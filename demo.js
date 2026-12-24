// All content is fixed. No user text, URLs, or stored HTML enter the templates.
const cases = [
  {
    key: "clock",
    title: "خطای اتصال امن به پنل",
    area: "کرمان، بم",
    name: "سارا احمدی",
    serial: "RT-T480-0118",
    image: "network-clock",
    alt: "پیام خطای اتصال امن در مرورگر",
    path: "راهنمای خودکار",
    level: "کم",
    color: "mint",
    component: "ساعت دستگاه و مرورگر",
    report:
      "اینترنت وصل است، ولی از صبح پنل دانش‌آموز و مکتب‌خونه باز نمی‌شوند. مرورگر می‌گوید اتصال امن برقرار نشد.",
    analysis:
      "تصویر خطا به تاریخ و ساعت دستگاه اشاره می‌کند. ابتدا سفیر می‌تواند تنظیمات ساعت را بررسی کند.",
    auto: "تاریخ، ساعت و منطقهٔ زمانی دستگاه را بررسی کنید. سپس پنل را در پنجرهٔ خصوصی مرورگر باز کنید. اگر هشدار باقی ماند، از آن عبور نکنید و همین‌جا درخواست پشتیبانی بدهید.",
    checks: ["بررسی تصویر خطای مرورگر", "بررسی نتیجهٔ تنظیم ساعت"],
    answer:
      "ممنون که ساعت را بررسی کردید. در مرورگری به‌روز پنل را باز کنید و اگر خطا تکرار شد، متن خطا و نسخهٔ مرورگر را در همین پرونده بفرستید.",
    result: "پنل دوباره باز شد.",
  },
  {
    key: "repair",
    title: "داغ شدن و خاموشی لپ‌تاپ",
    area: "سیستان و بلوچستان، زاهدان",
    name: "رضا نوری",
    serial: "RT-T480-0204",
    image: "bsod-battery",
    alt: "نمونهٔ صفحهٔ آبی و خطای برق",
    path: "تعمیر منطقه‌ای",
    level: "زیاد",
    color: "amber",
    component: "باتری، شارژر و خنک‌کننده",
    report:
      "لپ‌تاپ بعد از ده دقیقه داغ می‌شود، صفحهٔ آبی می‌آید و خاموش می‌شود. اتصال شارژر هم مرتب قطع و وصل می‌شود.",
    analysis:
      "خاموشی مکرر همراه با داغ شدن و ناپایداری برق نیاز به بررسی حضوری دارد. پرونده مستقیم به صف پشتیبان می‌رود.",
    checks: ["تطبیق شمارهٔ سریال دستگاه", "هماهنگی تحویل با تعمیرکار منطقه"],
    answer:
      "لطفاً دستگاه را خاموش نگه دارید. برای بررسی حضوری، تحویل لپ‌تاپ و شارژر به تعمیرکار منطقه را هماهنگ کردیم. زمان تحویل را در همین پرونده پیگیری کنید.",
    result: "دستگاه از تعمیر برگشت و آزمون عملکرد موفق بود.",
  },
  {
    key: "recovery",
    title: "شکستگی لولا و توقف استفاده",
    area: "لرستان، خرم‌آباد",
    name: "مریم کیانی",
    serial: "RT-T480-0089",
    image: "broken-hinge",
    alt: "تصویر نمونهٔ لولای آسیب‌دیده",
    path: "بررسی استرداد",
    level: "بحرانی",
    color: "rose",
    component: "بدنه و لولای نمایشگر",
    report:
      "دو ماه است که دانش‌آموز از لپ‌تاپ استفاده نکرده. امروز متوجه شدم لولای نمایشگر شکسته و دستگاه دست یکی دیگر از اعضای خانواده بوده است.",
    analysis:
      "آسیب فیزیکی و تغییر وضعیت نگهداری به بررسی مسئول پرونده نیاز دارد. تصمیم دربارهٔ استرداد را پشتیبان پس از تطبیق مدارک می‌گیرد.",
    checks: [
      "تطبیق سریال با پروندهٔ تحویل",
      "بررسی تعهدنامه‌های سفیر و دانش‌آموز",
      "ثبت اقلام همراه دستگاه",
    ],
    answer:
      "لطفاً لپ‌تاپ و شارژر را در محل امن نگه دارید و قاب را باز نکنید. مدارک تحویل بررسی شد. همکار منطقه برای دریافت دستگاه با شما هماهنگ می‌کند.",
    result: "مسئول منطقه دستگاه و اقلام همراه را تحویل گرفت.",
  },
];

