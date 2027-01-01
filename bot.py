import ast

import asyncio
import hashlib
import hmac
import html
import time
from urllib.parse import parse_qsl
from aiohttp import web
import io
import json
import logging
import os
import re
import secrets
import base64
import zipfile

import httpx
from cryptography.fernet import Fernet
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update, WebAppInfo
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, PicklePersistence, filters
from telegram.request import HTTPXRequest

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger("xenomaker-bot")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
GEMINI_KEY = os.getenv("GEMINI_KEY", "")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
KINDS = {"music": "Musiqa bot", "movies": "Kino bot", "friends": "Qiziqishlar bo‘yicha do‘st topish bot", "shop": "Onlayn do‘kon bot"}
LANGS = {"uz": "O‘zbekcha", "ru": "Русский", "en": "English"}
TEXT = {
    "uz": {
        "choose_lang": "Tilni tanlang:", "welcome": "XenoMaker — Telegram bot yaratish studiyasi.\n\nBu yerning o‘zida bot turini tanlang, vazifasini yozing va AI yordamida loyiha yarating.",
        "create": "Bot yaratish", "bots": "Mening botlarim", "templates": "Shablonlar", "ai": "AI ustaxona",
        "new_bot": "Yangi bot yaratish", "my_bots": "Mening botlarim", "ready_templates": "Tayyor shablonlar", "help": "Yordam", "menu": "Menyu",
        "pick_kind": "Qaysi turdagi bot kerak?", "pick_template": "Tayyor shablondan birini tanlang:",
        "music": "Musiqa bot", "movies": "Kino bot", "friends": "Do‘st topish bot", "shop": "Onlayn do‘kon bot",
        "selected": "Tanlandi: {title}.\n\nQo‘shimcha talablaringizni yozing. Shablonni o‘zgartirmasdan yaratish uchun: ‘Shu holicha yarat’ deb yuboring.",
        "empty_bots": "Hozircha saqlangan loyihalaringiz yo‘q.", "no_project": "Avval bot loyihasini yarating. Keyin AI ustaxonasida uni takomillashtirasiz.",
        "cancelled": "Jarayon bekor qilindi.", "choose_section": "Bo‘limni tanlang yoki /start yuboring.",
        "too_short": "Iltimos, vazifani batafsilroq yozing.", "too_long": "Matn 3000 belgidan oshmasin.",
        "generating": "Bot loyihasi tayyorlanmoqda...", "ready": "Tayyor. Yana bot yaratish uchun /create yuboring.",
        "token_warn": "Maxfiy token yoki parolni chatga yubormang.",
        "lang_changed": "Til o‘zgartirildi.", "language": "Til", "faq": "Savol-javob bot", "quiz": "Test bot", "register": "Ro‘yxatdan o‘tish bot", "feedback": "Fikr-mulohaza bot", "channel": "Kanal boshqaruv bot", "reminder": "Eslatma bot", "translate": "Tarjimon bot", "tasks": "Vazifalar bot", "ai_chat": "AI suhbat bot"
    },
    "ru": {
        "choose_lang": "Выберите язык:", "welcome": "XenoMaker — студия создания Telegram-ботов.\n\nВыберите тип бота, опишите его задачи и создайте проект с помощью ИИ.",
        "create": "Создать бота", "bots": "Мои боты", "templates": "Шаблоны", "ai": "ИИ-мастерская",
        "new_bot": "Создать нового бота", "my_bots": "Мои боты", "ready_templates": "Готовые шаблоны", "help": "Помощь", "menu": "Меню",
        "pick_kind": "Какой тип бота вам нужен?", "pick_template": "Выберите готовый шаблон:",
        "music": "Музыкальный бот", "movies": "Кино-бот", "friends": "Поиск друзей по интересам", "shop": "Интернет-магазин",
        "selected": "Выбрано: {title}.\n\nОпишите дополнительные требования. Чтобы создать без изменений, отправьте: «Создать как есть».",
        "empty_bots": "У вас пока нет сохранённых проектов.", "no_project": "Сначала создайте проект бота. Затем сможете улучшить его в ИИ-мастерской.",
        "cancelled": "Действие отменено.", "choose_section": "Выберите раздел или отправьте /start.",
        "too_short": "Пожалуйста, опишите задачу подробнее.", "too_long": "Текст не должен превышать 3000 символов.",
        "generating": "Готовим проект бота...", "ready": "Готово. Чтобы создать ещё одного бота, отправьте /create.",
        "token_warn": "Не отправляйте секретные токены и пароли в чат.",
        "lang_changed": "Язык изменён.", "language": "Язык", "faq": "Бот вопросов и ответов", "quiz": "Бот викторин", "register": "Бот регистрации", "feedback": "Бот отзывов", "channel": "Бот управления каналом", "reminder": "Бот напоминаний", "translate": "Бот-переводчик", "tasks": "Бот задач", "ai_chat": "ИИ-чат-бот"
    },
    "en": {
        "choose_lang": "Choose your language:", "welcome": "XenoMaker — a Telegram bot creation studio.\n\nChoose a bot type, describe what it should do, and let AI prepare the project.",
        "create": "Create bot", "bots": "My bots", "templates": "Templates", "ai": "AI workshop",
        "new_bot": "Create a new bot", "my_bots": "My bots", "ready_templates": "Ready-made templates", "help": "Help", "menu": "Menu",
        "pick_kind": "What type of bot do you need?", "pick_template": "Choose a ready-made template:",
        "music": "Music bot", "movies": "Movie bot", "friends": "Find friends by interests", "shop": "Online shop bot",
        "selected": "Selected: {title}.\n\nDescribe any extra requirements. To create it unchanged, send: “Create as is”.",
        "empty_bots": "You don't have any saved projects yet.", "no_project": "Create a bot project first. Then you can improve it in the AI workshop.",
        "cancelled": "The process was cancelled.", "choose_section": "Choose a section or send /start.",
        "too_short": "Please describe the task in more detail.", "too_long": "The text must not exceed 3,000 characters.",
        "generating": "Preparing your bot project...", "ready": "Done. Send /create to make another bot.",
        "token_warn": "Never send secret tokens or passwords in the chat.",
        "lang_changed": "Language updated.", "language": "Language", "faq": "FAQ bot", "quiz": "Quiz bot", "register": "Registration bot", "feedback": "Feedback bot", "channel": "Channel manager bot", "reminder": "Reminder bot", "translate": "Translation bot", "tasks": "Task list bot", "ai_chat": "AI chat bot"
    }
}



EXTRA_TEXT = {
    "uz": {
        "help_text": "/start — bosh menyu\n/create — bot yaratish\n/bots — mening botlarim\n/templates — shablonlar\n/ai — AI ustaxona\n/language — tilni o‘zgartirish\n/cancel — bekor qilish\n/help — yordam\n\nMaxfiy token yoki parolni chatga yubormang.",
        "refresh_done": "Menyu yangilandi.", "cancel_done": "Jarayon bekor qilindi.",
        "bots_title": "Mening botlarim", "ai_choose": "Qaysi loyihani AI bilan rivojlantiramiz?",
        "ai_empty": "Avval bot loyihasini yarating. Keyin AI ustaxonasida uni takomillashtirasiz.",
        "template_choose": "Tayyor shablonlardan birini tanlang:",
        "selected_template": "Tanlandi: {title}.\n\nQo‘shimcha talablaringizni yozing. O‘zgartirmasdan yaratish uchun: Shu holicha yarat.",
        "ai_empty_title": "AI loyiha ustaxonasi\n\nAvval bot yarating. Keyin loyihani shu yerda AI bilan rivojlantirasiz.",
        "ai_prompt": "Tanlandi: {name}.\n\nNimani yaxshilash kerakligini yozing. Masalan: yangi bo‘lim qo‘shish yoki xatolarni tuzatish.",
        "guide_text": "1. Bot turini tanlang.\n2. Vazifasini yozing.\n3. AI loyiha fayllarini tayyorlaydi.\n4. ZIP faylni yuklab, README.md ko‘rsatmalariga amal qiling.\n\nTokenni chatga yubormang.",
        "main_menu": "Asosiy menyu:", "ai_started": "AI suhbat boshlandi. Xabar yozishingiz mumkin.",
        "generating": "Bot loyihasi tayyorlanmoqda...", "ready": "Tayyor. Yana bot yaratish uchun /create yuboring.",
        "not_found": "Loyiha topilmadi. Qayta urinib ko‘ring.", "ai_working": "AI loyihani tahlil qilib, yaxshilayapti...",
        "language_prompt": "Tilni tanlang:", "ai_cancel_btn": "Bekor qilish", "ai_menu_btn": "Menyu", "ai_zip_btn": "ZIP faylni olish", "ai_placeholder": "AIga topshiriq yozing..."
    },
    "ru": {
        "help_text": "/start — главное меню\n/create — создать бота\n/bots — мои боты\n/templates — шаблоны\n/ai — ИИ-мастерская\n/language — сменить язык\n/cancel — отмена\n/help — помощь\n\nНе отправляйте секретные токены и пароли в чат.",
        "refresh_done": "Меню обновлено.", "cancel_done": "Действие отменено.",
        "bots_title": "Мои боты", "ai_choose": "Какой проект улучшим с помощью ИИ?",
        "ai_empty": "Сначала создайте проект бота. Затем вы сможете улучшить его в ИИ-мастерской.",
        "template_choose": "Выберите готовый шаблон:",
        "selected_template": "Выбрано: {title}.\n\nОпишите дополнительные требования. Чтобы создать без изменений, отправьте: Создать как есть.",
        "ai_empty_title": "ИИ-мастерская проектов\n\nСначала создайте бота. Затем сможете улучшать проект здесь с помощью ИИ.",
        "ai_prompt": "Выбрано: {name}.\n\nНапишите, что нужно улучшить. Например: добавить раздел или исправить ошибки.",
        "guide_text": "1. Выберите тип бота.\n2. Опишите его задачи.\n3. ИИ подготовит файлы проекта.\n4. Скачайте ZIP и следуйте README.md.\n\nНе отправляйте токен в чат.",
        "main_menu": "Главное меню:", "ai_started": "ИИ-чат начат. Напишите сообщение.",
        "generating": "Готовим проект бота...", "ready": "Готово. Отправьте /create, чтобы создать ещё одного бота.",
        "not_found": "Проект не найден. Попробуйте ещё раз.", "ai_working": "ИИ анализирует и улучшает проект...",
        "language_prompt": "Выберите язык:", "ai_cancel_btn": "Отмена", "ai_menu_btn": "Меню", "ai_zip_btn": "Скачать ZIP", "ai_placeholder": "Опишите задачу для ИИ..."
    },
    "en": {
        "help_text": "/start — main menu\n/create — create a bot\n/bots — my bots\n/templates — templates\n/ai — AI workshop\n/language — change language\n/cancel — cancel\n/help — help\n\nNever send secret tokens or passwords in chat.",
        "refresh_done": "Menu refreshed.", "cancel_done": "The process was cancelled.",
        "bots_title": "My bots", "ai_choose": "Which project should we improve with AI?",
        "ai_empty": "Create a bot project first. Then you can improve it in the AI workshop.",
        "template_choose": "Choose a ready-made template:",
        "selected_template": "Selected: {title}.\n\nDescribe any extra requirements. To create it unchanged, send: Create as is.",
        "ai_empty_title": "AI project workshop\n\nCreate a bot first. Then you can improve its project here with AI.",
        "ai_prompt": "Selected: {name}.\n\nDescribe what to improve. For example: add a section or fix bugs.",
        "guide_text": "1. Choose a bot type.\n2. Describe its tasks.\n3. AI prepares the project files.\n4. Download the ZIP and follow README.md.\n\nNever send the token in chat.",
        "main_menu": "Main menu:", "ai_started": "AI chat started. You can send a message.",
        "generating": "Preparing your bot project...", "ready": "Done. Send /create to make another bot.",
        "not_found": "Project not found. Please try again.", "ai_working": "AI is reviewing and improving the project...",
        "language_prompt": "Choose your language:", "ai_cancel_btn": "Cancel", "ai_menu_btn": "Menu", "ai_zip_btn": "Get ZIP file", "ai_placeholder": "Describe a task for AI..."
    }
}
for _language, _values in EXTRA_TEXT.items():
    TEXT[_language].update(_values)


