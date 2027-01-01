import { Loading } from "./Feedback";
import { Select } from "./Select";
import { Serial, workflows } from "./Portal";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Upload,
  X,
  Wifi,
  Wrench,
  PackageCheck,
  Search,
} from "lucide-react";
import { api, Alert, date, go, number, useRead } from "./shared";
import type { Page, Scenario } from "./shared";

const hosted = import.meta.env.VITE_HOSTED === "1";
const maxImageMiB = hosted ? 4 : 5;

export function Samples({
  items,
  onPick,
}: {
  items: Scenario[];
  onPick: (sample: Scenario) => void;
}) {
  const icons = [Wifi, Wrench, PackageCheck];
  return (
    <section>
      <h2>گزارش‌های نمونه</h2>
      <div className="samples">
        {items.map((s, i) => {
          const Icon = icons[i] || Wrench;
          return (
            <button
              key={s.id}
              onClick={() => onPick(s)}
              className={"sample " + s.id}
            >
              <span className="sample-icon">
                <Icon size={22} />
              </span>
              <span>
                <strong>{s.label}</strong>
                <small>
                  {s.province_ambassador.split(" /")[0]} ·{" "}
                  <bdi>{s.device_serial}</bdi>
                </small>
              </span>
              <ChevronLeft size={17} />
            </button>
          );
        })}
      </div>
    </section>
  );
}

export function Intake({
  initial,
  samples,
}: {
  initial?: Scenario;
  samples: Scenario[];
}) {
  const [desc, setDesc] = useState(initial?.description || "");
  const [serial, setSerial] = useState(initial?.device_serial || "");
  const [province, setProvince] = useState(initial?.province_ambassador || "");
  const [sample, setSample] = useState(initial);
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [key, setKey] = useState(() => crypto.randomUUID());
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    if (!file) {
      setPreview(sample?.image || "");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file, sample]);
  function pick(value: Scenario) {
    setDesc(value.description);
    setSerial(value.device_serial);
    setProvince(value.province_ambassador);
    setFile(undefined);
    setSample(value);
    setKey(crypto.randomUUID());
    setError("");
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const data = new FormData();
      data.set("description", desc.trim());
      if (serial.trim()) data.set("device_serial", serial.trim());
      if (province.trim()) data.set("province_ambassador", province.trim());
      if (file) data.set("image", file);
      else if (sample) {
        const r = await fetch(sample.image);
        if (!r.ok) throw new Error("تصویر نمونه در دسترس نیست.");
        data.set("image", await r.blob(), "sample.png");
      }
      const row = await api<{ id: string }>("/v1/tickets", {
        method: "POST",
        body: data,
        headers: { "Idempotency-Key": key },
      });
      go("/tickets/" + row.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <h1>ثبت گزارش دستگاه</h1>
      <p className="subtitle">
        مشکل دستگاه و متن خطا را بنویسید. اگر تصویری از خطا دارید، آن را هم
        پیوست کنید.
      </p>
      {hosted && (
        <p className="alert">
          متن و تصویر برای بررسی به Gemini ارسال می‌شوند. فقط از دادهٔ آزمایشی
          استفاده کنید و اطلاعات شخصی، رمزها و مدارک هویتی را وارد نکنید.
        </p>
      )}
      <div className="two-col">
        <form
          onSubmit={submit}
          className="card form"
          onChange={() => setKey(crypto.randomUUID())}
        >
          <fieldset disabled={busy}>
            <label>
              شرح مشکل
              <textarea
                autoFocus
                required
                rows={5}
                value={desc}
                onChange={(e) => setDesc(e.target.value)}
                placeholder="چه اتفاقی افتاده و چه پیامی روی صفحه می‌بینید؟"
              />
            </label>
            <div className="fields">
              <label>
                شمارهٔ سریال دستگاه
                <input
                  dir="ltr"
                  maxLength={80}
                  value={serial}
                  onChange={(e) => setSerial(e.target.value)}
                  placeholder="RT-T480-0000"
                />
              </label>
              <label>
                استان و سفیر
                <input
                  maxLength={160}
                  value={province}
                  onChange={(e) => setProvince(e.target.value)}
                  placeholder="استان / شهر — نام سفیر"
                />
              </label>
            </div>
            <label className="upload">
              <Upload size={20} /> انتخاب تصویر{" "}
              <small>PNG یا JPEG تا {number(maxImageMiB)} مگابایت</small>
              <input
                type="file"
                accept="image/png,image/jpeg"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (!f) return;
                  if (
                    f.size > maxImageMiB * 1024 * 1024 ||
                    !["image/png", "image/jpeg"].includes(f.type)
                  ) {
                    setError(
                      `تصویر PNG یا JPEG حداکثر ${number(maxImageMiB)} مگابایت انتخاب کنید.`,
                    );
                    return;
                  }
                  setFile(f);
                  setSample(undefined);
                  setError("");
                }}
              />
            </label>
            {preview && (
              <figure>
                <img src={preview} alt="پیش‌نمایش تصویر پیوست" />
                <figcaption>
                  {file?.name || "تصویر نمونه"}
                  <button
                    type="button"
                    aria-label="حذف تصویر"
                    onClick={() => {
                      setSample(undefined);
                      setFile(undefined);
                      setKey(crypto.randomUUID());
                    }}
                  >
                    <X size={16} />
                  </button>
                </figcaption>
              </figure>
            )}
            <Alert text={error} />
            <button className="primary" disabled={!desc.trim() || busy}>
              {busy ? "در حال ثبت…" : "ثبت و بررسی گزارش"}{" "}
              <ArrowLeft size={16} />
            </button>
          </fieldset>
        </form>
        {samples.length > 0 && (
          <aside className="sample-panel">
            <fieldset disabled={busy}>
              <Samples items={samples} onPick={pick} />
            </fieldset>
          </aside>
        )}
      </div>
    </>
  );
}

