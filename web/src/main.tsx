import { Disclosure } from "./Disclosure";
import { Loading, NotFound } from "./Feedback";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowLeft,
  ArrowUpLeft,
  ArrowRight,
  ChevronLeft,
  BookOpen,
  Activity,
  Clock3,
  Layers3,
  LogOut,
  Wallet,
} from "lucide-react";
import "@fontsource-variable/vazirmatn";
import logo from "./assets/logo.png";
import hero from "./assets/hero.webp";
import { Intake, List, Samples } from "./Reports";
import { Detail } from "./Detail";
import { Alert, api, go, number, useRead } from "./shared";
import type { Guide, Metrics, Scenario } from "./shared";
import { ActivityLog, Members, roles, Tour } from "./Portal";
import type { User } from "./Portal";
import "./style.css";

const dollars = (amount: number) =>
  amount.toLocaleString("fa-IR", { maximumFractionDigits: 6 });
const refreshMetrics = () => 15000;
function Stats() {
  const { data: m, error } = useRead<Metrics>(
    "/v1/metrics?days=30",
    0,
    refreshMetrics,
  );
  const val = (value: number | null | undefined) =>
    value == null ? "—" : number(value);
  return (
    <section>
      <div className="section-head">
        <h2>عملکرد میز پشتیبانی</h2>
        <small>۳۰ روز گذشته</small>
      </div>
      <Alert text={error} />
      <div className="metrics">
        {[
          { Icon: Layers3, label: "گزارش بررسی‌شده", value: val(m?.finished) },
          {
            Icon: Activity,
            label: "رفع مشکل با پاسخ خودکار",
            value: val(m?.auto_resolved),
          },
          {
            Icon: Clock3,
            label: "میانگین زمان بررسی",
            value: m?.total_seconds
              ? number(Number(m.total_seconds)) + " ثانیه"
              : "—",
          },
          {
            Icon: Wallet,
            label: "هزینهٔ ثبت‌شدهٔ مدل",
            value: m ? dollars(Number(m.known_usd)) + " دلار" : "—",
          },
        ].map(({ Icon, label, value }) => (
          <div key={label}>
            <Icon size={19} />
            <strong>{value}</strong>
            <small>{label}</small>
          </div>
        ))}
      </div>
      {m && (
        <div className="usage-summary">
          <span>{number(m.remote_calls)} فراخوانی مدل</span>
          <span>{number(m.remote_tokens)} توکن ثبت‌شده</span>
          {m.unknown_calls > 0 && (
            <span className="unknown-cost">
              هزینهٔ {number(m.unknown_calls)} فراخوانی نامشخص است
            </span>
          )}
          <Disclosure className="cost-details" summary="جزئیات محاسبه">
            <p>
              مبلغ از مصرف ثبت‌شده و تعرفهٔ مدل محاسبه می‌شود. فراخوانی‌های بدون
              آمار مصرف از جمع خارج‌اند.
            </p>
            {m.tickets > 0 && (
              <p>
                میانگین هزینهٔ ثبت‌شده به‌ازای هر گزارش ·{" "}
                {dollars(Number(m.known_usd) / m.tickets)} دلار
              </p>
            )}
            <p>
              رفع خودکار یعنی سفیر بعد از راهنمای خودکار، حل مشکل را بدون ارجاع
              به پشتیبان تأیید کرده است.
            </p>
          </Disclosure>
        </div>
      )}
    </section>
  );
}
const guideDescriptions: Record<string, string> = {
  R1: "نشانه‌های خرابی باتری، شارژر و نمایشگر",
  R2: "مشکل ورود، اتصال و همگام‌سازی دوره‌ها",
  R3: "آماده‌سازی دستگاه و هماهنگی تحویل به تعمیرکار",
  R4: "بررسی وضعیت دستگاه و مدارک لازم با سفیر",
  R5: "نوشتن پیام کوتاه و قابل انجام برای سفیر",
};

function GuideReturn() {
  return (
    <a className="guide-return secondary" href="#/guides">
      <ArrowRight size={17} aria-hidden="true" />
      بازگشت به فهرست راهنماها
    </a>
  );
}