async def language_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Choose your language / Выберите язык / Tilni tanlang:",
        reply_markup=language_menu()
    )


def get_lang(context):
    return context.user_data.get("_language", "uz")


def clear_user_state(context):
    language = get_lang(context)
    context.user_data.clear()
    context.user_data["_language"] = language


def tr(context, key, **values):
    lang = get_lang(context)
    template = TEXT.get(lang, TEXT["uz"]).get(key, TEXT["uz"].get(key, key))
    return template.format(**values)


def language_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("O‘zbekcha", callback_data="lang:uz")],
        [InlineKeyboardButton("Русский", callback_data="lang:ru")],
        [InlineKeyboardButton("English", callback_data="lang:en")],
    ])


def menu(context):
    return ReplyKeyboardMarkup(
        [[KeyboardButton(tr(context, "create")), KeyboardButton(tr(context, "bots"))],
         [KeyboardButton(tr(context, "templates")), KeyboardButton(tr(context, "ai"))],
         ],
        resize_keyboard=True, is_persistent=True,
        input_field_placeholder=tr(context, "choose_section")
    )


def kinds_menu(context):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(tr(context, "music"), callback_data="tpl:music")],
        [InlineKeyboardButton(tr(context, "movies"), callback_data="tpl:movies")],
        [InlineKeyboardButton(tr(context, "friends"), callback_data="tpl:friends")],
        [InlineKeyboardButton(tr(context, "shop"), callback_data="tpl:shop")],
        [InlineKeyboardButton(tr(context, "menu"), callback_data="home")],
    ])


def home_menu(context):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("＋ " + tr(context, "new_bot"), callback_data="create")],
        [InlineKeyboardButton("▦ " + tr(context, "ready_templates"), callback_data="templates"),
         InlineKeyboardButton("✳ " + tr(context, "ai"), callback_data="ai")],
        [InlineKeyboardButton("⌘ " + tr(context, "my_bots"), callback_data="my_bots"),
         InlineKeyboardButton("ⓘ " + tr(context, "help"), callback_data="guide")],
        [InlineKeyboardButton("⚙ " + tr(context, "language"), callback_data="language")],
    ])


TEMPLATES = {
    "music": ("Musiqa bot", "Faqat bot egasi yuklagan yoki tarqatish huquqiga ega bo‘lgan audio fayllar katalogi, qidiruv va admin boshqaruvi. Ruxsatsiz tarqatish bo‘lmasin."),
    "movies": ("Kino bot", "Faqat litsenziyalangan yoki huquq egasi ruxsat bergan video va havolalar katalogi, janrlar, qidiruv va admin boshqaruvi. Ruxsatsiz nusxalarni tarqatmasin."),
    "friends": ("Do‘st topish bot", "Romantik tanishuvsiz, umumiy qiziqishlar asosida do‘stlar topish. Maxfiylik, bloklash, shikoyat va moderator nazorati bo‘lsin. Voyaga yetmaganlarni kattalar xizmatlariga yo‘naltirmasin."),
    "faq": ("Savol-javob bot", "Tez-tez so‘raladigan savollarga menyu orqali javob beradigan FAQ bot."),
    "shop": ("Onlayn do‘kon bot", "Mahsulotlar katalogi, savat, buyurtma yuborish va admin xabarnomasi bo‘lgan do‘kon bot."),
    "quiz": ("Test va viktorina bot", "Savollar, javob variantlari, ball hisoblash va yakuniy natija ko‘rsatadigan test bot."),
    "register": ("Ro‘yxatdan o‘tish bot", "Foydalanuvchidan ism va aloqa ma’lumotlarini olib, admin uchun ariza shakllantiradigan bot."),
    "feedback": ("Fikr-mulohaza bot", "Foydalanuvchi fikri, murojaati va bahosini qabul qilib, adminga yuboradigan bot."),
    "channel": ("Kanal boshqaruv bot", "Kanal postlarini tayyorlash va admin tasdig‘idan keyin yuborishga yordam beradigan bot."),
    "reminder": ("Eslatma bot", "Foydalanuvchi eslatma matni va vaqtini kiritib, belgilangan vaqtda xabar oladigan bot."),
    "translate": ("Tarjimon bot", "Matnni tanlangan tillar orasida tarjima qilish uchun sodda interfeysli bot."),
    "tasks": ("Vazifalar ro‘yxati bot", "Vazifa qo‘shish, bajarildi deb belgilash, ro‘yxatni ko‘rish va o‘chirish imkoniyatli bot."),
    "ai_chat": ("AI suhbat bot", "Gemini API orqali foydalanuvchi bilan suhbatlashadigan, maxfiy kalitni environment variable orqali oladigan bot."),
}