const app = document.querySelector("#app");
const dialog = document.querySelector("dialog");
const fa = (n) => n.toLocaleString("fa-IR");
const icon = (d) =>
  `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${d}"/></svg>`;
const arrow = icon("M20 12H4m7-7-7 7 7 7");
const back = icon("M4 12h16m-7-7 7 7-7 7");
const tick = icon("M5 12l5 5L20 7");
const zoom = icon("M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5");
const roleIcons = {
  ambassador: icon("M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 0 1 16 0"),
  support: icon(
    "M3 13v-2a9 9 0 0 1 18 0v5q0 5-6 5h-3M3 12h4v6H5a2 2 0 0 1-2-2Zm18 0h-4v6h3",
  ),
  manager: icon("M4 20V10m8 10V4m8 16v-7"),
};
const phases = {
  start: ["سفیر", "ثبت گزارش", "ambassador"],
  auto: ["سفیر", "بررسی راهنمای خودکار", "ambassador"],
  support: ["پشتیبان", "بررسی و پاسخ", "support"],
  reply: ["سفیر", "پیگیری پاسخ", "ambassador"],
  done: ["مدیر", "نتیجهٔ پرونده", "manager"],
};

const fresh = () => ({
  step: "start",
  assigned: false,
  checked: new Set(),
  events: [],
});
const records = new Map(cases.map((item) => [item.key, fresh()]));
const badge = (text, tone) => `<span class="badge ${tone}">${text}</span>`;
const serial = (item) => `<bdi dir="ltr" class="serial">${item.serial}</bdi>`;
const status = (s) =>
  ({
    start: "آمادهٔ ثبت",
    auto: "پاسخ خودکار",
    support: "در صف پشتیبانی",
    reply: "در انتظار سفیر",
    done: "حل‌شده",
  })[s.step];
const chip = (s) =>
  badge(
    status(s),
    {
      start: "gray",
      auto: "blue",
      support: "amber",
      reply: "blue",
      done: "mint",
    }[s.step],
  );
const progress = (s) =>
  s.step === "done"
    ? "مرور نتیجه"
    : s.step === "start"
      ? "شروع سناریو"
      : "ادامهٔ سناریو";
const button = (action, label, secondary = false) =>
  `<button data-action="${action}" class="${secondary ? "outline" : "primary"}">${label} ${secondary ? "" : arrow}</button>`;
const returnLink = `<a class="return" href="#/">${back}بازگشت به سناریوها</a>`;

function home() {
  return `<section class="intro">
    <div><span class="eyebrow">دموی تعاملی روبی‌تریاژ</span>
      <h1>میز پشتیبانی روبیتک</h1>
      <p>یک پرونده را انتخاب کنید. از نگاه سفیر گزارش بدهید، پاسخ پشتیبان را ببینید و نتیجه را در گزارش مدیر دنبال کنید.</p>
    </div>
    <img src="assets/hero.webp" alt="" width="809" height="688">
  </section>
  <div class="section-title"><h2>پرونده‌های نمونه</h2><span>بدون نیاز به حساب کاربری</span></div>
  <div class="rows">${cases
    .map((item) => {
      const s = records.get(item.key);
      return `<a class="scenario" href="#/case/${item.key}">
      <img src="assets/${item.image}.png" width="114" height="71" alt="">
      <div class="summary"><h3>${item.title}</h3><span>${item.area}</span>${serial(item)}</div>
      <div class="route"><small>مسیر رسیدگی</small><strong>${item.path}</strong></div>
      ${badge("شدت " + item.level, item.color)}
      <span class="launch">${progress(s)} ${arrow}</span>
    </a>`;
    })
    .join("")}</div>`;
}

function timeline(s) {
  if (!s.events.length) return "<p>هنوز گزارشی ثبت نشده است.</p>";
  return `<ol class="timeline">${s.events.map(([role, event]) => `<li><strong>${role}</strong><span>${event}</span></li>`).join("")}</ol>`;
}

