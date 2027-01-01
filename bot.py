import asyncio
import base64
import hashlib
import logging
import os
import re
from datetime import datetime, timezone

import aiosqlite
from aiohttp import web
from cryptography.fernet import Fernet, InvalidToken
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton,
    KeyboardButtonRequestManagedBot, InlineKeyboardMarkup, InlineKeyboardButton
)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DATABASE_PATH", "xenomaker.sqlite3")
FERNET_KEY = os.getenv("FERNET_KEY", "").strip()
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "5342599864,7060961318").split(",") if x.strip().isdigit()}
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("xenomaker")

KINDS = {
    "music": ("🎵 Musiqa", "Audio katalogi, qidiruv, audio yuborish va admin boshqaruvi. Faqat tarqatishga ruxsat berilgan fayllar."),
    "movie": ("🎬 Kino", "Litsenziyalangan video katalogi, janrlar, qidiruv va admin boshqaruvi."),
    "friends": ("💞 Do‘stlar", "Umumiy qiziqishlar asosida do‘st topish. Bloklash, shikoyat va maxfiylik boshqaruvi mavjud bo‘ladi."),
    "shop": ("🛒 Do‘kon", "Mahsulotlar katalogi, buyurtmalar, savat va admin xabarnomalari.")
}
KIND_FEATURES = {
    "music": "🎵 Musiqa bot\n\n• Audio katalog\n• Qidiruv\n• Audio yuborish\n• Admin boshqaruvi",
    "movie": "🎬 Kino bot\n\n• Video katalog\n• Janrlar\n• Qidiruv\n• Faqat ruxsat etilgan kontent",
    "friends": "💞 Do‘stlar bot\n\n• Qiziqishlar bo‘yicha moslashtirish\n• Profilni yashirish\n• Bloklash va shikoyat\n• Romantik tanishuv funksiyasi yo‘q",
    "shop": "🛒 Do‘kon bot\n\n• Mahsulotlar katalogi\n• Buyurtmalar\n• Savat\n• Admin xabarnomalari"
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

async def start_child(bot_id: int, token: str):
    if bot_id in child_tasks and not child_tasks[bot_id].done():
        return
    child = Bot(token=token)
    try:
        await child.get_me()  # Validate token before starting a long-polling task.
    except TelegramUnauthorizedError:
        await child.session.close()
        raise
    dp = Dispatcher()

    async def child_start(message: Message):
        if not message.from_user or message.chat.type != "private":
            return
        row = await db.execute("SELECT greeting,required_channel,active FROM bots WHERE bot_id=?", (bot_id,))
        settings = await row.fetchone()
        if not settings or not settings[2]:
            await message.answer("Bu bot vaqtincha to‘xtatilgan.")
            return
        await db.execute("INSERT OR IGNORE INTO bot_users(bot_id,user_id,first_seen) VALUES(?,?,?)",
                         (bot_id, message.from_user.id, datetime.now(timezone.utc).isoformat()))
        await db.commit()
        channel = settings[1]
        if channel:
            try:
                member = await child.get_chat_member(channel, message.from_user.id)
                if member.status not in ("member", "administrator", "creator"):
                    await message.answer(f"Botdan foydalanish uchun {channel} kanaliga obuna bo‘ling.")
                    return
            except Exception:
                await message.answer("Obunani tekshirib bo‘lmadi. Kanal username va bot adminligini tekshiring.")
                return
        await message.answer(settings[0] or "Assalomu alaykum! Botimizga xush kelibsiz.")

    async def child_text(message: Message):
        if not message.from_user or message.chat.type != "private":
            return
        await db.execute("INSERT OR IGNORE INTO bot_users(bot_id,user_id,first_seen) VALUES(?,?,?)",
                         (bot_id, message.from_user.id, datetime.now(timezone.utc).isoformat()))
        await db.commit()
        row = await db.execute("SELECT kind,active FROM bots WHERE bot_id=?", (bot_id,))
        info = await row.fetchone()
        if not info or not info[1]:
            await message.answer("Bot vaqtincha to‘xtatilgan.")
            return
        kind = info[0]
        replies = {
            "music": "Musiqa katalogi hozircha bo‘sh. Admin audio fayllarni qo‘shishi mumkin.",
            "movie": "Kino katalogi hozircha bo‘sh. Faqat ruxsat etilgan videolar joylanadi.",
            "friends": "Qiziqishlaringizni yozing. Shaxsiy ma’lumotlaringizni ommaga yubormang.",
            "shop": "Do‘kon katalogi hozircha bo‘sh. Mahsulotlar tez orada qo‘shiladi."
        }
        await message.answer(replies.get(kind, "Xabaringiz qabul qilindi."))

    dp.message.register(child_start, CommandStart())
    dp.message.register(child_text, F.text)
    # Polling and webhook cannot run at the same time. Clear any old webhook first.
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