async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    clear_user_state(context)
    stored = context.bot_data.setdefault("user_languages", {}).get(str(update.effective_user.id))
    if stored not in LANGS:
        await update.effective_message.reply_text(
            "Choose your language / Выберите язык / Tilni tanlang:",
            reply_markup=language_menu()
        )
        return
    context.user_data["_language"] = stored
    await update.effective_message.reply_text(
        tr(context, "welcome"),
        reply_markup=home_menu(context)
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("/start — bosh menyu\n/refresh — menyuni yangilash\n/create — bot yaratish\n/bots — mening botlarim\n/ai — AI ustaxonasi\n/templates — tayyor shablonlar\n/cancel — bekor qilish\n/help — yordam\n\nMaxfiy token yoki parolni chatga yubormang.", reply_markup=ai_controls(context) if context.user_data.get("waiting_ai") else menu(context))


async def refresh(update: Update, context: ContextTypes.DEFAULT_TYPE):
    clear_user_state(context)
    await update.effective_message.reply_text(tr(context, "refresh_done"), reply_markup=ReplyKeyboardRemove())
    await update.effective_message.reply_text("XenoMaker bosh menyusi:", reply_markup=menu(context))


async def bots_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
    if not saved:
        await update.effective_message.reply_text(tr(context, "empty_bots"), reply_markup=menu(context))
        return
    lines = [tr(context, "bots_title"), ""]
    for i, item in enumerate(saved[-20:], 1):
        lines.append("{}. {}\n   {}".format(i, item.get("name", "Loyiha"), item.get("summary", "")))
    await update.effective_message.reply_text("\n".join(lines), reply_markup=menu(context))


async def ai_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
    editable = [(i, item) for i, item in enumerate(saved) if item.get("files")]
    if not editable:
        await update.effective_message.reply_text(tr(context, "ai_empty"), reply_markup=menu(context))
        return
    rows = [[InlineKeyboardButton("🛠 " + str(item.get("name", "Loyiha"))[:45], callback_data="ai_project:{}".format(i))] for i, item in editable[-20:]]
    await update.effective_message.reply_text(tr(context, "ai_choose"), reply_markup=InlineKeyboardMarkup(rows))


async def templates_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = [[InlineKeyboardButton("{}. {}".format(i, tr(context, key) if key in TEXT[get_lang(context)] else item[0]), callback_data="tpl:{}".format(key))] for i, (key, item) in enumerate(TEMPLATES.items(), 1)]
    await update.effective_message.reply_text(tr(context, "template_choose"), reply_markup=InlineKeyboardMarkup(rows))


async def set_commands(app):
    from telegram import BotCommand
    uz = [
        BotCommand("start", "Bosh menyu"), BotCommand("create", "Yangi bot yaratish"),
        BotCommand("bots", "Mening botlarim"), BotCommand("templates", "Tayyor shablonlar"),
        BotCommand("ai", "AI ustaxona"), BotCommand("help", "Yordam"),
        BotCommand("cancel", "Jarayonni bekor qilish"), BotCommand("language", "Tilni o‘zgartirish")
    ]
    ru = [
        BotCommand("start", "Главное меню"), BotCommand("create", "Создать бота"),
        BotCommand("bots", "Мои боты"), BotCommand("templates", "Шаблоны"),
        BotCommand("ai", "ИИ-мастерская"), BotCommand("help", "Помощь"),
        BotCommand("cancel", "Отмена"), BotCommand("language", "Сменить язык")
    ]
    en = [
        BotCommand("start", "Main menu"), BotCommand("create", "Create a bot"),
        BotCommand("bots", "My bots"), BotCommand("templates", "Templates"),
        BotCommand("ai", "AI workshop"), BotCommand("help", "Help"),
        BotCommand("cancel", "Cancel"), BotCommand("language", "Change language")
    ]
    await app.bot.set_my_commands(uz)
    await app.bot.set_my_commands(ru, language_code="ru")
    await app.bot.set_my_commands(en, language_code="en")

async def create(update: Update, context: ContextTypes.DEFAULT_TYPE):
    clear_user_state(context)
    await update.effective_message.reply_text(tr(context, "pick_kind"), reply_markup=kinds_menu(context))

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    clear_user_state(context)
    await update.effective_message.reply_text(tr(context, "cancel_done"), reply_markup=menu(context))

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    context.user_data["_language"] = context.bot_data.setdefault("user_languages", {}).get(str(q.from_user.id), context.user_data.get("_language", "uz"))
    await q.answer()
    data = q.data or ""
    if data == "language":
        await q.edit_message_text(tr(context, "language_prompt"), reply_markup=language_menu())
    elif data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang not in LANGS:
            return
        context.bot_data.setdefault("user_languages", {})[str(q.from_user.id)] = lang
        context.user_data["_language"] = lang
        await context.application.update_persistence()
        await q.edit_message_text(TEXT[lang]["lang_changed"] + "\\n\\n" + TEXT[lang]["welcome"], reply_markup=home_menu(context))
    elif data in ("home", "cancel"):
        clear_user_state(context)
        await q.edit_message_text(tr(context, "main_menu"), reply_markup=home_menu(context))
    elif data == "create":
        clear_user_state(context)
        await q.edit_message_text(tr(context, "pick_kind"), reply_markup=kinds_menu(context))
    elif data == "no_idea":
        await q.edit_message_text(
            "Muammo emas. Avval Telegram’da @BotFather’ni oching:\n\n"
            "1. /newbot buyrug‘ini yuboring.\n"
            "2. Yangi bot uchun nom tanlang.\n"
            "3. Username kiriting. U bot bilan tugashi kerak.\n"
            "4. BotFather sizga maxsus API token beradi.\n\n"
            "Keyin XenoMaker’da tayyor shablonni tanlaysiz. Qolgan loyiha kodini Builder tayyorlaydi. "
            "Tokenni bu chatga yubormang. Keyinchalik uni alohida himoyalangan sahifada ulaysiz.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🧱 Shablonlarni ko‘rish", callback_data="templates")],
                [InlineKeyboardButton("⬅️ Orqaga", callback_data="create")],
            ]))
    elif data == "templates":
        rows = [[InlineKeyboardButton(tr(context, key) if key in ("music", "movies", "friends", "shop") else item[0], callback_data=f"tpl:{key}")] for key, item in TEMPLATES.items()]
        rows.append([InlineKeyboardButton("Menyu", callback_data="home")])
        await q.edit_message_text(tr(context, "pick_template"), reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("tpl:"):
        key = data.split(":", 1)[1]
        if key not in TEMPLATES:
            return
        title, base = TEMPLATES[key]
        clear_user_state(context)
        context.user_data["kind"] = key if key in KINDS else "custom"
        context.user_data["template_description"] = base
        context.user_data["waiting"] = True
        await q.edit_message_text(f"Tanlandi: {title}.\n\nQo‘shimcha talablaringizni yozing. Shablonni o‘zgartirmasdan yaratish uchun: ‘Shu holicha yarat’ deb yuboring.")
    elif data == "ai":
        saved = context.bot_data.get("saved_bots", {}).get(str(q.from_user.id), [])
        editable = [(i, item) for i, item in enumerate(saved) if item.get("files")]
        if not editable:
            await q.edit_message_text(
                "✨ AI loyiha ustaxonasi\n\nAvval bot yarating. Yaratilgan loyiha shu yerda ko‘rinadi va AI bilan suhbat orqali uni rivojlantirasiz.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🤖 Bot yaratish", callback_data="create")],
                    [InlineKeyboardButton("⬅️ Menyu", callback_data="home")],
                ]))
        else:
            rows = [[InlineKeyboardButton("🛠 " + str(item.get("name", "Loyiha"))[:45], callback_data=f"ai_project:{i}")] for i, item in editable[-20:]]
            rows.append([InlineKeyboardButton("⬅️ Menyu", callback_data="home")])
            await q.edit_message_text("✨ AI loyiha ustaxonasi\n\nQaysi loyihani takomillashtiramiz? Tanlang, keyin AIga o‘zgartirishlaringizni yozasiz.", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("ai_project:"):
        try:
            index = int(data.split(":", 1)[1])
            saved = context.bot_data.get("saved_bots", {}).get(str(q.from_user.id), [])
            project = saved[index]
            if not project.get("files"):
                raise ValueError("Fayllar topilmadi")
        except (ValueError, IndexError, KeyError, TypeError):
            await q.edit_message_text("Loyiha topilmadi. AI bo‘limidan qayta tanlang.", reply_markup=menu(context))
            return
        clear_user_state(context)
        context.user_data["ai_project_index"] = index
        context.user_data["waiting_ai"] = True
        context.user_data["ai_history"] = []
        await q.edit_message_text(
            "Tanlandi: " + str(project.get("name", "Loyiha")) + "\n\nNimani yaxshilash kerakligini yozing. Masalan: dizaynni yangila, yangi bo‘lim qo‘sh, xatolarni tuzat yoki kodni optimallashtir. AI loyihani tahrir qilib, yangilangan ZIP yuboradi.")
        await q.message.reply_text(tr(context, "ai_started"), reply_markup=ai_controls(context))
    elif data == "ai_cancel":
        context.user_data.pop("waiting_ai", None)
        context.user_data.pop("ai_project_index", None)
        context.user_data.pop("ai_history", None)
        await q.edit_message_text("AI tahrirlash sessiyasi bekor qilindi.", reply_markup=menu(context))
    elif data == "ai_download":
        index = context.user_data.get("ai_project_index", -1)
        saved = context.bot_data.get("saved_bots", {}).get(str(q.from_user.id), [])
        if isinstance(index, int) and 0 <= index < len(saved) and saved[index].get("files"):
            project = saved[index]
            filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("name", "telegram-bot"))).strip("-")[:40] or "telegram-bot"
            await q.message.reply_document(document=zip_project({"project_name": project["name"], "summary": project["summary"], "files": project["files"]}), filename=filename + ".zip", caption="Yangilangan loyiha ZIP fayli.")
        else:
            await q.message.reply_text("Loyiha topilmadi. AI bo‘limini qayta oching.", reply_markup=menu(context))
    elif data == "my_bots":
        saved = context.bot_data.get("saved_bots", {}).get(str(q.from_user.id), [])
        if not saved:
            await q.edit_message_text("📂 Hozircha saqlangan botlaringiz yo‘q.\n\nBot yaratganingizdan keyin u shu yerda ko‘rinadi.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🤖 Bot yaratish", callback_data="create")], [InlineKeyboardButton("⬅️ Menyu", callback_data="home")]]))
        else:
            lines = [tr(context, "bots_title"), ""]
            for i, item in enumerate(saved[-20:], 1):
                lines.append(f"{i}. {item['name']}\n   {item['summary']}")
            await q.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🤖 Yana bot yaratish", callback_data="create")], [InlineKeyboardButton("⬅️ Menyu", callback_data="home")]]))
    elif data == "types":
        await q.edit_message_text("🛟 Yordamchi bot — savollar va murojaatlar.\n\n🧠 AI yordamchi — AI bilan suhbat.\n\n⚙️ Maxsus bot — buyurtma, test, ro‘yxatdan o‘tish va boshqa vazifalar.\n\n✨ Boshqa — o‘z g‘oyangiz.", reply_markup=menu(context))
    elif data == "guide":
        await q.edit_message_text("1. Bot turini yoki tayyor shablonni tanlang.\n2. Bot vazifalarini yozing.\n3. AI loyiha fayllarini tayyorlaydi.\n4. ZIP arxivni yuklab, README.md ko‘rsatmalariga amal qiling.\n\nYangi bot tokenini faqat @BotFather beradi. Tokenni bu chatga yubormang.", reply_markup=menu(context))
    elif data == "about":
        await q.edit_message_text("XenoMaker — Telegram botlar uchun kod loyihalarini o‘zbek tilida tayyorlaydigan AI yordamchi. Kod avtomatik ishga tushirilmaydi.", reply_markup=menu(context))
    elif data.startswith("kind:"):
        kind = data.split(":", 1)[1]
        if kind not in KINDS:
            return
        context.user_data["kind"] = kind
        context.user_data["waiting"] = True
        await q.edit_message_text("Tanlandi: " + KINDS[kind] + ".\n\nBot nima ish bajarishini yozing. Kerakli tugma va funksiyalarni ham kiriting. Maxfiy token yoki parol yubormang.")

