import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import re
from datetime import datetime, timezone

import aiosqlite
import aiohttp
from urllib.parse import quote
from aiohttp import web
from cryptography.fernet import Fernet, InvalidToken
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton,
    KeyboardButtonRequestManagedBot, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DATABASE_PATH", "xenomaker.sqlite3")
FERNET_KEY = os.getenv("FERNET_KEY", "").strip()
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "5342599864,7060961318").split(",") if x.strip().isdigit()}
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("xenomaker")

KINDS = {
    "music": ("🎧 Musiqa studiyasi", "Tartibli audio katalog, trek tavsiflari, qidiruv va administrator orqali material qo‘shish."),
    "movie": ("🎬 Kino katalogi", "Video katalog, tavsiflar, qidiruv va administrator orqali yangi materiallarni joylash."),
    "friends": ("👥 Qiziqishlar jamoasi", "Ochiq profil, qiziqishlar bo‘yicha tanishish, profilni yashirish va maxfiylik boshqaruvi."),
    "shop": ("🛍 Onlayn do‘kon", "Mahsulot katalogi, narxlar, buyurtma yuborish va buyurtmalarni boshqarish.")
}
KIND_FEATURES = {
    "music": "🎧 MUSIQA STUDIYASI\n\n🎵 Audio katalog va trek tavsiflari\n🔎 Nomi bo‘yicha qidiruv\n📥 Admin tomonidan audio qo‘shish\n⚙️ Alohida boshqaruv paneli\n\nAdmin: /admin · Material qo‘shish: /additem",
    "movie": "🎬 KINO KATALOGI\n\n🎞 Video katalog va tavsiflar\n🔎 Nomi bo‘yicha qidiruv\n📥 Admin tomonidan video qo‘shish\n⚙️ Alohida boshqaruv paneli\n\nFaqat tarqatishga ruxsat berilgan kontent.\nAdmin: /admin · Material qo‘shish: /additem",
    "friends": "👥 QIZIQISHLAR JAMOASI\n\n👤 Ochiq profil yaratish\n🔎 Boshqa profillarni ko‘rish\n🚫 Keraksiz profilni yashirish\n🛡 Profilni o‘chirish va maxfiylik\n\nRomantik tanishuv emas. Profilga maxfiy ma’lumot kiritmang.",
    "shop": "🛍 ONLAYN DO‘KON\n\n📦 Mahsulotlar katalogi\n💳 Narx va tavsiflar\n🛒 Buyurtma yuborish\n📋 Buyurtmalar tarixini ko‘rish\n⚙️ Admin panel va buyurtmalar\n\nAdmin: /admin · Mahsulot qo‘shish: /additem"
}

db: aiosqlite.Connection | None = None
cipher: Fernet | None = None
manager: Bot | None = None
child_tasks: dict[int, asyncio.Task] = {}
child_bots: dict[int, Bot] = {}
user_state: dict[int, tuple[str, str | None]] = {}

def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Bot yaratish"), KeyboardButton(text="🤖 Botlarim")],
            [KeyboardButton(text="📖 Qo‘llanma"), KeyboardButton(text="👤 Profilim")],
            [KeyboardButton(text="💎 Premium"), KeyboardButton(text="🆘 Yordam")],
            [KeyboardButton(text="🌐 Til")]
        ], resize_keyboard=True, is_persistent=True
    )

def type_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎵 Musiqa", callback_data="kind:music"),
         InlineKeyboardButton(text="🎬 Kino", callback_data="kind:movie")],
        [InlineKeyboardButton(text="💞 Do‘stlar", callback_data="kind:friends"),
         InlineKeyboardButton(text="🛒 Do‘kon", callback_data="kind:shop")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="home")]
    ])

def kind_actions(kind: str):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆕 Yangi bot yaratish", callback_data=f"new:{kind}")],
        [InlineKeyboardButton(text="🔑 Token orqali ulash", callback_data=f"token:{kind}")],
        [InlineKeyboardButton(text="👀 Namunani ko‘rish", callback_data=f"sample:{kind}")],
        [InlineKeyboardButton(text="⬅️ Boshqa tur", callback_data="types")]
    ])

def bot_panel(bot_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika", callback_data=f"stats:{bot_id}"),
         InlineKeyboardButton(text="✉️ Xabar yuborish", callback_data=f"broadcast:{bot_id}")],
        [InlineKeyboardButton(text="⚙️ Sozlamalar", callback_data=f"settings:{bot_id}"),
         InlineKeyboardButton(text="📝 Salomlashish", callback_data=f"greeting:{bot_id}")],
        [InlineKeyboardButton(text="📢 Majburiy obuna", callback_data=f"subscription:{bot_id}"),
         InlineKeyboardButton(text="👮 Adminlar", callback_data=f"admins:{bot_id}")],
        [InlineKeyboardButton(text="⏸ To‘xtatish", callback_data=f"pause:{bot_id}"),
         InlineKeyboardButton(text="▶️ Yoqish", callback_data=f"resume:{bot_id}")],
        [InlineKeyboardButton(text="🗑 O‘chirish", callback_data=f"delete:{bot_id}")],
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data="bots")]
    ])

async def init_db():
    global db
    db = await aiosqlite.connect(DB_PATH)
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("""CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, created_at TEXT)""")
    await db.execute("""CREATE TABLE IF NOT EXISTS bots(
        bot_id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL, username TEXT, name TEXT,
        kind TEXT NOT NULL, token_enc TEXT NOT NULL, active INTEGER DEFAULT 1,
        greeting TEXT DEFAULT '', required_channel TEXT DEFAULT '', created_at TEXT)""")
    await db.execute("""CREATE TABLE IF NOT EXISTS bot_users(
        bot_id INTEGER NOT NULL, user_id INTEGER NOT NULL, first_seen TEXT,
        PRIMARY KEY(bot_id,user_id))""")
    await db.execute("""CREATE TABLE IF NOT EXISTS bot_admins(
        bot_id INTEGER NOT NULL, user_id INTEGER NOT NULL, PRIMARY KEY(bot_id,user_id))""")
    await db.execute("""CREATE TABLE IF NOT EXISTS catalog_items(
        item_id INTEGER PRIMARY KEY AUTOINCREMENT, bot_id INTEGER NOT NULL,
        title TEXT NOT NULL, description TEXT DEFAULT '', price TEXT DEFAULT '',
        file_id TEXT DEFAULT '', file_type TEXT DEFAULT '', created_at TEXT)""")
    await db.execute("""CREATE TABLE IF NOT EXISTS shop_orders(
        order_id INTEGER PRIMARY KEY AUTOINCREMENT, bot_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL, item_id INTEGER NOT NULL, status TEXT DEFAULT 'new',
        created_at TEXT)""")
    await db.execute("""CREATE TABLE IF NOT EXISTS friend_profiles(
        bot_id INTEGER NOT NULL, user_id INTEGER NOT NULL, display_name TEXT NOT NULL,
        interests TEXT NOT NULL, bio TEXT DEFAULT '', created_at TEXT,
        PRIMARY KEY(bot_id,user_id))""")
    await db.execute("""CREATE TABLE IF NOT EXISTS friend_blocks(
        bot_id INTEGER NOT NULL, user_id INTEGER NOT NULL, blocked_id INTEGER NOT NULL,
        PRIMARY KEY(bot_id,user_id,blocked_id))""")
    await db.execute("""CREATE TABLE IF NOT EXISTS music_likes(
        bot_id INTEGER NOT NULL, user_id INTEGER NOT NULL, item_id INTEGER NOT NULL,
        PRIMARY KEY(bot_id,user_id,item_id))""")
    await db.commit()

def encrypt_token(token: str) -> str:
    if cipher is None:
        raise RuntimeError("FERNET_KEY sozlanmagan")
    return cipher.encrypt(token.encode()).decode()

def decrypt_token(value: str) -> str:
    if cipher is None:
        raise RuntimeError("FERNET_KEY sozlanmagan")
    return cipher.decrypt(value.encode()).decode()

async def save_user(user):
    await db.execute(
        "INSERT INTO users(user_id,username,first_name,created_at) VALUES(?,?,?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,first_name=excluded.first_name",
        (user.id, user.username or "", user.first_name or "", datetime.now(timezone.utc).isoformat())
    )
    await db.commit()

async def save_bot(owner_id: int, bot_id: int, username: str, name: str, kind: str, token: str):
    await db.execute(
        "INSERT OR REPLACE INTO bots(bot_id,owner_id,username,name,kind,token_enc,active,greeting,required_channel,created_at) "
        "VALUES(?,?,?,?,?,?,1,'','',?)",
        (bot_id, owner_id, username, name, kind, encrypt_token(token), datetime.now(timezone.utc).isoformat())
    )
    await db.commit()

async def get_owned_bot(owner_id: int, bot_id: int):
    cur = await db.execute("SELECT bot_id,owner_id,username,name,kind,token_enc,active,greeting,required_channel FROM bots WHERE bot_id=? AND owner_id=?", (bot_id, owner_id))
    return await cur.fetchone()

def template_keyboard(kind: str, bot_id: int | None = None):
    layouts = {
        "music": [["🎧 Musiqa katalogi", "🔎 Qidirish"], ["ℹ️ Loyiha haqida"]],
        "movie": [["🎬 Filmlar katalogi", "🔎 Qidirish"], ["🗂 Janrlar", "ℹ️ Loyiha haqida"]],
        "shop": [["🛍 Mahsulotlar", "🛒 Buyurtmalarim"], ["📞 Aloqa", "ℹ️ Do‘kon haqida"]],
        "friends": [["👤 Profil yaratish", "🔎 Do‘stlarni ko‘rish"], ["🛡 Maxfiylik", "ℹ️ Qoidalar"]]
    }
    rows = [[KeyboardButton(text=item) for item in line] for line in layouts.get(kind, [["ℹ️ Ma’lumot"]])]
    if bot_id is not None:
        public_url = os.getenv("PUBLIC_URL", "https://bot-builder-28lg.onrender.com").rstrip("/")
        rows.insert(0, [KeyboardButton(
            text="🚀 Mini App ochish",
            web_app=WebAppInfo(url=f"{public_url}/{'music' if kind == 'music' else 'miniapp'}?bot_id={bot_id}")
        )])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


def template_intro(kind: str):
    intros = {
        "music": "🎧 MUSIQA STUDIYASI\n\nSevimli audio materiallaringizni tartibli katalogdan toping.\n\n• Audio katalog va qidiruv\n• Har bir trek uchun tavsif\n• Yangi materiallar muntazam qo‘shiladi",
        "movie": "🎬 KINO KATALOGI\n\nRuxsat etilgan video materiallarni yagona katalogda toping.\n\n• Film va videolar katalogi\n• Janrlar bo‘yicha saralash\n• Qisqa tavsif va qidiruv",
        "shop": "🛍 ONLAYN DO‘KON\n\nMahsulotlarni ko‘ring va buyurtmangizni Telegram orqali yuboring.\n\n• Mahsulotlar katalogi\n• Narx va tavsiflar\n• Buyurtma holatini do‘kon egasi bilan aniqlash",
        "friends": "👥 QIZIQISHLAR JAMOASI\n\nUmumiy qiziqishlar asosida yangi tanishlar toping.\n\n• O‘zingiz haqingizda qisqa profil\n• Qiziqishlar bo‘yicha tanishuv\n• Bloklash va maxfiylik boshqaruvi\n\nShaxsiy yoki maxfiy ma’lumotlarni profilingizga yozmang."
    }
    return intros.get(kind, "Xush kelibsiz!")


async def child_is_admin(bot_id: int, user_id: int):
    cur = await db.execute("SELECT owner_id FROM bots WHERE bot_id=?", (bot_id,))
    row = await cur.fetchone()
    if row and row[0] == user_id:
        return True
    cur = await db.execute("SELECT 1 FROM bot_admins WHERE bot_id=? AND user_id=?", (bot_id, user_id))
    return await cur.fetchone() is not None


