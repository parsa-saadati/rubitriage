import { AttachmentPreview } from "./AttachmentPreview";
import { Disclosure } from "./Disclosure";
import { useAnimatedDialog } from "./useAnimatedDialog";
import {
  Headphones,
  UserRound,
  UsersRound,
  ShieldCheck,
  UserRoundPlus,
  Sparkles,
  BookOpen,
  Hash,
} from "lucide-react";
import { Loading } from "./Feedback";
import { Select } from "./Select";
import { useEffect, useState } from "react";
import { Alert, api, number, states, useRead } from "./shared";
import type { Ticket } from "./shared";

export const roles = {
  ambassador: "سفیر",
  operator: "پشتیبان",
  lead: "مدیر کل",
};
export type Role = keyof typeof roles;
export type User = { username: string; role: Role };
const instructions: Record<Role, string[]> = {
  ambassador: [
    "از «ثبت گزارش» شروع کنید. مشکل دستگاه و پیام روی صفحه را بنویسید.",
    "در «گزارش‌های من» پاسخ راهنما یا پشتیبان را بخوانید.",
    "نتیجه را اعلام کنید. اگر مشکل باقی ماند، همان پرونده برای پشتیبان فرستاده می‌شود.",
  ],
  operator: [
    "در صف پشتیبانی، پرونده‌ای را که منتظر پاسخ است باز کنید.",
    "شدت، بخش مرتبط، راهنما و چک‌لیست داخلی را بررسی کنید.",
    "پاسخ را مرور و برای سفیر ارسال کنید. اگر سفیر دوباره کمک بخواهد، پرونده به صف برمی‌گردد.",
  ],
  lead: [
    "آمار بررسی‌ها و مصرف مدل را در صفحهٔ مدیریت ببینید.",
    "از بخش اعضا برای سفیر یا پشتیبان حساب بسازید و دسترسی را مدیریت کنید.",
    "در فعالیت‌های اخیر ببینید چه کسی گزارش ثبت کرده، پاسخ داده یا نتیجه را تأیید کرده است.",
  ],
};
export function Tour({ user }: { user: User }) {
  const { open, close, dialogProps } = useAnimatedDialog();
  const marker = "rubi-tour-v1-" + user.role + "-" + user.username;
  useEffect(() => {
    if (!localStorage.getItem(marker)) open();
  }, [marker, open]);
  return (
    <>
      <button onClick={open}>راهنمای پنل</button>
      <dialog
        {...dialogProps}
        aria-labelledby="tour-title"
        onClose={() => localStorage.setItem(marker, "seen")}
      >
        <h2 id="tour-title">راهنمای پنل {roles[user.role]}</h2>
        <ol>
          {instructions[user.role].map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        <button className="primary" autoFocus onClick={close}>
          متوجه شدم
        </button>
      </dialog>
    </>
  );
}

type Member = User & { active: boolean };
const events: Record<string, string> = {
  submitted: "گزارش ثبت کرد",
  model_reply: "مدل، راهنمای مرتبط را برای سفیر فرستاد",
  auto_reply: "راهنمای محلی برای سفیر ارسال شد",
  handoff: "گزارش به صف پشتیبانی رسید",
  reply: "برای سفیر پاسخ فرستاد",
  escalate: "درخواست بررسی دوباره داد",
  resolve: "حل مشکل را تأیید کرد",
};
const accountActions: Record<string, string> = {
  created_member: "ساخت حساب",
  enabled_member: "فعال‌سازی دسترسی",
  disabled_member: "قطع دسترسی",
};
type ActivityEvent = {
  id: string;
  actor: string;
  actor_role: Role | "system" | null;
  action: string;
  target: string;
  at: string;
  device_serial: string | null;
  workflow: Ticket["workflow"] | null;
};
const stageAfter: Record<string, Ticket["workflow"]> = {
  submitted: "processing",
  handoff: "support",
  reply: "ambassador",
  model_reply: "ambassador",
  auto_reply: "ambassador",
  resolve: "closed",
  escalate: "support",
};
const timeFormat = new Intl.DateTimeFormat("fa-IR", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
function Timestamp({ value }: { value: string }) {
  return <time dateTime={value}>{timeFormat.format(new Date(value))}</time>;
}
export function Serial({ value }: { value: string | null }) {
  return (
    <span className="serial">
      <Hash size={14} aria-hidden="true" />
      <span>سریال</span>
      <bdi>{value || "ثبت نشده"}</bdi>
    </span>
  );
}
const refreshActivity = () => 15000;
type ActivityGroup = Pick<
  ActivityEvent,
  "target" | "at" | "workflow" | "device_serial" | "action"
> & {
  kind: "ticket" | "account";
  title: string | null;
  reporter: string | null;
  province_ambassador: string | null;
};
type ActivityPage = {
  items: ActivityGroup[];
  until: string;
  next_offset: number | null;
};
function EventHistory({ group }: { group: ActivityGroup }) {
  const params = new URLSearchParams({
    kind: group.kind,
    target: group.target,
  });
  const { data, error } = useRead<ActivityEvent[]>(
    "/v1/activity/history?" + params,
    0,
    refreshActivity,
  );
  return (
    <>
      <Alert text={error} />
      {!data && !error && <Loading>در حال دریافت سابقه…</Loading>}
      <ol className="timeline">
        {data?.map((e) => (
          <li key={e.id}>
            <div>
              <strong
                className={
                  group.kind === "account" ? "account-action " + e.action : ""
                }
              >
                {events[e.action] || accountActions[e.action] || e.action}
              </strong>
              <small className="account-actor">
                {e.actor_role &&
                  e.actor_role !== "system" &&
                  roles[e.actor_role] + " · "}
                <bdi>{e.actor}</bdi>
              </small>
            </div>
            {stageAfter[e.action] && (
              <span className={"badge " + stageAfter[e.action]}>
                {workflows[stageAfter[e.action]]}
              </span>
            )}
            <Timestamp value={e.at} />
          </li>
        ))}
      </ol>
      {group.kind === "ticket" && (
        <a className="activity-link" href={"#/tickets/" + group.target}>
          مشاهدهٔ پرونده و گفت‌وگو
        </a>
      )}
    </>
  );
}
function GroupSummary({ group }: { group: ActivityGroup }) {
  return (
    <Disclosure
      className={
        "activity-item " +
        (group.kind === "ticket" ? "case-group" : "account-group")
      }
      summary={
        <>
          <span className="group-description">
            <strong>
              {group.kind === "ticket" ? (
                group.title || "گزارش دستگاه"
              ) : (
                <>
                  حساب <bdi>{group.target}</bdi>
                </>
              )}
            </strong>
            <span className="group-meta">
              {group.kind === "ticket" && (
                <>
                  <Serial value={group.device_serial} />
                  <span>
                    سفیر · <bdi>{group.reporter || "ثبت نشده"}</bdi>
                  </span>
                  {group.province_ambassador && (
                    <span>{group.province_ambassador}</span>
                  )}
                  <bdi>#{group.target.slice(0, 8)}</bdi>
                </>
              )}
              <Timestamp value={group.at} />
            </span>
          </span>
          <span className={"badge " + (group.workflow || group.action)}>
            {group.workflow
              ? workflows[group.workflow]
              : accountActions[group.action] || group.action}
          </span>
        </>
      }
    >
      <EventHistory group={group} />
    </Disclosure>
  );
}
export function ActivityLog() {
  const [action, setAction] = useState(""),
    [workflow, setWorkflow] = useState(""),
    [term, setTerm] = useState(""),
    [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0),
    [until, setUntil] = useState("");
  function resetPage() {
    setOffset(0);
    setUntil("");
  }
  const params = new URLSearchParams({
    action,
    workflow,
    q: search,
    offset: String(offset),
  });
  if (until) params.set("until", until);
  const { data, error } = useRead<ActivityPage>(
    "/v1/activity/groups?" + params,
    0,
    offset === 0 ? refreshActivity : undefined,
  );
  return (
    <section className="card section activity">
      <div className="section-head">
        <h2>فعالیت‌های اخیر</h2>
      </div>
      <form
        className="activity-filters"
        onSubmit={(e) => {
          e.preventDefault();
          setSearch(term.trim());
          resetPage();
        }}
      >
        <Select
          label="نوع عملیات"
          options={{ "": "همهٔ عملیات", ...events, ...accountActions }}
          value={action}
          onChange={(v) => {
            setAction(v);
            resetPage();
          }}
        />
        <Select
          label="وضعیت فعلی پرونده"
          options={{ "": "همهٔ وضعیت‌ها", ...workflows }}
          value={workflow}
          onChange={(v) => {
            setWorkflow(v);
            resetPage();
          }}
        />
        <label>
          جست‌وجو
          <input
            type="search"
            maxLength={160}
            value={term}
            onChange={(e) => setTerm(e.target.value)}
            placeholder="سریال، سفیر، شرح یا نام حساب"
          />
        </label>
        <button type="submit">جست‌وجو</button>
      </form>
      <Alert text={error} />
      {!data && !error && <Loading>در حال دریافت فعالیت‌ها…</Loading>}
      {data?.items.length === 0 && <p>فعالیتی با این مشخصات پیدا نشد.</p>}
      {(["ticket", "account"] as const).map((kind) => {
        const items = data?.items.filter((g) => g.kind === kind);
        return items?.length ? (
          <section key={kind} className="activity-section">
            <h3>
              {kind === "ticket" ? "پیگیری پرونده‌ها" : "تغییرات حساب‌ها"}
            </h3>
            {items.map((g) => (
              <GroupSummary key={g.target} group={g} />
            ))}
          </section>
        ) : null;
      })}
      {(offset > 0 || data?.next_offset != null) && (
        <nav className="pager" aria-label="صفحات فعالیت">
          <button
            disabled={!offset || !data}
            onClick={() => {
              if (offset === 50) resetPage();
              else setOffset(offset - 50);
            }}
          >
            صفحهٔ قبل
          </button>
          <span>صفحهٔ {number(1 + offset / 50)}</span>
          <button
            disabled={data?.next_offset == null}
            onClick={() => {
              if (data?.next_offset != null) {
                setUntil(data.until);
                setOffset(data.next_offset);
              }
            }}
          >
            صفحهٔ بعد
          </button>
        </nav>
      )}
    </section>
  );
}
const roleIcons = {
  lead: ShieldCheck,
  operator: Headphones,
  ambassador: UserRound,
};
export function Members() {
  const [role, setRole] = useState("ambassador");
  const [rev, refresh] = useState(0),
    [err, setErr] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  const { data, error } = useRead<Member[]>("/v1/members", rev);
  async function change(
    url: string,
    method: string,
    body: object,
    done?: () => void,
  ) {
    setBusy(true);
    setErr("");
    setNotice("");
    try {
      await api(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      done?.();
      refresh((n) => n + 1);
      setNotice("تغییرات ذخیره شد.");
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <h1>مدیریت اعضا</h1>
      <div className="two-col members-layout">
        <section className="card section roster">
          <header className="members-heading">
            <h2>
              <UsersRound size={21} aria-hidden="true" />
              اعضای تیم
            </h2>
            {data && <small>{number(data.length)} عضو</small>}
          </header>
          <Alert text={error} />
          {!data && !error && <Loading>در حال دریافت اعضا…</Loading>}
          <ul className="member-list">
            {data?.map((m) => {
              const Icon = roleIcons[m.role];
              return (
                <li className="member-row" key={m.username}>
                  <div className="member-identity">
                    <span className="member-icon">
                      <Icon size={18} aria-hidden="true" />
                    </span>
                    <div>
                      <strong>
                        <bdi>{m.username}</bdi>
                      </strong>
                      <small>{roles[m.role]}</small>
                    </div>
                  </div>
                  <span
                    className={
                      "access-status " + (m.active ? "enabled" : "disabled")
                    }
                  >
                    {m.active ? "فعال" : "غیرفعال"}
                  </span>
                  {m.role !== "lead" && (
                    <button
                      className={m.active ? "revoke-access" : "enable-access"}
                      disabled={busy}
                      onClick={() =>
                        void change(
                          "/v1/members/" + encodeURIComponent(m.username),
                          "PATCH",
                          { active: !m.active },
                        )
                      }
                    >
                      {m.active ? "قطع دسترسی" : "فعال‌سازی"}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
        <form
          className="card form member-form"
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            void change(
              "/v1/members",
              "POST",
              Object.fromEntries(new FormData(form)),
              () => {
                form.reset();
                setRole("ambassador");
              },
            );
          }}
        >
          <header className="members-heading">
            <h2>
              <UserRoundPlus size={21} aria-hidden="true" />
              افزودن عضو
            </h2>
          </header>
          <label>
            نام کاربری
            <input
              name="username"
              required
              pattern="[a-zA-Z0-9_.\-]{2,64}"
              dir="ltr"
              autoComplete="off"
              title="۲ تا ۶۴ حرف لاتین، عدد، نقطه، خط تیره یا زیرخط"
            />
          </label>
          <Select
            label="نقش عضو"
            name="role"
            options={{ ambassador: roles.ambassador, operator: roles.operator }}
            value={role}
            onChange={setRole}
          />
          <label>
            رمز اولیه (حداقل ۱۲ نویسه)
            <input
              name="password"
              dir="ltr"
              type="password"
              autoComplete="new-password"
              minLength={12}
              maxLength={256}
              required
            />
          </label>
          <button disabled={busy} className="primary">
            ساخت حساب
          </button>
        </form>
      </div>
      <Alert text={err} />
      <p role="status">{notice}</p>
    </>
  );
}
export const workflows = {
  processing: "در حال بررسی اولیه",
  support: "در صف پشتیبانی",
  ambassador: "در انتظار نتیجهٔ سفیر",
  closed: "حل‌شده",
};
export function Conversation({
  ticket,
  ambassador,
  onSaved,
}: {
  ticket: Ticket;
  ambassador: boolean;
  onSaved: () => void;
}) {
  const [text, setText] = useState(""),
    [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  async function post(action: string) {
    setBusy(true);
    setErr("");
    try {
      await api("/v1/tickets/" + ticket.id + "/conversation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action,
          body: text.trim(),
          revision: ticket.revision,
        }),
      });
      setText("");
      onSaved();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const editing = ambassador
    ? ticket.workflow === "ambassador"
    : ticket.workflow === "support";
  const draft = ticket.outcome?.ambassador_reply_fa || ticket.outcome?.question;
  return (
    <section className="card section conversation">
      <div className="section-head">
        <h2>گفت‌وگوی پرونده</h2>
        <strong className={"badge " + ticket.workflow}>
          {workflows[ticket.workflow]}
        </strong>
      </div>
      <article className="bubble initial">
        <header>
          <span className="speaker">
            <UserRound size={17} />
            پیام اولیهٔ سفیر
          </span>
          {ambassador ? (
            <small>شما</small>
          ) : (
            <small>
              <bdi>{ticket.reporter}</bdi>
            </small>
          )}
          <Timestamp value={ticket.created_at} />
        </header>
        <p className="message">{ticket.description}</p>
        {ticket.has_image && <AttachmentPreview ticketId={ticket.id} />}
      </article>
      {ticket.messages.map((m) => {
        const [Icon, label] = (
          {
            operator: [Headphones, "پشتیبان روبیتک"],
            ambassador: [UserRound, "سفیر"],
            model: [Sparkles, "مدل · راهنمای تأییدشده"],
            system: [BookOpen, "راهنمای خودکار محلی"],
          } as const
        )[m.sender];
        return (
          <article key={m.id} className={"bubble " + m.sender}>
            <header>
              <span className="speaker">
                <Icon size={16} />
                {label}
              </span>
              <Timestamp value={m.at} />
            </header>
            <p className="message">{m.body}</p>
          </article>
        );
      })}
      {ticket.workflow === "processing" && (
        <Loading>{`گزارش ثبت شد. ${states[ticket.status] || "بررسی اولیه"}… نیازی به ارسال دوباره نیست.`}</Loading>
      )}
      {ticket.workflow === "support" && ambassador && (
        <p>گزارش به پشتیبان رسیده است. پاسخ او همین‌جا نمایش داده می‌شود.</p>
      )}
      {ticket.workflow === "ambassador" && !ambassador && (
        <p>
          پاسخ در پنل سفیر قرار گرفت. سفیر می‌تواند نتیجه را تأیید کند یا دوباره
          کمک بخواهد.
        </p>
      )}
      {editing && (
        <div className="compose">
          {!ambassador && draft && (
            <button
              disabled={busy || text === draft}
              onClick={() => setText(draft)}
            >
              استفاده از پیش‌نویس
            </button>
          )}
          <label htmlFor="conversation-text">
            {ambassador ? "توضیح نتیجه (اختیاری)" : "پاسخ به سفیر"}
          </label>
          <textarea
            id="conversation-text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={2200}
            rows={3}
          />
          <div className="actions">
            {ambassador ? (
              <>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => void post("resolve")}
                >
                  مشکل حل شد
                </button>
                <button disabled={busy} onClick={() => void post("escalate")}>
                  هنوز کمک می‌خواهم
                </button>
              </>
            ) : (
              <button
                className="primary"
                disabled={busy || !text.trim()}
                onClick={() => void post("reply")}
              >
                ارسال پاسخ به سفیر
              </button>
            )}
          </div>
        </div>
      )}
      <Alert text={err} />
    </section>
  );
}
