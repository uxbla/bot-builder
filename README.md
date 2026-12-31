# BRUZ Bot Builder AI

Foydalanuvchi yozgan topshiriq asosida bot loyihasi kodini yaratadigan web-ilova.

## Texnologiyalar
- HTML, CSS, JavaScript
- Vercel Serverless Function
- Google Gemini API

## Ishga tushirish
1. Repository'ni Vercel'ga ulang.
2. Vercel → Settings → Environment Variables bo‘limida `GEMINI_KEY` nomli o‘zgaruvchi yarating.
3. Google AI Studio'dan olingan API kalitini qiymat sifatida kiriting.
4. Loyihani qayta deploy qiling.

API kalitini hech qachon frontend kodiga yoki GitHub repository'ga joylamang.

## API
`POST /api/generate`

Body:
```json
{
  "type": "Telegram bot (Python)",
  "prompt": "Salomlashuvchi Telegram bot yarat"
}
```

Javob:
```json
{ "result": "AI yaratgan loyiha..." }
```