async def start_child(bot_id: int, token: str):
    if bot_id in child_tasks and not child_tasks[bot_id].done():
        return
    child = Bot(token=token)
    try:
        await child.get_me()
    except TelegramUnauthorizedError:
        await child.session.close()
        raise
    dp = Dispatcher()
    child_state: dict[int, str] = {}

    async def record_user(message: Message):
        if message.from_user:
            await db.execute(
                "INSERT OR IGNORE INTO bot_users(bot_id,user_id,first_seen) VALUES(?,?,?)",
                (bot_id, message.from_user.id, datetime.now(timezone.utc).isoformat())
            )
            await db.commit()

    async def child_start(message: Message):
        if not message.from_user or message.chat.type != "private":
            return
        await record_user(message)
        row = await db.execute("SELECT greeting,required_channel,active,kind FROM bots WHERE bot_id=?", (bot_id,))
        settings = await row.fetchone()
        if not settings or not settings[2]:
            await message.answer("Bot vaqtincha to‘xtatilgan.")
            return
        channel = settings[1]
        if channel:
            try:
                member = await child.get_chat_member(channel, message.from_user.id)
                if member.status not in ("member", "administrator", "creator"):
                    await message.answer(
                        f"Botdan foydalanish uchun {channel} kanaliga obuna bo‘ling.",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                            InlineKeyboardButton(text="🔄 Obunani tekshirish", callback_data="check_subscription")
                        ]])
                    )
                    return
            except Exception:
                await message.answer("Obunani tekshirib bo‘lmadi. Kanal username va bot adminligini tekshiring.")
                return
        greeting = settings[0] or template_intro(settings[3])
        await message.answer(greeting, reply_markup=template_keyboard(settings[3], bot_id))

    async def show_catalog(message: Message, search: str = ""):
        # Search in Python so Uzbek letters, apostrophes and mixed letter case work consistently.
        cur = await db.execute(
            "SELECT item_id,title,description,price FROM catalog_items "
            "WHERE bot_id=? ORDER BY item_id DESC LIMIT 1000",
            (bot_id,)
        )
        all_rows = await cur.fetchall()
        query = " ".join((search or "").casefold().split())
        if query:
            terms = [term for term in re.findall(r"[\w‘’ʻʼ'-]+", query, flags=re.UNICODE) if term]
            rows = []
            for row in all_rows:
                haystack = " ".join((row[1] or "", row[2] or "")).casefold()
                normalized = " ".join(haystack.split())
                if all(term in normalized for term in terms):
                    rows.append(row)
                if len(rows) >= 20:
                    break
        else:
            rows = all_rows[:20]
        if not rows:
            if not all_rows:
                answer = "Katalog hozircha bo‘sh. Admin /additem orqali audio qo‘shishi kerak."
            else:
                answer = f"«{search[:80]}» bo‘yicha natija topilmadi. Boshqa kalit so‘z bilan qidiring."
            await message.answer(answer, reply_markup=template_keyboard(
                (await (await db.execute("SELECT kind FROM bots WHERE bot_id=?", (bot_id,))).fetchone())[0], bot_id
            ))
            return
        buttons = []
        for item_id, title, description, price in rows:
            label = title[:35] + (f" · {price}" if price else "")
            buttons.append([InlineKeyboardButton(text=label[:60], callback_data=f"item:{item_id}")])
        await message.answer(
            (f"🔎 «{search[:60]}» bo‘yicha {len(rows)} ta natija" if query else f"📚 KATALOG | {len(rows)} ta material")
            + "\nMaterialni ochish uchun tanlang:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )

    async def child_admin(message: Message):
        if not message.from_user or not await child_is_admin(bot_id, message.from_user.id):
            await message.answer("Bu bo‘lim faqat bot administratorlari uchun.")
            return
        total = await db.execute("SELECT COUNT(*) FROM bot_users WHERE bot_id=?", (bot_id,))
        users = (await total.fetchone())[0]
        items = await db.execute("SELECT COUNT(*) FROM catalog_items WHERE bot_id=?", (bot_id,))
        item_count = (await items.fetchone())[0]
        orders = await db.execute("SELECT COUNT(*) FROM shop_orders WHERE bot_id=? AND status='new'", (bot_id,))
        order_count = (await orders.fetchone())[0]
        await message.answer(
            "⚙️ BOT BOSHQARUVI\n\n"
            f"👥 Foydalanuvchilar: {users}\n"
            f"📦 Katalog elementlari: {item_count}\n"
            f"🧾 Yangi buyurtmalar: {order_count}\n\n"
            "Material qo‘shish: /additem\n"
            "Buyurtmalarni ko‘rish: /orders\n"
            "Yordam: /help"
        )

    async def add_item(message: Message):
        if not message.from_user or not await child_is_admin(bot_id, message.from_user.id):
            await message.answer("Bu amal faqat bot administratorlari uchun.")
            return
        child_state[message.from_user.id] = "add_item"
        await message.answer(
            "Yangi katalog elementi yuboring.\n\n"
            "Musiqa botida audio, kino botida video, do‘konda mahsulot rasmi yoki matn yuboring.\n"
            "Xabar izohini quyidagi tartibda yozing:\n"
            "Nomi | Tavsif | Narx (ixtiyoriy)\n\n"
            "Bekor qilish: /cancel"
        )

    async def child_media(message: Message):
        if not message.from_user or child_state.get(message.from_user.id) != "add_item":
            return
        if not await child_is_admin(bot_id, message.from_user.id):
            child_state.pop(message.from_user.id, None)
            return
        media = message.audio or message.video or message.photo[-1] if message.photo else None
        if message.audio:
            media, file_type = message.audio, "audio"
        elif message.video:
            media, file_type = message.video, "video"
        elif message.photo:
            media, file_type = message.photo[-1], "photo"
        else:
            media, file_type = None, ""
        raw = (message.caption or message.text or "").strip()
        parts = [part.strip() for part in raw.split("|", 2)]
        title = parts[0] if parts and parts[0] else "Nomsiz material"
        description = parts[1] if len(parts) > 1 else ""
        price = parts[2] if len(parts) > 2 else ""
        if not media and not raw:
            await message.answer("Matn yoki media yuboring. Format: Nomi | Tavsif | Narx")
            return
        await db.execute(
            "INSERT INTO catalog_items(bot_id,title,description,price,file_id,file_type,created_at) VALUES(?,?,?,?,?,?,?)",
            (bot_id, title[:120], description[:700], price[:40], media.file_id if media else "", file_type,
             datetime.now(timezone.utc).isoformat())
        )
        await db.commit()
        child_state.pop(message.from_user.id, None)
        await message.answer(f"✅ «{title[:100]}» katalogga qo‘shildi.", reply_markup=template_keyboard(
            (await (await db.execute("SELECT kind FROM bots WHERE bot_id=?", (bot_id,))).fetchone())[0], bot_id
        ))

    async def child_text(message: Message):
        if not message.from_user or message.chat.type != "private":
            return
        await record_user(message)
        uid = message.from_user.id
        text_value = (message.text or "").strip()
        row = await db.execute("SELECT kind,active FROM bots WHERE bot_id=?", (bot_id,))
        info = await row.fetchone()
        if not info or not info[1]:
            await message.answer("Bot vaqtincha to‘xtatilgan.")
            return
        kind = info[0]
        if child_state.get(uid) == "add_item":
            await child_media(message)
            return
        if child_state.get(uid) == "search":
            if text_value in ("❌ Bekor qilish", "/cancel"):
                child_state.pop(uid, None)
                await message.answer("Qidiruv bekor qilindi.", reply_markup=template_keyboard(kind, bot_id))
                return
            child_state.pop(uid, None)
            await show_catalog(message, text_value[:100])
            return
        if child_state.get(uid) == "friend_profile":
            parts = [part.strip() for part in text_value.split("|", 2)]
            if len(parts) < 2 or not parts[0] or not parts[1]:
                await message.answer("Format: Ismingiz | Qiziqishlaringiz | Qisqa bio (ixtiyoriy)")
                return
            await db.execute(
                "INSERT INTO friend_profiles(bot_id,user_id,display_name,interests,bio,created_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(bot_id,user_id) DO UPDATE SET display_name=excluded.display_name,interests=excluded.interests,bio=excluded.bio",
                (bot_id, uid, parts[0][:60], parts[1][:180], parts[2][:300] if len(parts) > 2 else "",
                 datetime.now(timezone.utc).isoformat())
            )
            await db.commit()
            child_state.pop(uid, None)
            await message.answer("✅ Profilingiz saqlandi. Uni /find orqali ko‘rish mumkin.", reply_markup=template_keyboard(kind, bot_id))
            return
        if text_value in ("🎧 Musiqa katalogi", "🎬 Filmlar katalogi", "🛍 Mahsulotlar"):
            await show_catalog(message)
        elif text_value == "🔎 Qidirish":
            child_state[uid] = "search"
            await message.answer("Qo‘shiq nomi, ijrochi yoki tavsifdan kalit so‘z yuboring. Bir nechta so‘z yozsangiz, hammasi qidiriladi. Bekor qilish: /cancel")
        elif text_value == "🗂 Janrlar":
            await show_catalog(message)
        elif text_value == "🛒 Buyurtmalarim":
            cur = await db.execute(
                "SELECT o.order_id,i.title,o.status,o.created_at FROM shop_orders o "
                "JOIN catalog_items i ON i.item_id=o.item_id WHERE o.bot_id=? AND o.user_id=? ORDER BY o.order_id DESC LIMIT 10",
                (bot_id, uid)
            )
            rows = await cur.fetchall()
            if not rows:
                await message.answer("Sizda hali buyurtmalar yo‘q.")
            else:
                lines = ["📦 BUYURTMALARIM"]
                lines.extend([f"#{oid} · {title} · {status}" for oid, title, status, created in rows])
                await message.answer("\n".join(lines))
        elif text_value == "📞 Aloqa":
            cur = await db.execute("SELECT owner_id FROM bots WHERE bot_id=?", (bot_id,))
            owner = (await cur.fetchone())[0]
            await message.answer(f"Do‘kon egasiga murojaat qilish uchun: Telegram ID {owner}")
        elif text_value == "👤 Profil yaratish" or text_value == "/profile":
            child_state[uid] = "friend_profile"
            await message.answer("Profil ma’lumotlarini yuboring:\nIsmingiz | Qiziqishlaringiz | Qisqa bio (ixtiyoriy)\n\nOchiq joylanadigan ma’lumotlarni ehtiyotkorlik bilan tanlang.")
        elif text_value in ("🔎 Do‘stlarni ko‘rish", "/find"):
            cur = await db.execute(
                "SELECT user_id,display_name,interests,bio FROM friend_profiles "
                "WHERE bot_id=? AND user_id!=? ORDER BY created_at DESC LIMIT 20",
                (bot_id, uid)
            )
            profiles = await cur.fetchall()
            shown = 0
            for profile_id, display_name, interests, bio in profiles:
                blocked = await db.execute(
                    "SELECT 1 FROM friend_blocks WHERE bot_id=? AND ((user_id=? AND blocked_id=?) OR (user_id=? AND blocked_id=?))",
                    (bot_id, uid, profile_id, profile_id, uid)
                )
                if await blocked.fetchone():
                    continue
                await message.answer(
                    f"👤 {display_name}\n⭐ Qiziqishlar: {interests}\n{bio or ''}",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(text="🚫 Profilni yashirish", callback_data=f"block:{profile_id}")
                    ]])
                )
                shown += 1
                if shown >= 10:
                    break
            if not shown:
                await message.answer("Hozircha ko‘rsatish uchun profil yo‘q.")
        elif text_value == "🛡 Maxfiylik":
            await message.answer("Maxfiylik: faqat o‘zingiz yuborgan profil matni ko‘rinadi. Profilingizni o‘chirish uchun /deleteprofile, boshqa profilni yashirish uchun «Profilni yashirish» tugmasini bosing.")
        elif text_value == "ℹ️ Qoidalar":
            await message.answer("Qoidalar:\n• Hurmat bilan muloqot qiling.\n• Shaxsiy ma’lumot va manzillarni ulashmang.\n• Noqulay xabarlarni bloklang va bot egasiga xabar bering.")
        elif text_value in ("ℹ️ Loyiha haqida", "ℹ️ Do‘kon haqida"):
            await message.answer(template_intro(kind))
        else:
            await message.answer("Menyudan kerakli bo‘limni tanlang.", reply_markup=template_keyboard(kind, bot_id))

    async def child_command_profile(message: Message):
        if message.from_user:
            child_state[message.from_user.id] = "friend_profile"
            await message.answer("Format: Ismingiz | Qiziqishlaringiz | Qisqa bio (ixtiyoriy)")

    async def child_find(message: Message):
        if message.from_user:
            await child_text(message)

    async def child_delete_profile(message: Message):
        if message.from_user:
            await db.execute("DELETE FROM friend_profiles WHERE bot_id=? AND user_id=?", (bot_id, message.from_user.id))
            await db.commit()
            await message.answer("Profilingiz o‘chirildi.")

    async def child_orders(message: Message):
        if not message.from_user or not await child_is_admin(bot_id, message.from_user.id):
            await message.answer("Bu bo‘lim faqat administratorlar uchun.")
            return
        cur = await db.execute(
            "SELECT o.order_id,o.user_id,i.title,o.created_at FROM shop_orders o "
            "JOIN catalog_items i ON i.item_id=o.item_id WHERE o.bot_id=? AND o.status='new' ORDER BY o.order_id DESC LIMIT 20",
            (bot_id,)
        )
        rows = await cur.fetchall()
        if not rows:
            await message.answer("Yangi buyurtmalar yo‘q.")
            return
        for order_id, user_id, title, created in rows:
            await message.answer(
                f"🧾 Buyurtma #{order_id}\nMahsulot: {title}\nMijoz ID: {user_id}\nSana: {created[:16]}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="✅ Qabul qilindi", callback_data=f"orderdone:{order_id}")
                ]])
            )

    async def child_callback(call: CallbackQuery):
        data = call.data or ""
        if data == "check_subscription":
            row = await db.execute("SELECT required_channel FROM bots WHERE bot_id=?", (bot_id,))
            channel = (await row.fetchone())[0]
            try:
                member = await child.get_chat_member(channel, call.from_user.id)
                if member.status in ("member", "administrator", "creator"):
                    await call.message.answer("✅ Obuna tasdiqlandi.", reply_markup=template_keyboard(
                        (await (await db.execute("SELECT kind FROM bots WHERE bot_id=?", (bot_id,))).fetchone())[0], bot_id
                    ))
                else:
                    await call.answer("Avval kanalga obuna bo‘ling.", show_alert=True)
                    return
            except Exception:
                await call.answer("Obunani tekshirib bo‘lmadi.", show_alert=True)
                return
        elif data.startswith("item:"):
            item_id = int(data.split(":", 1)[1])
            cur = await db.execute(
                "SELECT title,description,price,file_id,file_type FROM catalog_items WHERE bot_id=? AND item_id=?",
                (bot_id, item_id)
            )
            item = await cur.fetchone()
            if item:
                title, description, price, file_id, file_type = item
                details = f"**{title}**\n{description or ''}"
                if price:
                    details += f"\nNarx: {price}"
                if file_id and file_type == "audio":
                    await call.message.answer_audio(file_id, caption=details)
                elif file_id and file_type == "video":
                    await call.message.answer_video(file_id, caption=details)
                elif file_id and file_type == "photo":
                    await call.message.answer_photo(file_id, caption=details)
                else:
                    await call.message.answer(details)
                kind_cur = await db.execute("SELECT kind FROM bots WHERE bot_id=?", (bot_id,))
                kind = (await kind_cur.fetchone())[0]
                if kind == "shop":
                    await call.message.answer(
                        "Ushbu mahsulotga buyurtma berasizmi?",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                            InlineKeyboardButton(text="🛒 Buyurtma berish", callback_data=f"order:{item_id}")
                        ]])
                    )
        elif data.startswith("order:"):
            item_id = int(data.split(":", 1)[1])
            cur = await db.execute("SELECT title FROM catalog_items WHERE bot_id=? AND item_id=?", (bot_id, item_id))
            item = await cur.fetchone()
            if item:
                await db.execute(
                    "INSERT INTO shop_orders(bot_id,user_id,item_id,created_at) VALUES(?,?,?,?)",
                    (bot_id, call.from_user.id, item_id, datetime.now(timezone.utc).isoformat())
                )
                await db.commit()
                owner_cur = await db.execute("SELECT owner_id FROM bots WHERE bot_id=?", (bot_id,))
                owner_id = (await owner_cur.fetchone())[0]
                username = f"@{call.from_user.username}" if call.from_user.username else "Username yo‘q"
                await child.send_message(owner_id, f"🧾 Yangi buyurtma\nMahsulot: {item[0]}\nMijoz: {username}\nBuyurtma bot ichida saqlandi.")
                await call.message.answer("✅ Buyurtma qabul qilindi. Do‘kon egasi siz bilan bog‘lanadi.")
        elif data.startswith("block:"):
            blocked_id = int(data.split(":", 1)[1])
            if blocked_id != call.from_user.id:
                await db.execute("INSERT OR IGNORE INTO friend_blocks(bot_id,user_id,blocked_id) VALUES(?,?,?)",
                                 (bot_id, call.from_user.id, blocked_id))
                await db.commit()
                await call.message.edit_reply_markup(reply_markup=None)
        elif data.startswith("orderdone:"):
            if not await child_is_admin(bot_id, call.from_user.id):
                await call.answer("Ruxsat yo‘q", show_alert=True)
                return
            order_id = int(data.split(":", 1)[1])
            await db.execute("UPDATE shop_orders SET status='accepted' WHERE bot_id=? AND order_id=?", (bot_id, order_id))
            await db.commit()
            await call.message.edit_reply_markup(reply_markup=None)
            await call.answer("Buyurtma qabul qilindi.")
            return
        await call.answer()


    async def child_webapp_data(message: Message):
        if not message.from_user or not message.web_app_data:
            return
        try:
            payload = json.loads(message.web_app_data.data)
            action = payload.get("action")
            if action == "open_item":
                item_id = int(payload.get("item_id", 0))
                cur = await db.execute(
                    "SELECT title,description,price,file_id,file_type FROM catalog_items WHERE bot_id=? AND item_id=?",
                    (bot_id, item_id)
                )
                item = await cur.fetchone()
                if not item:
                    await message.answer("Material topilmadi.")
                    return
                title, description, price, file_id, file_type = item
                caption = f"{title}\\n{description or ''}" + (f"\\nNarx: {price}" if price else "")
                if file_id and file_type == "audio":
                    await message.answer_audio(file_id, caption=caption)
                elif file_id and file_type == "video":
                    await message.answer_video(file_id, caption=caption)
                elif file_id and file_type == "photo":
                    await message.answer_photo(file_id, caption=caption)
                else:
                    await message.answer(caption)
            elif action == "hide_profile":
                blocked_id = int(payload.get("user_id", 0))
                if blocked_id and blocked_id != message.from_user.id:
                    await db.execute(
                        "INSERT OR IGNORE INTO friend_blocks(bot_id,user_id,blocked_id) VALUES(?,?,?)",
                        (bot_id, message.from_user.id, blocked_id)
                    )
                    await db.commit()
                    await message.answer("Profil yashirildi.")
        except (ValueError, TypeError, json.JSONDecodeError):
            await message.answer("Mini App so‘rovi noto‘g‘ri.")

    dp.message.register(child_start, CommandStart())
    dp.message.register(child_admin, Command("admin"))
    dp.message.register(add_item, Command("additem"))
    dp.message.register(child_orders, Command("orders"))
    async def child_search_command(message: Message):
        if not message.from_user:
            return
        query = (message.text or "").partition(" ")[2].strip()
        if query:
            await show_catalog(message, query[:100])
        else:
            child_state[message.from_user.id] = "search"
            await message.answer("Qidirish uchun nom yoki kalit so‘zni yuboring. Bekor qilish: /cancel")
    dp.message.register(child_search_command, Command("search"))
    dp.message.register(child_command_profile, Command("profile"))
    dp.message.register(child_find, Command("find"))
    dp.message.register(child_delete_profile, Command("deleteprofile"))
    async def child_cancel(message: Message):
        if message.from_user:
            child_state.pop(message.from_user.id, None)
        kind_cur = await db.execute("SELECT kind FROM bots WHERE bot_id=?", (bot_id,))
        kind = (await kind_cur.fetchone())[0]
        await message.answer("Jarayon bekor qilindi.", reply_markup=template_keyboard(kind, bot_id))

    dp.message.register(child_cancel, Command("cancel"))
    dp.message.register(child_webapp_data, F.web_app_data)
    dp.message.register(child_media, F.audio | F.video | F.photo)
    dp.message.register(child_text, F.text)
    dp.callback_query.register(child_callback)
    await child.delete_webhook(drop_pending_updates=False)
    task = asyncio.create_task(dp.start_polling(child, allowed_updates=dp.resolve_used_update_types()))
    child_bots[bot_id] = child
    child_tasks[bot_id] = task

