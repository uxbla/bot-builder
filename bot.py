import ast
import io
import json
import logging
import os
import re
import zipfile

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, Update, WebAppInfo
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, PicklePersistence, filters

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger("xenomaker-bot")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
GEMINI_KEY = os.getenv("GEMINI_KEY", "")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
KINDS = {"support": "Yordamchi bot", "ai": "AI yordamchi bot", "custom": "Maxsus bot", "other": "Boshqa bot"}
TEMPLATES = {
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


def menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 XenoMaker ilovasini ochish", web_app=WebAppInfo(url="https://xenomaker-miniapp.onrender.com"))],
        [InlineKeyboardButton("🤖 Bot yaratish", callback_data="create")],
        [InlineKeyboardButton("📂 Mening botlarim", callback_data="my_bots")],
        [InlineKeyboardButton("✨ AI — loyihani rivojlantirish", callback_data="ai")],
        [InlineKeyboardButton("🧱 Tayyor shablonlar (10 ta)", callback_data="templates")],
        [InlineKeyboardButton("🧩 Bot turlari", callback_data="types"), InlineKeyboardButton("📘 Qo‘llanma", callback_data="guide")],
        [InlineKeyboardButton("ℹ️ Bot haqida", callback_data="about")],
    ])

def kinds_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🛟 Yordamchi bot", callback_data="kind:support")],
        [InlineKeyboardButton("🧠 AI yordamchi bot", callback_data="kind:ai")],
        [InlineKeyboardButton("⚙️ Maxsus bot", callback_data="kind:custom")],
        [InlineKeyboardButton("✨ Boshqa g‘oya", callback_data="kind:other")],
        [InlineKeyboardButton("💡 Mening g‘oyam yo‘q", callback_data="no_idea")],
        [InlineKeyboardButton("⬅️ Menyu", callback_data="home")],
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.effective_message.reply_text(
        "Salom! Men XenoMaker. Sizning g‘oyangiz asosida Telegram bot kodini yaratib, ZIP fayl qilib yuboraman.\n\nKerakli bo‘limni tanlang:",
        reply_markup=menu())

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("/start — bosh menyu\n/refresh — menyuni yangilash\n/create — bot yaratish\n/bots — mening botlarim\n/ai — AI ustaxonasi\n/templates — tayyor shablonlar\n/cancel — bekor qilish\n/help — yordam\n\nMaxfiy token yoki parolni chatga yubormang.", reply_markup=ai_controls() if context.user_data.get("waiting_ai") else menu())