const refreshQueue = () => 12000;
export function List({
  ambassador = false,
  queue = false,
  recent = false,
  serial = "",
}: {
  ambassador?: boolean;
  queue?: boolean;
  recent?: boolean;
  serial?: string;
}) {
  const [filter, setFilter] = useState(queue ? "support" : ""),
    [search, setSearch] = useState(serial),
    [offset, setOffset] = useState(0),
    [revision, setRevision] = useState(0);
  const limit = recent ? 4 : 15;
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (filter) query.set("workflow", filter);
  if (search.trim()) query.set("device_serial", search.trim());
  const { data, error } = useRead<Page>(
    "/v1/tickets?" + query,
    revision,
    refreshQueue,
  );
  return (
    <section>
      <div className="section-head">
        {recent ? (
          <h2>گزارش‌های اخیر</h2>
        ) : (
          <h1>{ambassador ? "گزارش‌های من" : "پرونده‌های پشتیبانی"}</h1>
        )}
        {recent ? (
          <a href="#/tickets">
            مشاهدهٔ همه <ChevronLeft size={15} />
          </a>
        ) : (
          ambassador && (
            <a className="primary" href="#/new">
              ثبت گزارش
            </a>
          )
        )}
      </div>
      {!recent && (
        <div className="filters">
          <Select
            label="وضعیت پرونده"
            options={{ "": "همهٔ وضعیت‌ها", ...workflows }}
            value={filter}
            onChange={(value) => {
              setFilter(value);
              setOffset(0);
            }}
          />
          <label>
            سابقهٔ سریال
            <input
              value={search}
              dir="ltr"
              placeholder="RT-T480-…"
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          <button onClick={() => setRevision(revision + 1)}>به‌روزرسانی</button>
        </div>
      )}
      <Alert text={error} />
      <div className="card listing">
        {!data && !error && <Loading>در حال دریافت گزارش‌ها…</Loading>}
        {data?.items.length === 0 && (
          <div className="empty">
            <Search size={22} />
            <p>
              {filter || search
                ? "گزارشی با این مشخصات پیدا نشد."
                : "هنوز گزارشی ثبت نشده است."}
            </p>
            {ambassador && !filter && !search && (
              <a href="#/new">ثبت اولین گزارش</a>
            )}
          </div>
        )}
        {(["support", "ambassador", "processing", "closed"] as const).map(
          (stage) => {
            const rows = data?.items.filter((t) => t.workflow === stage);
            if (!rows?.length) return null;
            return (
              <section className="report-group" key={stage}>
                <h3>
                  <span className={"badge " + stage}>{workflows[stage]}</span>
                  <small>{number(rows.length)} گزارش در این صفحه</small>
                </h3>
                {rows.map((t) => (
                  <a className="list-row" key={t.id} href={"#/tickets/" + t.id}>
                    <div>
                      <Serial value={t.device_serial} />
                      <strong>{t.description}</strong>
                      <small>{t.province_ambassador || "استان ثبت نشده"}</small>
                    </div>
                    <time dateTime={t.created_at}>{date(t.created_at)}</time>
                    <ChevronLeft size={16} />
                  </a>
                ))}
              </section>
            );
          },
        )}
      </div>
      {!recent && data && (offset > 0 || data.next_offset !== null) && (
        <div className="pager">
          <button disabled={!offset} onClick={() => setOffset(offset - limit)}>
            <ChevronRight size={16} />
            قبلی
          </button>
          <span>صفحهٔ {number(1 + offset / limit)}</span>
          <button
            disabled={data.next_offset === null}
            onClick={() => setOffset(offset + limit)}
          >
            بعدی
            <ChevronLeft size={16} />
          </button>
        </div>
      )}
    </section>
  );
}
