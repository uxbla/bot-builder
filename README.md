# BRUZ Bot Builder

O‘zbek tilida ishlaydigan Telegram bot yaratish yordamchisi.

## Imkoniyatlar
- Yordamchi, AI yordamchi, maxsus va boshqa turdagi botlar
- Bot yaratish tajribasini so‘rash
- Foydalanuvchi g‘oyasi asosida Python kod va loyiha fayllarini yaratish
- ZIP arxiv yuborish
- /start, /create, /help va /cancel buyruqlari

## Muhim
Telegram yangi bot tokenini faqat rasmiy @BotFather beradi. BRUZ Bot Builder token yaratmaydi va maxfiy tokenni chatga yuborishni so‘ramaydi. U kod loyihasini yaratadi, lekin kodni avtomatik ishga tushirmaydi.

## Render
1. Repozitoriyani Render'ga ulang va render.yaml orqali Background Worker yarating.
2. Environment bo‘limida TELEGRAM_BOT_TOKEN va GEMINI_KEY qiymatlarini kiriting.
3. GEMINI_MODEL qiymatini gemini-2.5-flash qilib qoldiring.
4. Deploy tugagach, botga /start yuboring.

## Lokal ishga tushirish
Python 3.11+ kerak. requirements.txt kutubxonalarini o‘rnating, TELEGRAM_BOT_TOKEN va GEMINI_KEY muhit o‘zgaruvchilarini belgilang, keyin python bot.py buyrug‘ini bajaring.

Haqiqiy kalitlarni GitHub'ga yuklamang. .env.example faqat namuna.
