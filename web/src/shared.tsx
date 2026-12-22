import { useEffect, useRef, useState } from "react";

export const routes = {
  self_fix: "رفع مشکل با راهنمایی سفیر",
  regional_repair: "تعمیر منطقه‌ای",
  platform_tech: "تیم فنی پلتفرم",
  asset_recovery: "بررسی استرداد",
};
export type Route = keyof typeof routes;
export const severity = {
  low: "کم",
  medium: "متوسط",
  high: "زیاد",
  critical: "بحرانی",
};
export const states: Record<string, string> = {
  Queued: "در صف",
  "Analyzing Log": "خواندن گزارش",
  "Analyzing Image": "بررسی تصویر",
  "Searching Docs": "جست‌وجوی راهنما",
  "Generating Triage": "انتخاب مسیر",
  Ready: "آماده",
  "Needs Human Review": "بررسی انسانی",
};
export type Scenario = {
  id: string;
  label: string;
  description: string;
  device_serial: string;
  province_ambassador: string;
  image: string;
};
export type Guide = { id: string; title: string; body: string; url: string };
export type Summary = {
  workflow: "processing" | "support" | "ambassador" | "closed";
  id: string;
  description: string;
  device_serial: string | null;
  province_ambassador: string | null;
  status: string;
  created_at: string;
  route_category?: Route;
};
export type Page = { items: Summary[]; next_offset: number | null };
export type Outcome = {
  route_category?: Route;
  severity?: keyof typeof severity;
  hardware_component?: string;
  extracted_error_summary?: string;
  root_cause_hypothesis?: string;
  ambassador_reply_fa?: string;
  required_safeguards?: string[];
  internal_ops_handoff?: string;
  matched_sops?: string[];
  confidence_score?: number;
  question?: string;
  decision_source?: "model" | "model_template" | "local";
  provider_error?: string;
};
export type Ticket = Summary & {
  has_image: boolean;
  reporter: string | null;
  revision: number;
  messages: {
    id: number;
    sender: "model" | "system" | "operator" | "ambassador";
    body: string;
    at: string;
  }[];
  outcome: Outcome | null;
  followup_state: FollowupState;
  followups: { id: number; state: FollowupState; note: string; at: string }[];
  checked_safeguards: string[];
  observations: {
    image?: {
      state: string;
      reprocessed_at?: string;
      findings?: { quote: string }[];
    };
    search?: { doc_id: string; title: string; url: string }[];
  };
  history: { stage: string; event: string }[];
};
export type Metrics = {
  remote_calls: number;
  remote_tokens: number;
  tickets: number;
  finished: number;
  auto_resolved: number;
  total_seconds: string | null;
  unknown_calls: number;
  known_usd: string;
};
export const number = (v: number) =>
  v.toLocaleString("fa-IR", { maximumFractionDigits: 3 });
export const date = (v: string) =>
  new Date(v).toLocaleDateString("fa-IR", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}
export async function api<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Rubi-Request", "portal");
  const response = await fetch(url, { ...init, headers });
  if (!response.ok) {
    if (response.status === 401 && url !== "/v1/auth/session") {
      window.dispatchEvent(new Event("rubi-signout"));
    }
    const error = await response.json().catch(() => ({}));
    throw new ApiError(
      error.message ||
        "دریافت اطلاعات ناموفق بود. اتصال به سرویس را بررسی کنید.",
      response.status,
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
export function useRead<T>(
  url: string | null,
  revision = 0,
  polling?: (data: T) => boolean | number,
) {
  const [data, setData] = useState<T>();
  const previousUrl = useRef<string | null>(null);
  const [error, setError] = useState("");
  const [status, setStatus] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const read = async () => {
      if (!url) return;
      try {
        const next = await api<T>(url, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setData(next);
        setStatus(200);
        setError("");
        const delay = polling?.(next);
        if (delay)
          timer = setTimeout(read, typeof delay === "number" ? delay : 650);
      } catch (e) {
        if (!controller.signal.aborted) {
          setError((e as Error).message);
          const code = e instanceof ApiError ? e.status : 0;
          setStatus(code);
          if (polling && (!code || code >= 500 || code === 429))
            timer = setTimeout(read, 1800);
        }
      }
    };
    if (previousUrl.current !== url) {
      setData(undefined);
      setStatus(0);
      previousUrl.current = url;
    }
    setError("");
    void read();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [url, revision, polling]);
  return { data, error, status };
}
export function Alert({ text }: { text: string }) {
  return text ? (
    <p role="alert" className="alert">
      {text}
    </p>
  ) : null;
}
export function RouteBadge({ route }: { route: Route }) {
  return <span className={"badge " + route}>{routes[route]}</span>;
}
export function go(path: string) {
  location.hash = path;
}

export const followupLabels = {
  open: "در حال پیگیری",
  referred: "ارجاع شد",
  resolved: "حل شد",
};
export type FollowupState = keyof typeof followupLabels;