function dashboard() {
  const values = [...records.values()];
  const submitted = values.filter((s) => s.step !== "start").length;
  const closed = values.filter((s) => s.step === "done").length;
  return `${returnLink}<h1>گزارش مدیر</h1><p>این آمار با اجرای سناریوها در همین صفحه تغییر می‌کند. برای دیدن مراحل، پرونده را باز کنید.</p>
    <div class="stats">${[
      [submitted, "گزارش ثبت‌شده"],
      [submitted - closed, "در حال پیگیری"],
      [closed, "حل‌شده"],
      [
        values.filter((s) => s.step === "done" && !s.assigned).length,
        "حل با پاسخ خودکار",
      ],
    ]
      .map(([n, label]) => `<div><strong>${fa(n)}</strong>${label}</div>`)
      .join("")}</div>
    <h2>پیگیری پرونده‌ها</h2>
    ${cases
      .map((item) => {
        const s = records.get(item.key);
        return `<details><summary><div class="summary"><h3>${item.title}</h3><span>سفیر · ${item.name}</span>${serial(item)}</div>${chip(s)}${icon("m6 9 6 6 6-6")}</summary><div class="history">${timeline(s)}
      <a class="outline" href="#/case/${item.key}">${progress(s)} ${arrow}</a></div></details>`;
      })
      .join("")}`;
}

function message(title, text, kind = "") {
  return `<article class="message ${kind}"><h3>${title}</h3><p>${text}</p></article>`;
}
function caseView(item, s) {
  const [role, step, iconKey] = phases[s.step];
  const initial = s.step === "start";
  const solved = s.step === "done";
  const human = s.step === "support";
  const action = {
    start: button("submit", "ثبت گزارش نمونه"),
    auto:
      button("resolve", "مشکل حل شد") +
      button("escalate", "هنوز کمک می‌خواهم", true),
    support: button("answer", "ارسال پاسخ به سفیر"),
    reply: button(
      "resolve",
      item.key === "recovery" ? "تأیید تحویل" : "تأیید رفع مشکل",
    ),
    done: `<a class="primary" href="#/dashboard">گزارش مدیر ${arrow}</a><a href="#/" class="outline">انتخاب سناریوی دیگر</a>`,
  };

  const trail = [
    "start",
    ...(item.auto ? ["auto"] : []),
    ...(!item.auto || s.assigned ? ["support", "reply"] : []),
    "done",
  ];
  const index = trail.indexOf(s.step);
  return `${returnLink}
  <div class="page-title"><h1>${item.title}</h1><button class="text" data-action="replay">تکرار سناریو</button></div>
  <ol class="steps">${trail.map((key, i) => `<li ${i === index ? 'aria-current="step"' : ""} class="${i < index ? "passed" : ""}"><span>${i < index ? tick : fa(i + 1)}</span>${phases[key][1]}</li>`).join("")}</ol>
  <div class="workspace">
    <section class="panel">
      <div class="role-title"><h2>${roleIcons[iconKey]} نمای ${role}</h2>${initial ? badge("پیش‌نویس", "gray") : chip(s)}</div>
      ${initial ? "<p>شرح و تصویر نمونه آماده‌اند. با ثبت گزارش، مسیر رسیدگی را ببینید.</p>" : ""}
      ${message("گزارش " + item.name + " · سفیر", item.report, "report")}
      ${solved ? `${message("نتیجهٔ ثبت‌شده", item.result, "success")}<h3>روند رسیدگی</h3>${timeline(s)}` : ""}
      ${s.step === "auto" ? message("راهنمای خودکار", item.auto, "answer") : ""}
      ${
        human
          ? `${message(item.auto ? "درخواست بررسی دوباره" : "نتیجهٔ بررسی اولیه", item.auto ? "سفیر پس از تنظیم ساعت همچنان خطای اتصال را می‌بیند." : item.analysis)}
      <fieldset><legend>چک‌لیست پشتیبان</legend>${item.checks.map((check, i) => `<label><input type="checkbox" data-index="${i}" ${s.checked.has(i) ? "checked" : ""}>${check}</label>`).join("")}</fieldset>
      ${message("پیش‌نویس پاسخ به سفیر", item.answer, "answer")}`
          : ""
      }
      ${s.step === "reply" ? message("پاسخ پشتیبان روبیتک", item.answer, "answer") + message("نتیجهٔ نمونه پس از پیگیری", item.result) : ""}
      <div class="actions">${action[s.step]}</div>
    </section>
    <aside class="panel">
      <h2>مشخصات دستگاه</h2>
      <dl>
        <div><dt>سریال</dt><dd>${serial(item)}</dd></div>
        <div><dt>منطقه</dt><dd>${item.area}</dd></div>
        ${
          initial
            ? ""
            : `<div><dt>شدت</dt><dd>${badge(item.level, item.color)}</dd></div>
          <div><dt>بخش مرتبط</dt><dd>${item.component}</dd></div>
          <div><dt>مسیر اولیه</dt><dd>${item.path}</dd></div>`
        }
      </dl>
      <button class="attachment" data-action="image"><img src="assets/${item.image}.png" alt="${item.alt}"><span>${zoom}بزرگ‌نمایی تصویر</span></button>
    </aside>
  </div>`;
}