async def refresh(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.effective_message.reply_text("Menyu yangilandi.", reply_markup=ReplyKeyboardRemove())
    await update.effective_message.reply_text("XenoMaker bosh menyusi:", reply_markup=menu())


async def bots_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
    if not saved:
        await update.effective_message.reply_text("Hozircha saqlangan loyihalaringiz yo‘q.", reply_markup=menu())
        return
    lines = ["📂 Mening botlarim", ""]
    for i, item in enumerate(saved[-20:], 1):
        lines.append("{}. {}\n   {}".format(i, item.get("name", "Loyiha"), item.get("summary", "")))
    await update.effective_message.reply_text("\n".join(lines), reply_markup=menu())


async def ai_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
    editable = [(i, item) for i, item in enumerate(saved) if item.get("files")]
    if not editable:
        await update.effective_message.reply_text("Avval bot loyihasini yarating. Keyin AI ustaxonasida uni takomillashtirasiz.", reply_markup=menu())
        return
    rows = [[InlineKeyboardButton("🛠 " + str(item.get("name", "Loyiha"))[:45], callback_data="ai_project:{}".format(i))] for i, item in editable[-20:]]
    await update.effective_message.reply_text("Qaysi loyihani AI bilan rivojlantiramiz?", reply_markup=InlineKeyboardMarkup(rows))


async def templates_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = [[InlineKeyboardButton("{}. {}".format(i, item[0]), callback_data="tpl:{}".format(key))] for i, (key, item) in enumerate(TEMPLATES.items(), 1)]
    await update.effective_message.reply_text("Tayyor shablonlardan birini tanlang:", reply_markup=InlineKeyboardMarkup(rows))


async def set_commands(app):
    from telegram import BotCommand
    await app.bot.set_my_commands([
        BotCommand("start", "Bosh menyu"),
        BotCommand("refresh", "Menyuni yangilash"),
        BotCommand("create", "Yangi bot yaratish"),
        BotCommand("bots", "Mening botlarim"),
        BotCommand("ai", "AI loyiha ustaxonasi"),
        BotCommand("templates", "Tayyor shablonlar"),
        BotCommand("cancel", "Jarayonni bekor qilish"),
        BotCommand("help", "Yordam"),
    ])


async def create(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.effective_message.reply_text("Qanday turdagi bot yaratamiz?", reply_markup=kinds_menu())

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.effective_message.reply_text("Jarayon bekor qilindi.", reply_markup=menu())

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    data = q.data or ""
    if data in ("home", "cancel"):
        context.user_data.clear()
        await q.edit_message_text("Asosiy menyu:", reply_markup=menu())
    elif data == "create":
        context.user_data.clear()
        await q.edit_message_text("Qanday turdagi bot yaratamiz?", reply_markup=kinds_menu())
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
        rows = [[InlineKeyboardButton(f"{i}. {item[0]}", callback_data=f"tpl:{key}")] for i, (key, item) in enumerate(TEMPLATES.items(), 1)]
        rows.append([InlineKeyboardButton("⬅️ Menyu", callback_data="home")])
        await q.edit_message_text("🧱 Tayyor bot shablonlari\n\nKerakli turini tanlang. Keyin uni o‘zingizga moslab yaratishingiz mumkin.", reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("tpl:"):
        key = data.split(":", 1)[1]
        if key not in TEMPLATES:
            return
        title, base = TEMPLATES[key]
        context.user_data.clear()
        context.user_data["kind"] = "custom"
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
            await q.edit_message_text("Loyiha topilmadi. AI bo‘limidan qayta tanlang.", reply_markup=menu())
            return
        context.user_data.clear()
        context.user_data["ai_project_index"] = index
        context.user_data["waiting_ai"] = True
        context.user_data["ai_history"] = []
        await q.edit_message_text(
            "Tanlandi: " + str(project.get("name", "Loyiha")) + "\n\nNimani yaxshilash kerakligini yozing. Masalan: dizaynni yangila, yangi bo‘lim qo‘sh, xatolarni tuzat yoki kodni optimallashtir. AI loyihani tahrir qilib, yangilangan ZIP yuboradi.")
        await q.message.reply_text("AI suhbat boshlandi. Xabar yozishingiz mumkin.", reply_markup=ai_controls())
    elif data == "ai_cancel":
        context.user_data.pop("waiting_ai", None)
        context.user_data.pop("ai_project_index", None)
        context.user_data.pop("ai_history", None)
        await q.edit_message_text("AI tahrirlash sessiyasi bekor qilindi.", reply_markup=menu())
    elif data == "ai_download":
        index = context.user_data.get("ai_project_index", -1)
        saved = context.bot_data.get("saved_bots", {}).get(str(q.from_user.id), [])
        if isinstance(index, int) and 0 <= index < len(saved) and saved[index].get("files"):
            project = saved[index]
            filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("name", "telegram-bot"))).strip("-")[:40] or "telegram-bot"
            await q.message.reply_document(document=zip_project({"project_name": project["name"], "summary": project["summary"], "files": project["files"]}), filename=filename + ".zip", caption="Yangilangan loyiha ZIP fayli.")
        else:
            await q.message.reply_text("Loyiha topilmadi. AI bo‘limini qayta oching.", reply_markup=menu())
    elif data == "my_bots":
        saved = context.bot_data.get("saved_bots", {}).get(str(q.from_user.id), [])
        if not saved:
            await q.edit_message_text("📂 Hozircha saqlangan botlaringiz yo‘q.\n\nBot yaratganingizdan keyin u shu yerda ko‘rinadi.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🤖 Bot yaratish", callback_data="create")], [InlineKeyboardButton("⬅️ Menyu", callback_data="home")]]))
        else:
            lines = ["📂 Mening botlarim", ""]
            for i, item in enumerate(saved[-20:], 1):
                lines.append(f"{i}. {item['name']}\n   {item['summary']}")
            await q.edit_message_text("\n".join(lines), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🤖 Yana bot yaratish", callback_data="create")], [InlineKeyboardButton("⬅️ Menyu", callback_data="home")]]))
    elif data == "types":
        await q.edit_message_text("🛟 Yordamchi bot — savollar va murojaatlar.\n\n🧠 AI yordamchi — AI bilan suhbat.\n\n⚙️ Maxsus bot — buyurtma, test, ro‘yxatdan o‘tish va boshqa vazifalar.\n\n✨ Boshqa — o‘z g‘oyangiz.", reply_markup=menu())
    elif data == "guide":
        await q.edit_message_text("1. Bot turini yoki tayyor shablonni tanlang.\n2. Bot vazifalarini yozing.\n3. AI loyiha fayllarini tayyorlaydi.\n4. ZIP arxivni yuklab, README.md ko‘rsatmalariga amal qiling.\n\nYangi bot tokenini faqat @BotFather beradi. Tokenni bu chatga yubormang.", reply_markup=menu())
    elif data == "about":
        await q.edit_message_text("XenoMaker — Telegram botlar uchun kod loyihalarini o‘zbek tilida tayyorlaydigan AI yordamchi. Kod avtomatik ishga tushirilmaydi.", reply_markup=menu())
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

async def make_project(kind, experience, description):
    if not GEMINI_KEY:
        raise RuntimeError("GEMINI_KEY sozlanmagan.")
    prompt = f"""Sen tajribali Python Telegram bot dasturchisisan. Python 3.11 va python-telegram-bot 21.x bilan ISHLAYDIGAN, ishga tushirishga tayyor loyiha yarat.
Bot turi: {KINDS.get(kind, 'Boshqa bot')}
Foydalanuvchi tajribasi: {experience}
Talablar: {description}

MAJBURIY TALABLAR:
- Barcha foydalanuvchi interfeysi matnlari o‘zbek tilida bo‘lsin.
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
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + MODEL + ":generateContent"
    async with httpx.AsyncClient(timeout=90) as client:
        res = await client.post(url, params={"key": GEMINI_KEY}, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.25, "responseMimeType": "application/json"}})
        res.raise_for_status()
        body = res.json()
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

async def refine_project(project, request, history=None):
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
- Barcha interfeys matnlari o‘zbek tilida bo‘lsin.
- Barcha callback va tugmalar real ishlasin.
- Token, parol va API kalitlarni kodga yozma yoki chat orqali so‘rama.
- Python kodini to‘liq va sintaktik to‘g‘ri qaytar. TODO, pass yoki placeholder bo‘lmasin.
- Kerak bo‘lmagan fayllarni olib tashlama. Yangi zarur fayllarni qo‘shish mumkin.
- requirements.txt va README.md ni yangi holatga mosla.
- Xavfli yoki noqonuniy funksiyalar qo‘shma.
- 8 tagacha fayl qaytar.

Faqat JSON qaytar:
{{"project_name":"nom","summary":"yangilangan izoh","files":[{{"name":"bot.py","content":"to‘liq kod"}},{{"name":"requirements.txt","content":"kutubxonalar"}},{{"name":"README.md","content":"yo‘riqnoma"}}],"run_steps":["qadam"]}}"""
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + MODEL + ":generateContent"
    async with httpx.AsyncClient(timeout=120) as client:
        res = await client.post(url, params={"key": GEMINI_KEY}, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}})
        res.raise_for_status()
        body = res.json()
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

