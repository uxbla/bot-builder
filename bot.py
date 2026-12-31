import ast
import base64
import io
import json
import logging
import os
import re
import zipfile

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, PicklePersistence, filters

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bruz-builder")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
GEMINI_KEY = os.getenv("GEMINI_KEY", "")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
RENDER_API_KEY = os.getenv("RENDER_API_KEY", "")
RENDER_OWNER_ID = os.getenv("RENDER_OWNER_ID", "")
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
        [InlineKeyboardButton("🤖 Bot yaratish", callback_data="create")],
        [InlineKeyboardButton("📂 Mening botlarim", callback_data="my_bots")],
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
        [InlineKeyboardButton("⬅️ Menyu", callback_data="home")],
    ])

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.effective_message.reply_text(
        "Salom! Men BRUZ Bot Builder. Sizning g‘oyangiz asosida Telegram bot kodini yaratib, ZIP fayl qilib yuboraman.\n\nKerakli bo‘limni tanlang:",
        reply_markup=menu())

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("/start — menyu\n/create — bot yaratish\n/cancel — bekor qilish\n/help — yordam\n\nMaxfiy token yoki parolni chatga yubormang.")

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
        context.user_data["experience"] = "no"
        context.user_data["template_description"] = base
        context.user_data["waiting"] = True
        await q.edit_message_text(f"Tanlandi: {title}.\n\nQo‘shimcha talablaringizni yozing. Shablonni o‘zgartirmasdan yaratish uchun: ‘Shu holicha yarat’ deb yuboring.")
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
        await q.edit_message_text("1. Bot turini tanlang.\n2. Avval bot yaratganingizni belgilang.\n3. G‘oyangizni yozing.\n4. AI kod fayllarini tayyorlaydi.\n5. ZIP arxivni yuklab, hostingga joylaysiz.\n\nYangi bot tokenini faqat @BotFather beradi. Tokenni bu chatga yubormang.", reply_markup=menu())
    elif data == "about":
        await q.edit_message_text("BRUZ Bot Builder — Telegram botlar uchun kod loyihalarini o‘zbek tilida tayyorlaydigan AI yordamchi. Kod avtomatik ishga tushirilmaydi.", reply_markup=menu())
    elif data.startswith("kind:"):
        kind = data.split(":", 1)[1]
        if kind not in KINDS:
            return
        context.user_data["kind"] = kind
        await q.edit_message_text("Tanlandi: " + KINDS[kind] + ".\n\nOldin Telegram bot yaratganmisiz?", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("Ha", callback_data="exp:yes"), InlineKeyboardButton("Yo‘q", callback_data="exp:no")],
            [InlineKeyboardButton("⬅️ Orqaga", callback_data="create")]]))
    elif data.startswith("exp:"):
        context.user_data["experience"] = data.split(":", 1)[1]
        context.user_data["waiting"] = True
        await q.edit_message_text("Endi botingiz nima ish bajarishini batafsil yozing. Kerakli tugmalar va funksiyalarni ham kiriting. Maxfiy token yoki parol yubormang.")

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

def zip_project(project):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in project["files"]:
            z.writestr(name, content)
        z.writestr("README.md", "# " + str(project.get("project_name", "Bot")) + "\n\n" + str(project.get("summary", "")) + "\n\n" + "\n".join("- " + str(x) for x in project.get("run_steps", [])))
    out.seek(0)
    return out


async def validate_telegram_token(client, token):
    response = await client.get(f"https://api.telegram.org/bot{token}/getMe", timeout=20)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok") or not payload.get("result", {}).get("is_bot"):
        raise ValueError("Bu Telegram bot tokeni yaroqsiz.")
    return payload["result"]


async def github_request(client, method, url, token, **kwargs):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    response = await client.request(method, url, headers=headers, timeout=40, **kwargs)
    if response.is_error:
        detail = response.text[:300]
        raise RuntimeError(f"GitHub xatosi ({response.status_code}): {detail}")
    return response.json() if response.content else {}