def parse_json(raw):
    raw = raw.strip()
    raw = re.sub(r"^\x60\x60\x60(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*\x60\x60\x60$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        a, b = raw.find("{"), raw.rfind("}")
        if a < 0 or b <= a:
            raise ValueError("AI javob formati noto‘g‘ri")
        return json.loads(raw[a:b + 1])


async def gemini_generate(prompt, timeout):
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + MODEL + ":generateContent"
    headers = {"x-goog-api-key": GEMINI_KEY}
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"}
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(3):
            try:
                res = await client.post(url, headers=headers, json=payload)
                if res.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    await asyncio.sleep(2 ** (attempt + 1))
                    continue
                res.raise_for_status()
                return res.json()
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt >= 2:
                    raise
                await asyncio.sleep(2 ** (attempt + 1))
    raise RuntimeError("Gemini xizmatidan javob olinmadi.")


async def make_project(kind, experience, description, language="uz"):
    if not GEMINI_KEY:
        raise RuntimeError("GEMINI_KEY sozlanmagan.")
    prompt = f"""Sen tajribali Python Telegram bot dasturchisisan. Python 3.11 va python-telegram-bot 21.x bilan ISHLAYDIGAN, ishga tushirishga tayyor loyiha yarat.
Bot turi: {KINDS.get(kind, 'Boshqa bot')}
Foydalanuvchi tajribasi: {experience}
Talablar: {description}

MAJBURIY TALABLAR:
- Barcha foydalanuvchi interfeysi matnlari {LANGS.get(language, 'O‘zbekcha')} tilida bo‘lsin.
- bot.py to‘liq ishlaydigan kod bo‘lsin: /start, /help, menyu tugmalari, callback handlerlar va xatolarni boshqarish.
- Har bir tugma haqiqiy funksiyani bajarsin. Tugma bosilganda ishlamaydigan yoki faqat bezak bo‘lgan funksiya bo‘lmasin.
- Kerakli ma’lumotlar foydalanuvchilar kesimida saqlansin. Qayta ishga tushganda yo‘qolmasligi kerak bo‘lsa, SQLite ishlat.
- Tashqi API kerak bo‘lsa, kalitni environment variable orqali ol. API kaliti bo‘lmasa, foydalanuvchiga aniq xabar ko‘rsat.
- Token, parol yoki API kalitni kodga yozma. Hech qachon maxfiy ma’lumot so‘rab chatga yubortirma.
- Kod ichida TODO, pass, placeholder yoki “keyin qo‘shiladi” bo‘lmasin.
- Asosiy fayl bot.py bo‘lsin. requirements.txt ichida barcha zarur kutubxonalar va versiyalari bo‘lsin. .env.example va batafsil README.md ham yarat.
- Botni Render yoki boshqa Python hostingda ishga tushirish bo‘yicha aniq buyruqlarni README.md ga yoz.
- Kod Python 3.11 bilan mos bo‘lsin. Telegram API va kutubxona versiyalariga mos metodlardan foydalan.
- Xavfli, noqonuniy yoki platforma qoidalarini buzuvchi funksiyalar yaratma.
- 4-8 ta kerakli fayl yarat. Fayl nomlari oddiy bo‘lsin.

Faqat quyidagi formatda JSON qaytar:
{{"project_name":"nom","summary":"qisqa izoh","files":[{{"name":"bot.py","content":"to‘liq kod"}},{{"name":"requirements.txt","content":"kutubxonalar"}},{{"name":"README.md","content":"yo‘riqnoma"}},{{"name":".env.example","content":"namuna"}}],"run_steps":["qadam"]}}"""
    body = await gemini_generate(prompt, 90)
    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError("AI javob qaytarmadi.")
    raw = "\n".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))
    data = parse_json(raw)
    safe = []
    for item in data.get("files", [])[:8]:
        if not isinstance(item, dict):
            continue
        name, content = item.get("name", ""), item.get("content", "")
        if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name) and isinstance(content, str) and content.strip() and name.endswith((".py", ".md", ".txt", ".json", ".html", ".css", ".js")):
            safe.append((name, content))
    names = {name for name, _ in safe}
    if "bot.py" not in names or "requirements.txt" not in names or "README.md" not in names:
        raise ValueError("Loyihada bot.py, requirements.txt yoki README.md yetishmaydi.")
    for name, content in safe:
        if name.endswith(".py"):
            try:
                ast.parse(content, filename=name)
            except SyntaxError as exc:
                raise ValueError(f"{name} faylida Python sintaksis xatosi: {exc.msg}, qator {exc.lineno}.") from exc
    data["files"] = safe
    return data

async def refine_project(project, request, history=None, language="uz"):
    if not GEMINI_KEY:
        raise RuntimeError("GEMINI_KEY sozlanmagan.")
    existing = [{"name": name, "content": content} for name, content in project.get("files", [])]
    prompt = f"""Sen katta tajribali Python dasturchi va dasturiy mahsulot arxitektorisan.
Quyidagi mavjud loyihani foydalanuvchi talabiga ko‘ra professional darajada takomillashtir.
Loyiha: {project.get('name', 'Telegram bot')}
Hozirgi izoh: {project.get('summary', '')}
Foydalanuvchi talabi: {request}
Oldingi AI suhbat konteksti: {json.dumps(history or [], ensure_ascii=False)}
Mavjud fayllar JSON: {json.dumps(existing, ensure_ascii=False)}

QOIDALAR:
- Mavjud ishlayotgan funksiyalarni saqla, faqat talabga muvofiq o‘zgartir.
- Barcha interfeys matnlari {LANGS.get(language, 'O‘zbekcha')} tilida bo‘lsin.
- Barcha callback va tugmalar real ishlasin.
- Token, parol va API kalitlarni kodga yozma yoki chat orqali so‘rama.
- Python kodini to‘liq va sintaktik to‘g‘ri qaytar. TODO, pass yoki placeholder bo‘lmasin.
- Kerak bo‘lmagan fayllarni olib tashlama. Yangi zarur fayllarni qo‘shish mumkin.
- requirements.txt va README.md ni yangi holatga mosla.
- Xavfli yoki noqonuniy funksiyalar qo‘shma.
- 8 tagacha fayl qaytar.

Faqat JSON qaytar:
{{"project_name":"nom","summary":"yangilangan izoh","files":[{{"name":"bot.py","content":"to‘liq kod"}},{{"name":"requirements.txt","content":"kutubxonalar"}},{{"name":"README.md","content":"yo‘riqnoma"}}],"run_steps":["qadam"]}}"""
    body = await gemini_generate(prompt, 120)
    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError("AI javob qaytarmadi.")
    raw = "\n".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))
    data = parse_json(raw)
    safe = []
    for item in data.get("files", [])[:8]:
        if not isinstance(item, dict):
            continue
        name, content = item.get("name", ""), item.get("content", "")
        if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name) and isinstance(content, str) and content.strip() and name.endswith((".py", ".md", ".txt", ".json", ".html", ".css", ".js")):
            safe.append((name, content))
    names = {name for name, _ in safe}
    if "bot.py" not in names or "requirements.txt" not in names or "README.md" not in names:
        raise ValueError("Yangilangan loyihada majburiy fayllar yetishmaydi.")
    for name, content in safe:
        if name.endswith(".py"):
            try:
                ast.parse(content, filename=name)
            except SyntaxError as exc:
                raise ValueError(f"{name} faylida sintaksis xatosi: {exc.msg}, qator {exc.lineno}.") from exc
    data["files"] = safe
    return data

def zip_project(project):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in project["files"]:
            z.writestr(name, content)
        z.writestr("README.md", "# " + str(project.get("project_name", "Bot")) + "\n\n" + str(project.get("summary", "")) + "\n\n" + "\n".join("- " + str(x) for x in project.get("run_steps", [])))
    out.seek(0)
    return out

def ai_controls(context):
    return ReplyKeyboardMarkup(
        [[KeyboardButton(tr(context, "ai_zip_btn")), KeyboardButton(tr(context, "ai_menu_btn"))],
         [KeyboardButton(tr(context, "ai_cancel_btn")), KeyboardButton("/refresh")],
         [KeyboardButton("/start"), KeyboardButton("/help")]],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder=tr(context, "ai_placeholder"),
    )

