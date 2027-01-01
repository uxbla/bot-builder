# XenoMaker Bot Builder

O‘zbek tilidagi Telegram bot yasovchi bot. Interfeys to‘liq Telegram chatida ishlaydi, Mini App yo‘q.

## Texnologiyalar
- Python 3.11+
- aiogram 3.28.2
- SQLite (aiosqlite)
- Telegram Managed Bots API

## Muhim ishlash prinsipi
Foydalanuvchi yangi bot yaratishni tanlaganda Telegram’ning rasmiy Managed Bot oynasi ochiladi. Tasdiqlangan bot tokeni boshqaruvchi bot tomonidan `getManagedBotToken` orqali olinadi va Fernet bilan shifrlangan holda SQLite’da saqlanadi. Yaratilgan botlar XenoMaker markaziy worker’i orqali ishlaydi. Demak, foydalanuvchiga alohida server kerak emas, lekin XenoMaker serveri doimiy ishlashi shart.

## Render sozlamalari
1. Repository'ni Render Background Worker sifatida ulang.
2. `TELEGRAM_BOT_TOKEN` qiymatiga boshqaruvchi bot tokenini kiriting.
3. `FERNET_KEY` uchun quyidagi buyruq bilan kalit yarating va Environment'ga kiriting:
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
4. SQLite ma’lumotlari deploylar orasida saqlanishi uchun Render persistent disk kerak. Disk ulanmagan bepul worker qayta ishga tushganda ma’lumotlar yo‘qolishi mumkin.
5. @BotFather orqali boshqaruvchi botga boshqa botlarni boshqarish ruxsatini yoqing.

## Xususiyatlar
- Bot turi: musiqa, kino, qiziqishlar asosida do‘st topish, do‘kon
- Managed Bot orqali yangi bot ochish
- Token orqali mavjud botni ulash
- Botlar ro‘yxati va statistika
- Xabar tarqatish
- Salomlashish matni
- Majburiy obuna
- Admin ID qo‘shish
- Botni to‘xtatish, yoqish va ro‘yxatdan o‘chirish

## Xavfsizlik
- Bot tokenlari GitHub'ga yozilmaydi; SQLite ichida shifrlanadi.
- Haqiqiy kalitlarni repository'ga joylamang.
- Do‘st topish shabloni romantik tanishuv emas; maxfiylik va bloklash qoidalariga rioya qiling.
- Musiqa va video katalogiga faqat tarqatishga ruxsat berilgan materiallarni joylang.
