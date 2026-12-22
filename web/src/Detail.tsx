import { AttachmentPreview } from "./AttachmentPreview";
import { Loading, NotFound } from "./Feedback";
import { Conversation } from "./Portal";
import { Followup } from "./Followup";
import { useState } from "react";
import {
  Check,
  Clipboard,
  ArrowLeft,
  GitPullRequest,
  BookOpen,
  Clock3,
} from "lucide-react";
import {
  Alert,
  api,
  date,
  number,
  RouteBadge,
  severity,
  states,
  useRead,
} from "./shared";
import type { Ticket } from "./shared";

const components: Record<string, string> = {
  "Battery / Charger / Cooling": "باتری، شارژر و خنک‌کننده",
  "Physical Chassis / Hinge": "بدنه و لولای نمایشگر",
  "OS / Wi-Fi": "سیستم‌عامل و وای‌فای",
};
type Delivery = { state: string; url?: string };
type Export = {
  eligible: boolean;
  repo?: string;
  digest?: string;
  payload?: { title: string; body: string };
  delivery?: Delivery;
};
const pending = (ticket: Ticket) =>
  !["Ready", "Needs Human Review"].includes(ticket.status);
const sending = (p: Export) =>
  ["queued", "sending", "repair", "reconcile"].includes(
    p.delivery?.state || "",
  );
const deliveryLabels: Record<string, string> = {
  queued: "در صف ارسال",
  sending: "در حال ارسال",
  repair: "در حال اصلاح",
  reconcile: "در حال بررسی رسید",
  published: "در گیت‌هاب ثبت شد",
  demo_saved: "رسید نمایشی در همین پرونده ذخیره شد.",
  uncertain: "نتیجهٔ ارسال نامعلوم است. مخزن را پیش از ارسال مجدد بررسی کنید.",
  partial: "برچسب‌ها کامل نیستند.",
  failed: "ارسال ناموفق بود.",
};
function ExportIssue({ id, demo }: { id: string; demo: boolean }) {
  const [revision, refresh] = useState(0),
    [confirm, show] = useState(false),
    [busy, setBusy] = useState(false),
    [err, setErr] = useState("");
  const endpoint = "/v1/tickets/" + id + "/github-issue";
  const { data, error } = useRead<Export>(endpoint, revision, sending);
  async function submit() {
    setBusy(true);
    setErr("");
    try {
      await api(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          digest: data?.digest,
          confirm_retry: data?.delivery?.state === "uncertain",
        }),
      });
      show(false);
      refresh((v) => v + 1);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (!data) return <Alert text={error} />;
  if (!data.eligible)
    return <small>اتصال به مخزن پیگیری پیکربندی نشده است.</small>;
  const state = data.delivery?.state;
  return (
    <section className="card section">
      <h2>
        <GitPullRequest size={20} />
        ثبت پیگیری {demo ? "نمایشی" : "در گیت‌هاب"}
      </h2>
      {state && <p role="status">{deliveryLabels[state] || state}</p>}
      {data.delivery?.url && <a href={data.delivery.url}>مشاهدهٔ Issue</a>}
      {(!state || ["uncertain", "partial", "failed"].includes(state)) &&
        (!confirm ? (
          <button onClick={() => show(true)}>مرور درخواست</button>
        ) : (
          <>
            <p>
              {demo
                ? "این رسید فقط در محیط نمایشی ذخیره می‌شود."
                : "مقصد انتشار"}{" "}
              <bdi>{data.repo}</bdi>
            </p>
            <pre>{data.payload?.body.split("<!--")[0]}</pre>
            <div className="actions">
              <button className="primary" onClick={submit} disabled={busy}>
                {demo ? "ثبت رسید نمایشی" : "تأیید انتشار"}
              </button>
              <button disabled={busy} onClick={() => show(false)}>
                انصراف
              </button>
            </div>
          </>
        ))}
      <Alert text={err || error} />
    </section>
  );
}
const refreshTicket = (t: Ticket) =>
  pending(t) ? 650 : t.workflow === "closed" ? false : 6000;
