"""RubiTech domain contract and deterministic demo scenarios."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RouteCategory = Literal[
    "self_fix",
    "regional_repair",
    "platform_tech",
    "asset_recovery",
]
Severity = Literal["critical", "high", "medium", "low"]


class TriageFields(BaseModel):
    """The stable output shown to ambassadors and RubiTech operations."""

    model_config = ConfigDict(extra="forbid")

    route_category: RouteCategory
    severity: Severity
    hardware_component: str | None = Field(default=None)
    extracted_error_summary: str = Field(min_length=1, max_length=600)
    root_cause_hypothesis: str = Field(min_length=1, max_length=600)
    internal_ops_handoff: str = Field(min_length=1, max_length=1200)
    required_safeguards: list[str] = Field(default_factory=list)
    matched_sops: list[str] = Field(min_length=1)
    confidence_score: float = Field(ge=0.0, le=1.0)


class RubiTriageResult(TriageFields):
    ambassador_reply_fa: str = Field(min_length=1, max_length=1800)

    @field_validator("ambassador_reply_fa")
    @classmethod
    def require_numbered_steps(cls, value: str) -> str:
        steps = re.findall(r"(?m)^\s*[0-9۰-۹]+[.)]\s+", value)
        if not 3 <= len(steps) <= 5:
            raise ValueError("ambassador_reply_fa must contain 3 to 5 numbered steps")
        if "سفیر گرامی" not in value:
            raise ValueError("ambassador_reply_fa must address the ambassador respectfully")
        return value


class FleetFields(BaseModel):
    """Nullable fleet metadata accepted by the ticket boundary."""

    device_serial: str | None = Field(default=None, max_length=80)
    province_ambassador: str | None = Field(default=None, max_length=160)


SCENARIOS: dict[str, dict[str, str]] = {
    "self_fix": {
        "label": "قابل حل توسط سفیر",
        "description": "سلام، لپ‌تاپ دانش‌آموز از صبح سایت مکتب‌خونه و پنل رو باز نمی‌کنه و ارور اتصال امن میده، اینترنتش وصله ولی هیچ صفحه‌ای لود نمیشه.",
        "device_serial": "RT-T480-0118",
        "province_ambassador": "کرمان / بم — سفیر مدرسه",
        "image": "/samples/network-clock.png",
    },
    "regional_repair": {
        "label": "ارجاع به تعمیر منطقه‌ای",
        "description": "لپ‌تاپ روشن میشه ولی بعد از ۱۰ دقیقه داغ می‌کنه و یه صفحه آبی میاد و خاموش میشه، شارژر هم فقط وقتی تکونش میدیم وصل میشه.",
        "device_serial": "RT-T480-0204",
        "province_ambassador": "سیستان و بلوچستان / زاهدان — سفیر منطقه",
        "image": "/samples/bsod-battery.png",
    },
    "asset_recovery": {
        "label": "هشدار استرداد و مدارک",
        "description": "دانش‌آموز دو ماهه اصلاً با دستگاه کار نکرده و الان که لپ‌تاپ رو چک کردم لولای صفحه شکسته و میگن دست برادر کوچیکترش افتاده.",
        "device_serial": "RT-T480-0089",
        "province_ambassador": "لرستان / خرم‌آباد — سفیر مدرسه",
        "image": "/samples/broken-hinge.png",
    },
}


def demo_result(scenario: str) -> RubiTriageResult:
    """Return a pre-validated result for a stakeholder-safe offline demo."""

    if scenario == "self_fix":
        return RubiTriageResult(
            route_category="self_fix",
            severity="low",
            hardware_component="OS / Wi-Fi",
            extracted_error_summary="اتصال اینترنت برقرار است اما گواهی امن پنل به‌دلیل ساعت نادرست یا کش مرورگر پذیرفته نمی‌شود.",
            root_cause_hypothesis="اختلاف ساعت سیستم یا دادهٔ ذخیره‌شدهٔ مرورگر، خطای اتصال امن را ایجاد کرده است.",
            ambassador_reply_fa="سفیر گرامی، ممنون که این مشکل را گزارش کردید.\n۱. لطفاً تاریخ و ساعت لپ‌تاپ را روی حالت خودکار بگذارید و دستگاه را یک‌بار خاموش و روشن کنید.\n۲. یک پنجرهٔ خصوصی مرورگر باز کنید و آدرس پنل را دوباره وارد کنید.\n۳. اگر صفحه باز نشد، از همان پیام خطا و برچسب سریال عکس بگیرید تا بررسی را ادامه دهیم.",
            internal_ops_handoff="خوددرمانی سطح یک پیشنهاد شد. در صورت تداوم، زمان سیستم، نسخهٔ مرورگر و تصویر خطا را برای بررسی پلتفرم دریافت کنید.",
            required_safeguards=[],
            matched_sops=[
                "01_lenovo_t_series_hardware.md",
                "02_panel_and_maktabkhooneh.md",
                "05_ambassador_communication_guide.md",
            ],
            confidence_score=0.94,
        )
    if scenario == "regional_repair":
        return RubiTriageResult(
            route_category="regional_repair",
            severity="high",
            hardware_component="Battery / Charger / Cooling",
            extracted_error_summary="خاموشی پس از داغی همراه با صفحهٔ آبی و قطع‌و‌وصل‌شدن شارژر گزارش شده است.",
            root_cause_hypothesis="ترکیبی از فرسودگی باتری یا سوکت برق و مشکل خنک‌کاری محتمل است و با راهنمایی متنی نباید ادامه پیدا کند.",
            ambassador_reply_fa="سفیر گرامی، ممنون که نشانه‌ها را دقیق فرستادید.\n۱. لطفاً دستگاه را خاموش کنید و تا زمان بررسی دوباره روشن نکنید.\n۲. از صفحهٔ آبی، برچسب سریال و شارژر عکس بگیرید و آن‌ها را در همین تیکت بفرستید.\n۳. فایل‌های ضروری دانش‌آموز را با هماهنگی شما بررسی می‌کنیم و مسیر تعمیر منطقه‌ای را برای ارسال اعلام می‌کنیم.",
            internal_ops_handoff="ارجاع به لجستیک و شریک تعمیر منطقه‌ای. پیش از حمل، سلامت فایل‌ها، اقلام همراه و امکان دستگاه جایگزین موقت بررسی شود.",
            required_safeguards=[
                "تطبیق شماره سریال دستگاه",
                "بررسی پشتیبان‌گیری پیش از ارسال",
                "ثبت کد پیگیری حمل",
                "بررسی دستگاه جایگزین موقت",
            ],
            matched_sops=[
                "01_lenovo_t_series_hardware.md",
                "03_regional_repair_logistics.md",
                "05_ambassador_communication_guide.md",
            ],
            confidence_score=0.97,
        )
    if scenario == "asset_recovery":
        return RubiTriageResult(
            route_category="asset_recovery",
            severity="critical",
            hardware_component="Physical Chassis / Hinge",
            extracted_error_summary="دو ماه عدم استفاده همراه با شکستگی لولا و گزارش جابه‌جایی دستگاه خارج از کاربر اصلی ثبت شده است.",
            root_cause_hypothesis="آسیب فیزیکی و قطع زنجیرهٔ نگهداری نیازمند بررسی تعهد و استرداد دارایی است.",
            ambassador_reply_fa="سفیر گرامی، ممنون که وضعیت دستگاه را اطلاع دادید.\n۱. لطفاً دستگاه و شارژر را در محل امن نگه دارید و قاب را باز نکنید.\n۲. از شکستگی لولا، برچسب سریال و اقلام همراه عکس بگیرید.\n۳. ما مدارک تعهدنامه را با شما تطبیق می‌دهیم و زمان تحویل به تیم استرداد را اعلام می‌کنیم.",
            internal_ops_handoff="پرچم استرداد دارایی فعال شود. پروندهٔ تعهد سفیر، تعهد دانش‌آموز و کارت شناسایی ولی در کانال امن تطبیق داده شود و دستگاه به صف بازسازی خرداد–تیر برود.",
            required_safeguards=[
                "تطبیق شماره سریال دستگاه",
                "بررسی تعهدنامه سفیر",
                "بررسی تعهدنامه دانش‌آموز",
                "بررسی کارت شناسایی ولی",
                "ثبت اقلام همراه",
            ],
            matched_sops=[
                "04_safeguards_and_asset_recovery.md",
                "03_regional_repair_logistics.md",
                "05_ambassador_communication_guide.md",
            ],
            confidence_score=0.98,
        )
    raise ValueError(f"unknown RubiTriage scenario: {scenario}")