async def publish_to_github(project, bot_username, user_id):
    if not GITHUB_TOKEN:
        raise RuntimeError("GITHUB_TOKEN sozlanmagan.")
    base_name = re.sub(r"[^a-z0-9-]+", "-", str(project.get("project_name", "telegram-bot")).lower()).strip("-")[:30] or "telegram-bot"
    repo_name = f"{base_name}-{str(user_id)[-5:]}-{bot_username[:8].lower()}"
    async with httpx.AsyncClient() as client:
        repo = await github_request(client, "POST", "https://api.github.com/user/repos", GITHUB_TOKEN, json={
            "name": repo_name, "description": "BRUZ Bot Builder orqali yaratilgan Telegram bot",
            "private": False, "auto_init": False
        })
        full_name = repo["full_name"]
        for filename, content in project["files"]:
            encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
            await github_request(client, "PUT", f"https://api.github.com/repos/{full_name}/contents/{filename}", GITHUB_TOKEN, json={
                "message": f"Add {filename}", "content": encoded
            })
    return repo


async def create_render_service(repo_url, repo_name, telegram_token):
    if not RENDER_API_KEY:
        raise RuntimeError("RENDER_API_KEY sozlanmagan.")
    headers = {"Authorization": f"Bearer {RENDER_API_KEY}", "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=45) as client:
        owner_id = RENDER_OWNER_ID
        if not owner_id:
            owners_response = await client.get("https://api.render.com/v1/owners", headers=headers, params={"limit": 10})
            owners_response.raise_for_status()
            owners = owners_response.json()
            if not owners:
                raise RuntimeError("Render workspace topilmadi.")
            first = owners[0].get("owner", owners[0])
            owner_id = first.get("id")
        if not owner_id:
            raise RuntimeError("RENDER_OWNER_ID aniqlanmadi.")
        payload = {
            "type": "web_service",
            "name": repo_name[:50],
            "ownerId": owner_id,
            "repo": repo_url,
            "branch": "main",
            "autoDeploy": "yes",
            "autoDeployTrigger": "commit",
            "envVars": [{"key": "TELEGRAM_BOT_TOKEN", "value": telegram_token}],
            "serviceDetails": {
                "runtime": "python",
                "plan": "free",
                "region": "oregon",
                "envSpecificDetails": {
                    "buildCommand": "pip install -r requirements.txt",
                    "startCommand": "python bot.py"
                }
            }
        }
        response = await client.post("https://api.render.com/v1/services", headers=headers, json=payload)
        if response.is_error:
            raise RuntimeError(f"Render xatosi ({response.status_code}): {response.text[:300]}")
        result = response.json()
        service = result.get("service", result)
        details = service.get("serviceDetails", {})
        url = details.get("url") or service.get("url")
        if not url and service.get("slug"):
            url = f"https://{service['slug']}.onrender.com"
        return {"service_id": service.get("id"), "url": url, "deploy": result.get("deploy", {})}


async def deploy_project(update, context, token):
    project = context.user_data.get("pending_project")
    if not project:
        await update.effective_message.reply_text("Avval bot loyihasini yarating: /create")
        return
    # Delete the message immediately. The token is used only in this function and is never persisted.
    try:
        await update.effective_message.delete()
    except Exception:
        log.warning("Token xabarini o‘chirish imkoni bo‘lmadi.")
    status = await context.bot.send_message(update.effective_chat.id, "🔐 Token tekshirilmoqda...")
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            bot_info = await validate_telegram_token(client, token)
        await status.edit_text("✅ Token tasdiqlandi. GitHub loyihasi yaratilmoqda...")
        repo = await publish_to_github(project, bot_info.get("username", "bot"), update.effective_user.id)
        await status.edit_text("✅ Kod GitHub’ga joylandi. Render xizmati ishga tushirilmoqda...")
        service = await create_render_service(repo["html_url"], repo["name"], token)
        saved = context.bot_data.setdefault("saved_bots", {}).setdefault(str(update.effective_user.id), [])
        saved.append({
            "name": str(project.get("project_name", "Bot"))[:80],
            "summary": str(project.get("summary", ""))[:120],
            "repo": repo["html_url"],
            "url": service.get("url") or "Render deploy boshlandi"
        })
        del saved[:-20]
        text = "🚀 GitHub loyihasi yaratildi: " + repo["html_url"]
        if service.get("url"):
            text += "\nRender: " + service["url"]
        text += "\n\nRender deploy jarayoni boshlandi. Bir necha daqiqa kuting. Bot tokeni chat xabaridan o‘chirildi."
        await status.edit_text(text, disable_web_page_preview=True)
    except httpx.HTTPStatusError as exc:
        log.exception("Token tekshirish yoki tashqi API xatosi")
        await status.edit_text(f"Xizmat xatosi: HTTP {exc.response.status_code}. Token yoki integratsiya sozlamalarini tekshiring.")
    except Exception as exc:
        log.exception("Avtomatik joylash muvaffaqiyatsiz")
        safe_error = str(exc).replace(token, "[TOKEN]").replace(GITHUB_TOKEN, "[GITHUB_KEY]").replace(RENDER_API_KEY, "[RENDER_KEY]")
        await status.edit_text("Joylash amalga oshmadi: " + safe_error[:500])
    finally:
        context.user_data.pop("pending_project", None)
        context.user_data.pop("waiting_token", None)


async def token_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    token = (update.effective_message.text or "").strip()
    if len(token) > 200 or not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_-]{20,}", token):
        try:
            await update.effective_message.delete()
        except Exception:
            pass
        await update.effective_chat.send_message("Token formati noto‘g‘ri. @BotFather bergan tokenni qayta yuboring.")
        return
    await deploy_project(update, context, token)


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        project = await make_project(context.user_data.get("kind", "other"), context.user_data.get("experience", "no"), description)
        filename = re.sub(r"[^A-Za-z0-9_-]+", "-", str(project.get("project_name", "telegram-bot"))).strip("-")[:40] or "telegram-bot"
        saved_bots = context.bot_data.setdefault("saved_bots", {}).setdefault(str(update.effective_user.id), [])
        saved_bots.append({"name": str(project.get("project_name", "Bot loyihasi"))[:80], "summary": str(project.get("summary", ""))[:180]})
        del saved_bots[:-20]
        context.user_data["pending_project"] = {
            "project_name": str(project.get("project_name", "Bot loyihasi")),
            "summary": str(project.get("summary", "")),
            "files": project["files"]
        }
        context.user_data["waiting_token"] = True
        await update.effective_message.reply_document(document=zip_project(project), filename=filename + ".zip", caption="✅ " + str(project.get("project_name", "Bot loyihasi")) + " kodi tayyor. Endi bot tokenini yuboring. Xabar darhol o‘chiriladi va token faqat deploy uchun ishlatiladi.")
        await status.edit_text("Loyiha tayyor. Avtomatik joylash uchun bot tokenini yuboring. Bekor qilish: /cancel")
    except httpx.HTTPStatusError as exc:
        log.exception("Gemini HTTP xatosi")
        await status.edit_text("AI xizmatida xatolik: HTTP " + str(exc.response.status_code) + ". API kaliti va modelni tekshiring.")
    except Exception:
        log.exception("Loyiha yaratilmadi")
        await status.edit_text("Loyiha yaratishda xatolik. Sozlamalarni tekshirib, qayta urinib ko‘ring.")
    finally:
        context.user_data.clear()

def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN kiritilmagan.")
    persistence = PicklePersistence(filepath="bot_builder_data.pkl")
    app = Application.builder().token(TOKEN).persistence(persistence).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("create", create))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message))
    log.info("BRUZ Bot Builder ishga tushdi")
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