def ai_controls():
    return ReplyKeyboardMarkup(
        [[KeyboardButton("📦 ZIP faylni olish"), KeyboardButton("🏠 Menyu")],
         [KeyboardButton("❌ Bekor qilish"), KeyboardButton("/refresh")],
         [KeyboardButton("/start"), KeyboardButton("/help")]],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="AIga topshiriq yozing...",
    )

async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("waiting_ai"):
        request = (update.effective_message.text or "").strip()
        if request == "❌ Bekor qilish":
            context.user_data.clear()
            await update.effective_message.reply_text("AI suhbat bekor qilindi.", reply_markup=ReplyKeyboardRemove())
            await update.effective_message.reply_text("Asosiy menyu:", reply_markup=menu())
            return
        if request == "🏠 Menyu":
            context.user_data.clear()
            await update.effective_message.reply_text("Asosiy menyu:", reply_markup=ReplyKeyboardRemove())
            await update.effective_message.reply_text("Kerakli bo‘limni tanlang:", reply_markup=menu())
            return
        if request == "📦 ZIP faylni olish":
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
            await update.effective_message.reply_text("Matn 3000 belgidan oshmasin.")
            return
        index = context.user_data.get("ai_project_index", -1)
        saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
        if not isinstance(index, int) or index < 0 or index >= len(saved) or not saved[index].get("files"):
            context.user_data.clear()
            await update.effective_message.reply_text("Loyiha topilmadi. /start orqali AI bo‘limini qayta oching.", reply_markup=menu())
            return
        history = context.user_data.setdefault("ai_history", [])
        status = await update.effective_message.reply_text("✨ AI loyihani tahlil qilib, yaxshilayapti...")
        try:
            project = await refine_project(saved[index], request, history[-10:])
            filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("project_name", saved[index].get("name", "telegram-bot")))).strip("-")[:40] or "telegram-bot"
            saved[index] = {"name": str(project.get("project_name", saved[index].get("name", "Bot loyihasi")))[:80], "summary": str(project.get("summary", ""))[:180], "files": project["files"]}
            history.append({"user": request, "assistant": str(project.get("summary", "Loyiha yangilandi"))[:500]})
            del history[:-10]
            await status.edit_text("✅ O‘zgarishlar saqlandi. AI bilan davom etishingiz mumkin.")
            await update.effective_message.reply_document(document=zip_project(project), filename=filename + ".zip", caption="Yangilangan loyiha.")
            await update.effective_message.reply_text("AI suhbat davom etmoqda. Keyingi o‘zgarishni yozing.", reply_markup=ai_controls())
        except httpx.HTTPStatusError as exc:
            log.exception("AI loyiha tahriri HTTP xatosi")
            await status.edit_text("AI xizmatida xatolik: HTTP " + str(exc.response.status_code) + ".")
            await update.effective_message.reply_text("Talabni o‘zgartirib qayta urinib ko‘ring yoki sessiyani bekor qiling.", reply_markup=ai_controls())
        except Exception:
            log.exception("AI loyiha tahriri bajarilmadi")
            await status.edit_text("Loyihani yangilashda xatolik. Talabni aniqlashtirib, qayta urinib ko‘ring.")
            await update.effective_message.reply_text("AI suhbat davom etmoqda. Yangi talab yuborishingiz mumkin.", reply_markup=ai_controls())
        return
    if not context.user_data.get("waiting"):
        await update.effective_message.reply_text("Bot yaratish uchun /create buyrug‘ini yuboring.", reply_markup=menu())
        return
    description = (update.effective_message.text or "").strip()
    template_description = context.user_data.get("template_description")
    if template_description:
        if description.lower() in ("shu holicha yarat", "shunday yarat", "yarat"):
            description = template_description
        else:
            description = template_description + "\n\nQo‘shimcha talablar: " + description
    if len(description) < 12:
        await update.effective_message.reply_text("Iltimos, vazifani batafsilroq yozing.")
        return
    if len(description) > 3000:
        await update.effective_message.reply_text("Matn 3000 belgidan oshmasin.")
        return
    context.user_data["waiting"] = False
    status = await update.effective_message.reply_text("⏳ Bot loyihasi tayyorlanmoqda...")
    try:
        project = await make_project(context.user_data.get("kind", "other"), "tajriba talab qilinmaydi", description)
        filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("project_name", "telegram-bot"))).strip("-")[:40] or "telegram-bot"
        saved_bots = context.bot_data.setdefault("saved_bots", {}).setdefault(str(update.effective_user.id), [])
        saved_bots.append({"name": str(project.get("project_name", "Bot loyihasi"))[:80], "summary": str(project.get("summary", ""))[:180], "files": project["files"]})
        del saved_bots[:-20]
        await update.effective_message.reply_document(document=zip_project(project), filename=filename + ".zip", caption="✅ " + str(project.get("project_name", "Bot loyihasi")) + " tayyor! README.md faylidagi ko‘rsatmalarni bajaring. Tokenni chatga yubormang.")
        await status.edit_text("Tayyor. Yana bot yaratish uchun /create yuboring.")
    except httpx.HTTPStatusError as exc:
        log.exception("Gemini HTTP xatosi")
        await status.edit_text("AI xizmatida xatolik: HTTP " + str(exc.response.status_code) + ". API kaliti va modelni tekshiring.")
    except Exception:
        log.exception("Loyiha yaratilmadi")
        await status.edit_text("Loyiha yaratishda xatolik. Sozlamalarni tekshirib, qayta urinib ko‘ring.")
    finally:
        context.user_data.clear()