let current;
function render(focus = true) {
  if (dialog.open) dialog.close();
  current = cases.find((item) => location.hash === "#/case/" + item.key);
  const manager = location.hash === "#/dashboard";
  const title = manager
    ? "گزارش مدیر"
    : current
      ? current.title
      : "دموی تعاملی";
  document.title = title + " | روبی‌تریاژ";
  document.querySelectorAll("nav a").forEach((link) => {
    if ((link.hash === "#/dashboard") === manager)
      link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  app.innerHTML = current
    ? caseView(current, records.get(current.key))
    : manager
      ? dashboard()
      : home();
  if (current && records.get(current.key).step === "support") checkReady();
  if (focus) {
    const heading =
      app.querySelector(".role-title h2") || app.querySelector("h1");
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}
function checkReady() {
  const s = records.get(current.key);
  const send = app.querySelector('[data-action="answer"]');
  send.disabled = s.checked.size !== current.checks.length;
  send.innerHTML = send.disabled
    ? "ابتدا چک‌لیست را تکمیل کنید"
    : "ارسال پاسخ به سفیر " + arrow;
}
function modal(title, content) {
  document.querySelector("#modal-title").textContent = title;
  document.querySelector("#modal-content").innerHTML = content;
  dialog.showModal();
}
document.addEventListener("change", (e) => {
  if (!e.target.matches("[data-index]")) return;
  const set = records.get(current.key).checked;
  const id = Number(e.target.dataset.index);
  if (e.target.checked) set.add(id);
  else set.delete(id);
  checkReady();
});
dialog.addEventListener("click", (e) => {
  if (e.target === dialog) {
    const box = dialog.getBoundingClientRect();
    if (
      e.clientX < box.left ||
      e.clientX > box.right ||
      e.clientY < box.top ||
      e.clientY > box.bottom
    )
      dialog.close();
  }
});
document.addEventListener("click", (e) => {
  const action = e.target.closest("[data-action]")?.dataset.action;
  if (!action) return;
  const s = current && records.get(current.key);
  switch (action) {
    case "close":
      return dialog.close();
    case "image":
      return modal(
        "تصویر پیوست",
        `<img class="large" src="assets/${current.image}.png" alt="${current.alt}">`,
      );
    case "help":
      return modal(
        "راهنمای دمو",
        `<p>یک پرونده را باز و گزارش آماده را ثبت کنید. اگر پرونده به پشتیبان رسید، موارد چک‌لیست را انتخاب کنید و پاسخ نمونه را بفرستید. در نقش سفیر نتیجه را تأیید کنید.</p><p>در «گزارش مدیر» می‌توانید مراحل هر پرونده را ببینید. متن‌ها و پاسخ‌ها از پیش نوشته شده‌اند. هیچ گزارشی ارسال نمی‌شود و با بارگذاری دوباره، دمو از ابتدا شروع می‌شود.</p>${button("close", "متوجه شدم")}`,
      );
    case "reset":
      return modal(
        "شروع دوبارهٔ دمو",
        `<p>پیشرفت هر سه پرونده در این صفحه پاک شود؟</p><div class="actions">${button("confirm", "شروع دوباره")}${button("close", "انصراف", true)}</div>`,
      );
    case "confirm":
      for (const item of cases) records.set(item.key, fresh());
      dialog.close();
      if (location.hash !== "#/") {
        location.hash = "/";
        return;
      }
      break;
    case "replay":
      records.set(current.key, fresh());
      break;
    case "submit":
      s.assigned = !current.auto;
      s.step = current.auto ? "auto" : "support";
      s.events.push(
        ["سفیر", "ثبت گزارش و تصویر دستگاه"],
        [
          "سامانه",
          current.auto
            ? "ارسال راهنمای خودکار"
            : "ارجاع به پشتیبانی · " + current.path,
        ],
      );
      break;
    case "escalate":
      s.assigned = true;
      s.step = "support";
      s.events.push(["سفیر", "ادامهٔ مشکل و ارجاع به پشتیبان"]);
      break;
    case "answer":
      s.step = "reply";
      s.events.push(["پشتیبان", "تکمیل چک‌لیست و ارسال پاسخ"]);
      break;
    case "resolve":
      s.step = "done";
      s.events.push(["سفیر", "تأیید نتیجه و بستن پرونده"]);
      break;
    default:
      return;
  }
  render();
});
window.addEventListener("hashchange", () => render());
render(false);