function Guides({ id }: { id?: string }) {
  const { data, error } = useRead<Guide[]>("/v1/guides");
  const guide = data?.find((g) => g.id === id);
  if (error) return <Alert text={error} />;
  if (!data) return <Loading>در حال دریافت راهنماها…</Loading>;
  if (id && !guide)
    return (
      <NotFound
        title="این راهنما پیدا نشد"
        back="/#/guides"
        label="بازگشت به فهرست راهنماها"
      />
    );
  if (id && guide)
    return (
      <>
        <GuideReturn />
        <h1>{guide.title}</h1>
        <article className="card section guide">
          {guide.body
            .split("\n")
            .slice(1)
            .filter(Boolean)
            .map((line, i) => {
              const text = line.replaceAll(String.fromCharCode(96), "");
              return text.startsWith("## ") ? (
                <h2 key={i}>{text.slice(3)}</h2>
              ) : (
                <p key={i}>{text}</p>
              );
            })}
        </article>
        <GuideReturn />
      </>
    );
  return (
    <>
      <h1>فهرست راهنماها</h1>
      <div className="guides">
        {data?.map((g) => (
          <a href={"#/guides/" + g.id} key={g.id} className="card guide-card">
            <BookOpen size={21} aria-hidden="true" />
            <div>
              <h2>{g.title}</h2>
              <p>{guideDescriptions[g.id]}</p>
            </div>
            <ChevronLeft size={19} aria-hidden="true" />
          </a>
        ))}
      </div>
    </>
  );
}
function Login({ done }: { done: (u: User) => void }) {
  const [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  return (
    <section className="login-layout">
      <div>
        <img src={hero} alt="" />
        <h1>پشتیبانی دستگاه‌های روبیتک</h1>
        <p>
          با نام کاربری و رمز عبورتان وارد شوید. پنل متناسب با دسترسی حساب شما
          باز می‌شود.
        </p>
      </div>
      <form
        className="card form"
        onSubmit={async (e) => {
          e.preventDefault();
          const fields = Object.fromEntries(new FormData(e.currentTarget));
          setBusy(true);
          setErr("");
          try {
            done(
              await api<User>("/v1/auth/session", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(fields),
              }),
            );
          } catch (e) {
            setErr((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <h2>ورود به پنل</h2>
        <label>
          نام کاربری
          <input required name="username" dir="ltr" autoComplete="username" />
        </label>
        <label>
          رمز عبور
          <input
            required
            type="password"
            dir="ltr"
            name="password"
            autoComplete="current-password"
          />
        </label>
        <Alert text={err} />
        <button className="primary" disabled={busy}>
          ورود
        </button>
      </form>
    </section>
  );
}
function Workspace({
  path,
  demo,
  me,
}: {
  path: string;
  demo: boolean;
  me: User;
}) {
  const ambassador = me.role === "ambassador",
    lead = me.role === "lead";
  const [page, query] = path.split("?");
  const showSamples = demo && ambassador && (page === "/" || page === "/new");
  const { data, error } = useRead<Record<string, Scenario>>(
    showSamples ? "/v1/rubi/scenarios" : null,
  );
  const params = new URLSearchParams(query);
  const items = demo ? Object.values(data || {}) : [];
  if (
    page === "/new" &&
    ambassador &&
    demo &&
    params.has("sample") &&
    !data &&
    !error
  )
    return <Loading>در حال دریافت نمونه…</Loading>;
  if (page === "/new" && ambassador)
    return (
      <>
        <Alert text={error} />
        <Intake
          key={path}
          initial={demo ? data?.[params.get("sample") || ""] : undefined}
          samples={items}
        />
      </>
    );
  if (/^\/tickets\/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(page))
    return (
      <Detail id={page.split("/")[2]} demo={demo} ambassador={ambassador} />
    );
  if (page === "/tickets")
    return (
      <List
        ambassador={ambassador}
        queue={!ambassador && !params.has("serial")}
        serial={params.get("serial") || ""}
      />
    );
  if (/^\/guides(?:\/[^/]+)?$/.test(page) && !ambassador)
    return <Guides id={page.split("/")[2]} />;
  if (page === "/members" && lead) return <Members />;
  if (page !== "/") return <NotFound />;
  if (lead)
    return (
      <>
        <div className="section-head">
          <h1>نمای کلی مدیریت</h1>
          <a className="primary" href="#/members">
            مدیریت اعضا <ArrowLeft size={17} />
          </a>
        </div>
        <Stats />
        <ActivityLog />
      </>
    );
  if (!ambassador)
    return (
      <>
        <h1>میز پشتیبانی روبیتک</h1>
        <p className="subtitle">
          پرونده‌های منتظر پاسخ را باز کنید. راهنمای داخلی و گفت‌وگو با سفیر در
          هر پرونده کنار هم هستند.
        </p>
        <List queue />
      </>
    );
  return (
    <>
      <section className="hero">
        <div>
          <h1>گزارش و پیگیری دستگاه</h1>
          <p>
            مشکل دستگاه را گزارش کنید. پاسخ و پیگیری بعدی در همان پرونده ثبت
            می‌شود.
          </p>
          <div className="actions">
            <a className="primary" href="#/new">
              ثبت گزارش دستگاه <ArrowLeft size={17} />
            </a>
            <a className="secondary" href="#/tickets">
              گزارش‌های من
            </a>
          </div>
        </div>
        <img src={hero} alt="" width="420" height="354" />
      </section>
      <List ambassador recent />
      {demo && (
        <>
          <Alert text={error} />
          <Samples items={items} onPick={(s) => go("/new?sample=" + s.id)} />
        </>
      )}
    </>
  );
}
function App() {
  const [path, setPath] = useState(location.hash.slice(1) || "/"),
    [version, retry] = useState(0);
  const [demo, setDemo] = useState(false),
    [me, setMe] = useState<User | null>(null),
    [ready, setReady] = useState(false),
    [err, setErr] = useState("");
  useEffect(() => {
    const route = () => {
      setPath(location.hash.slice(1) || "/");
      window.scrollTo(0, 0);
    };
    const signout = () => {
      setMe(null);
      retry((n) => n + 1);
    };
    window.addEventListener("hashchange", route);
    window.addEventListener("rubi-signout", signout);
    return () => {
      window.removeEventListener("hashchange", route);
      window.removeEventListener("rubi-signout", signout);
    };
  }, []);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setErr("");
    setReady(false);
    async function init() {
      try {
        const config = await api<{ demo: boolean }>("/v1/config");
        if (!active) return;
        setDemo(config.demo);
        sessionStorage.removeItem("rubitriage-session");
        const response = await fetch("/v1/me", { signal: controller.signal });
        if (!response.ok && response.status !== 401)
          throw new Error("دریافت اطلاعات حساب ناموفق بود.");
        const operator = response.ok ? await response.json() : null;
        if (active) setMe(operator);
      } catch (e) {
        if (active) setErr((e as Error).message);
      } finally {
        if (active) setReady(true);
      }
    }
    void init();
    return () => {
      active = false;
      controller.abort();
    };
  }, [version]);
  const unknown =
    location.pathname !== "/" ||
    !/^\/(?:new|members|tickets(?:\/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})?|guides(?:\/[^/]+)?)?$/i.test(
      path.split("?")[0],
    );
  return (
    <>
      <a
        className="skip"
        href="#content"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("content")?.focus();
        }}
      >
        رفتن به محتوا
      </a>
      <header className="top">
        <div className="bar">
          <a className="brand" href="/#/" aria-label="خانهٔ روبی‌تریاژ">
            <img src={logo} alt="روبیتک" />
          </a>
          {me && (
            <nav aria-label="بخش‌های برنامه">
              {[
                ["/", "خانه"],
                ...(me.role === "ambassador" ? [["/new", "ثبت گزارش"]] : []),
                [
                  "/tickets",
                  me.role === "ambassador" ? "گزارش‌های من" : "صف پشتیبانی",
                ],
                ...(me.role === "lead" ? [["/members", "اعضا"]] : []),
                ...(me.role !== "ambassador" ? [["/guides", "راهنماها"]] : []),
              ].map(([href, label]) => (
                <a
                  key={href}
                  href={"/#" + href}
                  aria-current={
                    (href === "/" ? path === "/" : path.startsWith(href))
                      ? "page"
                      : undefined
                  }
                >
                  {label}
                </a>
              ))}
            </nav>
          )}
          <div className="bar-end">
            {demo && !me && <span className="demo">محیط نمایشی</span>}
            {me && (
              <>
                <small>{roles[me.role]}</small>
                <Tour key={me.username} user={me} />
                <button
                  aria-label="خروج"
                  onClick={async () => {
                    try {
                      await api("/v1/auth/logout", { method: "POST" });
                      setMe(null);
                      go("/");
                    } catch (e) {
                      setErr((e as Error).message);
                    }
                  }}
                >
                  <LogOut size={16} />
                </button>
              </>
            )}
            <a
              className="site"
              href="https://www.rubitech.org/"
              target="_blank"
              rel="noreferrer"
            >
              سایت روبیتک <ArrowUpLeft size={14} />
            </a>
          </div>
        </div>
      </header>
      <main id="content" tabIndex={-1}>
        {unknown ? (
          <NotFound />
        ) : err ? (
          <>
            <Alert text={err} />
            <button onClick={() => retry((v) => v + 1)}>تلاش دوباره</button>
          </>
        ) : !ready ? (
          <Loading>در حال آماده‌سازی میز پشتیبانی…</Loading>
        ) : me ? (
          <Workspace key={path} path={path} demo={demo} me={me} />
        ) : (
          <Login done={setMe} />
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