async def webapp_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    try:
        payload = json.loads(message.web_app_data.data or "{}")
    except (json.JSONDecodeError, AttributeError, TypeError):
        await message.reply_text("Ilova yuborgan ma’lumotni o‘qib bo‘lmadi. /start orqali qayta oching.", reply_markup=menu())
        return

    action = payload.get("action")
    if action == "create":
        description = str(payload.get("description", "")).strip()
        if len(description) < 12 or len(description) > 3000:
            await message.reply_text("Bot vazifasi 12–3000 belgi oralig‘ida bo‘lishi kerak.", reply_markup=menu())
            return
        status = await message.reply_text("⏳ Ilovadagi g‘oyangiz asosida bot loyihasi tayyorlanmoqda...")
        try:
            project = await make_project("other", "tajriba talab qilinmaydi", description)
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
            await message.reply_text("Shablon topilmadi. Ilovani qayta oching.", reply_markup=menu())
            return
        title, base = TEMPLATES[key]
        context.user_data.clear()
        context.user_data["kind"] = "custom"
        context.user_data["template_description"] = base
        context.user_data["waiting"] = True
        await message.reply_text("🧱 Tanlandi: " + title + ". Qo‘shimcha talablaringizni yozing yoki shablonni shu holicha yaratish uchun: Shu holicha yarat", reply_markup=menu())
    elif action == "bots":
        await bots_cmd(update, context)
    elif action == "ai":
        request = str(payload.get("request", "")).strip()
        saved = context.bot_data.get("saved_bots", {}).get(str(update.effective_user.id), [])
        editable = [(i, item) for i, item in enumerate(saved) if item.get("files")]
        if not editable:
            await message.reply_text("Avval bot loyihasini yarating. Keyin AI ustaxonasida uni rivojlantirasiz.", reply_markup=menu())
            return
        if len(request) < 8 or len(request) > 3000:
            await message.reply_text("AI topshirig‘i 8–3000 belgi oralig‘ida bo‘lishi kerak.", reply_markup=menu())
            return
        index, project = editable[-1]
        status = await message.reply_text("✨ AI oxirgi loyihangizni tahlil qilib, yangilayapti...")
        try:
            refined = await refine_project(project, request, [])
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
        await message.reply_text("XenoMaker bosh menyusi:", reply_markup=menu())

def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN kiritilmagan.")
    persistence = PicklePersistence(filepath="bot_builder_data.pkl")
    app = Application.builder().token(TOKEN).persistence(persistence).post_init(set_commands).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("refresh", refresh))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("create", create))
    app.add_handler(CommandHandler("bots", bots_cmd))
    app.add_handler(CommandHandler("ai", ai_cmd))
    app.add_handler(CommandHandler("templates", templates_cmd))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, webapp_data))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
    log.info("XenoMaker ishga tushdi")
    hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if hostname:
        port = int(os.getenv("PORT", "10000"))
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path="telegram",
            webhook_url=f"https://{hostname}/telegram",
            allowed_updates=Update.ALL_TYPES,
        )
    else:
        app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
