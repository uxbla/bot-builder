(() => {
  "use strict";
  const tg = window.Telegram && window.Telegram.WebApp;
  if (tg) {
    tg.ready();
    tg.expand();
    
  }
  const view = document.getElementById("view");
  const avatar = document.getElementById("profile-avatar");
  if (!view || !avatar) return;
  const user = tg && tg.initDataUnsafe ? tg.initDataUnsafe.user : null;
  const themeButton = document.getElementById("theme-toggle");
  const savedTheme = (() => { try { return localStorage.getItem("xenomaker-theme"); } catch (_) { return null; } })();
  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    if (themeButton) { themeButton.textContent = theme === "dark" ? "☀" : "◐"; themeButton.setAttribute("aria-label", theme === "dark" ? "Yorug‘ rejim" : "Tungi rejim"); }
    try { localStorage.setItem("xenomaker-theme", theme); } catch (_) {}
    if (tg && tg.setHeaderColor) tg.setHeaderColor(theme === "dark" ? "#101114" : "#ffffff");
    if (tg && tg.setBackgroundColor) tg.setBackgroundColor(theme === "dark" ? "#101114" : "#ffffff");
  }
  applyTheme(savedTheme === "dark" ? "dark" : "light");
  if (themeButton) themeButton.addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  if (user && user.first_name) avatar.textContent = user.first_name.slice(0, 1).toUpperCase();

  const templates = [
    ["Savol-javob bot","FAQ va tezkor javoblar","▤"],
    ["Onlayn do‘kon bot","Katalog, savat va buyurtmalar","▣"],
    ["Test va viktorina","Savollar, ball va natijalar","✎"],
    ["Ro‘yxatdan o‘tish","Ariza va foydalanuvchi ma’lumotlari","⌑"],
    ["Fikr-mulohaza bot","Taklif va murojaatlarni qabul qilish","♡"],
    ["Kanal boshqaruv","Post tayyorlash va yuborish","▥"],
    ["Eslatma bot","Belgilangan vaqtda eslatmalar","◷"],
    ["Tarjimon bot","Matnlarni tarjima qilish","文"],
    ["Vazifalar ro‘yxati","Vazifalarni boshqarish","☷"],
    ["AI suhbat bot","Gemini bilan suhbat","✳"]
  ];

  const icons = {
    plus:'<path d="M24 8v32M8 24h32" />',
    sparkle:'<path d="M24 4c3 11 9 17 20 20-11 3-17 9-20 20C21 33 15 27 4 24 15 21 21 15 24 4Z" fill="currentColor" stroke="none"/>',
    grid:'<rect x="6" y="6" width="15" height="15" rx="3"/><rect x="27" y="6" width="15" height="15" rx="3"/><rect x="6" y="27" width="15" height="15" rx="3"/><rect x="27" y="27" width="15" height="15" rx="3"/>',
    folder:'<path d="M5 13a4 4 0 0 1 4-4h11l5 6h14a4 4 0 0 1 4 4v16a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4Z" fill="currentColor" stroke="none"/>',
    bolt:'<path d="M27 4 9 26h13l-2 18 19-25H26Z" fill="currentColor" stroke="none"/>',
    gear:'<path d="M20 5h8l2 5 5 2 5-2 4 7-3 4v6l3 4-4 7-5-2-5 2-2 5h-8l-2-5-5-2-5 2-4-7 3-4v-6l-3-4 4-7 5 2 5-2Z"/><circle cx="24" cy="24" r="7"/>',
    chart:'<rect x="6" y="26" width="8" height="16" rx="2" fill="currentColor" stroke="none"/><rect x="20" y="16" width="8" height="26" rx="2" fill="currentColor" stroke="none"/><rect x="34" y="6" width="8" height="36" rx="2" fill="currentColor" stroke="none"/>',
    crown:'<path d="m5 14 10 8 9-15 9 15 10-8-4 25H9Z" fill="currentColor" stroke="none"/><path d="M10 43h28"/>',
    help:'<circle cx="24" cy="24" r="19"/><path d="M18 19a6 6 0 1 1 10 4c-4 3-4 4-4 7M24 36v.5"/>',
    share:'<path d="m15 24 18-12M15 24l18 12"/><circle cx="11" cy="24" r="6" fill="currentColor"/><circle cx="36" cy="8" r="6" fill="currentColor"/><circle cx="36" cy="40" r="6" fill="currentColor"/>',
    bell:'<path d="M8 34c4-5 4-9 4-16a12 12 0 0 1 24 0c0 7 0 11 4 16Z" fill="currentColor" stroke="none"/><path d="M19 40a5 5 0 0 0 10 0"/>',
    logout:'<path d="M25 7H10a4 4 0 0 0-4 4v26a4 4 0 0 0 4 4h15M22 24h21m-9-9 9 9-9 9"/>'
  };
  const icon = name => '<span class="quick-icon"><svg viewBox="0 0 48 48" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round">'+(icons[name] || icons.grid)+'</svg></span>';
  const escapeHtml = value => String(value).replace(/[&<>"']/g, char => ({
    "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
  }[char]));

  const API = "https://bot-builder-28lg.onrender.com/api";
  async function api(path, options = {}) {
    if (!tg || !tg.initData) throw new Error("XenoMaker’ni Telegram ichidagi Ilovani ochish tugmasi yoki asosiy ilova havolasi orqali oching.");
    const response = await fetch(API + path, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": tg.initData,
        ...(options.headers || {})
      }
    });
    if (!response.ok) {
      let message = "Serverda xatolik yuz berdi.";
      try { message = (await response.json()).message || await response.text(); } catch (_) {}
      throw new Error(message);
    }
    return response;
  }
  async function loadBotChoices(selectId) {
    const select = document.getElementById(selectId);
    if (!select) return;
    try {
      const data = await (await api("/bots")).json();
      select.innerHTML = '<option value="">Bot tanlanmagan</option>' + data.bots.map(b => '<option value="'+escapeHtml(b.id)+'">'+escapeHtml(b.name)+' (@'+escapeHtml(b.username)+')</option>').join("");
    } catch (error) { select.innerHTML = '<option value="">Botlar yuklanmadi</option>'; }
  }
  async function saveConnectedBot(button) {
    const field = document.getElementById("connect-bot-token");
    const token = field ? field.value.trim() : "";
    if (!token) { alert("BotFather bergan API tokenni kiriting."); return; }
    button.disabled = true; button.textContent = "Token tekshirilmoqda…";
    try {
      const response = await api("/bots", {method:"POST", body:JSON.stringify({token})});
      const result = await response.json();
      if (field) field.value = "";
      alert("Ulandi: "+result.bot.name+" (@"+result.bot.username+")");
      await loadBotChoices("project-bot-id");
    } catch (error) { alert(error.message); }
    finally { button.disabled = false; button.textContent = "Botni xavfsiz ulash"; }
  }
  async function createProject(description, templateIndex, botId) {
    const response = await api("/create", {
      method: "POST",
      body: JSON.stringify({description, ...(templateIndex === undefined ? {} : {templateIndex}), ...(botId ? {botId} : {})})
    });
    return response.json();
  }
  function showResult(project, actionLabel = "Loyiha tayyor") {
    view.innerHTML = pageHeader(actionLabel, "Loyiha saqlandi. Endi uni Telegram bot sifatida ishga tushirishingiz mumkin.") +
      '<div class="empty-card"><div class="empty-icon">✓</div><b>'+escapeHtml(project.name)+'</b><p>'+escapeHtml(project.summary || "Loyiha tayyor.")+'</p><button class="primary" data-launch-page="'+project.index+'">Botni ishga tushirish →</button><button class="back" data-page="bots">Mening botlarimga o‘tish</button></div>';
  }
  async function launchPage(index) {
    const data = await (await api("/projects")).json();
    const project = data.projects.find(p => Number(p.index) === Number(index));
    view.innerHTML = pageHeader("Botni ishga tushirish", "Bot tokenini shu yerga kiriting. U kodga yoki GitHub repositoryga yozilmaydi.") +
      '<div class="form-card"><label for="deploy-bot-id">Avval ulangan bot</label><select id="deploy-bot-id"><option value="">Saqlangan botni tanlang</option></select><label for="deploy-token">Yoki yangi Bot API tokeni</label><input id="deploy-token" type="password" autocomplete="off" placeholder="BotFather tokeni"><button class="primary" data-deploy="'+index+'">Botni ishga tushirish</button></div>';
    loadBotChoices("deploy-bot-id");
  }
  async function loadBots() {
    try {
      const data = await (await api("/projects")).json();
      if (!data.projects.length) {
        view.innerHTML = pageHeader("Mening botlarim","Yaratilgan loyihalaringiz shu yerda saqlanadi.") +
          '<div class="empty-card"><div class="empty-icon">▰</div><b>Hozircha loyihalar yo‘q</b><p>Birinchi botingizni yarating. U shu bo‘limda paydo bo‘ladi.</p><button class="primary" data-go="create">Bot yaratish</button></div>';
        return;
      }
      view.innerHTML = pageHeader("Mening botlarim","Loyihalar shu hisobda saqlanadi.") +
        '<div class="project-list">'+data.projects.map(p=>'<div class="list-card"><span class="list-icon">⌘</span><span><b>'+escapeHtml(p.name)+'</b><small>'+escapeHtml(p.summary)+'</small></span><button class="primary" data-launch-page="'+p.index+'">Ochish</button></div>').join("")+'</div>';
    } catch (error) {
      view.innerHTML = pageHeader("Mening botlarim","") + '<div class="empty-card"><b>'+escapeHtml(error.message)+'</b></div>';
    }
  }
  async function downloadProject(index) {
    try {
      const response = await api("/download/" + encodeURIComponent(index));
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "xenomaker-bot.zip";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) { alert(error.message); }
  }
  async function loadAIProjects() {
    const select = document.getElementById("ai-project-index");
    if (!select) return;
    try {
      const data = await (await api("/projects")).json();
      select.innerHTML = data.projects.length
        ? data.projects.map(p=>'<option value="'+p.index+'">'+escapeHtml(p.name)+'</option>').join("")
        : '<option value="">Avval bot yarating</option>';
    } catch (error) { select.innerHTML = '<option value="">'+escapeHtml(error.message)+'</option>'; }
  }

  function home() {
    const cards = [
      ["plus","Bot yaratish","create"],["folder","Mening botlarim","bots"],
      ["grid","Shablonlar","templates"],["sparkle","AI ustaxona","ai"],
      ["gear","Integratsiyalar","settings"],["help","Qo‘llanma","guide"]
    ];
    view.innerHTML =
      '<section class="hero"><div class="hero-copy"><span class="eyebrow"><i></i> YOUR BOT WORKSPACE</span><h1>Fikringizni<br><em>ishga tushiring.</em></h1><p>Telegram bot yaratish, sozlash va boshqarish uchun yagona ish maydoni.</p><button class="primary hero-button" data-go="create">Bot yaratishni boshlash <span>↗</span></button></div><div class="hero-art" aria-hidden="true"><div class="art-orbit orbit-a"></div><div class="art-orbit orbit-b"></div><div class="art-tile">X</div><span class="art-dot dot-a"></span><span class="art-dot dot-b"></span><span class="art-line"></span></div><div class="hero-foot"><span>01</span><span>CREATE · CONNECT · LAUNCH</span></div></section>' +
      '<section class="dashboard-section"><div class="section-heading"><div><span class="eyebrow">WORKSPACE</span><h2>Ish maydoni</h2></div><span class="section-note">HAMMASI BIR JOYDA</span></div>' +
      '<div class="quick-grid function-grid">' + cards.map(([name,label,page]) => {
        const attr = page === "create" ? 'data-go="create"' :
          ["ai","templates","bots","guide"].includes(page) ? 'data-page="'+page+'"' :
          'data-extra="'+page+'"';
        return '<button class="quick-card" '+attr+'>'+icon(name)+'<b>'+label+'</b><small>Bo‘limni ochish</small><span class="card-arrow">↗</span></button>';
      }).join("") + '</div></section>' +
      '<section class="security-strip"><span class="security-mark">✓</span><div><b>Hisobingiz himoyalangan</b><p>Bot tokenlarini faqat xavfsiz ulash oynasiga kiriting.</p></div><span class="security-arrow">↗</span></section>' +
      '<footer class="app-footer"><span>XENOMAKER STUDIO</span><span>BUILD SOMETHING USEFUL.</span></footer>';
  }

  function pageHeader(title, subtitle) {
    return '<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">'+title+'</h1>' +
      (subtitle ? '<p class="page-sub">'+subtitle+'</p>' : '');
  }
  const templateArts = [
    '<path d="M8 10h32v22H20l-10 8v-8H8z"/><path d="M15 18h18M15 25h12"/>',
    '<path d="M7 19 24 8l17 11v22H7z"/><path d="M17 41V27h14v14M17 22h14"/>',
    '<rect x="10" y="6" width="28" height="36" rx="4"/><path d="m17 24 5 5 10-11M17 13h14"/>',
    '<rect x="7" y="9" width="34" height="30" rx="5"/><circle cx="18" cy="21" r="5"/><path d="M11 33c2-6 12-6 14 0M29 19h7M29 26h7M29 33h5"/>',
    '<path d="M24 40S7 30 7 18a9 9 0 0 1 17-4 9 9 0 0 1 17 4c0 12-17 22-17 22Z"/><path d="M15 24h18"/>',
    '<path d="M7 19h8l17-8v26l-17-8H7z"/><path d="M15 29 19 41h8l-5-10M37 18l5-5M38 25h6M37 32l5 5"/>',
    '<circle cx="24" cy="24" r="17"/><path d="M24 13v12l8 5M17 5h14"/>',
    '<rect x="7" y="8" width="34" height="32" rx="5"/><path d="M15 17h8M15 25h18M15 33h12M31 14l4 4-4 4"/>',
    '<rect x="9" y="7" width="30" height="34" rx="4"/><path d="m15 18 3 3 5-6M27 18h6m-18 10 3 3 5-6m3 3h6"/>',
    '<circle cx="24" cy="24" r="5"/><circle cx="9" cy="10" r="3"/><circle cx="39" cy="10" r="3"/><circle cx="9" cy="38" r="3"/><circle cx="39" cy="38" r="3"/><path d="m12 12 8 8m16-8-8 8m-16 16 8-8m16 8-8-8M24 4v15m0 10v15"/>'
  ];
  function templateArt(index) {
    return '<div class="template-art"><svg viewBox="0 0 48 48" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'+templateArts[index]+'</svg></div>';
  }
  function templatesPage() {
    view.innerHTML = pageHeader("Tayyor shablonlar","Kerakli loyihani tanlang. Har bir shablon o‘z funksiyasiga mos tasvir bilan.") +
      '<div class="template-grid">' + templates.map((item,index) =>
        '<button class="template-card" data-template="'+index+'">'+templateArt(index)+
        '<span class="template-card-copy"><b>'+item[0]+'</b><small>'+item[1]+'</small><span class="template-open">Shablonni tanlash <i>→</i></span></span></button>'
      ).join("") + '</div>';
  }
  function botsPage() {
    view.innerHTML = pageHeader("Mening botlarim","Yuklanmoqda...");
    loadBots();
  }
  function aiPage() {
    view.innerHTML = pageHeader("AI ustaxona","Loyihani tanlang va o‘zgartirish talabini yozing.") +
      '<div class="form-card"><label for="ai-project-index">Loyiha</label><select id="ai-project-index"></select><label for="ai-request" style="margin-top:14px">AI uchun topshiriq</label><textarea id="ai-request" rows="4" placeholder="Masalan: botga statistika va admin panel qo‘sh..."></textarea><button class="primary" data-action="ai">AI bilan yaxshilash →</button></div>';
    loadAIProjects();
  }
  function guidePage() {
    view.innerHTML = pageHeader("Qanday ishlaydi?","XenoMaker bilan bot yaratish uch bosqichdan iborat.") +
      '<div class="list-card"><span class="list-icon">01</span><span><b>G‘oyani tanlang</b><small>Yangi loyiha yoki tayyor shablon.</small></span></div>' +
      '<div class="list-card"><span class="list-icon">02</span><span><b>Talablarni yozing</b><small>Bot nima ish bajarishini tushuntiring.</small></span></div>' +
      '<div class="list-card"><span class="list-icon">03</span><span><b>Botni ishga tushiring</b><small>Tokenni kiriting va Render’da deploy qiling.</small></span></div>';
  }
  const botTypes = [
    {id:"music",name:"Musiqa bot",desc:"Musiqa qidirish, audio yuborish va kutubxona",icon:"♫",features:["Musiqa qidirish","Audio fayl yuborish","Sevimlilar ro‘yxati"]},
    {id:"movie",name:"Kino bot",desc:"Kino katalogi, qidiruv va tavsiflar",icon:"▣",features:["Kino katalogi","Janr bo‘yicha qidiruv","Kino haqida ma’lumot"]},
    {id:"friends",name:"Do‘st topish bot",desc:"Qiziqishlar asosida xavfsiz do‘stlar hamjamiyati",icon:"◎",features:["Qiziqishlar anketasi","Mos guruhlarni topish","Shikoyat va bloklash"]},
    {id:"shop",name:"Do‘kon bot",desc:"Mahsulotlar katalogi va buyurtmalar",icon:"⌂",features:["Mahsulot katalogi","Savat va buyurtma","Buyurtma holati"]}
  ];
  let selectedBotType = null;
  function createPage() {
    selectedBotType = null;
    view.innerHTML = pageHeader("Bot turini tanlang","Kerakli yo‘nalishni tanlang. Keyingi bosqichda bot imkoniyatlarini ko‘rasiz.") +
      '<div class="builder-type-grid">' + botTypes.map(t =>
        '<button class="builder-type-card" data-bot-type="'+t.id+'"><span class="builder-type-icon">'+t.icon+'</span><b>'+t.name+'</b><small>'+t.desc+'</small><span class="builder-type-arrow">→</span></button>'
      ).join("") + '</div>' +
      '<div class="notice"><span class="notice-dot"></span><div><b>Bitta boshqaruv paneli</b><p>Yaratilgan botlaringizni shu ilovadan boshqarishingiz mumkin.</p></div></div>';
  }
  function botTypePage(type) {
    const item = botTypes.find(t=>t.id===type);
    if (!item) return createPage();
    selectedBotType = type;
    view.innerHTML = pageHeader(item.name,item.desc) +
      '<div class="builder-detail-hero"><span class="builder-type-icon">'+item.icon+'</span><div><b>Asosiy imkoniyatlar</b><small>Tanlangan bot turi uchun boshlang‘ich to‘plam</small></div></div>' +
      '<div class="builder-feature-list">'+item.features.map((f,i)=>'<div class="builder-feature"><span>0'+(i+1)+'</span><b>'+f+'</b><i>✓</i></div>').join("")+'</div>' +
      '<div class="builder-action-stack"><button class="primary" data-create-mode="new">Yangi bot yaratish <span>→</span></button><button class="secondary-action" data-create-mode="token">Token orqali ulash</button><button class="secondary-action" data-create-mode="sample">Namunani ko‘rish</button><button class="back" data-go="create">← Boshqa tur</button></div>';
  }
  function botCreateMode(mode) {
    if (mode === "sample") {
      const item = botTypes.find(t=>t.id===selectedBotType);
      view.innerHTML = pageHeader("Namuna: "+item.name,"Bu demo ko‘rinish. Haqiqiy ma’lumotlar bot ulangandan keyin chiqadi.") +
        '<div class="sample-chat"><div class="sample-top"><span class="sample-avatar">'+item.icon+'</span><div><b>'+item.name+'</b><small>Bot namunasi</small></div><span class="sample-online">●</span></div><div class="sample-message">Assalomu alaykum! Men '+item.name+'. Quyidagi menyudan kerakli bo‘limni tanlang.</div><div class="sample-buttons">'+item.features.map(f=>'<span>'+f+'</span>').join("")+'</div></div><button class="primary full-action" data-create-mode="new">Shu turdagi botni yaratish →</button><button class="back" data-bot-type="'+selectedBotType+'">← Orqaga</button>';
      return;
    }
    if (mode === "token") {
      view.innerHTML = pageHeader("Bot tokenini ulash","BotFather bergan tokenni xavfsiz ulash oynasiga kiriting.") +
        '<div class="form-card"><label for="connect-bot-token">Telegram Bot API tokeni</label><input id="connect-bot-token" type="password" autocomplete="off" placeholder="Tokenni kiriting"><button class="primary" data-action="connect-bot">Botni ulash →</button><p class="field-hint">Token chatga yuborilmaydi. Uni hech kimga ko‘rsatmang.</p></div>';
      return;
    }
    const item = botTypes.find(t=>t.id===selectedBotType);
    const idea = item.name+" yaratish. Kerakli funksiyalar: "+item.features.join(", ")+".";
    view.innerHTML = pageHeader("Botni sozlash",item.name+" uchun loyiha tayyorlang.") +
      '<div class="form-card"><label for="project-bot-id">Ulangan Telegram bot (ixtiyoriy)</label><select id="project-bot-id"><option value="">Hozircha tanlanmagan</option></select><label for="bot-idea">Qo‘shimcha talablar</label><textarea id="bot-idea" rows="5" placeholder="Bot nomi, menyulari va kerakli funksiyalar...">'+idea+'</textarea><button class="primary" data-action="create">Loyihani yaratish →</button></div><button class="back" data-bot-type="'+selectedBotType+'">← Orqaga</button>';
    loadBotChoices("project-bot-id");
  }
  function templateCreatePage(index) {
    const item = templates[index];
    view.innerHTML = pageHeader(item[0], item[1]) +
      '<div class="form-card"><label for="project-bot-id">Ulangan Telegram bot</label><select id="project-bot-id"><option value="">Bot tanlanmagan</option></select><label for="template-extra">Qo‘shimcha talablar (ixtiyoriy)</label><textarea id="template-extra" rows="5" placeholder="Dizayn, admin panel yoki boshqa kerakli funksiyalar..."></textarea><button class="primary" data-template-create="'+index+'">Shu shablondan bot yaratish →</button></div>';
    loadBotChoices("project-bot-id");
  }
  async function extraPage(key) {
    const names = {automation:"Avtomatlashtirish",settings:"Integratsiyalar",stats:"Statistika",premium:"Premium",share:"Ulashish",notifications:"Bildirishnomalar",logout:"Chiqish"};
    if (key === "settings") {
      view.innerHTML = pageHeader("Xizmatlarni ulash","Google va GitHub akkauntlaringizni xavfsiz bog‘lang.") +
        '<div class="integration-list"><div class="integration-card"><b>Google</b><small>Google hisobini tasdiqlash</small><span data-status="google">Tekshirilmoqda…</span><button class="primary" data-oauth="google">Google’ni ulash</button></div><div class="integration-card"><b>GitHub</b><small>GitHub hisobini bog‘lash</small><span data-status="github">Tekshirilmoqda…</span><button class="primary" data-oauth="github">GitHub’ni ulash</button></div><div class="integration-card"><b>Render</b><small>Deploy API kaliti</small><span data-status="render">Tekshirilmoqda…</span></div><div class="integration-card"><b>cron-job.org</b><small>Rejali vazifalar API kaliti</small><span data-status="cron">Tekshirilmoqda…</span></div></div>' +
        '<div class="notice"><span class="notice-dot"></span><div><b>Himoyalangan ulanish</b><p>OAuth ruxsati provayder sahifasida beriladi. Maxfiy kalitlar serverda saqlanadi.</p></div></div>';
      try {
        const data = await (await api("/integrations")).json();
        Object.entries(data.integrations || {}).forEach(([name, ready]) => {
          const node = view.querySelector('[data-status="'+name+'"]');
          if (node) node.textContent = data.linked && data.linked[name] ? "Akkaunt ulangan" : (ready ? "Server sozlamasi mavjud" : "Sozlanmagan");
          if (node) node.classList.toggle("configured", !!(data.linked && data.linked[name]));
        });
        view.querySelectorAll("[data-oauth]").forEach(button => {
          const provider = button.dataset.oauth;
          if (!data.integrations || !data.integrations[provider]) { button.disabled = true; button.textContent = "OAuth sozlanmagan"; }
          else if (data.linked && data.linked[provider]) button.textContent = "Qayta ulash";
        });
      } catch (error) {
        view.querySelectorAll("[data-status]").forEach(node => node.textContent = "Holatni tekshirib bo‘lmadi");
      }
      return;
    }
    view.innerHTML = pageHeader(names[key] || "Bo‘lim","") +
      '<div class="empty-card"><div class="empty-icon">○</div><b>Bu bo‘lim tayyorlanmoqda</b><p>Funksiya keyingi yangilanishda ishga tushadi.</p></div>';
  }
  function profilePage() {
    const first = user && user.first_name ? escapeHtml(user.first_name) : "Telegram foydalanuvchisi";
    const uname = user && user.username ? "@"+escapeHtml(user.username) : "Telegram orqali ulangan";
    view.innerHTML = pageHeader("Profil","") +
      '<div class="list-card"><span class="list-icon">◎</span><span><b>'+first+'</b><small>'+uname+'</small></span></div>';
  }
  function setPage(page) {
    document.querySelectorAll(".tab").forEach(button => button.classList.toggle("active", button.dataset.page === page));
    if (page === "home") home();
    else if (page === "templates") templatesPage();
    else if (page === "bots") botsPage();
    else if (page === "ai") aiPage();
    else if (page === "guide") guidePage();
    else if (page === "profile") profilePage();
  }

  function connectPage(account) {
    const name = account && account.first_name ? escapeHtml(account.first_name) : "Telegram foydalanuvchisi";
    const username = account && account.username ? "@"+escapeHtml(account.username) : "Telegram akkaunti";
    view.innerHTML = '<section class="hero"><div class="eyebrow">XENOMAKER ACCOUNT</div><h1>Akkauntingizni<br><em>ulang.</em></h1><p>Loyihalaringizni saqlash va boshqarish uchun Telegram akkauntingizni tasdiqlang.</p></section>' +
      '<div class="list-card"><span class="list-icon">◎</span><span><b>'+name+'</b><small>'+username+'</small></span><span class="notice-dot"></span></div>' +
      '<div class="form-card"><b>Ruxsat berish</b><p>Telegram akkauntingiz XenoMaker hisobiga bog‘lanadi. Profilingiz va loyihalaringiz shu akkaunt bilan saqlanadi.</p><button class="primary wide" data-connect-account>Akkauntni ulash →</button></div>';
    document.querySelectorAll(".tab").forEach(button => button.classList.remove("active"));
  }
  async function boot() {
    if (!tg || !tg.initData) {
      view.innerHTML = pageHeader("Telegram orqali kiring","XenoMaker akkauntni xavfsiz aniqlashi uchun ilovani Telegram ichidan oching.");
      document.querySelectorAll(".tab").forEach(button => button.classList.remove("active"));
      return;
    }
    try {
      const account = await (await api("/me")).json();
      const key = "xenomaker-account-" + account.id;
      let connected = false;
      try { connected = localStorage.getItem(key) === "connected"; } catch (_) {}
      if (connected) home();
      else connectPage(account);
    } catch (error) {
      view.innerHTML = pageHeader("Ulanishda xatolik",escapeHtml(error.message)) +
        '<div class="empty-card"><button class="primary" data-retry-account>Qayta urinish</button></div>';
    }
  }

  document.addEventListener("click", async event => {
    const target = event.target.closest("button");
    if (!target) return;
    if (target.hasAttribute("data-connect-account")) {
      if (!tg || !tg.initData || !user || !user.id) { alert("Telegram akkaunti aniqlanmadi. Ilovani Telegram ichidan qayta oching."); return; }
      try { localStorage.setItem("xenomaker-account-" + user.id, "connected"); } catch (_) {}
      home();
      return;
    }
    if (target.hasAttribute("data-retry-account")) { await boot(); return; }
    if (target.dataset.page) { setPage(target.dataset.page); return; }
    if (target.dataset.oauth) {
      const provider = target.dataset.oauth;
      target.disabled = true; target.textContent = "Ulanmoqda…";
      try {
        const response = await api("/oauth/" + provider + "/start");
        const data = await response.json();
        if (!data.authorization_url) throw new Error("OAuth manzili olinmadi.");
        if (tg && tg.openLink) tg.openLink(data.authorization_url);
        else window.location.href = data.authorization_url;
      } catch (error) { alert(error.message); target.disabled = false; target.textContent = provider === "google" ? "Google’ni ulash" : "GitHub’ni ulash"; }
      return;
    }
    if (target.dataset.extra) { extraPage(target.dataset.extra); return; }
    if (target.dataset.go === "create") { createPage(); document.querySelectorAll(".tab").forEach(button => button.classList.remove("active")); return; }
    if (target.dataset.botType) { botTypePage(target.dataset.botType); return; }
    if (target.dataset.createMode) { botCreateMode(target.dataset.createMode); return; }
    if (target.dataset.template !== undefined) {
      const index = Number(target.dataset.template);
      if (templates[index]) templateCreatePage(index);
      return;
    }
    if (target.dataset.action === "connect-bot") { await saveConnectedBot(target); return; }
    if (target.dataset.launchPage !== undefined) { try { await launchPage(target.dataset.launchPage); } catch (error) { alert(error.message); } return; }
    if (target.dataset.deploy !== undefined) {
      const index = target.dataset.deploy;
      const tokenField = document.getElementById("deploy-token");
      const botSelect = document.getElementById("deploy-bot-id");
      const token = tokenField ? tokenField.value.trim() : "";
      const botId = botSelect ? botSelect.value : "";
      if (!token && !botId) { alert("Saqlangan botni tanlang yoki token kiriting."); return; }
      target.disabled = true; target.textContent = "GitHub va Render’ga uzatilmoqda…";
      try {
        const response = await api("/deploy/" + encodeURIComponent(index), {method:"POST", body:JSON.stringify({token, botId})});
        const result = await response.json();
        view.innerHTML = pageHeader("Deploy boshlandi", "Bot Render’da tayyorlanmoqda.") +
          '<div class="empty-card"><b>Bot serverga yuborildi</b><p>'+(result.url ? '<a href="'+escapeHtml(result.url)+'" target="_blank" rel="noopener">Bot serverini ochish</a>' : 'Render deploy holatini tekshiring.')+'</p><button class="back" data-page="bots">Mening botlarim</button></div>';
      } catch (error) { alert(error.message); target.disabled = false; target.textContent = "Botni ishga tushirish"; }
      return;
    }
    if (target.dataset.action === "create") {
      const field = document.getElementById("bot-idea");
      const description = field ? field.value.trim() : "";
      const botSelect = document.getElementById("project-bot-id");
      const botId = botSelect ? botSelect.value : "";
      if (description.length < 12) { alert("Bot vazifasini kamida 12 belgida yozing."); return; }
      const button = target;
      button.disabled = true; button.textContent = "AI loyiha tayyorlayapti...";
      try { const result = await createProject(description, undefined, botId); showResult(result.project); }
      catch (error) { alert(error.message); button.disabled = false; button.textContent = "Loyihani yaratish →"; }
      return;
    }
    if (target.dataset.action === "ai") {
      const field = document.getElementById("ai-request");
      const request = field ? field.value.trim() : "";
      if (request.length < 8) { alert("AI uchun topshiriqni yozing."); return; }
      const projectIndex = document.getElementById("ai-project-index").value;
      const button = target;
      button.disabled = true; button.textContent = "AI ishlayapti...";
      try {
        const response = await api("/ai", {method:"POST", body:JSON.stringify({request, projectIndex})});
        const result = await response.json(); showResult(result.project, "Loyiha yangilandi");
      } catch (error) { alert(error.message); button.disabled = false; button.textContent = "AI bilan yaxshilash →"; }
      return;
    }
    if (target.dataset.templateCreate !== undefined) {
      const index = Number(target.dataset.templateCreate);
      const field = document.getElementById("template-extra");
      const botSelect = document.getElementById("project-bot-id");
      const botId = botSelect ? botSelect.value : "";
      const button = target;
      button.disabled = true; button.textContent = "Shablon tayyorlanmoqda...";
      try {
        const result = await createProject(field ? field.value.trim() : "", index, botId);
        showResult(result.project);
      } catch (error) { alert(error.message); button.disabled = false; button.textContent = "Shu shablondan bot yaratish →"; }
      return;
    }

  });

  document.querySelectorAll(".tab-icon").forEach(node => { node.innerHTML = icon(node.dataset.icon); });
  avatar.addEventListener("click", profilePage);
  boot();
})();