async def load_children():
    cur = await db.execute("SELECT bot_id,token_enc,active FROM bots")
    for bot_id, encrypted, active in await cur.fetchall():
        if not active:
            continue
        try:
            await start_child(bot_id, decrypt_token(encrypted))
        except TelegramUnauthorizedError:
            log.error("Bot tokeni yaroqsiz, bot vaqtincha to‘xtatildi: %s", bot_id)
            await db.execute("UPDATE bots SET active=0 WHERE bot_id=?", (bot_id,))
            await db.commit()
        except Exception:
            log.exception("Botni ishga tushirib bo‘lmadi: %s", bot_id)

async def stop_child(bot_id: int):
    task = child_tasks.pop(bot_id, None)
    child = child_bots.pop(bot_id, None)
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    if child:
        await child.session.close()

async def cmd_start(message: Message):
    await save_user(message.from_user)
    await message.answer(
        "✨🚀━━━━━━━━━━━━🚀✨\n"
        "   𝗫𝗘𝗡𝗢𝗠𝗔𝗞𝗘𝗥 | 𝗕𝗢𝗧 𝗦𝗧𝗨𝗗𝗜𝗢\n"
        "✨🚀━━━━━━━━━━━━🚀✨\n\n"
        "🤖 𝗢‘𝘇 𝗧𝗲𝗹𝗲𝗴𝗿𝗮𝗺 𝗯𝗼𝘁𝗶𝗻𝗴𝗶𝘇𝗻𝗶 𝘆𝗮𝗿𝗮𝘁𝗶𝗻𝗴 𝘃𝗮 𝗯𝗼𝘀𝗵𝗾𝗮𝗿𝗶𝗻𝗴! 🎛\n\n"
        "💡 Dasturlash shart emas!\n"
        "👇 Kerakli bo‘limni tanlang va bosqichlarni bajaring.\n\n"
        "💎━━━━━━━━━━━━━━💎\n"
        "➕ 𝗕𝗼𝘁 𝘆𝗮𝗿𝗮𝘁𝗶𝘀𝗵 — yangi loyiha boshlash 🆕\n"
        "🤖 𝗕𝗼𝘁𝗹𝗮𝗿𝗶𝗺 — botlaringizni boshqarish ⚙️\n"
        "📖 𝗤𝗼‘𝗹𝗹𝗮𝗻𝗺𝗮 — foydalanish yo‘riqnomasi 🧭\n"
        "💎━━━━━━━━━━━━━━💎\n\n"
        "🎉 𝗫𝘂𝘀𝗵 𝗸𝗲𝗹𝗶𝗯𝘀𝗶𝘇! 🤝🔥",
        reply_markup=main_menu()
    )

async def cmd_create(message: Message):
    await message.answer(
        "BOT TURINI TANLANG\n\n"
        "🎵 Musiqa — audio katalog va qidiruv\n"
        "🎬 Kino — video katalog va janrlar\n"
        "💞 Do‘stlar — qiziqishlar bo‘yicha do‘st topish\n"
        "🛒 Do‘kon — mahsulot va buyurtmalar\n\n"
        "Davom etish uchun turini tanlang.",
        reply_markup=type_menu()
    )

async def cmd_bots(message: Message):
    cur = await db.execute("SELECT bot_id,name,username,kind,active FROM bots WHERE owner_id=? ORDER BY created_at DESC", (message.from_user.id,))
    rows = await cur.fetchall()
    if not rows:
        await message.answer("Hozircha botlaringiz yo‘q.", reply_markup=main_menu())
        return
    for bot_id, name, username, kind, active in rows:
        status = "Ishlayapti" if active else "To‘xtatilgan"
        await message.answer(f"🤖 {name}\n@{username}\n{KINDS.get(kind, (kind,''))[0]}\nHolati: {status}",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                 [InlineKeyboardButton(text="Boshqarish", callback_data=f"manage:{bot_id}")]
                             ]))

def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm:stats"),
         InlineKeyboardButton(text="👥 Foydalanuvchilar", callback_data="adm:users")],
        [InlineKeyboardButton(text="🤖 Barcha botlar", callback_data="adm:bots")],
        [InlineKeyboardButton(text="🟢 Faol botlar", callback_data="adm:active"),
         InlineKeyboardButton(text="🔴 To‘xtatilgan botlar", callback_data="adm:stopped")],
        [InlineKeyboardButton(text="🕒 Oxirgi yaratilgan botlar", callback_data="adm:recent")],
        [InlineKeyboardButton(text="📣 Umumiy xabar yuborish", callback_data="adm:broadcast")],
        [InlineKeyboardButton(text="🔄 Yangilash", callback_data="adm:home")]
    ])

async def send_admin_panel(message: Message):
    users_cur = await db.execute("SELECT COUNT(*) FROM users")
    users_total = (await users_cur.fetchone())[0]
    bots_cur = await db.execute("SELECT COUNT(*), COALESCE(SUM(active),0) FROM bots")
    bots_total, active_total = await bots_cur.fetchone()
    await message.answer(
        "🛡✨━━━━━━━━━━━━✨🛡\n"
        "   𝗫𝗲𝗻𝗼𝗠𝗮𝗸𝗲𝗿 | 𝗔𝗗𝗠𝗜𝗡 𝗣𝗔𝗡𝗘𝗟𝗜\n"
        "🛡✨━━━━━━━━━━━━✨🛡\n\n"
        "📊 𝗦𝘁𝗮𝘁𝗶𝘀𝘁𝗶𝗸𝗮\n\n"
        f"👥 Foydalanuvchilar: {users_total}\n"
        f"🤖 Jami botlar: {bots_total}\n"
        f"🟢 Ishlayotgan botlar: {active_total}\n"
        f"🔴 To‘xtatilgan botlar: {bots_total-active_total}\n\n"
        "💎━━━━━━━━━━━━━━💎\n"
        "⚙️ Boshqaruv uchun bo‘limni tanlang 👇",
        reply_markup=admin_menu()
    )

async def cmd_admin(message: Message):
    if not message.from_user or message.from_user.id not in ADMIN_IDS:
        await message.answer("Bu bo‘lim faqat platforma administratorlari uchun.")
        return
    await send_admin_panel(message)

async def cmd_profile(message: Message):
    cur = await db.execute("SELECT COUNT(*) FROM bots WHERE owner_id=?", (message.from_user.id,))
    count = (await cur.fetchone())[0]
    await message.answer(f"👤 Profilim\nID: {message.from_user.id}\nYaratilgan botlar: {count}\nTarif: Bepul")

async def cmd_help(message: Message):
    await message.answer("📖 Qo‘llanma\n1. Bot yaratish bo‘limiga kiring.\n2. Bot turini tanlang.\n3. Yangi bot yaratish tugmasini bosing va Telegram oynasida tasdiqlang.\n4. Botlarim bo‘limidan boshqaring.\n\nBotlar ishlashi uchun XenoMaker markaziy serveri doimiy ishlashi kerak.")

