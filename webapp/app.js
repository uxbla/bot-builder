(() => {
  const tg = window.Telegram?.WebApp;
  if (tg) { tg.ready(); tg.expand(); tg.setHeaderColor?.("#0b0d12"); tg.setBackgroundColor?.("#0b0d12"); }
  const view = document.getElementById("view");
  const avatar = document.getElementById("profile-avatar");
  const user = tg?.initDataUnsafe?.user;
  if (user) avatar.textContent = (user.first_name || "X").slice(0,1).toUpperCase();
  const templates = [
    ["Savol-javob bot","FAQ va tezkor javoblar","▤"],["Onlayn do‘kon bot","Katalog, savat va buyurtmalar","▣"],
    ["Test va viktorina","Savollar, ball va natijalar","✎"],["Ro‘yxatdan o‘tish","Ariza va foydalanuvchi ma’lumotlari","⌑"],
    ["Fikr-mulohaza bot","Taklif va murojaatlarni qabul qilish","♡"],["Kanal boshqaruv","Post tayyorlash va yuborish","▥"],
    ["Eslatma bot","Belgilangan vaqtda eslatmalar","◷"],["Tarjimon bot","Matnlarni tarjima qilish","文"],
    ["Vazifalar ro‘yxati","Vazifalarni boshqarish","☷"],["AI suhbat bot","Gemini bilan suhbat","✳"]
  ];
  const esc = s => String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  function send(action, extra={}) {
    if (!tg) { alert("Bu bo‘lim Telegram ichida ochilganda ishlaydi."); return; }
    tg.sendData(JSON.stringify({action,...extra}));
  }
  function setPage(page) {
    document.querySelectorAll(".tab").forEach(b=>b.classList.toggle("active",b.dataset.page===page));
    if(page==="home") return home();
    if(page==="templates") return templatesPage();
    if(page==="bots") return botsPage();
    if(page==="ai") return aiPage();
    if(page==="guide") return guidePage();
    if(page==="profile") return profilePage();
  }
  function home(){view.innerHTML=`<section class="hero"><div class="eyebrow">AI BOT BUILDER</div><h1>G‘oyangizni<br><em>ishga tushiring.</em></h1><p>Telegram botingizni AI yordamida loyihalang, sozlang va kodini oling.</p><button class="primary wide" data-go="create">＋ Yangi bot yaratish</button><div class="hero-orbit"><div class="orbit-core">X</div><i></i><b></b><span></span></div></section><div class="section-head"><h2>Tezkor bo‘limlar</h2><span>STUDIO</span></div><div class="quick-grid"><button class="quick-card" data-page="templates"><span class="quick-icon purple">▦</span><b>Shablonlar</b><small>10 ta tayyor loyiha</small></button><button class="quick-card" data-page="ai"><span class="quick-icon blue">✳</span><b>AI ustaxona</b><small>Loyihani rivojlantirish</small></button><button class="quick-card" data-page="bots"><span class="quick-icon green">⌘</span><b>Mening botlarim</b><small>Saqlangan loyihalar</small></button><button class="quick-card" data-page="guide"><span class="quick-icon orange">ⓘ</span><b>Qo‘llanma</b><small>Boshlash uchun</small></button></div><div class="notice"><span class="notice-dot"></span><div><b>Xavfsizlik birinchi o‘rinda</b><p>Bot tokenlari va maxfiy kalitlarni chatga yubormang.</p></div></div>`;}
  function templatesPage(){view.innerHTML=`<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">Tayyor shablonlar</h1><p class="page-sub">Kerakli loyihani tanlang. XenoMaker uni sizning talabingizga moslaydi.</p>${templates.map((t,i)=>`<button class="list-card" data-template="${i}"><span class="list-icon">${t[2]}</span><span><b>${t[0]}</b><small>${t[1]}</small></span><span class="arrow">›</span></button>`).join("")}`;}
  function botsPage(){view.innerHTML=`<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">Mening botlarim</h1><p class="page-sub">Yaratilgan loyihalaringiz shu yerda boshqariladi.</p><div class="empty-card"><div class="empty-icon">⌘</div><b>Loyihalar Telegram botda saqlanadi</b><p>Ro‘yxatni ko‘rish va ZIP fayllarni olish uchun XenoMaker chatiga o‘tamiz.</p><button class="primary" data-action="bots">Botlarimni ochish</button></div>`;}
  function aiPage(){view.innerHTML=`<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">AI ustaxona</h1><p class="page-sub">Loyihangizga yangi imkoniyat qo‘shing yoki mavjud kodni yaxshilang.</p><div class="form-card"><label for="ai-request">AI uchun topshiriq</label><textarea id="ai-request" rows="4" placeholder="Masalan: botga foydalanuvchilar statistikasi va admin panel qo‘sh..."></textarea><button class="primary" data-action="ai">AI bilan davom etish →</button></div><div class="notice"><span class="notice-dot"></span><div><b>Avval loyiha yarating</b><p>AI mavjud bot loyihalaringizni takomillashtiradi.</p></div></div>`;}
  function guidePage(){view.innerHTML=`<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">Qanday ishlaydi?</h1><p class="page-sub">XenoMaker bilan bot yaratish bir necha bosqichdan iborat.</p><div class="list-card"><span class="list-icon">01</span><span><b>G‘oyani tanlang</b><small>Yangi loyiha yoki tayyor shablon.</small></span></div><div class="list-card"><span class="list-icon">02</span><span><b>Talablarni yozing</b><small>Bot nima ish bajarishini tushuntiring.</small></span></div><div class="list-card"><span class="list-icon">03</span><span><b>ZIP loyihani oling</b><small>AI kodni tayyorlaydi va tekshiradi.</small></span></div><div class="notice"><span class="notice-dot"></span><div><b>Maxfiylik</b><p>Bot tokeni yoki API kalitni chatga yubormang.</p></div></div>`;}
  function profilePage(){view.innerHTML=`<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">Profil</h1><div class="list-card"><span class="list-icon">◎</span><span><b>${esc(user?.first_name || "Telegram foydalanuvchisi")}</b><small>${user?.username ? "@"+esc(user.username) : "Telegram orqali ulangan"}</small></span></div><div class="list-card"><span class="list-icon">⚙</span><span><b>XenoMaker</b><small>Telegram Mini App</small></span></div>`;}
  function createPage(){view.innerHTML=`<button class="back" data-page="home">← Bosh sahifa</button><h1 class="page-title">Yangi bot yaratish</h1><p class="page-sub">Bot vazifasini qisqa va aniq yozing. XenoMaker kod loyihasini tayyorlaydi.</p><div class="form-card"><label for="bot-idea">Bot g‘oyasi</label><textarea id="bot-idea" rows="5" placeholder="Masalan: foydalanuvchilar savollariga javob beradigan yordamchi bot..."></textarea><button class="primary" data-action="create">Loyihani yaratish →</button></div>`;}
  document.addEventListener("click",e=>{
    const page=e.target.closest("[data-page]")?.dataset.page;
    const go=e.target.closest("[data-go]")?.dataset.go;
    const tpl=e.target.closest("[data-template]")?.dataset.template;
    const action=e.target.closest("[data-action]")?.dataset.action;
    if(page){setPage(page);return;}
    if(go==="create"){createPage();document.querySelectorAll(".tab").forEach(b=>b.classList.remove("active"));return;}
    if(tpl!==undefined){send("template",{templateIndex:Number(tpl),templateName:templates[Number(tpl)]?.[0]});return;}
    if(action==="create"){const description=document.getElementById("bot-idea")?.value.trim();if(!description||description.length<12){alert("Bot vazifasini kamida 12 belgida yozing.");return;}send("create",{description});return;}
    if(action==="ai"){const request=document.getElementById("ai-request")?.value.trim();if(!request||request.length<8){alert("AI uchun topshiriqni yozing.");return;}send("ai",{request});return;}
    if(action==="bots")send("bots");
  });
  avatar.addEventListener("click",()=>setPage("profile"));
  home();
})();