async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("waiting_ai"):
        request = (update.effective_message.text or "").strip()
        if request in (tr(context, "ai_cancel_btn"), "❌ Bekor qilish"):
            clear_user_state(context)
            await update.effective_message.reply_text("AI suhbat bekor qilindi.", reply_markup=ReplyKeyboardRemove())
            await update.effective_message.reply_text(tr(context, "main_menu"), reply_markup=menu(context))
            return
        if request in (tr(context, "ai_menu_btn"), "🏠 Menyu"):
            clear_user_state(context)
            await update.effective_message.reply_text("Asosiy menyu:", reply_markup=ReplyKeyboardRemove())
            await update.effective_message.reply_text(tr(context, "choose_section"), reply_markup=menu(context))
            return
        if request in (tr(context, "ai_zip_btn"), "📦 ZIP faylni olish"):
            index = context.user_data.get("ai_project_index", -1)
            saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
            if isinstance(index, int) and 0 <= index < len(saved) and saved[index].get("files"):
                project = saved[index]
                filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("name", "telegram-bot"))).strip("-")[:40] or "telegram-bot"
                await update.effective_message.reply_document(document=zip_project({"project_name": project["name"], "summary": project["summary"], "files": project["files"]}), filename=filename + ".zip", caption="Yangilangan loyiha ZIP fayli.")
            else:
                await update.effective_message.reply_text("Loyiha topilmadi. AI bo‘limini qayta oching.")
            return
        if len(request) < 8:
            await update.effective_message.reply_text("O‘zgartirish talabini biroz batafsilroq yozing.")
            return
        if len(request) > 3000:
            await update.effective_message.reply_text(tr(context, "too_long"))
            return
        index = context.user_data.get("ai_project_index", -1)
        saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
        if not isinstance(index, int) or index < 0 or index >= len(saved) or not saved[index].get("files"):
            clear_user_state(context)
            await update.effective_message.reply_text("Loyiha topilmadi. /start orqali AI bo‘limini qayta oching.", reply_markup=menu(context))
            return
        history = context.user_data.setdefault("ai_history", [])
        status = await update.effective_message.reply_text(tr(context, "ai_working"))
        try:
            project = await refine_project(saved[index], request, history[-10:], get_lang(context))
            filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("project_name", saved[index].get("name", "telegram-bot")))).strip("-")[:40] or "telegram-bot"
            saved[index] = {"name": str(project.get("project_name", saved[index].get("name", "Bot loyihasi")))[:80], "summary": str(project.get("summary", ""))[:180], "files": project["files"]}
            history.append({"user": request, "assistant": str(project.get("summary", "Loyiha yangilandi"))[:500]})
            del history[:-10]
            await status.edit_text("✅ O‘zgarishlar saqlandi. AI bilan davom etishingiz mumkin.")
            await update.effective_message.reply_document(document=zip_project(project), filename=filename + ".zip", caption="Yangilangan loyiha.")
            await update.effective_message.reply_text(tr(context, "ai_started"), reply_markup=ai_controls(context))
        except httpx.HTTPStatusError as exc:
            log.exception("AI loyiha tahriri HTTP xatosi")
            await status.edit_text("AI xizmatida xatolik: HTTP " + str(exc.response.status_code) + ".")
            await update.effective_message.reply_text(tr(context, "not_found"), reply_markup=ai_controls(context))
        except Exception:
            log.exception("AI loyiha tahriri bajarilmadi")
            await status.edit_text("Loyihani yangilashda xatolik. Talabni aniqlashtirib, qayta urinib ko‘ring.")
            await update.effective_message.reply_text(tr(context, "ai_started"), reply_markup=ai_controls(context))
        return
    if not context.user_data.get("waiting"):
        context.user_data["_language"] = context.bot_data.setdefault("user_languages", {}).get(str(update.effective_user.id), context.user_data.get("_language", "uz"))
        shortcut = (update.effective_message.text or "").strip().lower()
        lang = get_lang(context)
        shortcuts = {
            "uz": {"bot yaratish": "create", "mening botlarim": "bots", "shablonlar": "templates", "ai ustaxona": "ai"},
            "ru": {"создать бота": "create", "мои боты": "bots", "шаблоны": "templates", "ии-мастерская": "ai"},
            "en": {"create bot": "create", "my bots": "bots", "templates": "templates", "ai workshop": "ai"}
        }
        action = shortcuts.get(lang, {}).get(shortcut)
        if action == "create":
            await create(update, context)
        elif action == "bots":
            await bots_cmd(update, context)
        elif action == "templates":
            await templates_cmd(update, context)
        elif action == "ai":
            await ai_cmd(update, context)
        else:
            await update.effective_message.reply_text("Bo‘limni tanlang yoki /start yuboring.", reply_markup=menu(context))
        return
    description = (update.effective_message.text or "").strip()
    template_description = context.user_data.get("template_description")
    if template_description:
        if description.lower() in ("shu holicha yarat", "shunday yarat", "yarat", "создать как есть", "создать без изменений", "create as is"):
            description = template_description
        else:
            description = template_description + "\n\nQo‘shimcha talablar: " + description
    if len(description) < 12:
        await update.effective_message.reply_text(tr(context, "too_short"))
        return
    if len(description) > 3000:
        await update.effective_message.reply_text("Matn 3000 belgidan oshmasin.")
        return
    context.user_data["waiting"] = False
    status = await update.effective_message.reply_text(tr(context, "generating"))
    try:
        project = await make_project(context.user_data.get("kind", "other"), "tajriba talab qilinmaydi", description, get_lang(context))
        filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("project_name", "telegram-bot"))).strip("-")[:40] or "telegram-bot"
        saved_bots = context.bot_data.setdefault("saved_bots", {}).setdefault(str(update.effective_user.id), [])
        saved_bots.append({"name": str(project.get("project_name", "Bot loyihasi"))[:80], "summary": str(project.get("summary", ""))[:180], "files": project["files"]})
        del saved_bots[:-20]
        await update.effective_message.reply_document(document=zip_project(project), filename=filename + ".zip", caption="✅ " + str(project.get("project_name", "Bot loyihasi")) + " tayyor! README.md faylidagi ko‘rsatmalarni bajaring. Tokenni chatga yubormang.")
        await status.edit_text(tr(context, "ready"))
    except httpx.HTTPStatusError as exc:
        log.exception("Gemini HTTP xatosi")
        await status.edit_text("AI xizmatida xatolik: HTTP " + str(exc.response.status_code) + ". API kaliti va modelni tekshiring.")
    except Exception:
        log.exception("Loyiha yaratilmadi")
        await status.edit_text("Loyiha yaratishda xatolik. Sozlamalarni tekshirib, qayta urinib ko‘ring.")
    finally:
        clear_user_state(context)


async def webapp_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    try:
        payload = json.loads(message.web_app_data.data or "{}")
    except (json.JSONDecodeError, AttributeError, TypeError):
        await message.reply_text("Ilova yuborgan ma’lumotni o‘qib bo‘lmadi. /start orqali qayta oching.", reply_markup=menu(context))
        return

    action = payload.get("action")
    if action == "create":
        description = str(payload.get("description", "")).strip()
        if len(description) < 12 or len(description) > 3000:
            await message.reply_text("Bot vazifasi 12–3000 belgi oralig‘ida bo‘lishi kerak.", reply_markup=menu(context))
            return
        status = await message.reply_text("⏳ Ilovadagi g‘oyangiz asosida bot loyihasi tayyorlanmoqda...")
        try:
            project = await make_project("other", "tajriba talab qilinmaydi", description, context.bot_data.get("user_languages", {}).get(str(update.effective_user.id), "uz"))
            saved = context.bot_data.setdefault("saved_bots", {}).setdefault(str(update.effective_user.id), [])
            saved.append({"name": str(project.get("project_name", "Bot loyihasi"))[:80], "summary": str(project.get("summary", ""))[:180], "files": project["files"]})
            del saved[:-20]
            filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("project_name", "telegram-bot"))).strip("-")[:40] or "telegram-bot"
            await status.edit_text("✅ Bot loyihangiz tayyor.")
            await message.reply_document(document=zip_project(project), filename=filename + ".zip", caption="XenoMaker loyihani tayyorladi. README.md faylini o‘qing. Tokenni chatga yubormang.")
        except httpx.HTTPStatusError as exc:
            log.exception("Mini App loyiha yaratish HTTP xatosi")
            await status.edit_text("AI xizmatida xatolik: HTTP " + str(exc.response.status_code) + ".")
        except Exception:
            log.exception("Mini App loyiha yaratilmadi")
            await status.edit_text("Loyiha yaratishda xatolik. Keyinroq qayta urinib ko‘ring.")
    elif action == "template":
        try:
            index = int(payload.get("templateIndex", -1))
            key = list(TEMPLATES.keys())[index]
        except (ValueError, IndexError, TypeError):
            await message.reply_text("Shablon topilmadi. Ilovani qayta oching.", reply_markup=menu(context))
            return
        title, base = TEMPLATES[key]
        clear_user_state(context)
        context.user_data["kind"] = "custom"
        context.user_data["template_description"] = base
        context.user_data["waiting"] = True
        await message.reply_text("🧱 Tanlandi: " + title + ". Qo‘shimcha talablaringizni yozing yoki shablonni shu holicha yaratish uchun: Shu holicha yarat", reply_markup=menu(context))
    elif action == "bots":
        await bots_cmd(update, context)
    elif action == "ai":
        request = str(payload.get("request", "")).strip()
        saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
        editable = [(i, item) for i, item in enumerate(saved) if item.get("files")]
        if not editable:
            await message.reply_text("Avval bot loyihasini yarating. Keyin AI ustaxonasida uni rivojlantirasiz.", reply_markup=menu(context))
            return
        if len(request) < 8 or len(request) > 3000:
            await message.reply_text("AI topshirig‘i 8–3000 belgi oralig‘ida bo‘lishi kerak.", reply_markup=menu(context))
            return
        index, project = editable[-1]
        status = await message.reply_text("✨ AI oxirgi loyihangizni tahlil qilib, yangilayapti...")
        try:
            refined = await refine_project(project, request, [], context.bot_data.get('user_languages', {}).get(str(update.effective_user.id), 'uz'))
            saved[index] = {"name": str(refined.get("project_name", project.get("name", "Bot")))[:80], "summary": str(refined.get("summary", ""))[:180], "files": refined["files"]}
            filename = re.sub(r"[^A-Za-z0-9_-]+", "-", saved[index]["name"]).strip("-")[:40] or "telegram-bot"
            await status.edit_text("✅ Loyiha yangilandi.")
            await message.reply_document(document=zip_project(refined), filename=filename + ".zip", caption="Yangilangan loyiha ZIP fayli.")
        except httpx.HTTPStatusError as exc:
            log.exception("Mini App AI HTTP xatosi")
            await status.edit_text("AI xizmatida xatolik: HTTP " + str(exc.response.status_code) + ".")
        except Exception:
            log.exception("Mini App AI tahriri bajarilmadi")
            await status.edit_text("AI loyiha tahririda xatolik. Keyinroq qayta urinib ko‘ring.")
    else:
        await message.reply_text("XenoMaker bosh menyusi:", reply_markup=menu(context))