export function Detail({
  id,
  demo,
  ambassador,
}: {
  id: string;
  demo: boolean;
  ambassador: boolean;
}) {
  const [revision, refresh] = useState(0),
    [copied, notify] = useState(""),
    [err, setErr] = useState(""),
    [saving, setSaving] = useState(false);
  const [checks, setChecks] = useState<string[]>();
  const {
    data: t,
    error,
    status,
  } = useRead<Ticket>("/v1/tickets/" + id, revision, refreshTicket);
  if (status === 404)
    return (
      <NotFound
        title="این پرونده پیدا نشد"
        back="/#/tickets"
        label="بازگشت به پرونده‌ها"
      />
    );
  if (!t)
    return (
      <>
        <Alert text={error} />
        {!error && <Loading>در حال دریافت پرونده…</Loading>}
      </>
    );
  const o = t.outcome;
  const resolved = t.workflow === "closed" || t.followup_state === "resolved";
  const showDraft = !resolved && (!t.reporter || t.workflow === "support");
  const check = async (item: string, checked: boolean) => {
    const before = checks ?? t.checked_safeguards;
    setChecks(checked ? [...before, item] : before.filter((v) => v !== item));
    setSaving(true);
    setErr("");
    try {
      const saved = await api<{ checked_safeguards: string[] }>(
        "/v1/tickets/" + id + "/safeguards",
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ item, checked }),
        },
      );
      setChecks(saved.checked_safeguards);
    } catch (e) {
      setChecks(before);
      setErr((e as Error).message);
    } finally {
      setSaving(false);
    }
  };
  if (ambassador)
    return (
      <>
        <a className="ticket-return" href="#/tickets">
          بازگشت به گزارش‌های من
        </a>
        <h1>
          گزارش دستگاه <bdi>{t.device_serial || id.slice(0, 8)}</bdi>
        </h1>
        <Alert text={error} />
        <Conversation
          ticket={t}
          ambassador
          onSaved={() => refresh((v) => v + 1)}
        />
      </>
    );
  const phases = [
    ["log", "ثبت گزارش"],
    ...(t.history.some((h) => h.stage === "image") || t.observations.image
      ? [["image", "بررسی تصویر"]]
      : []),
    ["search", "بازیابی راهنما"],
    ["merge", "تصمیم‌گیری"],
  ];
  return (
    <>
      <a className="ticket-return" href="#/tickets">
        بازگشت به پرونده‌ها
      </a>
      <header className="section-head">
        <div>
          <h1>
            گزارش دستگاه <bdi>{t.device_serial || id.slice(0, 8)}</bdi>
          </h1>
          <p>
            {t.province_ambassador || "استان ثبت نشده"} · {date(t.created_at)}
          </p>
        </div>
        {t.device_serial && (
          <a href={"#/tickets?serial=" + encodeURIComponent(t.device_serial)}>
            سابقهٔ این دستگاه
          </a>
        )}
      </header>
      {!t.reporter && (
        <section className="card section">
          <h2>شرح گزارش اولیه</h2>
          <p className="message">{t.description}</p>
        </section>
      )}
      <Alert text={err || error} />
      {t.reporter && (
        <Conversation
          ticket={t}
          ambassador={false}
          onSaved={() => refresh((v) => v + 1)}
        />
      )}
      <details className="analysis-progress">
        <summary>مراحل بررسی اولیه · {states[t.status]}</summary>
        <div className="steps" aria-live="polite">
          {phases.map(([key, label]) => (
            <span
              key={key}
              className={
                t.history.some(
                  (h) => h.stage === key && h.event === "completed",
                ) || key === "log"
                  ? "done"
                  : ""
              }
            >
              {t.history.some(
                (h) => h.stage === key && h.event === "completed",
              ) || key === "log" ? (
                <Check size={16} />
              ) : (
                <Clock3 size={16} />
              )}{" "}
              {label}
            </span>
          ))}
        </div>
      </details>
      {t.has_image && (
        <section className="card section image-result">
          <h2>نتیجهٔ بررسی تصویر</h2>
          {!t.reporter && <AttachmentPreview ticketId={t.id} />}
          {t.observations.image?.reprocessed_at && (
            <small>خوانش تصویر پس از بررسی اولیه به‌روز شد.</small>
          )}
          {t.observations.image?.findings?.length ? (
            <>
              <p>متن یا نشانهٔ استخراج‌شده از تصویر</p>
              <ul>
                {t.observations.image.findings.map((f, i) => (
                  <li key={i}>
                    <bdi>{f.quote}</bdi>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p>
              {(
                {
                  unavailable:
                    "ابزار خواندن تصویر در این بررسی در دسترس نبود. پیوست برای بررسی پشتیبان در دسترس است.",
                  unreadable: "متن خوانایی در تصویر تشخیص داده نشد.",
                  irrelevant:
                    "نشانه‌ای مرتبط با مشکل دستگاه در تصویر تشخیص داده نشد.",
                } as Record<string, string>
              )[t.observations.image?.state || ""] ||
                (pending(t)
                  ? "تصویر ثبت شد و در صف بررسی است."
                  : "برای این تصویر نتیجه‌ای ثبت نشده است.")}
            </p>
          )}
        </section>
      )}
      {showDraft && o?.question && (
        <section className="card section">
          <h2>پرسش پیشنهادی برای سفیر</h2>
          <small>
            {o.decision_source === "model"
              ? "پیش‌نویس مدل برای بررسی پشتیبان"
              : "پیش‌نویس برای بررسی پشتیبان"}
          </small>
          <p>{o.question}</p>
        </section>
      )}
      {!resolved && o?.provider_error && (
        <p className="subtitle">
          سرویس مدل هنگام بررسی در دسترس نبود. این پرونده با راهنمای محلی بررسی
          شده است.
        </p>
      )}
      {o?.route_category && (
        <>
          <section className="card section">
            <div className="section-head">
              <h2>نتیجهٔ بررسی</h2>
              <RouteBadge route={o.route_category} />
            </div>
            <dl className="case-facts">
              {o.severity && (
                <div className={"fact severity-" + o.severity}>
                  <dt>شدت مشکل</dt>
                  <dd>{severity[o.severity]}</dd>
                </div>
              )}
              <div className="fact component">
                <dt>بخش مرتبط دستگاه</dt>
                <dd>
                  <bdi>
                    {components[o.hardware_component || ""] ||
                      o.hardware_component ||
                      "نامشخص"}
                  </bdi>
                </dd>
              </div>
            </dl>
            <h3>خلاصهٔ گزارش</h3>
            <p>{o.extracted_error_summary}</p>
            <h3>علت احتمالی</h3>
            <p>{o.root_cause_hypothesis}</p>
          </section>
          <div className={showDraft ? "two-col" : ""}>
            {showDraft && (
              <section className="card section reply">
                <h2>پیش‌نویس پاسخ به سفیر</h2>
                <small>
                  {o.decision_source === "model"
                    ? "پیشنهاد Gemini"
                    : o.decision_source === "model_template"
                      ? "راهنمای تأییدشده به انتخاب Gemini"
                      : "بر اساس راهنمای محلی روبیتک"}
                </small>
                <p className="message">{o.ambassador_reply_fa}</p>
                <button
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(
                        o.ambassador_reply_fa || "",
                      );
                      notify("پیام کپی شد.");
                    } catch {
                      notify("کپی خودکار ممکن نشد. متن را انتخاب کنید.");
                    }
                  }}
                >
                  <Clipboard size={16} />
                  کپی پیام
                </button>
                <small role="status">{copied}</small>
              </section>
            )}
            <section className="card section">
              <h2>اقدام‌های داخلی پشتیبان</h2>
              <p>{o.internal_ops_handoff}</p>
              {o.required_safeguards?.map((item) => (
                <label className="check" key={item}>
                  <input
                    type="checkbox"
                    checked={(checks ?? t.checked_safeguards).includes(item)}
                    disabled={saving}
                    onChange={(e) => void check(item, e.target.checked)}
                  />
                  {item}
                </label>
              ))}
            </section>
          </div>
          <section className="card section">
            <h2>
              <BookOpen size={19} />
              راهنماهای مرتبط
            </h2>
            {o.matched_sops?.map((doc) => (
              <a className="guide-link" key={doc} href={"#/guides/" + doc}>
                {t.observations.search?.find((d) => d.doc_id === doc)?.title ||
                  doc}
                <ArrowLeft size={16} aria-hidden="true" />
              </a>
            ))}
            {o.confidence_score !== undefined && (
              <small>امتیاز پیشنهادی سامانه {number(o.confidence_score)}</small>
            )}
          </section>
          {o.route_category !== "self_fix" && (
            <details>
              <summary>ثبت ارجاع فنی در گیت‌هاب</summary>
              <p>
                این بخش برای پیگیری کار تیم فنی است. پاسخ سفیر را در گفت‌وگوی
                پرونده بفرستید.
              </p>
              <ExportIssue id={id} demo={demo} />
            </details>
          )}
        </>
      )}
      {!t.reporter && !pending(t) && (
        <Followup ticket={t} onSaved={() => refresh((v) => v + 1)} />
      )}
    </>
  );
}
