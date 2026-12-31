export default async function handler(req, res) {
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).json({ error: "Faqat POST so‘rovi qabul qilinadi." });
  }

  const apiKey = process.env.GEMINI_KEY;
  if (!apiKey) {
    return res.status(500).json({ error: "GEMINI_KEY sozlanmagan. Vercel → Settings → Environment Variables bo‘limiga Gemini API kalitini kiriting." });
  }

  const { type, prompt } = req.body || {};
  if (typeof prompt !== "string" || prompt.trim().length < 5) {
    return res.status(400).json({ error: "Bot vazifasini batafsilroq yozing." });
  }
  if (prompt.length > 5000) {
    return res.status(400).json({ error: "Topshiriq 5000 belgidan oshmasin." });
  }

  const instruction = [
    "Sen tajribali dasturchi va bot loyihalari arxitektorisan.",
    "Foydalanuvchiga ishlaydigan, xavfsiz va tushunarli bot loyihasini yarat.",
    "Tanlangan tur: " + String(type || "Boshqa tur"),
    "Talab: " + prompt.trim(),
    "Javobni o‘zbek tilida yoz.",
    "Kerakli fayllarni nomi bilan alohida kod bloklarida ber.",
    "Kutubxonalarni o‘rnatish, sozlash va ishga tushirish buyruqlarini ko‘rsat.",
    "Token va maxfiy kalitlarni environment variable orqali o‘qit; ularni kodga joylama.",
    "Xavfli, noqonuniy yoki zarar yetkazuvchi funksiyalarni yaratma.",
    "Faqat kod emas, qisqa arxitektura va ishga tushirish bosqichlarini ham ber."
  ].join("\n");

  try {
    const response = await fetch(
      "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=" + encodeURIComponent(apiKey),
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contents: [{ parts: [{ text: instruction }] }],
          generationConfig: { temperature: 0.35, maxOutputTokens: 8192 }
        })
      }
    );

    const data = await response.json();
    if (!response.ok) {
      const message = data?.error?.message || "Gemini API so‘rovi bajarilmadi.";
      return res.status(response.status >= 400 && response.status < 600 ? response.status : 502).json({ error: message });
    }

    const result = (data.candidates || [])
      .flatMap(candidate => candidate.content?.parts || [])
      .map(part => part.text || "")
      .join("\n")
      .trim();

    if (!result) return res.status(502).json({ error: "AI bo‘sh javob qaytardi. Qayta urinib ko‘ring." });
    return res.status(200).json({ result });
  } catch (error) {
    return res.status(502).json({ error: "AI serveriga ulanib bo‘lmadi. Keyinroq qayta urinib ko‘ring." });
  }
}