def validate_webapp_init_data(init_data: str):
    if not init_data or len(init_data) > 8192:
        raise web.HTTPUnauthorized(text="Telegram sessiyasi topilmadi.")
    values = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = values.pop("hash", "")
    if not received_hash:
        raise web.HTTPUnauthorized(text="Telegram imzosi mavjud emas.")
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise web.HTTPUnauthorized(text="Telegram sessiyasi tasdiqlanmadi.")
    auth_date = int(values.get("auth_date", "0") or 0)
    if auth_date <= 0 or time.time() - auth_date > 86400:
        raise web.HTTPUnauthorized(text="Sessiya muddati tugagan. Ilovani qayta oching.")
    try:
        user = json.loads(values.get("user", "{}"))
        user_id = str(int(user["id"]))
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        raise web.HTTPUnauthorized(text="Telegram foydalanuvchisi aniqlanmadi.")
    return user_id


@web.middleware
async def api_cors(request, handler):
    if request.method == "OPTIONS":
        response = web.Response(status=204)
    else:
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            response = web.json_response({"message": exc.text or "So‘rov bajarilmadi."}, status=exc.status)
    response.headers["Access-Control-Allow-Origin"] = "https://xenomaker-miniapp.onrender.com"
    response.headers["Vary"] = "Origin"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Telegram-Init-Data"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


def api_user(request):
    return validate_webapp_init_data(request.headers.get("X-Telegram-Init-Data", ""))


