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

  function send(action, extra) {
    if (!tg || !tg.sendData) {
      alert("Bu funksiya Telegram ichida ochilganda ishlaydi.");
      return;
    }
    tg.sendData(JSON.stringify(Object.assign({action:action}, extra || {})));
  }

  function home() {
    const cards = [
      ["plus","Bot yaratish","create"],["sparkle","AI","ai"],
      ["grid","Shablonlar","templates"],["folder","Loyihalar","bots"],
      ["bolt","Avtomatlashtirish","automation"],["gear","Sozlamalar","settings"],
      ["chart","Statistika","stats"],["crown","Premium","premium"],
      ["help","Yordam","guide"],["share","Ulashish","share"],
      ["bell","Bildirishnomalar","notifications"],["logout","Chiqish","logout"]
    ];
    view.innerHTML =
      '<section class="hero"><div class="eyebrow">XENOMAKER STUDIO</div><h1>Bot yaratish<br><em>osonlashdi.</em></h1><p>G‘oyangizni tanlang va Telegram botingizni yarating.</p><button class="primary wide" data-go="create">+ Yangi bot yaratish</button></section>' +
      '<div class="section-head"><h2>Barcha funksiyalar</h2><span>12 BO‘LIM</span></div>' +
      '<div class="quick-grid function-grid">' + cards.map(([name,label,page]) => {
        const attr = page === "create" ? 'data-go="create"' :
          ["ai","templates","bots","guide"].includes(page) ? 'data-page="'+page+'"' :
          'data-extra="'+page+'"';
        return '<button class="quick-card" '+attr+'>'+icon(name)+'<b>'+label+'</b></button>';
      }).join("") + '</div>' +
      '<div class="notice"><span class="notice-dot"></span><div><b>Xavfsizlik birinchi o‘rinda</b><p>Bot tokenlari va maxfiy kalitlarni chatga yubormang.</p></div></div>';
  }

  function pageHeader(title, subtitle) {
    return '<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">'+title+'</h1>' +
      (subtitle ? '<p class="page-sub">'+subtitle+'</p>' : '');
  }
  function templatesPage() {
    view.innerHTML = pageHeader("Tayyor shablonlar","Kerakli loyihani tanlang. XenoMaker uni sizning talabingizga moslaydi.") +
      templates.map((item,index) => '<button class="list-card" data-template="'+index+'"><span class="list-icon">'+item[2]+'</span><span><b>'+item[0]+'</b><small>'+item[1]+'</small></span><span class="arrow">›</span></button>').join("");
  }
  function botsPage() {
    view.innerHTML = pageHeader("Mening botlarim","Yaratilgan loyihalaringiz shu yerda boshqariladi.") +
      '<div class="empty-card"><div class="empty-icon">▰</div><b>Loyihalaringiz Telegram botda saqlanadi</b><p>Ro‘yxatni ko‘rish va ZIP fayllarni olish uchun XenoMaker chatiga o‘ting.</p><button class="primary" data-action="bots">Botlarimni ochish</button></div>';
  }
  function aiPage() {
    view.innerHTML = pageHeader("AI ustaxona","Loyihangizga yangi imkoniyat qo‘shing yoki mavjud kodni yaxshilang.") +
      '<div class="form-card"><label for="ai-request">AI uchun topshiriq</label><textarea id="ai-request" rows="4" placeholder="Masalan: botga statistika va admin panel qo‘sh..."></textarea><button class="primary" data-action="ai">AI bilan davom etish →</button></div><div class="notice"><span class="notice-dot"></span><div><b>Avval loyiha yarating</b><p>AI mavjud bot loyihangizni takomillashtiradi.</p></div></div>';
  }
  function guidePage() {
    view.innerHTML = pageHeader("Qanday ishlaydi?","XenoMaker bilan bot yaratish uch bosqichdan iborat.") +
      '<div class="list-card"><span class="list-icon">01</span><span><b>G‘oyani tanlang</b><small>Yangi loyiha yoki tayyor shablon.</small></span></div>' +
      '<div class="list-card"><span class="list-icon">02</span><span><b>Talablarni yozing</b><small>Bot nima ish bajarishini tushuntiring.</small></span></div>' +
      '<div class="list-card"><span class="list-icon">03</span><span><b>ZIP loyihani oling</b><small>AI kodni tayyorlaydi.</small></span></div>';
  }
  function createPage() {
    view.innerHTML = pageHeader("Yangi bot yaratish","Bot vazifasini qisqa va aniq yozing.") +
      '<div class="form-card"><label for="bot-idea">Bot g‘oyasi</label><textarea id="bot-idea" rows="5" placeholder="Masalan: foydalanuvchilar savollariga javob beradigan yordamchi bot..."></textarea><button class="primary" data-action="create">Loyihani yaratish →</button></div>';
  }
  function extraPage(key) {
    const names = {automation:"Avtomatlashtirish",settings:"Sozlamalar",stats:"Statistika",premium:"Premium",share:"Ulashish",notifications:"Bildirishnomalar",logout:"Chiqish"};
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

  document.addEventListener("click", event => {
    const target = event.target.closest("button");
    if (!target) return;
    if (target.dataset.page) { setPage(target.dataset.page); return; }
    if (target.dataset.extra) { extraPage(target.dataset.extra); return; }
    if (target.dataset.go === "create") { createPage(); document.querySelectorAll(".tab").forEach(button => button.classList.remove("active")); return; }
    if (target.dataset.template !== undefined) {
      const index = Number(target.dataset.template);
      send("template", {templateIndex:index, templateName:templates[index] ? templates[index][0] : ""});
      return;
    }
    if (target.dataset.action === "create") {
      const field = document.getElementById("bot-idea");
      const description = field ? field.value.trim() : "";
      if (description.length < 12) { alert("Bot vazifasini kamida 12 belgida yozing."); return; }
      send("create", {description:description});
      return;
    }
    if (target.dataset.action === "ai") {
      const field = document.getElementById("ai-request");
      const request = field ? field.value.trim() : "";
      if (request.length < 8) { alert("AI uchun topshiriqni yozing."); return; }
      send("ai", {request:request});
      return;
    }
    if (target.dataset.action === "bots") send("bots");
  });

  document.querySelectorAll(".tab-icon").forEach(node => { node.innerHTML = icon(node.dataset.icon); });
  avatar.addEventListener("click", profilePage);
  home();
})();