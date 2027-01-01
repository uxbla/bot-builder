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
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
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
ai_history: dict[int, list[dict[str, str]]] = {}
ai_pending: dict[int, dict] = {}

LANGUAGES = {
    "uz": {"name":"🇺🇿 O‘zbekcha","create":"➕ Bot yaratish","bots":"🤖 Botlarim","help":"📖 Qo‘llanma","profile":"👤 Profilim","premium":"💎 Premium","support":"🆘 Yordam","language":"🌐 Til","ai":"🧠 AI yordamchi","welcome":"XenoMaker’ga xush kelibsiz!","choose":"Kerakli bo‘limni tanlang.","language_saved":"Til o‘zgartirildi: O‘zbekcha","guide":"Qo‘llanma","guide_text":"1. Bot yaratish bo‘limiga kiring.\n2. Bot turini tanlang.\n3. Yangi bot yaratish tugmasini bosing.\n4. Botlarim bo‘limidan boshqaring."},
    "ru": {"name":"🇷🇺 Русский","create":"➕ Создать бота","bots":"🤖 Мои боты","help":"📖 Руководство","profile":"👤 Профиль","premium":"💎 Премиум","support":"🆘 Помощь","language":"🌐 Язык","ai":"🧠 AI-помощник","welcome":"Добро пожаловать в XenoMaker!","choose":"Выберите нужный раздел.","language_saved":"Язык изменён: Русский","guide":"Руководство","guide_text":"1. Откройте создание бота.\n2. Выберите тип.\n3. Нажмите «Создать нового бота».\n4. Управляйте ботом в разделе «Мои боты»."},
    "en": {"name":"🇬🇧 English","create":"➕ Create bot","bots":"🤖 My bots","help":"📖 Guide","profile":"👤 My profile","premium":"💎 Premium","support":"🆘 Help","language":"🌐 Language","ai":"🧠 AI assistant","welcome":"Welcome to XenoMaker!","choose":"Choose a section to continue.","language_saved":"Language changed: English","guide":"Guide","guide_text":"1. Open Create bot.\n2. Choose a bot type.\n3. Tap Create new bot.\n4. Manage it in My bots."}
}

async def get_language(user_id: int) -> str:
    cur = await db.execute("SELECT language FROM users WHERE user_id=?", (user_id,))
    row = await cur.fetchone()
    return row[0] if row and row[0] in LANGUAGES else "uz"

def main_menu(lang: str = "uz"):
    t = LANGUAGES.get(lang, LANGUAGES["uz"])
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text=t["create"]), KeyboardButton(text=t["bots"])],
        [KeyboardButton(text=t["ai"]), KeyboardButton(text=t["help"])],
        [KeyboardButton(text=t["profile"]), KeyboardButton(text=t["premium"])],
        [KeyboardButton(text=t["support"]), KeyboardButton(text=t["language"])]
    ], resize_keyboard=True, is_persistent=True)