async def on_text(message: Message):
    text = (message.text or "").strip()
    if text == "➕ Bot yaratish":
        await cmd_create(message)
    elif text == "🤖 Botlarim":
        await cmd_bots(message)
    elif text == "📖 Qo‘llanma":
        await cmd_help(message)
    elif text == "👤 Profilim":
        await cmd_profile(message)
    elif text == "💎 Premium":
        await message.answer("Premium tarif hozircha yoqilmagan. Tariflar tayyor bo‘lganda shu yerda ko‘rinadi.")
    elif text == "🆘 Yordam":
        await message.answer("Yordam uchun ushbu bot egasiga murojaat qiling.")
    elif text == "🌐 Til":
        await message.answer("Hozircha interfeys o‘zbek tilida ishlaydi.")
    else:
        state = user_state.get(message.from_user.id)
        if not state:
            await message.answer("Menyudan bo‘lim tanlang.", reply_markup=main_menu())
            return
        action, kind = state
        if action == "token":
            token = text
            try:
                await message.delete()
            except Exception:
                pass
            if not re.fullmatch(r"\d{5,20}:[A-Za-z0-9_-]{20,}", token):
                await message.answer("Token formati noto‘g‘ri. Qayta yuboring yoki /cancel bosing.")
                return
            try:
                test = Bot(token)
                info = await test.get_me()
                await test.session.close()
                await save_bot(message.from_user.id, info.id, info.username or "", info.first_name, kind or "shop", token)
                try:
                    await start_child(info.id, token)
                except Exception:
                    await db.execute("DELETE FROM bots WHERE bot_id=? AND owner_id=?", (info.id, message.from_user.id))
                    await db.commit()
                    raise
                user_state.pop(message.from_user.id, None)
                await message.answer(f"✅ @{info.username} botingiz ulandi va ishga tushdi.", reply_markup=main_menu())
            except Exception:
                log.exception("Token orqali bot ulashda xatolik")
                await message.answer("Token tekshirilmadi yoki bot ishga tushmadi. Tokenni BotFather orqali tekshiring.")
        elif action == "greeting":
            cur = await db.execute("UPDATE bots SET greeting=? WHERE bot_id=? AND owner_id=?", (text[:1000], int(kind), message.from_user.id))
            await db.commit()
            user_state.pop(message.from_user.id, None)
            await message.answer("Salomlashish matni saqlandi.")
        elif action == "broadcast":
            bot_id = int(kind)
            row = await get_owned_bot(message.from_user.id, bot_id)
            if not row:
                await message.answer("Bot topilmadi.")
                return
            cur = await db.execute("SELECT user_id FROM bot_users WHERE bot_id=?", (bot_id,))
            recipients = await cur.fetchall()
            target = child_bots.get(bot_id)
            if not target:
                await message.answer("Bot hozir ishlamayapti.")
                return
            sent = 0
            for (uid,) in recipients:
                try:
                    await target.send_message(uid, text[:4000])
                    sent += 1
                    await asyncio.sleep(0.04)
                except Exception:
                    continue
            user_state.pop(message.from_user.id, None)
            await message.answer(f"Xabar {sent} ta foydalanuvchiga yuborildi.")
        elif action == "subscription":
            await db.execute("UPDATE bots SET required_channel=? WHERE bot_id=? AND owner_id=?", (text[:100], int(kind), message.from_user.id))
            await db.commit()
            user_state.pop(message.from_user.id, None)
            await message.answer("Majburiy obuna kanali saqlandi. Bot kanal administratori bo‘lishi kerak.")
        elif action == "admins":
            try:
                admin_id = int(text)
                await db.execute("INSERT OR IGNORE INTO bot_admins(bot_id,user_id) VALUES(?,?)", (int(kind), admin_id))
                await db.commit()
                await message.answer("Admin qo‘shildi.")
            except ValueError:
                await message.answer("Admin Telegram ID raqamini yuboring.")
        elif action == "admin_broadcast":
            if message.from_user.id not in ADMIN_IDS:
                user_state.pop(message.from_user.id, None)
                return
            cur = await db.execute("SELECT user_id FROM users")
            recipients = await cur.fetchall()
            sent = 0
            failed = 0
            for (target_id,) in recipients:
                try:
                    await manager.send_message(target_id, text[:4000])
                    sent += 1
                    await asyncio.sleep(0.04)
                except Exception:
                    failed += 1
            user_state.pop(message.from_user.id, None)
            await message.answer(f"Xabar yuborildi: {sent}\nYetkazilmadi: {failed}", reply_markup=admin_menu())
        elif action == "admin_bot_broadcast":
            if message.from_user.id not in ADMIN_IDS:
                user_state.pop(message.from_user.id, None)
                return
            bot_id = int(kind)
            cur = await db.execute("SELECT user_id FROM bot_users WHERE bot_id=?", (bot_id,))
            recipients = await cur.fetchall()
            target = child_bots.get(bot_id)
            if not target:
                await message.answer("Bot ishlamayapti. Avval uni qayta yoqing.")
                return
            sent = failed = 0
            for (target_id,) in recipients:
                try:
                    await target.send_message(target_id, text[:4000])
                    sent += 1
                    await asyncio.sleep(0.04)
                except Exception:
                    failed += 1
            user_state.pop(message.from_user.id, None)
            await message.answer(f"Bot xabari yuborildi: {sent}\nYetkazilmadi: {failed}", reply_markup=admin_menu())
        elif action == "admin_greeting":
            if message.from_user.id not in ADMIN_IDS:
                user_state.pop(message.from_user.id, None)
                return
            bot_id = int(kind)
            await db.execute("UPDATE bots SET greeting=? WHERE bot_id=?", (text[:1000], bot_id))
            await db.commit()
            user_state.pop(message.from_user.id, None)
            await message.answer("Bot salomlashish matni yangilandi.", reply_markup=admin_menu())
        elif action == "admin_rename":
            if message.from_user.id not in ADMIN_IDS:
                user_state.pop(message.from_user.id, None)
                return
            bot_id = int(kind)
            row = await db.execute("SELECT token_enc FROM bots WHERE bot_id=?", (bot_id,))
            token_row = await row.fetchone()
            if not token_row:
                await message.answer("Bot topilmadi.")
                return
            try:
                target = child_bots.get(bot_id)
                if not target:
                    target = Bot(decrypt_token(token_row[0]))
                await target.set_my_name(name=text[:64])
                await db.execute("UPDATE bots SET name=? WHERE bot_id=?", (text[:64], bot_id))
                await db.commit()
                if bot_id not in child_bots:
                    await target.session.close()
                user_state.pop(message.from_user.id, None)
                await message.answer("Bot nomi yangilandi.", reply_markup=admin_menu())
            except Exception:
                log.exception("Admin bot nomini o‘zgartira olmadi")
                await message.answer("Bot nomini o‘zgartirib bo‘lmadi. Bot API ruxsatini tekshiring.")
        else:
            await message.answer("Kutilayotgan ma’lumot topilmadi.")