def oauth_state_encode(provider, user_id):
    secret = os.getenv("OAUTH_STATE_SECRET", "")
    if len(secret) < 32:
        raise web.HTTPServiceUnavailable(text="OAUTH_STATE_SECRET sozlanmagan yoki juda qisqa.")
    payload = json.dumps({"p": provider, "u": user_id, "e": int(time.time()) + 300, "n": secrets.token_urlsafe(18)}, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return encoded + "." + signature


def oauth_state_decode(state, provider):
    secret = os.getenv("OAUTH_STATE_SECRET", "")
    try:
        encoded, signature = state.split(".", 1)
        expected = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        if payload.get("p") != provider or int(payload.get("e", 0)) < int(time.time()):
            raise ValueError()
        nonce = payload.get("n", "")
        used = request_nonce_cache
        now = int(time.time())
        for old_nonce, expiry in list(used.items()):
            if expiry < now:
                used.pop(old_nonce, None)
        if not nonce or nonce in used:
            raise ValueError()
        used[nonce] = int(payload["e"])
        return str(int(payload["u"]))
    except Exception:
        raise web.HTTPBadRequest(text="OAuth state noto‘g‘ri yoki muddati tugagan.")


request_nonce_cache = {}


async def api_oauth_start(request):
    user_id = api_user(request)
    provider = request.match_info["provider"]
    if provider not in ("google", "github"):
        raise web.HTTPNotFound(text="OAuth xizmati topilmadi.")
    client_id = os.getenv("GOOGLE_CLIENT_ID" if provider == "google" else "GITHUB_CLIENT_ID", "")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET" if provider == "google" else "GITHUB_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        raise web.HTTPServiceUnavailable(text=provider.capitalize() + " OAuth kalitlari sozlanmagan.")
    state = oauth_state_encode(provider, user_id)
    hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if not hostname:
        raise web.HTTPServiceUnavailable(text="Backend domeni topilmadi.")
    callback = f"https://{hostname}/auth/{provider}/callback"
    if provider == "google":
        params = {"client_id": client_id, "redirect_uri": callback, "response_type": "code", "scope": "openid email profile", "state": state, "access_type": "online", "prompt": "select_account"}
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + httpx.QueryParams(params).__str__()
    else:
        params = {"client_id": client_id, "redirect_uri": callback, "scope": "repo read:user user:email", "state": state}
        url = "https://github.com/login/oauth/authorize?" + httpx.QueryParams(params).__str__()
    return web.json_response({"authorization_url": url})


async def oauth_callback(request):
    provider = request.match_info["provider"]
    if provider not in ("google", "github"):
        raise web.HTTPNotFound(text="OAuth xizmati topilmadi.")
    if request.query.get("error"):
        raise web.HTTPBadRequest(text="Ulanish bekor qilindi yoki provayder xatolik qaytardi.")
    user_id = oauth_state_decode(request.query.get("state", ""), provider)
    code = request.query.get("code", "")
    if not code or len(code) > 4096:
        raise web.HTTPBadRequest(text="OAuth tasdiqlash kodi topilmadi.")
    hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    callback = f"https://{hostname}/auth/{provider}/callback"
    if provider == "google":
        client_id, client_secret = os.getenv("GOOGLE_CLIENT_ID", ""), os.getenv("GOOGLE_CLIENT_SECRET", "")
        async with httpx.AsyncClient(timeout=20) as client:
            token_res = await client.post("https://oauth2.googleapis.com/token", data={"code": code, "client_id": client_id, "client_secret": client_secret, "redirect_uri": callback, "grant_type": "authorization_code"})
            token_res.raise_for_status()
            access_token = token_res.json().get("access_token", "")
            if not access_token:
                raise web.HTTPBadGateway(text="Google access token qaytarmadi.")
            profile_res = await client.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": "Bearer " + access_token})
            profile_res.raise_for_status()
            profile = profile_res.json()
        linked = {"provider": "google", "id": str(profile.get("sub", ""))[:128], "email": str(profile.get("email", ""))[:254], "name": str(profile.get("name", ""))[:100], "verified": bool(profile.get("email_verified"))}
    else:
        client_id, client_secret = os.getenv("GITHUB_CLIENT_ID", ""), os.getenv("GITHUB_CLIENT_SECRET", "")
        async with httpx.AsyncClient(timeout=20) as client:
            token_res = await client.post("https://github.com/login/oauth/access_token", headers={"Accept": "application/json"}, data={"code": code, "client_id": client_id, "client_secret": client_secret, "redirect_uri": callback})
            token_res.raise_for_status()
            access_token = token_res.json().get("access_token", "")
            if not access_token:
                raise web.HTTPBadGateway(text="GitHub access token qaytarmadi.")
            profile_res = await client.get("https://api.github.com/user", headers={"Authorization": "Bearer " + access_token, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
            profile_res.raise_for_status()
            profile = profile_res.json()
        linked = {"provider": "github", "id": str(profile.get("id", ""))[:128], "name": str(profile.get("name") or profile.get("login") or "")[:100], "username": str(profile.get("login", ""))[:100], "verified": True}
    if provider == "github":
        linked["access_token_encrypted"] = bot_token_cipher().encrypt(access_token.encode("utf-8")).decode("ascii")
    telegram_app = request.app["telegram_app"]
    links = telegram_app.bot_data.setdefault("oauth_links", {}).setdefault(user_id, {})
    links[provider] = linked
    await telegram_app.update_persistence()
    label = "Google" if provider == "google" else "GitHub"
    safe_name = html.escape(linked.get("name") or linked.get("email") or linked.get("username") or label)
    miniapp = "https://xenomaker-miniapp.onrender.com"
    return web.Response(text=f"""<!doctype html><html lang="uz"><meta name="viewport" content="width=device-width,initial-scale=1"><title>XenoMaker</title><body style="font-family:Arial,sans-serif;background:#f7f7f8;color:#17171a;display:grid;place-items:center;min-height:90vh;padding:20px"><main style="max-width:420px;background:white;border:1px solid #e5e5e8;border-radius:20px;padding:26px;text-align:center"><h2>{label} ulandi</h2><p>{safe_name} akkaunti XenoMaker’ga bog‘landi.</p><a href="{miniapp}" style="display:inline-block;padding:13px 20px;background:#3978e8;color:white;text-decoration:none;border-radius:12px">XenoMaker’ga qaytish</a></main></body></html>""", content_type="text/html")


async def api_me(request):
    user_id = api_user(request)
    values = dict(parse_qsl(request.headers.get("X-Telegram-Init-Data", ""), keep_blank_values=True))
    try:
        user = json.loads(values.get("user", "{}"))
    except json.JSONDecodeError:
        raise web.HTTPUnauthorized(text="Telegram akkauntini aniqlab bo‘lmadi.")
    return web.json_response({
        "id": user_id,
        "first_name": str(user.get("first_name", ""))[:64],
        "username": str(user.get("username", ""))[:64],
        "photo_url": str(user.get("photo_url", ""))[:2048]
    })


async def api_integrations(request):
    api_user(request)
    configured = {
        "google": bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET")),
        "github": bool(os.getenv("GITHUB_CLIENT_ID") and os.getenv("GITHUB_CLIENT_SECRET")),
        "render": bool(os.getenv("RENDER_API_KEY")),
        "cron": bool(os.getenv("CRONJOB_API_KEY")),
        "security": bool(os.getenv("OAUTH_STATE_SECRET")),
    }
    user_id = api_user(request)
    links = request.app["telegram_app"].bot_data.get("oauth_links", {}).get(user_id, {})
    return web.json_response({"integrations": configured, "linked": {"google": bool(links.get("google")), "github": bool(links.get("github"))}, "accounts": {k: {x: v for x, v in item.items() if x != "provider"} for k, item in links.items()}})


def bot_token_cipher():
    secret = os.getenv("OAUTH_STATE_SECRET", "").encode("utf-8")
    if len(secret) < 32:
        raise RuntimeError("OAUTH_STATE_SECRET kamida 32 belgidan iborat bo‘lishi kerak.")
    key = base64.urlsafe_b64encode(hashlib.sha256(b"xenomaker-bot-token:" + secret).digest())
    return Fernet(key)


async def api_bots_list(request):
    user_id = api_user(request)
    saved = request.app["telegram_app"].bot_data.get("connected_bots", {}).get(user_id, [])
    return web.json_response({"bots": [{k: item.get(k, "") for k in ("id", "name", "username")} for item in saved]})


async def api_bots_add(request):
    user_id = api_user(request)
    try:
        payload = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="So‘rov formati noto‘g‘ri.")
    token = str(payload.get("token", "")).strip()
    if not token or len(token) > 200 or not re.fullmatch(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,}", token):
        raise web.HTTPBadRequest(text="Telegram Bot API token formati noto‘g‘ri.")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get("https://api.telegram.org/bot" + token + "/getMe")
            response.raise_for_status()
            data = response.json()
        if not data.get("ok") or not data.get("result", {}).get("is_bot"):
            raise ValueError("Bu token botga tegishli emas.")
        profile = data["result"]
        encrypted = bot_token_cipher().encrypt(token.encode("utf-8")).decode("ascii")
    except httpx.HTTPError:
        raise web.HTTPBadGateway(text="Telegram tokenni tekshira olmadi. Qayta urinib ko‘ring.")
    except (ValueError, KeyError, RuntimeError) as exc:
        raise web.HTTPBadRequest(text=str(exc) or "Tokenni tekshirishda xatolik.")
    bot_id = str(profile["id"])
    store = request.app["telegram_app"].bot_data.setdefault("connected_bots", {}).setdefault(user_id, [])
    existing = next((item for item in store if item.get("id") == bot_id), None)
    record = {"id": bot_id, "name": str(profile.get("first_name", "Telegram bot"))[:64],
              "username": str(profile.get("username", ""))[:64], "token_encrypted": encrypted}
    if existing:
        existing.update(record)
    else:
        store.append(record)
    await request.app["telegram_app"].update_persistence()
    return web.json_response({"ok": True, "bot": {"id": bot_id, "name": record["name"], "username": record["username"]}})


async def api_bots_delete(request):
    user_id = api_user(request)
    bot_id = request.match_info["bot_id"]
    store = request.app["telegram_app"].bot_data.setdefault("connected_bots", {}).setdefault(user_id, [])
    before = len(store)
    store[:] = [item for item in store if item.get("id") != bot_id]
    if len(store) == before:
        raise web.HTTPNotFound(text="Ulangan bot topilmadi.")
    await request.app["telegram_app"].update_persistence()
    return web.json_response({"ok": True})


async def api_projects(request):
    user_id = api_user(request)
    saved = request.app["telegram_app"].bot_data.get("saved_bots", {}).get(user_id, [])
    return web.json_response({"projects": [
        {"index": i, "name": item.get("name", "Bot loyihasi"),
         "summary": item.get("summary", "")}
        for i, item in enumerate(saved[-20:])
    ]})


async def api_create(request):
    user_id = api_user(request)
    try:
        payload = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="So‘rov formati noto‘g‘ri.")
    description = str(payload.get("description", "")).strip()
    bot_id = str(payload.get("botId", "")).strip()
    connected = request.app["telegram_app"].bot_data.get("connected_bots", {}).get(user_id, [])
    selected_bot = next((item for item in connected if item.get("id") == bot_id), None) if bot_id else None
    if bot_id and not selected_bot:
        raise web.HTTPBadRequest(text="Tanlangan bot akkauntingizga ulanmagan.")
    template_index = payload.get("templateIndex")
    if template_index is not None:
        try:
            template_index = int(template_index)
            template = list(TEMPLATES.values())[template_index]
        except (ValueError, TypeError, IndexError):
            raise web.HTTPBadRequest(text="Shablon topilmadi.")
        description = template[1] + ("\n\nQo‘shimcha talablar: " + description if description else "")
    bot_context = (f"Ulangan Telegram bot: {selected_bot.get('name')} (@{selected_bot.get('username')}). " if selected_bot else "")
    description += ("\\n\\n" + bot_context +
                    "Telegram bot tokenini faqat os.getenv('BOT_TOKEN') yoki os.getenv('TELEGRAM_BOT_TOKEN') orqali ol. " 
                    "Tokenni kodga, README yoki repositoryga hech qachon yozma. .env.example faylida faqat bo‘sh qiymat ko‘rsat.")
    if len(description) < 12 or len(description) > 3000:
        raise web.HTTPBadRequest(text="Vazifa 12–3000 belgi oralig‘ida bo‘lishi kerak.")
    try:
        project = await make_project("other", "standart", description, request.app["telegram_app"].bot_data.get("user_languages", {}).get(user_id, "uz"))
        saved = request.app["telegram_app"].bot_data.setdefault("saved_bots", {}).setdefault(user_id, [])
        saved.append({"name": str(project.get("project_name", "Bot loyihasi"))[:80],
                      "summary": str(project.get("summary", ""))[:180],
                      "bot_id": bot_id or "", "bot_username": selected_bot.get("username", "") if selected_bot else "",
                      "files": project["files"]})
        del saved[:-20]
        await request.app["telegram_app"].update_persistence()
        return web.json_response({"ok": True, "project": {
            "index": len(saved) - 1, "name": saved[-1]["name"],
            "summary": saved[-1]["summary"],
            "files": [name for name, _ in saved[-1]["files"]]
        }})
    except httpx.HTTPStatusError as exc:
        log.exception("Mini App loyiha yaratish HTTP xatosi")
        raise web.HTTPBadGateway(text="AI xizmatida HTTP " + str(exc.response.status_code) + " xatolik.")
    except Exception:
        log.exception("Mini App loyiha yaratilmadi")
        raise web.HTTPBadGateway(text="Loyiha yaratilmadi. Server sozlamalarini tekshiring.")


async def api_refine(request):
    user_id = api_user(request)
    try:
        payload = await request.json()
        index = int(payload.get("projectIndex", -1))
    except (ValueError, TypeError, Exception):
        raise web.HTTPBadRequest(text="So‘rov formati noto‘g‘ri.")
    instruction = str(payload.get("request", "")).strip()
    if len(instruction) < 8 or len(instruction) > 3000:
        raise web.HTTPBadRequest(text="AI topshirig‘i 8–3000 belgi oralig‘ida bo‘lishi kerak.")
    saved = request.app["telegram_app"].bot_data.get("saved_bots", {}).get(user_id, [])
    if index < 0 or index >= len(saved) or not saved[index].get("files"):
        raise web.HTTPNotFound(text="Loyiha topilmadi.")
    try:
        refined = await refine_project(saved[index], instruction, [], request.app['telegram_app'].bot_data.get('user_languages', {}).get(user_id, 'uz'))
        saved[index] = {"name": str(refined.get("project_name", saved[index].get("name", "Bot")))[:80],
                        "summary": str(refined.get("summary", ""))[:180],
                        "files": refined["files"]}
        await request.app["telegram_app"].update_persistence()
        return web.json_response({"ok": True, "project": {
            "index": index, "name": saved[index]["name"],
            "summary": saved[index]["summary"],
            "files": [name for name, _ in saved[index]["files"]]
        }})
    except httpx.HTTPStatusError as exc:
        log.exception("Mini App AI HTTP xatosi")
        raise web.HTTPBadGateway(text="AI xizmatida HTTP " + str(exc.response.status_code) + " xatolik.")
    except Exception:
        log.exception("Mini App AI tahriri bajarilmadi")
        raise web.HTTPBadGateway(text="AI loyiha tahririda xatolik.")




async def api_deploy_project(request):
    user_id = api_user(request)
    try:
        index = int(request.match_info["index"])
        payload = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="Loyiha yoki so‘rov formati noto‘g‘ri.")
    saved = request.app["telegram_app"].bot_data.get("saved_bots", {}).get(user_id, [])
    if index < 0 or index >= len(saved) or not saved[index].get("files"):
        raise web.HTTPNotFound(text="Loyiha topilmadi.")
    project = saved[index]
    if project.get("render_service_id"):
        return web.json_response({"ok": True, "existing": True, "url": project.get("render_url", ""), "status": project.get("deploy_status", "created")})

    render_key = os.getenv("RENDER_API_KEY", "")
    owner_id = os.getenv("RENDER_OWNER_ID", "tea-d9srjac9v7es73fliu30")
    if not render_key:
        raise web.HTTPServiceUnavailable(text="Render API kaliti sozlanmagan.")
    links = request.app["telegram_app"].bot_data.get("oauth_links", {}).get(user_id, {})
    encrypted_github = links.get("github", {}).get("access_token_encrypted", "")
    if not encrypted_github:
        raise web.HTTPPreconditionRequired(text="GitHub’ni qayta ulang. Repository yaratish uchun repo ruxsati kerak.")
    try:
        github_token = bot_token_cipher().decrypt(encrypted_github.encode("ascii")).decode("utf-8")
    except Exception:
        raise web.HTTPPreconditionRequired(text="GitHub ulanishini qayta tasdiqlang.")

    token = str(payload.get("token", "")).strip()
    bot_id = str(payload.get("botId", "")).strip()
    connected = request.app["telegram_app"].bot_data.get("connected_bots", {}).get(user_id, [])
    selected = next((item for item in connected if item.get("id") == bot_id), None) if bot_id else None
    if token:
        if not re.fullmatch(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,}", token):
            raise web.HTTPBadRequest(text="Telegram bot token formati noto‘g‘ri.")
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                check = await client.get("https://api.telegram.org/bot" + token + "/getMe")
                check.raise_for_status()
                profile = check.json().get("result", {})
            if not profile.get("is_bot"):
                raise ValueError()
            encrypted_token = bot_token_cipher().encrypt(token.encode("utf-8")).decode("ascii")
            store = request.app["telegram_app"].bot_data.setdefault("connected_bots", {}).setdefault(user_id, [])
            record = {"id": str(profile["id"]), "name": str(profile.get("first_name", "Telegram bot"))[:64],
                      "username": str(profile.get("username", ""))[:64], "token_encrypted": encrypted_token}
            old = next((item for item in store if item.get("id") == record["id"]), None)
            old.update(record) if old else store.append(record)
            selected = record
        except (httpx.HTTPError, ValueError, KeyError):
            raise web.HTTPBadRequest(text="Telegram token noto‘g‘ri yoki tekshirib bo‘lmadi.")
    elif selected:
        try:
            token = bot_token_cipher().decrypt(selected["token_encrypted"].encode("ascii")).decode("utf-8")
        except Exception:
            raise web.HTTPBadRequest(text="Saqlangan bot tokenini ochib bo‘lmadi. Tokenni qayta kiriting.")
    else:
        project_bot_id = str(project.get("bot_id", ""))
        selected = next((item for item in connected if item.get("id") == project_bot_id), None)
        if selected:
            try:
                token = bot_token_cipher().decrypt(selected["token_encrypted"].encode("ascii")).decode("utf-8")
            except Exception:
                token = ""
        if not token:
            raise web.HTTPBadRequest(text="Avval ulangan botni tanlang yoki yangi token kiriting.")

    safe_name = re.sub(r"[^a-z0-9-]+", "-", project.get("name", "telegram-bot").lower()).strip("-")[:24] or "telegram-bot"
    repo_name = "xenomaker-" + safe_name + "-" + secrets.token_hex(3)
    headers = {"Authorization": "Bearer " + github_token, "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            user_res = await client.get("https://api.github.com/user", headers=headers)
            user_res.raise_for_status()
            repo_res = await client.post("https://api.github.com/user/repos", headers=headers,
                                         json={"name": repo_name, "private": True, "auto_init": False, "description": "XenoMaker generated Telegram bot"})
            repo_res.raise_for_status()
            repo_data = repo_res.json()
            full_name = repo_data["full_name"]
            normalized = {}
            for filename, content in project.get("files", []):
                path = str(filename).replace("\\", "/").lstrip("/")
                if not path or ".." in path.split("/") or path.startswith(".git/"):
                    continue
                normalized[path] = str(content)
            if not any(path.rsplit("/", 1)[-1] == "requirements.txt" for path in normalized):
                normalized["requirements.txt"] = "python-telegram-bot==21.10\nhttpx==0.28.1\n"
            entry = next((path for path in ("main.py", "bot.py", "app.py", "run.py") if path in normalized), None)
            if not entry:
                python_files = [path for path in normalized if path.endswith(".py")]
                entry = python_files[0] if python_files else None
            if not entry:
                raise web.HTTPBadRequest(text="Loyihada ishga tushiriladigan Python fayli topilmadi.")
            runner = (
                "import os, subprocess, sys, threading\n"
                "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
                f"ENTRY = {entry!r}\n"
                "class H(BaseHTTPRequestHandler):\n"
                " def do_GET(self):\n"
                "  self.send_response(200 if self.path == '/healthz' else 404); self.end_headers(); self.wfile.write(b'OK' if self.path == '/healthz' else b'Not found')\n"
                " def log_message(self, *args): pass\n"
                "def main():\n"
                " p = subprocess.Popen([sys.executable, ENTRY], env=os.environ.copy())\n"
                " threading.Thread(target=lambda: HTTPServer(('0.0.0.0', int(os.getenv('PORT','10000'))), H).serve_forever(), daemon=True).start()\n"
                " raise SystemExit(p.wait())\n"
                "if __name__ == '__main__': main()\n"
            )
            normalized["xenomaker_runner.py"] = runner
            for path, content in normalized.items():
                put = await client.put("https://api.github.com/repos/" + full_name + "/contents/" + path,
                    headers=headers, json={"message": "Add " + path, "content": base64.b64encode(content.encode("utf-8")).decode("ascii")})
                put.raise_for_status()
            render_headers = {"Authorization": "Bearer " + render_key, "Accept": "application/json", "Content-Type": "application/json"}
            service_payload = {
                "type": "web_service", "name": repo_name, "ownerId": owner_id,
                "repo": repo_data["html_url"], "branch": "main", "autoDeployTrigger": "off",
                "envVars": [{"key": "BOT_TOKEN", "value": token}, {"key": "TELEGRAM_BOT_TOKEN", "value": token}],
                "serviceDetails": {"runtime": "python", "plan": "free", "region": "frankfurt", "numInstances": 1,
                    "envSpecificDetails": {"buildCommand": "pip install -r requirements.txt", "startCommand": "python xenomaker_runner.py"}}
            }
            render_res = await client.post("https://api.render.com/v1/services", headers=render_headers, json=service_payload)
            if render_res.status_code >= 400:
                log.error("Render service create failed: %s", render_res.text[:1000])
                raise web.HTTPBadGateway(text="GitHub repository yaratildi, ammo Render xizmatini yaratolmadi. Render API ruxsatlari yoki GitHub ulanishini tekshiring.")
            service_data = render_res.json()
    except web.HTTPException:
        raise
    except httpx.HTTPStatusError as exc:
        log.exception("GitHub/Render deploy HTTP error")
        if exc.response.status_code in (401, 403):
            raise web.HTTPPreconditionRequired(text="GitHub yoki Render ruxsati yetarli emas. GitHub’ni repo ruxsati bilan qayta ulang va Render API ruxsatini tekshiring.")
        raise web.HTTPBadGateway(text="GitHub yoki Render deploy xizmati xatolik qaytardi.")
    except Exception:
        log.exception("Project deploy failed")
        raise web.HTTPBadGateway(text="Botni ishga tushirishda xatolik yuz berdi.")

    service = service_data.get("service", service_data)
    project["github_repo"] = repo_data.get("html_url", "")
    project["render_service_id"] = service.get("id", "")
    project["render_url"] = (service.get("serviceDetails") or {}).get("url", "") or service.get("url", "")
    project["deploy_status"] = "creating"
    await request.app["telegram_app"].update_persistence()
    return web.json_response({"ok": True, "repo": project["github_repo"], "url": project["render_url"],
                              "service_id": project["render_service_id"], "status": "creating"})


async def api_download(request):
    user_id = api_user(request)
    try:
        index = int(request.match_info["index"])
    except ValueError:
        raise web.HTTPBadRequest(text="Loyiha raqami noto‘g‘ri.")
    saved = request.app["telegram_app"].bot_data.get("saved_bots", {}).get(user_id, [])
    if index < 0 or index >= len(saved) or not saved[index].get("files"):
        raise web.HTTPNotFound(text="Loyiha topilmadi.")
    project = saved[index]
    archive = zip_project({"project_name": project["name"], "summary": project["summary"], "files": project["files"]})
    filename = re.sub(r"[^A-Za-z0-9_-]+", "-", project["name"]).strip("-")[:40] or "telegram-bot"
    return web.Response(body=archive.getvalue(), content_type="application/zip",
                         headers={"Content-Disposition": f'attachment; filename="{filename}.zip"'})


async def telegram_webhook(request):
    telegram_app = request.app["telegram_app"]
    data = await request.json()
    update = Update.de_json(data, telegram_app.bot)
    await telegram_app.update_queue.put(update)
    return web.Response(text="ok")


async def health(request):
    return web.json_response({"ok": True, "service": "xenomaker-api"})


async def register_telegram(telegram_app, webhook_url):
    while True:
        try:
            await set_commands(telegram_app)
            await telegram_app.bot.set_webhook(
                url=webhook_url,
                allowed_updates=Update.ALL_TYPES
            )
            log.info("Telegram webhook muvaffaqiyatli sozlandi")
            return
        except Exception as exc:
            log.warning("Telegram API vaqtincha ishlamadi: %s. 20 soniyada qayta uriniladi.", type(exc).__name__)
            await asyncio.sleep(20)


async def run_server(telegram_app):
    hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if not hostname:
        raise RuntimeError("RENDER_EXTERNAL_HOSTNAME topilmadi.")
    await telegram_app.initialize()
    await telegram_app.start()
    server = web.Application(middlewares=[api_cors], client_max_size=1024 * 1024)
    server["telegram_app"] = telegram_app
    server.router.add_get("/healthz", health)
    server.router.add_post("/telegram", telegram_webhook)
    server.router.add_get("/api/me", api_me)
    server.router.add_get("/api/integrations", api_integrations)
    server.router.add_get("/api/oauth/{provider}/start", api_oauth_start)
    server.router.add_get("/auth/{provider}/callback", oauth_callback)
    server.router.add_get("/api/projects", api_projects)
    server.router.add_get("/api/bots", api_bots_list)
    server.router.add_post("/api/bots", api_bots_add)
    server.router.add_delete("/api/bots/{bot_id}", api_bots_delete)
    server.router.add_post("/api/create", api_create)
    server.router.add_post("/api/ai", api_refine)
    server.router.add_post("/api/deploy/{index}", api_deploy_project)
    server.router.add_get("/api/download/{index}", api_download)
    runner = web.AppRunner(server)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000")))
    await site.start()
    log.info("XenoMaker API serveri ishga tushdi")
    webhook_task = asyncio.create_task(
        register_telegram(telegram_app, f"https://{hostname}/telegram")
    )
    try:
        await asyncio.Event().wait()
    finally:
        webhook_task.cancel()
        await runner.cleanup()
        await telegram_app.stop()
        await telegram_app.shutdown()


def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN kiritilmagan.")
    persistence = PicklePersistence(filepath="bot_builder_data.pkl")
    request = HTTPXRequest(connect_timeout=25, read_timeout=25, write_timeout=25, pool_timeout=25)
    telegram_app = Application.builder().token(TOKEN).request(request).persistence(persistence).build()
    telegram_app.add_handler(CommandHandler("start", start))
    telegram_app.add_handler(CommandHandler("create", create))
    telegram_app.add_handler(CommandHandler("bots", bots_cmd))
    telegram_app.add_handler(CommandHandler("templates", templates_cmd))
    telegram_app.add_handler(CommandHandler("ai", ai_cmd))
    telegram_app.add_handler(CommandHandler("help", help_cmd))
    telegram_app.add_handler(CommandHandler("language", language_cmd))
    telegram_app.add_handler(CommandHandler("cancel", cancel))
    telegram_app.add_handler(CommandHandler("refresh", refresh))
    telegram_app.add_handler(CallbackQueryHandler(buttons))
    telegram_app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, webapp_data))
    telegram_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
    log.info("XenoMaker ishga tushmoqda")
    asyncio.run(run_server(telegram_app))


if __name__ == "__main__":
    main()