def language_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=LANGUAGES["uz"]["name"], callback_data="language:uz")],
        [InlineKeyboardButton(text=LANGUAGES["ru"]["name"], callback_data="language:ru")],
        [InlineKeyboardButton(text=LANGUAGES["en"]["name"], callback_data="language:en")]
    ])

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
        user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, created_at TEXT, language TEXT DEFAULT 'uz')""")
    user_columns = await (await db.execute("PRAGMA table_info(users)")).fetchall()
    if "language" not in {column[1] for column in user_columns}:
        await db.execute("ALTER TABLE users ADD COLUMN language TEXT DEFAULT 'uz'")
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
        "INSERT INTO users(user_id,username,first_name,created_at,language) VALUES(?,?,?,?,?) "
        "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,first_name=excluded.first_name",
        (user.id, user.username or "", user.first_name or "", datetime.now(timezone.utc).isoformat(), "uz")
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
                if member.status not in ("member", "administrator", "creator") and not (member.status == "restricted" and getattr(member, "is_member", False)):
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
    lang = await get_language(message.from_user.id)
    t = LANGUAGES[lang]
    await message.answer("✨🚀━━━━━━━━━━━━🚀✨\n   𝗫𝗘𝗡𝗢𝗠𝗔𝗞𝗘𝗥 | 𝗕𝗢𝗧 𝗦𝗧𝗨𝗗𝗜𝗢\n✨🚀━━━━━━━━━━━━🚀✨\n\n🤖 " + t["welcome"] + "\n👇 " + t["choose"], reply_markup=main_menu(lang))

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

def ai_keyboard(action: dict | None):
    if not action or action.get("type") == "none":
        return None
    label = {
        "set_greeting": "✅ Salomlashishni o‘zgartirish",
        "rename_bot": "✅ Bot nomini o‘zgartirish",
        "pause_bot": "⏸ Botni to‘xtatish",
        "resume_bot": "▶️ Botni yoqish",
        "create_bot": "➕ Shu turdagi botni yaratish"
    }.get(action.get("type"))
    if not label:
        return None
    callback = "ai:create" if action["type"] == "create_bot" else "ai:apply"
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=label, callback_data=callback)
    ]])

async def ask_gemini(user_id: int, prompt: str, lang: str):
    api_key = os.getenv("GEMINI_KEY", "").strip()
    if not api_key:
        return {"reply": "Gemini API kaliti topilmadi. Render Environment’da GEMINI_KEY nomli kalit mavjudligini tekshiring.", "action": None}
    cur = await db.execute(
        "SELECT bot_id,name,username,kind,active,greeting FROM bots WHERE owner_id=? ORDER BY created_at DESC LIMIT 15",
        (user_id,)
    )
    rows = await cur.fetchall()
    bot_context = [
        {"id": r[0], "name": r[1], "username": r[2], "type": r[3], "active": bool(r[4]), "greeting": r[5] or ""}
        for r in rows
    ]
    language_name = {"uz": "o‘zbek", "ru": "rus", "en": "ingliz"}[lang]
    system_text = (
        "Sen XenoMaker ichidagi amaliy AI yordamchisan. Foydalanuvchiga Telegram bot yaratish, "
        "sozlash, xatolarni tushunish, g‘oya va matn tayyorlashda yordam ber. "
        f"Javoblarni {language_name} tilida yoz. Qisqa, aniq va amaliy bo‘l. "
        "Faqat foydalanuvchi aniq o‘zgartirishni so‘raganda action taklif qil. "
        "Hech qachon bot tokeni yoki maxfiy kalitni so‘rama. "
        "Faqat quyidagi JSON shaklida javob ber: "
        '{"reply":"foydalanuvchiga javob","action":{"type":"none|set_greeting|rename_bot|pause_bot|resume_bot|create_bot","bot_id":0,"value":"","kind":"music|movie|friends|shop"}}. '
        "Agar o‘zgartirish so‘ralmasa type=none bo‘lsin. "
        "Botni yaratish so‘ralsa create_bot va mos kind tanla. "
        "Tahrirlashda faqat berilgan botlar ro‘yxatidagi ID ni ishlat. "
        "set_greeting uchun value yangi salomlashish matni, rename_bot uchun yangi nom bo‘lsin. "
        "Noaniq bo‘lsa avval bitta aniqlashtiruvchi savol ber va action=none qil. "
        "Botni o‘zgartirishni o‘zing bajarganingni aytma, foydalanuvchi tasdiqlashi kerak."
    )
    history = ai_history.setdefault(user_id, [])
    contents = [{"role": x["role"], "parts": [{"text": x["text"]}]} for x in history[-8:]]
    contents.append({"role": "user", "parts": [{"text": prompt}]})
    payload = {
        "systemInstruction": {"parts": [{"text": system_text + "\nFoydalanuvchining botlari: " + json.dumps(bot_context, ensure_ascii=False)}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.45, "maxOutputTokens": 900}
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    timeout = aiohttp.ClientTimeout(total=45)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(url, headers={"x-goog-api-key": api_key}, json=payload) as response:
                data = await response.json(content_type=None)
                if response.status != 200:
                    log.error("Gemini API xatosi: HTTP %s | %s", response.status, str(data)[:700])
                    if response.status == 429:
                        return {"reply": "AI so‘rovlari limiti vaqtincha tugadi. Birozdan keyin qayta urinib ko‘ring.", "action": None}
                    if response.status in (401, 403):
                        return {"reply": "Gemini API kaliti yoki loyiha ruxsatida muammo bor. Render’dagi GEMINI_KEY sozlamasini tekshirish kerak.", "action": None}
                    return {"reply": f"Gemini xizmati hozir javob bermadi (HTTP {response.status}). Keyinroq qayta urinib ko‘ring.", "action": None}
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        raw = "".join(str(p.get("text", "")) for p in parts).strip()
        if not raw:
            return {"reply": "AI javobi bo‘sh qaytdi. Savolni boshqacha yozib ko‘ring.", "action": None}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            start, end = raw.find("{"), raw.rfind("}")
            if start < 0 or end <= start:
                return {"reply": raw[:3500], "action": None}
            try:
                parsed = json.loads(raw[start:end + 1])
            except json.JSONDecodeError:
                return {"reply": raw[:3500], "action": None}
        reply = str(parsed.get("reply", "")).strip()[:3500] or "Qanday yordam kerakligini yozing."
        action = parsed.get("action") if isinstance(parsed.get("action"), dict) else None
        allowed = {"set_greeting", "rename_bot", "pause_bot", "resume_bot", "create_bot"}
        if not action or action.get("type") not in allowed:
            action = None
        elif action["type"] == "create_bot":
            if action.get("kind") not in KINDS:
                action = None
            else:
                action = {"type": "create_bot", "kind": action["kind"]}
        else:
            try:
                bot_id = int(action.get("bot_id", 0))
            except (TypeError, ValueError):
                bot_id = 0
            owned = {int(r[0]) for r in rows}
            if bot_id not in owned:
                action = None
            else:
                value = str(action.get("value", "")).strip()[:1000]
                if action["type"] in ("set_greeting", "rename_bot") and not value:
                    action = None
                else:
                    action = {"type": action["type"], "bot_id": bot_id, "value": value}
        history.extend([{"role": "user", "text": prompt[:2000]}, {"role": "model", "text": reply}])
        ai_history[user_id] = history[-12:]
        return {"reply": reply, "action": action}
    except asyncio.TimeoutError:
        return {"reply": "AI javobi kechikyapti. Birozdan keyin yana urinib ko‘ring.", "action": None}
    except (aiohttp.ClientError, ValueError, KeyError, TypeError):
        log.exception("Gemini bilan ishlashda xatolik")
        return {"reply": "AI bilan bog‘lanishda xatolik yuz berdi. Keyinroq qayta urinib ko‘ring.", "action": None}


async def on_text(message: Message):
    if not message.from_user:
        return
    text = (message.text or "").strip()
    lang = await get_language(message.from_user.id)
    t = LANGUAGES[lang]
    if text == t["language"] or text == "🌐 Til":
        await message.answer("Interfeys tilini tanlang / Выберите язык / Choose language:", reply_markup=language_keyboard())
    elif text == t["create"] or text == "➕ Bot yaratish":
        await cmd_create(message)
    elif text == t["bots"] or text == "🤖 Botlarim":
        await cmd_bots(message)
    elif text == t["ai"] or text in ("🧠 AI yordamchi", "🧠 AI-помощник", "🧠 AI assistant"):
        user_state[message.from_user.id] = ("ai", None)
        await message.answer("🧠 XenoMaker AI\\n\\nBot yaratish, tahrirlash, sozlash yoki xatolarni tushuntirish bo‘yicha savolingizni yozing. Bekor qilish: /cancel", reply_markup=main_menu(lang))
    elif text == t["help"] or text == "📖 Qo‘llanma":
        await message.answer(t["guide"] + "\n" + t["guide_text"], reply_markup=main_menu(lang))
    elif text == t["profile"] or text == "👤 Profilim":
        cur = await db.execute("SELECT COUNT(*) FROM bots WHERE owner_id=?", (message.from_user.id,))
        count = (await cur.fetchone())[0]
        await message.answer(t["profile"] + f"\nID: {message.from_user.id}\nBots: {count}", reply_markup=main_menu(lang))
    elif text == t["premium"] or text == "💎 Premium":
        await message.answer("Premium tarif hozircha yoqilmagan. Tariflar tayyor bo‘lganda shu yerda ko‘rinadi.")
    elif text == t["support"] or text == "🆘 Yordam":
        await message.answer({"uz":"Yordam uchun bot egasiga murojaat qiling.","ru":"Обратитесь к владельцу бота за помощью.","en":"Contact the bot owner for help."}[lang], reply_markup=main_menu(lang))
    else:
        state = user_state.get(message.from_user.id)
        if not state:
            await message.answer("Menyudan bo‘lim tanlang.", reply_markup=main_menu())
            return
        action, kind = state
        if action == "ai":
            await message.bot.send_chat_action(message.chat.id, "typing")
            result = await ask_gemini(message.from_user.id, text, lang)
            pending = result.get("action")
            if pending:
                ai_pending[message.from_user.id] = pending
            await message.answer(result["reply"], reply_markup=ai_keyboard(pending))
            return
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
    if data == "ai:apply":
        pending = ai_pending.get(uid)
        if not pending or pending.get("type") == "create_bot":
            await call.answer("Tasdiqlash uchun amal topilmadi.", show_alert=True)
            return
        bot_id = int(pending["bot_id"])
        row = await get_owned_bot(uid, bot_id)
        if not row:
            ai_pending.pop(uid, None)
            await call.answer("Bu bot sizga tegishli emas yoki topilmadi.", show_alert=True)
            return
        try:
            kind = pending["type"]
            if kind == "set_greeting":
                await db.execute("UPDATE bots SET greeting=? WHERE bot_id=? AND owner_id=?", (pending["value"][:1000], bot_id, uid))
                await db.commit()
                result_text = "✅ Botning salomlashish matni yangilandi."
            elif kind == "rename_bot":
                target = child_bots.get(bot_id)
                temporary = target is None
                if temporary:
                    target = Bot(decrypt_token(row[5]))
                await target.set_my_name(name=pending["value"][:64])
                await db.execute("UPDATE bots SET name=? WHERE bot_id=? AND owner_id=?", (pending["value"][:64], bot_id, uid))
                await db.commit()
                if temporary:
                    await target.session.close()
                result_text = "✅ Bot nomi yangilandi."
            elif kind in ("pause_bot", "resume_bot"):
                active = 0 if kind == "pause_bot" else 1
                await db.execute("UPDATE bots SET active=? WHERE bot_id=? AND owner_id=?", (active, bot_id, uid))
                await db.commit()
                if active:
                    await start_child(bot_id, decrypt_token(row[5]))
                else:
                    await stop_child(bot_id)
                result_text = "✅ Bot ishga tushirildi." if active else "⏸ Bot to‘xtatildi."
            else:
                result_text = "Bu amal qo‘llab-quvvatlanmaydi."
            ai_pending.pop(uid, None)
            await call.message.answer(result_text, reply_markup=main_menu(await get_language(uid)))
        except Exception:
            log.exception("AI taklif qilgan amalni bajarishda xatolik")
            await call.message.answer("Amal bajarilmadi. Bot sozlamalarini tekshiring.")
        await call.answer()
        return
    if data == "ai:create":
        pending = ai_pending.get(uid)
        kind = (pending or {}).get("kind")
        if not pending or pending.get("type") != "create_bot" or kind not in KINDS:
            await call.answer("Yaratish so‘rovi topilmadi.", show_alert=True)
            return
        user_state[uid] = ("managed", kind)
        ai_pending.pop(uid, None)
        try:
            me = await manager.get_me()
            if not getattr(me, "can_manage_bots", False):
                await manager.set_my_settings(can_manage_bots=True)
                me = await manager.get_me()
            if not getattr(me, "can_manage_bots", False):
                user_state.pop(uid, None)
                await call.message.answer("Telegram bot yaratish ruxsati yoqilmagan. BotFather sozlamalarini tekshiring.")
            else:
                kb = ReplyKeyboardMarkup(keyboard=[[
                    KeyboardButton(text="🆕 Telegram orqali bot yaratish",
                        request_managed_bot=KeyboardButtonRequestManagedBot(
                            request_id=call.message.message_id, suggested_name="Yangi bot"
                        ))
                ]], resize_keyboard=True, one_time_keyboard=True)
                await call.message.answer("AI tavsiya qilgan bot turini yaratish uchun Telegram tugmasini bosing va yaratishni tasdiqlang.", reply_markup=kb)
        except Exception:
            log.exception("AI orqali bot yaratish oynasini ochishda xatolik")
            user_state.pop(uid, None)
            await call.message.answer("Bot yaratish oynasini ochib bo‘lmadi. Keyinroq urinib ko‘ring.")
        await call.answer()
        return
    if data.startswith("language:"):
        selected = data.split(":", 1)[1]
        if selected not in LANGUAGES:
            await call.answer("Unknown language", show_alert=True)
            return
        await db.execute("UPDATE users SET language=? WHERE user_id=?", (selected, uid))
        await db.commit()
        await call.answer("Language updated")
        await call.message.answer(LANGUAGES[selected]["language_saved"], reply_markup=main_menu(selected))
        return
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
    ai_pending.pop(message.from_user.id, None)
    await message.answer("Jarayon bekor qilindi.", reply_markup=main_menu())


MUSIC_MINIAPP_HTML = r"""<!doctype html>
<html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#111"><title>XenoMaker</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
*{box-sizing:border-box}body{margin:0;font:15px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:var(--bg);color:var(--text);min-height:100vh}button,input,textarea{font:inherit}button{cursor:pointer;border:0}header{padding:18px 20px;position:relative;z-index:2}main{max-width:900px;margin:auto;padding:0 18px 36px}.muted{color:var(--muted)}.empty{padding:42px 15px;text-align:center;color:var(--muted);background:var(--panel);border-radius:18px}.search{width:100%;padding:14px 16px;border:1px solid var(--line);border-radius:14px;background:var(--panel);color:var(--text);outline:none}.section-title{font-size:12px;font-weight:800;letter-spacing:.14em;color:var(--muted);margin:25px 0 12px}.pill{padding:9px 14px;border-radius:30px;background:var(--panel);border:1px solid var(--line);color:var(--text);white-space:nowrap}.pill.active{background:var(--accent);color:white;border-color:var(--accent)}
/* CINEMA */
body.movie{--bg:#0b090c;--panel:#1a151b;--text:#fff;--muted:#b9aeb7;--line:#382832;--accent:#e3435d;color-scheme:dark}.movie-head{background:linear-gradient(110deg,#190d14,#3a1422 55%,#160d15);padding:24px 20px 30px;border-bottom:1px solid #4c2533}.movie-brand{font-size:11px;letter-spacing:.22em;color:#ff9bab;font-weight:900}.movie-head h1{font-size:clamp(30px,7vw,54px);line-height:1;margin:18px 0 10px;max-width:570px}.movie-head p{color:#d4c1ca;max-width:480px;line-height:1.5}.movie-main{padding-top:18px}.movie-tools{display:flex;gap:8px;overflow:auto;padding:12px 0}.movie-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.movie-card{overflow:hidden;background:linear-gradient(145deg,#2b1a25,#171218);border:1px solid #422b37;border-radius:15px}.movie-poster{height:125px;background:radial-gradient(circle at 70% 20%,#854054,#2b1724 55%,#120e13);display:flex;align-items:end;padding:12px;color:#ffffffa8;font-size:11px;letter-spacing:.16em}.movie-copy{padding:13px}.movie-copy h3{margin:0 0 7px;font-size:16px}.movie-copy p{font-size:12px;line-height:1.45;min-height:34px;color:#c0b0b9}.movie-copy button{width:100%;padding:11px;border-radius:10px;background:#e3435d;color:white;font-weight:750}
/* SHOP */
body.shop{--bg:#f5f5f0;--panel:#fff;--text:#202820;--muted:#777f76;--line:#e5e8df;--accent:#176b50;color-scheme:light}.shop-head{background:#fff;padding:20px;border-bottom:1px solid var(--line)}.shop-top{display:flex;justify-content:space-between;align-items:center;gap:12px}.shop-brand{font-weight:900;font-size:20px;letter-spacing:-.04em}.shop-tag{font-size:10px;color:var(--accent);font-weight:850;letter-spacing:.16em}.shop-banner{margin:18px 0 0;padding:22px;border-radius:18px;background:linear-gradient(120deg,#dcebdd,#f4ead5);color:#203b2c}.shop-banner h1{font-size:28px;margin:0 0 7px}.shop-banner p{margin:0;color:#526c59;font-size:13px}.shop-main{padding-top:18px}.shop-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.product{background:#fff;border:1px solid #e5e8df;border-radius:17px;overflow:hidden;box-shadow:0 5px 20px #203b2c0b}.product-art{height:112px;background:linear-gradient(135deg,#e8eee5,#f2e8d9);display:grid;place-items:center;color:#66836e;font-size:30px;font-weight:800}.product-info{padding:12px}.product h3{font-size:15px;margin:0 0 6px}.product p{font-size:12px;line-height:1.4;min-height:32px;color:#777f76}.product-price{font-weight:850;margin:10px 0;color:#176b50}.product button{width:100%;padding:11px;border-radius:11px;background:#176b50;color:#fff;font-weight:750}
/* COMMUNITY */
body.friends{--bg:#100e1c;--panel:#211e34;--text:#f8f6ff;--muted:#b4afd0;--line:#393451;--accent:#9b8cff;color-scheme:dark}.friends-head{padding:25px 20px 22px;background:radial-gradient(circle at 90% 10%,#4d3c82,transparent 42%),linear-gradient(120deg,#272044,#171427);border-bottom:1px solid #393451}.friends-brand{font-size:11px;letter-spacing:.2em;color:#c7baff;font-weight:900}.friends-head h1{font-size:30px;margin:15px 0 7px}.friends-head p{color:#c2bddb;line-height:1.5;margin:0}.friends-main{padding-top:18px}.profile-panel{background:linear-gradient(145deg,#292541,#1d1a30);border:1px solid #40385f;border-radius:20px;padding:16px}.profile-panel h2{font-size:17px;margin:0 0 12px}.profile-form{display:grid;gap:9px}.profile-form input,.profile-form textarea{width:100%;padding:13px;border-radius:12px;border:1px solid #474064;background:#151326;color:white;outline:none}.profile-form textarea{min-height:75px;resize:vertical}.profile-form button{padding:13px;border-radius:12px;background:#9b8cff;color:#171329;font-weight:850}.people{display:grid;gap:10px}.person{padding:15px;border:1px solid #393451;border-radius:17px;background:#211e34}.person-top{display:flex;align-items:center;gap:11px}.avatar{width:40px;height:40px;border-radius:14px;background:linear-gradient(135deg,#9b8cff,#55458e);display:grid;place-items:center;font-weight:900;color:white}.person h3{margin:0;font-size:15px}.person p{margin:11px 0;color:#c7c2dd;font-size:13px;line-height:1.5}.person button{padding:8px 12px;border:1px solid #51476f;border-radius:20px;background:transparent;color:#c7baff;font-size:12px}
@media(min-width:650px){.movie-grid,.shop-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.movie-poster{height:160px}.product-art{height:150px}}@media(max-width:390px){.movie-grid,.shop-grid{grid-template-columns:1fr}.movie-poster,.product-art{height:145px}}
</style></head><body><div id="app"><div class="empty">Yuklanmoqda…</div></div>
<script>
const tg=window.Telegram?.WebApp;tg?.ready();tg?.expand();
const botId=Number(new URLSearchParams(location.search).get('bot_id'));
const app=document.getElementById('app');let state={kind:'',name:'',items:[],profiles:[],own:null,filter:'all'};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(action,extra={}){const r=await fetch('/api/miniapp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({bot_id:botId,init_data:tg?.initData||'',action,...extra})});const d=await r.json();if(!r.ok)throw Error(d.error||'So‘rov bajarilmadi');return d;}
function empty(text){return '<div class="empty">'+esc(text)+'</div>'}
function renderMovie(){document.body.className='movie';app.innerHTML='<header class="movie-head"><div class="movie-brand">XENOMAKER / CINEMA</div><h1>Keyingi filmingiz shu yerda.</h1><p>Video va filmlar katalogi. Materialni tanlang va Telegram orqali oching.</p></header><main class="movie-main"><input class="search" id="search" placeholder="Film yoki janr qidiring..."><div class="movie-tools" id="filters"><button class="pill active" data-filter="all">Barchasi</button><button class="pill" data-filter="action">Jangari</button><button class="pill" data-filter="comedy">Komediya</button><button class="pill" data-filter="drama">Drama</button><button class="pill" data-filter="animation">Animatsiya</button></div><div class="section-title">KATALOG / '+state.items.length+' TA</div><div class="movie-grid" id="cards"></div></main>';const search=document.getElementById('search');const draw=()=>{const q=search.value.toLowerCase();const words={action:['jangari','action','urush'],comedy:['komediya','comedy','kulgi'],drama:['drama','hayotiy'],animation:['animatsiya','multfilm','animation']};const rows=state.items.filter(x=>(x.title+' '+x.description).toLowerCase().includes(q)&&(state.filter==='all'||words[state.filter].some(w=>(x.title+' '+x.description).toLowerCase().includes(w))));document.getElementById('cards').innerHTML=rows.length?rows.map((x,i)=>'<article class="movie-card"><div class="movie-poster">XENOMAKER CINEMA · '+String(i+1).padStart(2,'0')+'</div><div class="movie-copy"><h3>'+esc(x.title)+'</h3><p>'+esc(x.description||'Tavsif mavjud emas')+'</p><button data-open="'+x.item_id+'">Tomosha qilish</button></div></article>').join(''):empty('Bu bo‘limda hozircha film yo‘q.');document.querySelectorAll('[data-open]').forEach(b=>b.onclick=()=>tg?.sendData(JSON.stringify({action:'open_item',item_id:Number(b.dataset.open)})));};search.oninput=draw;document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{state.filter=b.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('active',x===b));draw();});draw();}
function renderShop(){document.body.className='shop';app.innerHTML='<header class="shop-head"><div class="shop-top"><div><div class="shop-tag">XENOMAKER MARKET</div><div class="shop-brand">'+esc(state.name||'Do‘kon')+'</div></div><div class="shop-tag">ONLAYN KATALOG</div></div><section class="shop-banner"><h1>Yaxshi tanlov shu yerdan boshlanadi.</h1><p>Mahsulotlarni ko‘ring, narxlarni solishtiring va buyurtma yuboring.</p></section></header><main class="shop-main"><input class="search" id="search" placeholder="Mahsulot nomini qidiring..."><div class="section-title">MAHSULOTLAR</div><div class="shop-grid" id="cards"></div></main>';const search=document.getElementById('search');const draw=()=>{const rows=state.items.filter(x=>(x.title+' '+x.description).toLowerCase().includes(search.value.toLowerCase()));document.getElementById('cards').innerHTML=rows.length?rows.map((x,i)=>'<article class="product"><div class="product-art">X</div><div class="product-info"><h3>'+esc(x.title)+'</h3><p>'+esc(x.description||'Mahsulot tavsifi')+'</p><div class="product-price">'+esc(x.price||'Narx kelishiladi')+'</div><button data-order="'+x.item_id+'">Buyurtma berish</button></div></article>').join(''):empty('Hozircha mahsulot qo‘shilmagan.');document.querySelectorAll('[data-order]').forEach(b=>b.onclick=async()=>{b.disabled=true;b.textContent='Yuborilmoqda…';try{await api('order',{item_id:Number(b.dataset.order)});tg?.showAlert('Buyurtmangiz do‘kon egasiga yuborildi.');b.textContent='Yuborildi';}catch(e){b.disabled=false;b.textContent='Buyurtma berish';tg?.showAlert(e.message);}});};search.oninput=draw;draw();}
function renderFriends(){document.body.className='friends';const own=state.own;app.innerHTML='<header class="friends-head"><div class="friends-brand">XENOMAKER / COMMUNITY</div><h1>Qiziqishlar birlashtiradi.</h1><p>Profilingizni yarating, umumiy qiziqishlarga ega insonlarni toping va hamjamiyat bilan tanishing.</p></header><main class="friends-main"><section class="profile-panel"><h2>Profilingiz</h2><form class="profile-form" id="profile"><input name="name" maxlength="60" placeholder="Ismingiz" value="'+esc(own?.[0]||'')+'" required><input name="interests" maxlength="180" placeholder="Qiziqishlaringiz" value="'+esc(own?.[1]||'')+'" required><textarea name="bio" maxlength="300" placeholder="O‘zingiz haqingizda qisqacha">'+esc(own?.[2]||'')+'</textarea><button type="submit">Profilni saqlash</button></form></section><div class="section-title">HAMJAMIYAT AʼZOLARI</div><input class="search" id="search" placeholder="Ism yoki qiziqish bo‘yicha qidiring..."><div class="people" id="people" style="margin-top:12px"></div></main>';document.getElementById('profile').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{await api('save_profile',{display_name:f.get('name'),interests:f.get('interests'),bio:f.get('bio')});tg?.showAlert('Profil saqlandi.');}catch(err){tg?.showAlert(err.message);}};const search=document.getElementById('search');const draw=()=>{const rows=state.profiles.filter(p=>(p.display_name+' '+p.interests+' '+p.bio).toLowerCase().includes(search.value.toLowerCase()));document.getElementById('people').innerHTML=rows.length?rows.map(p=>'<article class="person"><div class="person-top"><div class="avatar">'+esc((p.display_name||'?').slice(0,1).toUpperCase())+'</div><div><h3>'+esc(p.display_name)+'</h3><div class="muted">'+esc(p.interests)+'</div></div></div><p>'+esc(p.bio||'')+'</p><button data-hide="'+p.user_id+'">Profilni yashirish</button></article>').join(''):empty('Hozircha boshqa profil yo‘q.');document.querySelectorAll('[data-hide]').forEach(b=>b.onclick=async()=>{try{await api('hide_profile',{user_id:Number(b.dataset.hide)});state.profiles=state.profiles.filter(p=>p.user_id!==Number(b.dataset.hide));draw();}catch(e){tg?.showAlert(e.message);}});};search.oninput=draw;draw();}
(async()=>{try{if(!botId)throw Error('Bot identifikatori topilmadi.');const d=await api('get');state={...state,...d};if(d.kind==='movie')renderMovie();else if(d.kind==='shop')renderShop();else if(d.kind==='friends')renderFriends();else throw Error('Bu Mini App turi qo‘llab-quvvatlanmaydi.');}catch(e){document.body.className='';app.innerHTML=empty(e.message);}})();
</script></body></html>"""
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
                cur = await db.execute("SELECT user_id,display_name,interests,bio FROM friend_profiles WHERE bot_id=? AND user_id!=? AND user_id NOT IN (SELECT blocked_id FROM friend_blocks WHERE bot_id=? AND user_id=?) ORDER BY created_at DESC LIMIT 50", (bot_id, uid, bot_id, uid))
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
        if action == "hide_profile" and kind == "friends":
            blocked_id = int(payload.get("user_id", 0))
            if blocked_id <= 0 or blocked_id == uid:
                return web.json_response({"error":"Profil identifikatori noto‘g‘ri."}, status=400)
            await db.execute("INSERT OR IGNORE INTO friend_blocks(bot_id,user_id,blocked_id) VALUES(?,?,?)", (bot_id,uid,blocked_id))
            await db.commit()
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