async def on_callback(call: CallbackQuery):
    data = call.data or ""
    uid = call.from_user.id
    if data == "adm:home":
        if uid in ADMIN_IDS:
            await send_admin_panel(call.message)
        else:
            await call.answer("Ruxsat yo‘q", show_alert=True)
    elif data == "adm:stats":
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        users = await db.execute("SELECT COUNT(*) FROM users")
        bots = await db.execute("SELECT COUNT(*),COALESCE(SUM(active),0) FROM bots")
        total_users = (await users.fetchone())[0]
        total_bots, active_bots = await bots.fetchone()
        await call.message.answer(f"📊 PLATFORMА STATISTIKASI\n\nFoydalanuvchilar: {total_users}\nBotlar: {total_bots}\nFaol: {active_bots}\nTo‘xtatilgan: {total_bots-active_bots}", reply_markup=admin_menu())
    elif data in ("adm:users", "adm:active", "adm:stopped", "adm:recent"):
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        if data == "adm:users":
            cur = await db.execute("SELECT username,first_name FROM users ORDER BY created_at DESC LIMIT 20")
            rows = await cur.fetchall()
            total_cur = await db.execute("SELECT COUNT(*) FROM users")
            total = (await total_cur.fetchone())[0]
            lines = [f"👥 FOYDALANUVCHILAR: {total}", "", "Oxirgi 20 ta foydalanuvchi:"]
            lines.extend([f"• @{username}" if username else f"• {name or 'Nomsiz foydalanuvchi'}" for username, name in rows])
            await call.message.answer("\\n".join(lines), reply_markup=admin_menu())
        else:
            condition = "active=1" if data == "adm:active" else "active=0" if data == "adm:stopped" else None
            if data == "adm:recent":
                cur = await db.execute("SELECT name,username,active,created_at FROM bots ORDER BY created_at DESC LIMIT 10")
                heading = "🕒 OXIRGI 10 TA BOT"
            else:
                cur = await db.execute(f"SELECT name,username,active,created_at FROM bots WHERE {condition} ORDER BY created_at DESC LIMIT 30")
                heading = "🟢 FAOL BOTLAR" if data == "adm:active" else "🔴 TO‘XTATILGAN BOTLAR"
            rows = await cur.fetchall()
            lines = [heading, ""]
            lines.extend([f"• {name or 'Nomsiz'} (@{username}) — {'Faol' if active else 'To‘xtatilgan'}" for name, username, active, created in rows])
            if not rows:
                lines.append("Hozircha ro‘yxat bo‘sh.")
            await call.message.answer("\\n".join(lines), reply_markup=admin_menu())
    elif data == "adm:broadcast":
        if uid in ADMIN_IDS:
            user_state[uid] = ("admin_broadcast", None)
            await call.message.answer("Barcha XenoMaker foydalanuvchilariga yuboriladigan xabarni yozing. Bekor qilish: /cancel")
        else:
            await call.answer("Ruxsat yo‘q", show_alert=True)
    elif data == "adm:bots":
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        cur = await db.execute("SELECT bot_id,name,username,active FROM bots ORDER BY created_at DESC")
        rows = await cur.fetchall()
        if not rows:
            await call.message.answer("Hozircha yaratilgan botlar yo‘q.", reply_markup=admin_menu())
        else:
            for bid, name, username, active in rows:
                await call.message.answer(
                    f"🤖 {name}\n@{username}\nHolat: {'Faol' if active else 'To‘xtatilgan'}",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="Boshqarish", callback_data=f"adm:bot:{bid}")]
                    ])
                )
    elif data.startswith("adm:bot:"):
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        bid = int(data.rsplit(":", 1)[1])
        cur = await db.execute("SELECT name,username,active FROM bots WHERE bot_id=?", (bid,))
        row = await cur.fetchone()
        if row:
            await call.message.answer(
                f"🤖 {row[0]} (@{row[1]})\nHolat: {'Faol' if row[2] else 'To‘xtatilgan'}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="📊 Statistika", callback_data=f"adm:bstats:{bid}"),
                     InlineKeyboardButton(text="✉️ Xabar yuborish", callback_data=f"adm:bbroadcast:{bid}")],
                    [InlineKeyboardButton(text="✏️ Bot nomini o‘zgartirish", callback_data=f"adm:rename:{bid}")],
                    [InlineKeyboardButton(text="📝 Salomlashishni o‘zgartirish", callback_data=f"adm:greeting:{bid}")],
                    [InlineKeyboardButton(text="⏯ Faollikni almashtirish", callback_data=f"adm:toggle:{bid}")],
                    [InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:home")]
                ])
            )
    elif data.startswith("adm:bstats:"):
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        bid = int(data.rsplit(":", 1)[1])
        cur = await db.execute("SELECT name,username,active FROM bots WHERE bot_id=?", (bid,))
        row = await cur.fetchone()
        users = await db.execute("SELECT COUNT(*) FROM bot_users WHERE bot_id=?", (bid,))
        total = (await users.fetchone())[0]
        if row:
            await call.message.answer(f"📊 {row[0]} (@{row[1]})\nFoydalanuvchilar: {total}\nHolat: {'Faol' if row[2] else 'To‘xtatilgan'}")
    elif data.startswith("adm:bbroadcast:"):
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        bid = int(data.rsplit(":", 1)[1])
        user_state[uid] = ("admin_bot_broadcast", str(bid))
        await call.message.answer("Ushbu bot foydalanuvchilariga yuboriladigan xabarni yozing. Bekor qilish: /cancel")
    elif data.startswith("adm:greeting:"):
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        bid = int(data.rsplit(":", 1)[1])
        user_state[uid] = ("admin_greeting", str(bid))
        await call.message.answer("Yangi salomlashish matnini yuboring.")
    elif data.startswith("adm:rename:"):
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        bid = int(data.rsplit(":", 1)[1])
        user_state[uid] = ("admin_rename", str(bid))
        await call.message.answer("Botning yangi nomini yozing (64 belgigacha).")
    elif data.startswith("adm:toggle:"):
        if uid not in ADMIN_IDS:
            await call.answer("Ruxsat yo‘q", show_alert=True)
            return
        bid = int(data.rsplit(":", 1)[1])
        cur = await db.execute("SELECT token_enc,active FROM bots WHERE bot_id=?", (bid,))
        row = await cur.fetchone()
        if row:
            active = 0 if row[1] else 1
            await db.execute("UPDATE bots SET active=? WHERE bot_id=?", (active, bid))
            await db.commit()
            if active:
                await start_child(bid, decrypt_token(row[0]))
            else:
                await stop_child(bid)
            await call.message.answer("Bot qayta yoqildi." if active else "Bot to‘xtatildi.", reply_markup=admin_menu())
    elif data == "home":
        await call.message.answer("Asosiy menyu", reply_markup=main_menu())
    elif data == "types":
        await call.message.answer("Bot turini tanlang:", reply_markup=type_menu())
    elif data == "bots":
        cur = await db.execute("SELECT bot_id,name,username,kind,active FROM bots WHERE owner_id=? ORDER BY created_at DESC", (uid,))
        rows = await cur.fetchall()
        if not rows:
            await call.message.answer("Hozircha botlaringiz yo‘q.", reply_markup=main_menu())
        else:
            for bot_id, name, username, kind, active in rows:
                status = "Ishlayapti" if active else "To‘xtatilgan"
                await call.message.answer(f"🤖 {name}\n@{username}\n{KINDS.get(kind, (kind,''))[0]}\nHolati: {status}",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Boshqarish", callback_data=f"manage:{bot_id}")]]))
    elif data.startswith("kind:"):
        kind = data.split(":", 1)[1]
        title, description = KINDS[kind]
        await call.message.answer(
            f"{title.upper()} BOT\n\n"
            f"{description}\n\n"
            "IMKONIYATLAR\n"
            f"{KIND_FEATURES[kind].split(chr(10)+chr(10), 1)[-1]}\n\n"
            "Qanday davom etamiz?",
            reply_markup=kind_actions(kind)
        )
    elif data.startswith("sample:"):
        kind = data.split(":", 1)[1]
        await call.message.answer("NAMUNA\n\n" + KIND_FEATURES[kind] + "\n\nAssalomu alaykum! Botimizga xush kelibsiz.")
    elif data.startswith("new:"):
        kind = data.split(":", 1)[1]
        user_state[uid] = ("managed", kind)
        try:
            me = await manager.get_me()
            if not getattr(me, "can_manage_bots", False):
                await manager.set_my_settings(can_manage_bots=True)
                me = await manager.get_me()
            if not getattr(me, "can_manage_bots", False):
                user_state.pop(uid, None)
                await call.message.answer(
                    "Telegram bot yaratish huquqi hali yoqilmagan. "
                    "XenoMaker boshqaruvchi botiga BotFather sozlamalarida bot boshqarish ruxsatini bering."
                )
                return
            kb = ReplyKeyboardMarkup(keyboard=[[
                KeyboardButton(text="🆕 Telegram orqali bot yaratish",
                    request_managed_bot=KeyboardButtonRequestManagedBot(
                        request_id=call.message.message_id,
                        suggested_name="Yangi bot"
                    ))
            ]], resize_keyboard=True, one_time_keyboard=True)
            await call.message.answer(
                "Yangi bot yaratish uchun tugmani bosing. Telegram oynasida bot nomi va username tanlang, so‘ng XenoMaker bilan ulashni tasdiqlang.",
                reply_markup=kb
            )
        except Exception as exc:
            log.exception("Managed bot yaratish tugmasini tayyorlashda xatolik")
            user_state.pop(uid, None)
            await call.message.answer(
                "Telegram bot yaratish oynasini ochib bo‘lmadi. "
                "Boshqaruvchi bot ruxsati yoki Telegram API holatini tekshirish kerak."
            )
    elif data.startswith("token:"):
        kind = data.split(":", 1)[1]
        user_state[uid] = ("token", kind)
        await call.message.answer("Bot tokenini yuboring. Xabar tekshirilgach, o‘chirib tashlanadi. Tokenni boshqa joyda ulashmang.")
    elif data.startswith("manage:"):
        bot_id = int(data.split(":")[1])
        row = await get_owned_bot(uid, bot_id)
        if row:
            await call.message.answer(
                f"BOT BOSHQARUVI\n\n"
                f"🤖 {row[3]}\n"
                f"@{row[2]}\n"
                f"Holati: {'Faol' if row[6] else 'To‘xtatilgan'}\n\n"
                "Kerakli amalni tanlang:",
                reply_markup=bot_panel(bot_id)
            )
        else:
            await call.answer("Bot topilmadi", show_alert=True)
    elif data.startswith("stats:"):
        bot_id = int(data.split(":")[1])
        row = await get_owned_bot(uid, bot_id)
        if row:
            cur = await db.execute("SELECT COUNT(*) FROM bot_users WHERE bot_id=?", (bot_id,))
            total = (await cur.fetchone())[0]
            await call.message.answer(f"📊 Statistika\nBot: @{row[2]}\nFoydalanuvchilar: {total}\nHolat: {'Ishlayapti' if row[6] else 'To‘xtatilgan'}")
    elif data.startswith("greeting:"):
        bot_id = int(data.split(":")[1])
        if await get_owned_bot(uid, bot_id):
            user_state[uid] = ("greeting", str(bot_id))
            await call.message.answer("Yangi salomlashish matnini yuboring (1000 belgigacha).")
    elif data.startswith("broadcast:"):
        bot_id = int(data.split(":")[1])
        if await get_owned_bot(uid, bot_id):
            user_state[uid] = ("broadcast", str(bot_id))
            await call.message.answer("Barcha bot foydalanuvchilariga yuboriladigan xabarni yozing.")
    elif data.startswith("subscription:"):
        bot_id = int(data.split(":")[1])
        if await get_owned_bot(uid, bot_id):
            user_state[uid] = ("subscription", str(bot_id))
            await call.message.answer("Majburiy obuna kanali username'ini yuboring. Masalan: @kanal")
    elif data.startswith("admins:"):
        bot_id = int(data.split(":")[1])
        if await get_owned_bot(uid, bot_id):
            user_state[uid] = ("admins", str(bot_id))
            await call.message.answer("Adminning Telegram ID raqamini yuboring.")
    elif data.startswith("pause:") or data.startswith("resume:"):
        action, raw_id = data.split(":")
        bot_id = int(raw_id)
        row = await get_owned_bot(uid, bot_id)
        if row:
            active = 0 if action == "pause" else 1
            await db.execute("UPDATE bots SET active=? WHERE bot_id=?", (active, bot_id))
            await db.commit()
            if active:
                await start_child(bot_id, decrypt_token(row[5]))
            else:
                await stop_child(bot_id)
            await call.message.answer("Bot to‘xtatildi." if not active else "Bot qayta yoqildi.")
    elif data.startswith("delete:"):
        bot_id = int(data.split(":")[1])
        row = await get_owned_bot(uid, bot_id)
        if row:
            await stop_child(bot_id)
            await db.execute("DELETE FROM bots WHERE bot_id=? AND owner_id=?", (bot_id, uid))
            await db.execute("DELETE FROM bot_users WHERE bot_id=?", (bot_id,))
            await db.execute("DELETE FROM bot_admins WHERE bot_id=?", (bot_id,))
            await db.commit()
            await call.message.answer("Bot XenoMaker ro‘yxatidan o‘chirildi. Telegram akkauntining o‘zi o‘chirilmaydi.")
    elif data.startswith("settings:"):
        bot_id = int(data.split(":")[1])
        row = await get_owned_bot(uid, bot_id)
        if row:
            await call.message.answer(f"⚙️ Sozlamalar\nSalomlashish: {'sozlangan' if row[7] else 'standart'}\nMajburiy obuna: {row[8] or 'yo‘q'}")
    await call.answer()

async def managed_bot_created(message: Message):
    info = message.managed_bot_created.bot
    owner_id = message.from_user.id
    state = user_state.get(owner_id)
    if not state or state[0] != "managed":
        await message.answer("Yangi bot yaratildi, lekin turi aniqlanmadi. Botlarim bo‘limidan qayta sozlang.")
        return
    kind = state[1] or "shop"
    try:
        token = await manager.get_managed_bot_token(user_id=info.id)
        await save_bot(owner_id, info.id, info.username or "", info.first_name, kind, token)
        try:
            await start_child(info.id, token)
        except Exception:
            await db.execute("DELETE FROM bots WHERE bot_id=? AND owner_id=?", (info.id, owner_id))
            await db.commit()
            raise
        user_state.pop(owner_id, None)
        await message.answer(
            f"✅ Bot muvaffaqiyatli yaratildi!\n\nNomi: {info.first_name}\nUsername: @{info.username}\n\n"
            "Bot ishga tushdi. Boshqarish uchun «🤖 Botlarim» bo‘limiga kiring.",
            reply_markup=main_menu()
        )
    except Exception:
        log.exception("Managed botni ulashda xatolik")
        await message.answer("Bot yaratildi, ammo ulashda xatolik yuz berdi. BotFather’da bot boshqarish ruxsatini tekshiring.")

async def cancel(message: Message):
    user_state.pop(message.from_user.id, None)
    await message.answer("Jarayon bekor qilindi.", reply_markup=main_menu())


MUSIC_MINIAPP_HTML = r"""<!doctype html>
<html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#101510"><title>XenoMaker Music</title><script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
:root{color-scheme:dark;--bg:#090d0a;--surface:#141a15;--surface2:#1c241d;--muted:#9aa69c;--green:#1ed760;--line:#263129}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#f5f8f5;font:15px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;padding:0 0 126px}
button,input{font:inherit}button{cursor:pointer}.top{max-width:1050px;margin:auto;padding:20px 20px 12px;display:flex;align-items:center;justify-content:space-between}
.brand{display:flex;align-items:center;gap:10px;font-weight:850;font-size:20px;letter-spacing:-.5px}.brand-mark{width:34px;height:34px;border-radius:11px;background:var(--green);color:#061009;display:grid;place-items:center;font-size:19px}
.top-right{font-size:12px;color:var(--muted)}main{max-width:1050px;margin:auto;padding:0 20px}
.hero{position:relative;overflow:hidden;border-radius:22px;padding:26px;background:radial-gradient(circle at 85% 15%,#347b4a 0,transparent 35%),linear-gradient(120deg,#183d25,#101b13 70%);min-height:190px;display:flex;align-items:end;margin:8px 0 22px;border:1px solid #2b4932}
.hero:after{content:"♫";position:absolute;right:8%;top:3px;font-size:150px;line-height:1;color:#ffffff0b;font-weight:900;transform:rotate(12deg)}
.hero-copy{position:relative;z-index:1;max-width:480px}.eyebrow{font-size:11px;letter-spacing:.17em;color:#b7d8bd;font-weight:800}.hero h1{font-size:clamp(27px,5vw,43px);line-height:1.05;letter-spacing:-1.5px;margin:9px 0}.hero p{color:#c4d4c7;margin:0 0 17px;font-size:13px}.hero-btn{border:0;border-radius:30px;background:var(--green);color:#07130a;padding:11px 18px;font-weight:800}
.search-wrap{position:relative;margin:0 0 17px}.search-wrap span{position:absolute;left:15px;top:12px;color:#9eaaa0;font-size:17px}.search{width:100%;border:1px solid #263129;background:#151c16;color:white;padding:13px 15px 13px 43px;border-radius:13px;outline:none}.search:focus{border-color:#4b9e60;box-shadow:0 0 0 3px #1ed76018}
.filters{display:flex;gap:8px;overflow:auto;padding:0 0 18px;scrollbar-width:none}.filters::-webkit-scrollbar{display:none}.filter{border:1px solid #29352c;background:#151c16;color:#dce5dd;border-radius:24px;padding:8px 15px;white-space:nowrap;font-size:12px;font-weight:700}.filter.active{background:#e9f5eb;color:#102014;border-color:#e9f5eb}
.section-head{display:flex;justify-content:space-between;align-items:center;margin:20px 0 12px}.section-head h2{font-size:18px;letter-spacing:-.4px;margin:0}.section-head span{font-size:11px;color:var(--muted)}
.feature-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.feature{min-width:0;background:var(--surface);border:1px solid #202b22;border-radius:16px;padding:11px;display:flex;align-items:center;gap:11px;text-align:left;color:white}.art{flex:0 0 58px;width:58px;height:58px;border-radius:11px;display:grid;place-items:center;font-size:25px;box-shadow:inset 0 0 25px #ffffff12}.art.a{background:linear-gradient(135deg,#285e3a,#10251a)}.art.b{background:linear-gradient(135deg,#6d3b79,#24172e)}.art.c{background:linear-gradient(135deg,#a05b36,#392319)}.art.d{background:linear-gradient(135deg,#315b86,#18273a)}
.feature strong{display:block;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.feature small{display:block;color:var(--muted);font-size:11px;margin-top:5px}
.track-list{display:flex;flex-direction:column}.track{display:grid;grid-template-columns:38px 44px minmax(0,1fr) auto;gap:11px;align-items:center;padding:9px 8px;border-radius:12px}.track:hover{background:#151d16}.num{color:#8e9a90;text-align:center;font-size:12px}.track-art{width:44px;height:44px;border-radius:8px;display:grid;place-items:center;font-size:18px;background:linear-gradient(135deg,#27583a,#19251c)}.track-info{min-width:0}.track-info b{display:block;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.track-info small{display:block;color:var(--muted);font-size:11px;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.track-actions{display:flex;gap:5px}.icon-btn{border:0;background:transparent;color:#b9c5bb;width:34px;height:34px;border-radius:50%;font-size:17px}.icon-btn:hover{background:#263129;color:white}.empty{padding:38px 15px;text-align:center;color:var(--muted);background:var(--surface);border:1px dashed #334238;border-radius:15px}
.player{position:fixed;bottom:0;left:0;right:0;z-index:10;background:#121a14f5;backdrop-filter:blur(18px);border-top:1px solid #304035;padding:10px 18px calc(10px + env(safe-area-inset-bottom))}
.player-inner{max-width:1050px;margin:auto;display:grid;grid-template-columns:minmax(130px,1fr) minmax(180px,1.3fr) minmax(80px,1fr);gap:20px;align-items:center}.now{display:flex;align-items:center;gap:10px;min-width:0}.now-art{width:43px;height:43px;border-radius:8px;background:linear-gradient(135deg,#2b7042,#17291c);display:grid;place-items:center}.now-info{min-width:0}.now-info b{display:block;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.now-info small{display:block;color:var(--muted);font-size:10px;margin-top:3px}
.controls{display:flex;align-items:center;justify-content:center;gap:16px}.main-play{width:38px;height:38px;border:0;border-radius:50%;background:var(--green);color:#061009;font-size:16px;font-weight:900}.time-row{display:flex;align-items:center;gap:8px;color:#aab5ac;font-size:10px;margin-top:5px}.progress{width:100%;height:4px;accent-color:var(--green);cursor:pointer}.volume{width:100%;accent-color:var(--green)}
@media(max-width:620px){.top{padding:16px}.top-right{display:none}main{padding:0 15px}.hero{min-height:175px;padding:20px}.feature-grid{grid-template-columns:1fr 1fr;gap:8px}.feature{padding:9px;gap:8px}.art{width:45px;height:45px;flex-basis:45px;font-size:20px}.section-head h2{font-size:16px}.player{padding-left:12px;padding-right:12px}.player-inner{grid-template-columns:minmax(0,1fr) auto;gap:8px}.controls{grid-column:2;grid-row:1}.progress-wrap{grid-column:1/-1;grid-row:2}.volume-wrap{display:none}.track{grid-template-columns:22px 40px minmax(0,1fr) auto;gap:8px}.track-art{width:40px;height:40px}}
</style></head><body>
<div class="top"><div class="brand"><div class="brand-mark">♫</div>XenoMaker Music</div><div class="top-right">SIZNING MUSIQA MAKONINGIZ</div></div>
<main><section class="hero"><div class="hero-copy"><div class="eyebrow">XENOMAKER MUSIC</div><h1>Musiqani his qiling.</h1><p>Sevimli treklaringizni toping va o‘z kutubxonangizni yarating.</p><button class="hero-btn" id="heroPlay">▶ Tinglash</button></div></section>
<div class="search-wrap"><span>⌕</span><input class="search" id="search" placeholder="Qo‘shiq, ijrochi yoki trekni qidiring..." aria-label="Musiqa qidirish"></div>
<div class="filters"><button class="filter active" data-tab="home">Barchasi</button><button class="filter" data-tab="liked">Sevimlilar</button><button class="filter" data-tab="library">Kutubxona</button></div>
<div class="section-head"><h2 id="featureTitle">Kayfiyatingizga mos</h2><span id="trackCount"></span></div><div class="feature-grid" id="features"></div>
<div class="section-head"><h2 id="listTitle">Barcha treklar</h2><span>YANGI QO‘SHILGANLAR</span></div><div class="track-list" id="content"></div><button class="filter" id="loadMore" style="margin:18px auto" hidden>Yana qo‘shiqlarni yuklash</button></main>
<div class="player"><div class="player-inner"><div class="now"><div class="now-art">♫</div><div class="now-info"><b id="playingTitle">Trek tanlanmagan</b><small id="playingArtist">XenoMaker Music</small></div></div><div><div class="controls"><button class="icon-btn" id="prevBtn" aria-label="Oldingi trek">|◀</button><button class="main-play" id="playBtn" aria-label="Ijro etish">▶</button><button class="icon-btn" id="nextBtn" aria-label="Keyingi trek">▶|</button></div><div class="time-row progress-wrap"><span id="elapsed">0:00</span><input class="progress" id="progress" type="range" min="0" max="100" value="0"><span id="duration">0:00</span></div></div><div class="volume-wrap"><input class="volume" id="volume" type="range" min="0" max="1" step=".01" value=".85"></div></div><audio id="audio" preload="metadata"></audio></div>
<script>
const tg=window.Telegram?.WebApp;tg?.ready();tg?.expand();const botId=Number(new URLSearchParams(location.search).get('bot_id'));
const content=document.getElementById('content'),features=document.getElementById('features'),search=document.getElementById('search'),audio=document.getElementById('audio'),progress=document.getElementById('progress');
let state={items:[],archiveItems:[],liked:[],tab:'home',queue:[],current:-1,blobUrl:null,archivePage:0,archiveTotal:0,archiveQuery:''};
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function fmt(n){if(!Number.isFinite(n))return '0:00';return Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0');}
async function api(action,extra={}){const r=await fetch('/api/miniapp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({bot_id:botId,init_data:tg?.initData||'',action,...extra})});const d=await r.json();if(!r.ok)throw Error(d.error||'So‘rov bajarilmadi');return d;}
async function loadArchive(query='',page=1){try{const r=await fetch('/api/music/catalog',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({bot_id:botId,init_data:tg?.initData||'',query,page})});const d=await r.json();if(!r.ok)throw Error(d.error||'Ochiq katalog yuklanmadi');if(page===1){state.archiveItems=[];state.archiveQuery=query;}const offset=(page-1)*50;const known=new Set(state.archiveItems.map(x=>x.source_url));state.archiveItems.push(...(d.items||[]).filter(x=>x.source_url&&!known.has(x.source_url)).map((x,i)=>({...x,item_id:-(offset+i+1),has_audio:true,archive:true})));state.externalSearch=d.external_search||{};state.providerTotals=d.providers||{};state.archivePage=page;state.archiveTotal=Number(d.total||0);const more=document.getElementById('loadMore');more.hidden=page*50>=state.archiveTotal;more.textContent='Yana qo‘shiqlarni yuklash';draw();}catch(e){if(page===1)state.archiveItems=[];draw();tg?.showAlert(e.message);}}
function visibleItems(){const q=search.value.trim().toLocaleLowerCase();let list=[...state.items,...(state.archiveItems||[])].filter(x=>x.has_audio&&(x.title+' '+x.description).toLocaleLowerCase().includes(q));if(state.tab!=='home')list=list.filter(x=>!x.archive&&state.liked.includes(x.item_id));return list;}
function draw(){const list=visibleItems();document.getElementById('trackCount').textContent=list.length+' ta trek';document.getElementById('featureTitle').textContent=state.tab==='home'?'Kayfiyatingizga mos':'Sizning tanlovingiz';document.getElementById('listTitle').textContent=state.tab==='home'?'Barcha treklar':'Sevimli treklar';features.innerHTML='';
const groups=[['Yangi qo‘shiqlar','Yangi qo‘shilgan treklar','a'],['Sevimli ohanglar','Siz saqlagan musiqalar','b'],['Musiqa olami','Turli ijrochilar va janrlar','c'],['Sizning kutubxonangiz','Shaxsiy tanlovingiz','d']];
const q=encodeURIComponent(search.value.trim());const external=document.createElement('div');external.className='feature';external.style.display='flex';external.style.flexWrap='wrap';external.style.gap='8px';external.innerHTML='<strong style="width:100%">Boshqa platformalarda qidirish</strong><a target="_blank" rel="noopener" href="https://open.spotify.com/search/'+q+'">Spotify</a><a target="_blank" rel="noopener" href="https://music.youtube.com/search?q='+q+'">YouTube Music</a><a target="_blank" rel="noopener" href="https://music.apple.com/search?term='+q+'">Apple Music</a>';features.append(external);groups.forEach((g,i)=>{const el=document.createElement('div');el.className='feature';el.innerHTML='<div class="art '+g[2]+'">'+['♫','♥','◉','▤'][i]+'</div><div><strong>'+g[0]+'</strong><small>'+g[1]+'</small></div>';if(i===1)el.onclick=()=>setTab('liked');if(i===3)el.onclick=()=>setTab('library');features.append(el);});
content.innerHTML='';if(!list.length){content.innerHTML='<div class="empty">Hozircha trek topilmadi. Qidiruvni o‘zgartiring yoki keyinroq urinib ko‘ring.</div>';return;}
list.forEach((x,i)=>{const el=document.createElement('div');el.className='track';el.innerHTML='<div class="num">'+String(i+1).padStart(2,'0')+'</div><div class="track-art">'+['♫','◈','♪','♬'][i%4]+'</div><div class="track-info"><b>'+esc(x.title)+'</b><small>'+esc(x.description||'Noma’lum ijrochi')+(x.archive?' · '+esc(x.provider||'Ochiq katalog')+' · <a href="'+esc(x.source_link)+'" target="_blank" rel="noopener">Manba</a> · <a href="'+esc(x.license)+'" target="_blank" rel="noopener">Litsenziya</a>':'')+'</small></div><div class="track-actions">'+(x.archive?'':'<button class="icon-btn" data-like="'+x.item_id+'" aria-label="Sevimliga qo‘shish">'+(state.liked.includes(x.item_id)?'♥':'♡')+'</button>')+'<button class="icon-btn" data-play="'+x.item_id+'" aria-label="Tinglash">▶</button></div>';content.append(el);});
content.querySelectorAll('[data-play]').forEach(b=>b.onclick=()=>play(Number(b.dataset.play)));content.querySelectorAll('[data-like]').forEach(b=>b.onclick=async()=>{try{const d=await api('like',{item_id:Number(b.dataset.like)});state.liked=d.liked?[...new Set([...state.liked,Number(b.dataset.like)])]:state.liked.filter(v=>v!==Number(b.dataset.like));draw();}catch(e){tg?.showAlert(e.message);}});
}
function setTab(tab){state.tab=tab;document.querySelectorAll('[data-tab]').forEach(x=>x.classList.toggle('active',x.dataset.tab===tab));draw();}
async function play(id){const item=[...state.items,...(state.archiveItems||[])].find(x=>x.item_id===id&&x.has_audio);if(!item)return;state.queue=visibleItems();state.current=state.queue.findIndex(x=>x.item_id===id);document.getElementById('playingTitle').textContent=item.title;document.getElementById('playingArtist').textContent=item.description||'XenoMaker Music';try{if(item.archive){if(state.blobUrl){URL.revokeObjectURL(state.blobUrl);state.blobUrl=null;}audio.src=item.source_url;audio.load();}else{const r=await fetch('/api/music/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({bot_id:botId,item_id:id,init_data:tg?.initData||''})});if(!r.ok){const d=await r.json();throw Error(d.error||'Audio yuklanmadi');}const blob=await r.blob();if(state.blobUrl)URL.revokeObjectURL(state.blobUrl);state.blobUrl=URL.createObjectURL(blob);audio.src=state.blobUrl;}await audio.play();document.getElementById('playBtn').textContent='Ⅱ';}catch(e){tg?.showAlert('Trek ijro etilmadi: '+e.message);}}
function next(step){if(!state.queue.length)return;const i=(state.current+step+state.queue.length)%state.queue.length;play(state.queue[i].item_id);}
document.getElementById('heroPlay').onclick=()=>{const list=visibleItems();if(list.length)play(list[0].item_id);else tg?.showAlert('Hozircha tinglash uchun trek yo‘q.');};
document.getElementById('playBtn').onclick=()=>{if(audio.paused){audio.play().then(()=>document.getElementById('playBtn').textContent='Ⅱ').catch(()=>{});}else{audio.pause();document.getElementById('playBtn').textContent='▶';}};
document.getElementById('prevBtn').onclick=()=>next(-1);document.getElementById('nextBtn').onclick=()=>next(1);
document.getElementById('volume').oninput=e=>audio.volume=Number(e.target.value);
audio.addEventListener('timeupdate',()=>{progress.value=audio.duration?audio.currentTime/audio.duration*100:0;document.getElementById('elapsed').textContent=fmt(audio.currentTime);document.getElementById('duration').textContent=fmt(audio.duration);});
progress.oninput=()=>{if(audio.duration)audio.currentTime=Number(progress.value)/100*audio.duration;};
audio.addEventListener('ended',()=>next(1));audio.addEventListener('play',()=>document.getElementById('playBtn').textContent='Ⅱ');audio.addEventListener('pause',()=>document.getElementById('playBtn').textContent='▶');
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>setTab(b.dataset.tab));let archiveTimer=null;search.addEventListener('input',()=>{draw();clearTimeout(archiveTimer);archiveTimer=setTimeout(()=>loadArchive(search.value.trim(),1),450);});document.getElementById('loadMore').onclick=()=>loadArchive(state.archiveQuery,state.archivePage+1);
(async()=>{try{if(!botId)throw Error('Bot identifikatori topilmadi');const d=await api('get');state={...state,...d};state.items=state.items.filter(x=>x.has_audio);document.getElementById('trackCount').textContent=state.items.length+' ta trek';draw();await loadArchive('');}catch(e){content.innerHTML='<div class="empty">'+esc(e.message)+'</div>';}})();
</script></body></html>"""


MINIAPP_HTML = r"""<!doctype html>
<html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#101114"><title>Mini App</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
:root{color-scheme:dark;--bg:#101114;--panel:#1b1d22;--muted:#969ba6;--accent:#6d8cff;--line:#2b2e36}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#f7f8fb;font:15px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
header{padding:22px 18px 16px;position:sticky;top:0;background:#101114ed;backdrop-filter:blur(18px);z-index:2;border-bottom:1px solid var(--line)}
h1{font-size:23px;margin:0 0 5px}header p{color:var(--muted);margin:0;font-size:13px}
main{padding:16px;max-width:760px;margin:auto}.tools{display:flex;gap:9px;margin-bottom:14px}
input,textarea{width:100%;border:1px solid var(--line);background:var(--panel);color:white;padding:13px;border-radius:13px;font:inherit;outline:none}
textarea{min-height:90px;resize:vertical}.card{background:var(--panel);border:1px solid var(--line);padding:15px;border-radius:17px;margin:10px 0}
.card h3{margin:0 0 7px;font-size:16px}.muted{color:var(--muted);font-size:13px;line-height:1.5}
button{border:0;background:var(--accent);color:white;border-radius:12px;padding:11px 14px;font:600 14px inherit;cursor:pointer}
button.secondary{background:#30343d}.price{font-weight:700;margin:10px 0}.empty{padding:36px 12px;text-align:center;color:var(--muted)}
form{display:grid;gap:10px}.section{font-size:12px;color:var(--muted);letter-spacing:.08em;margin:20px 2px 8px}#hero{display:none;margin:0 0 18px;padding:25px 21px;border-radius:22px;min-height:155px;position:relative;overflow:hidden}#hero .eyebrow{font-size:10px;letter-spacing:.18em;font-weight:800;opacity:.8}#hero h2{font-size:29px;line-height:1.08;margin:9px 0 7px;max-width:290px}#hero p{font-size:13px;opacity:.82;margin:0;max-width:290px;line-height:1.45}body.movie{--bg:#100d10;--panel:#21181e;--muted:#c0aeb8;--accent:#e84b5f;--line:#422630}body.movie header{background:#160f14ed;border-color:#48232d}body.movie #hero{display:block;background:radial-gradient(circle at 90% 15%,#8e273b,transparent 37%),linear-gradient(120deg,#521b2a,#1b1119);border:1px solid #713143}body.movie #hero:after{content:'▶';position:absolute;right:22px;bottom:-26px;font-size:112px;color:#ffffff12}body.movie .card{border-radius:12px;background:linear-gradient(115deg,#2a1b24,#191319);border-color:#482b37;border-left:3px solid #e84b5f}body.shop{color-scheme:light;--bg:#f4f2ec;--panel:#fff;--muted:#77756f;--accent:#1e745d;--line:#e5e0d5;color:#252821}body.shop header{background:#f4f2ecef;border-color:#e5e0d5}body.shop input,body.shop textarea{color:#252821;background:#fff}body.shop #hero{display:block;background:linear-gradient(115deg,#dce9d9,#f3e7d2);color:#203a2e;border:1px solid #d5e0d0}body.shop #hero:after{content:'✳';position:absolute;right:20px;bottom:-30px;font-size:130px;color:#1e745d18}body.shop .card{display:inline-block;vertical-align:top;width:calc(50% - 8px);margin:4px;background:#fff;border:1px solid #e7e3da;border-radius:18px;box-shadow:0 8px 24px #26301b0b;color:#252821}body.shop .card button{width:100%;border-radius:25px}body.friends{--bg:#111020;--panel:#211f36;--muted:#b4b0cf;--accent:#9b8cff;--line:#393451}body.friends header{background:#17152bed;border-color:#393451}body.friends #hero{display:block;background:radial-gradient(circle at 90% 15%,#6250a3,transparent 38%),linear-gradient(120deg,#3b326d,#1b1932);border:1px solid #50447f}body.friends #hero:after{content:'✦';position:absolute;right:22px;bottom:-30px;font-size:140px;color:#ffffff12}body.friends .card{border-radius:22px;border-color:#413b61;background:linear-gradient(145deg,#292641,#1c1a30)}body.friends form{padding:16px;border-radius:20px;background:#211f36;border:1px solid #393451}body.friends button{border-radius:24px}@media(max-width:480px){body.shop .card{width:100%;margin:5px 0}#hero{min-height:145px;padding:20px}#hero h2{font-size:26px}}
</style></head><body><header><h1 id="title">Mini App</h1><p id="subtitle">Yuklanmoqda…</p></header><main><section id="hero"><div class="eyebrow" id="heroEyebrow"></div><h2 id="heroTitle"></h2><p id="heroText"></p></section>
<div class="tools"><input id="search" placeholder="Qidirish..." aria-label="Qidirish"></div>
<div id="content"></div></main>
<script>
const tg=window.Telegram?.WebApp;tg?.ready();tg?.expand();
const params=new URLSearchParams(location.search),botId=Number(params.get('bot_id'));
const content=document.getElementById('content'),search=document.getElementById('search');function applyTheme(kind,name){document.body.classList.remove('movie','shop','friends');if(['movie','shop','friends'].includes(kind))document.body.classList.add(kind);const cfg={movie:['CINEMA • XENOMAKER','Keyingi tomoshangiz shu yerda.','Filmlar va videolar katalogini ko‘ring.','Film yoki janr qidiring...'],shop:['MARKETPLACE • XENOMAKER','Yaxshi tanlov shu yerdan boshlanadi.','Mahsulotlarni ko‘ring va buyurtma yuboring.','Mahsulot qidiring...'],friends:['COMMUNITY • XENOMAKER','O‘zingizga yaqin qiziqishlarni toping.','Profil yarating va hamjamiyat bilan tanishing.','Ism yoki qiziqish qidiring...']};const v=cfg[kind];if(v){document.getElementById('heroEyebrow').textContent=v[0];document.getElementById('heroTitle').textContent=v[1];document.getElementById('heroText').textContent=v[2];search.placeholder=v[3];document.getElementById('title').textContent=name||kind;}}
let state={kind:'',items:[],profiles:[],own:null};
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function api(action,extra={}){const r=await fetch('/api/miniapp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({bot_id:botId,init_data:tg?.initData||'',action,...extra})});const d=await r.json();if(!r.ok)throw Error(d.error||'So‘rov bajarilmadi');return d;}
function openItem(id){tg?.sendData(JSON.stringify({action:'open_item',item_id:id}));}
function render(){const q=search.value.trim().toLowerCase();content.innerHTML='';
if(state.kind==='friends'){content.innerHTML='<div class="section">PROFILINGIZ</div><form id="profile"><input name="name" maxlength="60" placeholder="Ismingiz" required><input name="interests" maxlength="180" placeholder="Qiziqishlaringiz" required><textarea name="bio" maxlength="300" placeholder="Qisqa bio (ixtiyoriy)"></textarea><button>Profilni saqlash</button></form><div class="section">JAMOA PROFILLARI</div>';
state.profiles.filter(p=>(p.display_name+' '+p.interests+' '+p.bio).toLowerCase().includes(q)).forEach(p=>{const el=document.createElement('article');el.className='card';el.innerHTML='<h3>'+esc(p.display_name)+'</h3><div class="muted">Qiziqishlar: '+esc(p.interests)+'</div><p>'+esc(p.bio)+'</p><button class="secondary" data-hide="'+p.user_id+'">Yashirish</button>';content.append(el);});
document.getElementById('profile').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('save_profile',{display_name:f.get('name'),interests:f.get('interests'),bio:f.get('bio')});tg?.showAlert('Profil saqlandi');}catch(err){tg?.showAlert(err.message);}});
content.querySelectorAll('[data-hide]').forEach(b=>b.onclick=()=>{tg?.sendData(JSON.stringify({action:'hide_profile',user_id:Number(b.dataset.hide)}));});
}else{state.items.filter(p=>(p.title+' '+p.description).toLowerCase().includes(q)).forEach(p=>{const el=document.createElement('article');el.className='card '+state.kind+'-item';el.innerHTML='<h3>'+esc(p.title)+'</h3><div class="muted">'+esc(p.description)+'</div>'+(p.price?'<div class="price">'+esc(p.price)+'</div>':'')+'<button data-item="'+p.item_id+'">'+(state.kind==='shop'?'Buyurtma berish':'Telegramda ochish')+'</button>';content.append(el);});
content.querySelectorAll('[data-item]').forEach(b=>b.onclick=async()=>{const id=Number(b.dataset.item);if(state.kind==='shop'){try{await api('order',{item_id:id});tg?.showAlert('Buyurtma qabul qilindi');}catch(err){tg?.showAlert(err.message);}}else openItem(id);});}
if(!content.children.length)content.innerHTML='<div class="empty">Hozircha ma’lumot yo‘q.</div>';}
search.addEventListener('input',render);
(async()=>{try{if(!botId)throw Error('Bot identifikatori topilmadi');const d=await api('get');state={...state,...d};applyTheme(d.kind,d.name);document.getElementById('title').textContent=d.name||'Mini App';document.getElementById('subtitle').textContent=({music:'Musiqa katalogi',movie:'Video va kino katalogi',shop:'Mahsulotlar va buyurtmalar',friends:'Qiziqishlar jamoasi'})[d.kind]||'Mini App';render();}catch(e){content.innerHTML='<div class="empty">'+esc(e.message)+'</div>';}})();
</script></main></body></html>"""
def validate_miniapp_data(init_data: str, token: str):
    values = dict(__import__("urllib.parse", fromlist=["parse_qsl"]).parse_qsl(init_data, keep_blank_values=True))
    received_hash = values.pop("hash", "")
    if not received_hash:
        return None
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        return None
    try:
        auth_date = int(values.get("auth_date", "0"))
        if abs(datetime.now(timezone.utc).timestamp() - auth_date) > 86400:
            return None
        return json.loads(values.get("user", "{}"))
    except (ValueError, json.JSONDecodeError):
        return None

async def miniapp_page(request):
    return web.Response(text=MINIAPP_HTML, content_type="text/html")


async def music_page(request):
    return web.Response(text=MUSIC_MINIAPP_HTML, content_type="text/html")


async def music_stream(request):
    temp_bot = None
    try:
        payload = await request.json()
        bot_id = int(payload.get("bot_id", 0))
        item_id = int(payload.get("item_id", 0))
        cur = await db.execute("SELECT token_enc,kind,active FROM bots WHERE bot_id=?", (bot_id,))
        row = await cur.fetchone()
        if not row or row[1] != "music" or not row[2]:
            return web.json_response({"error":"Musiqa boti faol emas."}, status=404)
        user = validate_miniapp_data(str(payload.get("init_data", "")), decrypt_token(row[0]))
        if not user or not user.get("id"):
            return web.json_response({"error":"Telegram sessiyasi tasdiqlanmadi."}, status=401)
        cur = await db.execute("SELECT file_id FROM catalog_items WHERE bot_id=? AND item_id=? AND file_type='audio'", (bot_id,item_id))
        item = await cur.fetchone()
        if not item or not item[0]:
            return web.json_response({"error":"Audio fayl topilmadi."}, status=404)
        bot = child_bots.get(bot_id)
        if bot is None:
            temp_bot = Bot(decrypt_token(row[0]))
            bot = temp_bot
        telegram_file = await bot.get_file(item[0])
        if not telegram_file.file_path:
            return web.json_response({"error":"Telegram audio manzilini bermadi."}, status=502)
        audio_buffer = await bot.download_file(telegram_file.file_path)
        return web.Response(body=audio_buffer.getvalue(), content_type="audio/mpeg",
                            headers={"Cache-Control":"private, no-store","Accept-Ranges":"none"})
    except Exception:
        log.exception("Mini App musiqa oqimida xatolik")
        return web.json_response({"error":"Audio ijro etishda server xatosi."}, status=500)
    finally:
        if temp_bot is not None:
            await temp_bot.session.close()


async def music_catalog(request):
    """Aggregate playable tracks from Internet Archive, Wikimedia Commons and Jamendo."""
    try:
        payload = await request.json()
        bot_id = int(payload.get("bot_id", 0))
        cur = await db.execute("SELECT token_enc,kind,active FROM bots WHERE bot_id=?", (bot_id,))
        bot_row = await cur.fetchone()
        if not bot_row or bot_row[1] != "music" or not bot_row[2]:
            return web.json_response({"error": "Musiqa boti faol emas."}, status=404)
        user = validate_miniapp_data(str(payload.get("init_data", "")), decrypt_token(bot_row[0]))
        if not user or not user.get("id"):
            return web.json_response({"error": "Telegram sessiyasi tasdiqlanmadi. Mini Appni bot ichidan oching."}, status=401)

        term = re.sub(r"[^\w\sʻ’'-]", " ", str(payload.get("query", "")), flags=re.UNICODE)
        term = " ".join(term.split())[:80]
        page = max(1, min(1000, int(payload.get("page", 1))))
        timeout = aiohttp.ClientTimeout(total=30)
        headers = {"User-Agent": "XenoMakerMusic/1.1 (open music catalogue)"}
        items = []
        totals = {"Internet Archive": 0, "Wikimedia Commons": 0, "Jamendo": 0}

        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            # Internet Archive: CC0, CC BY and CC BY-SA audio.
            ia_query = "mediatype:audio AND licenseurl:*creativecommons.org*"
            if term:
                safe_term = term.replace('"', "")
                ia_query += ' AND (title:("' + safe_term + '") OR creator:("' + safe_term + '"))'
            ia_params = [
                ("q", ia_query), ("fl[]", "identifier"), ("fl[]", "title"),
                ("fl[]", "creator"), ("fl[]", "licenseurl"),
                ("rows", "50"), ("page", str(page)), ("output", "json"),
                ("sort[]", "downloads desc")
            ]
            try:
                async with session.get("https://archive.org/advancedsearch.php", params=ia_params) as response:
                    if response.status == 200:
                        ia_data = await response.json(content_type=None)
                        ia_docs = ia_data.get("response", {}).get("docs", [])
                        totals["Internet Archive"] = int(ia_data.get("response", {}).get("numFound", 0))
                    else:
                        ia_docs = []
                semaphore = asyncio.Semaphore(6)
                async def resolve_archive(doc):
                    license_url = str(doc.get("licenseurl") or "")
                    low = license_url.lower()
                    allowed = ("creativecommons.org/publicdomain/zero/" in low
                               or "creativecommons.org/licenses/by/" in low
                               or "creativecommons.org/licenses/by-sa/" in low)
                    if not allowed or "/by-nc" in low or "/by-nd" in low:
                        return None
                    identifier = str(doc.get("identifier") or "")
                    if not identifier:
                        return None
                    async with semaphore:
                        async with session.get("https://archive.org/metadata/" + quote(identifier, safe="")) as mr:
                            if mr.status != 200:
                                return None
                            metadata = await mr.json(content_type=None)
                    candidates = []
                    for f in metadata.get("files", []):
                        name = str(f.get("name") or "")
                        ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
                        if ext not in ("mp3", "ogg", "opus", "m4a", "wav") or f.get("private"):
                            continue
                        try:
                            size = int(f.get("size") or 0)
                        except (TypeError, ValueError):
                            size = 0
                        if size and size > 80 * 1024 * 1024:
                            continue
                        candidates.append((0 if ext == "mp3" else 1, name))
                    if not candidates:
                        return None
                    candidates.sort()
                    filename = candidates[0][1]
                    creator = doc.get("creator") or "Noma’lum ijrochi"
                    if isinstance(creator, list):
                        creator = ", ".join(str(x) for x in creator[:2])
                    return {
                        "title": str(doc.get("title") or identifier)[:180],
                        "description": str(creator)[:180],
                        "source_url": "https://archive.org/download/" + quote(identifier, safe="") + "/" + quote(filename, safe=""),
                        "source_link": "https://archive.org/details/" + quote(identifier, safe=""),
                        "license": license_url, "provider": "Internet Archive"
                    }
                resolved = await asyncio.gather(*(resolve_archive(d) for d in ia_docs), return_exceptions=True)
                items.extend(x for x in resolved if isinstance(x, dict))
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                log.warning("Internet Archive qidiruvi vaqtincha ishlamadi", exc_info=True)

            # Wikimedia Commons: retain only clearly reusable audio licences.
            commons_params = {
                "action": "query", "format": "json", "generator": "search",
                "gsrnamespace": "6", "gsrsearch": ("filetype:audio " + term).strip(),
                "gsrlimit": "30", "prop": "imageinfo", "iiprop": "url|mime|extmetadata"
            }
            if not term:
                commons_params["gsrsearch"] = "filetype:audio"
            try:
                async with session.get("https://commons.wikimedia.org/w/api.php", params=commons_params) as response:
                    if response.status == 200:
                        cm_data = await response.json(content_type=None)
                        pages = cm_data.get("query", {}).get("pages", {}).values()
                        commons_count = 0
                        for page_data in pages:
                            info = (page_data.get("imageinfo") or [{}])[0]
                            if not str(info.get("mime", "")).startswith("audio/"):
                                continue
                            ext = info.get("extmetadata") or {}
                            lic = ext.get("LicenseShortName", {}).get("value", "")
                            lic_url = ext.get("LicenseUrl", {}).get("value", "")
                            lic_text = re.sub("<[^>]+>", "", str(lic)).lower()
                            allowed = ("cc by" in lic_text or "cc0" in lic_text or "public domain" in lic_text)
                            if not allowed or "nc" in lic_text or "nd" in lic_text:
                                continue
                            media_url = info.get("url")
                            if not media_url:
                                continue
                            artist = ext.get("Artist", {}).get("value", "Noma’lum ijrochi")
                            artist = re.sub("<[^>]+>", "", str(artist))[:180]
                            title = str(page_data.get("title", "Audio fayl")).removeprefix("File:")
                            items.append({
                                "title": title[:180], "description": artist,
                                "source_url": media_url,
                                "source_link": "https://commons.wikimedia.org/wiki/" + quote(str(page_data.get("title", "")).replace(" ", "_"), safe=""),
                                "license": lic_url or "https://commons.wikimedia.org/wiki/Commons:Licensing",
                                "provider": "Wikimedia Commons"
                            })
                            commons_count += 1
                        totals["Wikimedia Commons"] = commons_count
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                log.warning("Wikimedia Commons qidiruvi vaqtincha ishlamadi", exc_info=True)

            # Jamendo is enabled when JAMENDO_CLIENT_ID is configured in the host environment.
            jamendo_id = os.getenv("JAMENDO_CLIENT_ID", "").strip()
            if jamendo_id:
                jam_params = {
                    "client_id": jamendo_id, "format": "json",
                    "limit": "30", "offset": str((page - 1) * 30),
                    "include": "musicinfo", "audioformat": "mp32",
                    "order": "popularity_total"
                }
                if term:
                    jam_params["namesearch"] = term
                try:
                    async with session.get("https://api.jamendo.com/v3.0/tracks/", params=jam_params) as response:
                        if response.status == 200:
                            jam_data = await response.json(content_type=None)
                            totals["Jamendo"] = int(jam_data.get("headers", {}).get("results_count", 0))
                            for track in jam_data.get("results", []):
                                lic = str(track.get("license_ccurl") or "")
                                low = lic.lower()
                                allowed = any(x in low for x in (
                                    "creativecommons.org/licenses/by/",
                                    "creativecommons.org/licenses/by-sa/",
                                    "creativecommons.org/publicdomain/zero/"
                                ))
                                if not allowed or "/by-nc" in low or "/by-nd" in low or not track.get("audio"):
                                    continue
                                items.append({
                                    "title": str(track.get("name") or "Nomsiz trek")[:180],
                                    "description": str(track.get("artist_name") or "Noma’lum ijrochi")[:180],
                                    "source_url": track["audio"],
                                    "source_link": track.get("shareurl") or "https://www.jamendo.com/",
                                    "license": lic, "provider": "Jamendo"
                                })
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                    log.warning("Jamendo qidiruvi vaqtincha ishlamadi", exc_info=True)

        for index, item in enumerate(items):
            item["catalog_id"] = index + 1
        total = totals["Internet Archive"] + totals["Wikimedia Commons"] + totals["Jamendo"]
        return web.json_response({
            "items": items, "count": len(items), "total": total, "page": page,
            "providers": totals,
            "external_search": {
                "spotify": "https://open.spotify.com/search/" + quote(term, safe=""),
                "youtube_music": "https://music.youtube.com/search?q=" + quote(term, safe=""),
                "apple_music": "https://music.apple.com/search?term=" + quote(term, safe="")
            }
        })
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return web.json_response({"error": "Musiqa katalogiga ulanishda xatolik."}, status=502)
    except Exception:
        log.exception("Musiqa katalogi agregatorida xatolik")
        return web.json_response({"error": "Musiqa katalogini yuklashda server xatosi."}, status=500)

async def miniapp_api(request):
    try:
        payload = await request.json()
        bot_id = int(payload.get("bot_id", 0))
        cur = await db.execute("SELECT token_enc,kind,name,active FROM bots WHERE bot_id=?", (bot_id,))
        bot_row = await cur.fetchone()
        if not bot_row or not bot_row[3]:
            return web.json_response({"error": "Bot faol emas yoki topilmadi."}, status=404)
        user = validate_miniapp_data(str(payload.get("init_data", "")), decrypt_token(bot_row[0]))
        if not user or not user.get("id"):
            return web.json_response({"error": "Telegram sessiyasi tasdiqlanmadi. Mini Appni bot ichidan oching."}, status=401)
        uid, kind, name = int(user["id"]), bot_row[1], bot_row[2]
        action = payload.get("action", "get")
        if action == "get":
            if kind == "friends":
                cur = await db.execute("SELECT user_id,display_name,interests,bio FROM friend_profiles WHERE bot_id=? AND user_id!=? ORDER BY created_at DESC LIMIT 50", (bot_id, uid))
                profiles = [{"user_id":r[0],"display_name":r[1],"interests":r[2],"bio":r[3]} for r in await cur.fetchall()]
                cur = await db.execute("SELECT display_name,interests,bio FROM friend_profiles WHERE bot_id=? AND user_id=?", (bot_id, uid))
                own = await cur.fetchone()
                return web.json_response({"kind":kind,"name":name,"profiles":profiles,"own":own})
            cur = await db.execute("SELECT item_id,title,description,price,file_type FROM catalog_items WHERE bot_id=? ORDER BY item_id DESC LIMIT 300", (bot_id,))
            items = [{"item_id":r[0],"title":r[1],"description":r[2],"price":r[3],"has_audio":r[4]=="audio"} for r in await cur.fetchall()]
            cur = await db.execute("SELECT item_id FROM music_likes WHERE bot_id=? AND user_id=?", (bot_id, uid))
            liked = [r[0] for r in await cur.fetchall()]
            return web.json_response({"kind":kind,"name":name,"items":items,"liked":liked})
        if action == "like" and kind == "music":
            item_id = int(payload.get("item_id", 0))
            cur = await db.execute("SELECT 1 FROM catalog_items WHERE bot_id=? AND item_id=? AND file_type='audio'", (bot_id,item_id))
            if not await cur.fetchone():
                return web.json_response({"error":"Audio trek topilmadi."}, status=404)
            cur = await db.execute("SELECT 1 FROM music_likes WHERE bot_id=? AND user_id=? AND item_id=?", (bot_id,uid,item_id))
            if await cur.fetchone():
                await db.execute("DELETE FROM music_likes WHERE bot_id=? AND user_id=? AND item_id=?", (bot_id,uid,item_id))
                liked = False
            else:
                await db.execute("INSERT OR IGNORE INTO music_likes(bot_id,user_id,item_id) VALUES(?,?,?)", (bot_id,uid,item_id))
                liked = True
            await db.commit()
            return web.json_response({"ok":True,"liked":liked})
        if action == "order" and kind == "shop":
            item_id = int(payload.get("item_id", 0))
            cur = await db.execute("SELECT 1 FROM catalog_items WHERE bot_id=? AND item_id=?", (bot_id,item_id))
            if not await cur.fetchone():
                return web.json_response({"error":"Mahsulot topilmadi."}, status=404)
            await db.execute("INSERT INTO shop_orders(bot_id,user_id,item_id,created_at) VALUES(?,?,?,?)",(bot_id,uid,item_id,datetime.now(timezone.utc).isoformat()))
            await db.commit()
            owner_cur = await db.execute("SELECT owner_id FROM bots WHERE bot_id=?", (bot_id,))
            owner_id = (await owner_cur.fetchone())[0]
            await manager.send_message(owner_id, f"🧾 Mini App orqali yangi buyurtma. Mahsulot ID: {item_id}. Mijoz ID: {uid}")
            return web.json_response({"ok":True})
        if action == "save_profile" and kind == "friends":
            display_name = str(payload.get("display_name","")).strip()[:60]
            interests = str(payload.get("interests","")).strip()[:180]
            bio = str(payload.get("bio","")).strip()[:300]
            if not display_name or not interests:
                return web.json_response({"error":"Ism va qiziqishlar majburiy."}, status=400)
            await db.execute("INSERT INTO friend_profiles(bot_id,user_id,display_name,interests,bio,created_at) VALUES(?,?,?,?,?,?) ON CONFLICT(bot_id,user_id) DO UPDATE SET display_name=excluded.display_name,interests=excluded.interests,bio=excluded.bio",(bot_id,uid,display_name,interests,bio,datetime.now(timezone.utc).isoformat()))
            await db.commit()
            return web.json_response({"ok":True})
        return web.json_response({"error":"Noma’lum amal."}, status=400)
    except Exception:
        log.exception("Mini App API xatosi")
        return web.json_response({"error":"Serverda xatolik yuz berdi."}, status=500)

async def main():
    global cipher, manager, FERNET_KEY
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable kerak")
    if not FERNET_KEY:
        derived = hashlib.sha256(("xenomaker-token-key:" + TOKEN).encode()).digest()
        FERNET_KEY = base64.urlsafe_b64encode(derived).decode()
        log.warning("FERNET_KEY berilmagan: shifrlash kaliti boshqaruvchi bot tokenidan hosil qilindi.")
    cipher = Fernet(FERNET_KEY.encode())
    await init_db()
    manager = Bot(TOKEN)
    # Remove a webhook left by an earlier deployment before starting long polling.
    await manager.delete_webhook(drop_pending_updates=False)
    try:
        await manager.set_my_settings(can_manage_bots=True)
        log.info("Managed Bots ruxsati yoqildi.")
    except Exception:
        log.exception("Managed Bots ruxsatini avtomatik yoqib bo‘lmadi.")
    me = await manager.get_me()
    log.info("XenoMaker ishga tushdi: @%s | can_manage_bots=%s", me.username, getattr(me, "can_manage_bots", False))
    dp = Dispatcher()
    dp.message.register(cmd_start, CommandStart())
    dp.message.register(cancel, Command("cancel"))
    dp.message.register(cmd_admin, Command("admin"))
    dp.message.register(managed_bot_created, F.managed_bot_created)
    dp.message.register(on_text, F.text)
    dp.callback_query.register(on_callback)
    app = web.Application()
    async def health(request):
        return web.json_response({"ok": True, "service": "xenomaker-manager"})
    app.router.add_get("/", health)
    app.router.add_get("/miniapp", miniapp_page)
    app.router.add_get("/music", music_page)
    app.router.add_post("/api/miniapp", miniapp_api)
    app.router.add_post("/api/music/stream", music_stream)
    app.router.add_post("/api/music/catalog", music_catalog)
    app.router.add_get("/healthz", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000")))
    await site.start()
    await load_children()
    try:
        await dp.start_polling(manager, allowed_updates=dp.resolve_used_update_types())
    finally:
        for bot_id in list(child_tasks):
            await stop_child(bot_id)
        await runner.cleanup()
        await manager.session.close()
        if db:
            await db.close()

if __name__ == "__main__":
    asyncio.run(main())
