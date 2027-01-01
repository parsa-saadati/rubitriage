from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from pydantic import ValidationError

from snaptriage import db, github, model_triage, queue, vision
from snaptriage.rubi_schema import SCENARIOS, RubiTriageResult, demo_result
from tests.support import ApiDatabaseCase

ROOT = Path(__file__).resolve().parents[1]
DOCS = [{"doc_id": "R2", "title": "پنل", "url": "/docs/rubi-2#guide"}]


def test_gemini_request_reservation_counts_text_and_image_separately():
    parts = [{"text": "آزمایش"}]
    request = {"contents": [{"parts": parts}]}
    model = "gemini-3.1-flash-lite"
    text = vision.input_reservation(request, model)
    assert 4096 < text < 8192
    parts.append({"inlineData": {"data": "a" * 80000}})
    assert vision.input_reservation(request, model) == text + 4096
    assert vision.input_reservation(request, "other") == 1_048_576


def report(description):
    return {
        "description": description,
        "log_text": "",
        "observations": {"search": DOCS},
    }


@pytest.mark.parametrize("route", SCENARIOS)
def test_sample_contract(route):
    result = demo_result(route)
    assert result.route_category == route
    assert (ROOT / "web/public" / SCENARIOS[route]["image"].lstrip("/")).is_file()
    for entry in result.matched_sops:
        assert (ROOT / "knowledge_base" / entry).is_file()
    with pytest.raises(ValidationError):
        RubiTriageResult.model_validate(result.model_dump() | {"ambassador_reply_fa": "یک قدم"})


@pytest.mark.parametrize(
    ("description", "route"),
    [
        ("ساعت اشتباه است و مرورگر خطای اتصال امن دارد", "self_fix"),
        ("دستگاه بعد از حالت خواب روشن نمی‌شود", "self_fix"),
        ("سوکت لق است و شارژ نمی‌کند", "regional_repair"),
        ("مکتب‌خونه خطای ۵۰۰ می‌دهد", "platform_tech"),
        ("لپ تاپ گم شده است", "asset_recovery"),
        ("لپ تاپ مشکل دارد", None),
        ("هم سوکت لق است هم پنل خطای ۵۰۰ می‌دهد", None),
    ],
)
def test_custom_report(description, route):
    status, outcome = model_triage.offline(report(description))
    assert outcome.get("route_category") == route
    assert status == ("Ready" if route else "Needs Human Review")


def test_demo_text_uses_real_evidence_outside_demo():
    job = report(SCENARIOS["asset_recovery"]["description"])
    with (
        patch.dict("os.environ", DEMO_MODE="false", SNAPTRIAGE_TRIAGE="gemini"),
        patch.object(vision, "generate", return_value=model_triage.Answer(review=True)) as model,
    ):
        assert model_triage.offline(job)[0] == "Needs Human Review"
        assert model_triage.analyze(job)[0] == "Needs Human Review"
        model.assert_called_once()
        with patch.dict("os.environ", DEMO_MODE="true"):
            assert model_triage.analyze(job)[1]["severity"] == "critical"
        model.assert_called_once()


def test_malformed_provider_and_transport_fallback():
    job = report("پنل خطای ۵۰۰ می‌دهد")
    with patch.dict("os.environ", DEMO_MODE="false", SNAPTRIAGE_TRIAGE="gemini"):
        transport = httpx.MockTransport(
            lambda req: httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": "{"}]}}]}
            )
        )
        client = httpx.Client(transport=transport)
        with (
            patch("snaptriage.model_triage.httpx.Client", return_value=client),
            patch("snaptriage.usage.remote_start", return_value=(None, {})),
            patch.dict("os.environ", GEMINI_API_KEY="test", SNAPTRIAGE_GEMINI_MODEL="fixture"),
        ):
            assert model_triage.analyze(job)[0] == "Needs Human Review"
        with patch.object(
            vision,
            "generate",
            side_effect=vision.ProviderError("vision_transport", True),
        ):
            assert model_triage.analyze(job)[1]["route_category"] == "platform_tech"


def test_transient_model_failure_retries_once_then_uses_local_triage():
    job = report("پنل خطای ۵۰۰ می‌دهد")
    with (
        patch.dict("os.environ", SNAPTRIAGE_TRIAGE="gemini"),
        patch.object(
            vision, "generate", side_effect=vision.ProviderError("vision_transient", True)
        ),
    ):
        with pytest.raises(vision.ProviderError):
            model_triage.analyze(job | {"attempts": 1})
        status, result = model_triage.analyze(job | {"attempts": 2})
    assert status == "Ready" and result["provider_error"] == "vision_transient"


def test_generated_draft_stays_with_support():
    job = report("پیشرفت دورهٔ ریاضی بعد از فصل دوم ثبت نمی‌شود") | {"reporter": "test"}
    fields = demo_result("self_fix").model_dump(exclude={"ambassador_reply_fa", "matched_sops"})
    answer = model_triage.Answer(
        result=model_triage.Draft(
            **fields,
            matched_sops=["R2"],
            steps=[
                "نام دوره را بررسی کنید.",
                "نتیجهٔ فصل را ببینید.",
                "زمان آخرین تلاش را بفرستید.",
            ],
        )
    )
    with (
        patch.dict("os.environ", SNAPTRIAGE_TRIAGE="gemini"),
        patch.object(vision, "generate", return_value=answer) as generate,
    ):
        status, outcome = model_triage.analyze(job)
    generate.assert_called_once()
    assert status == "Ready" and outcome["decision_source"] == "model"
    assert "۲. نتیجهٔ فصل را ببینید." in outcome["ambassador_reply_fa"]
    assert model_triage.approved_reply(job, status, outcome) is None


def test_model_template_must_match_local_evidence():
    job = report("سایت در مرورگر باز نمی‌شود و باتری باد کرده") | {"reporter": "test"}
    with (
        patch.dict("os.environ", SNAPTRIAGE_TRIAGE="gemini"),
        patch.object(vision, "generate", return_value=model_triage.Answer(template="web_access")),
    ):
        status, outcome = model_triage.analyze(job)
    assert status == "Needs Human Review" and outcome["reason"] == "unverified_template"
    assert model_triage.approved_reply(job, status, outcome) is None


class Operations(ApiDatabaseCase):
    def submit_sample(self, route):
        sample = SCENARIOS[route]
        image = (ROOT / "web/public" / sample["image"].lstrip("/")).read_bytes()
        files = {
            k: (None, sample[k]) for k in ("description", "device_serial", "province_ambassador")
        }
        files["image"] = ("evidence.png", image, "image/png")
        response = self.client.post("/v1/tickets", files=files)
        self.assertEqual(response.status_code, 202, response.text)
        with (
            patch.dict("os.environ", DEMO_MODE="true"),
            patch("snaptriage.worker.time.sleep"),
        ):
            self.drain()
        return response.json()["url"]

    def test_sample_reports_reach_their_routes(self):
        for route in SCENARIOS:
            ticket = self.client.get(self.submit_sample(route)).json()
            self.assertEqual(ticket["status"], "Ready", ticket["outcome"])
            self.assertEqual(ticket["outcome"]["route_category"], route)
            self.assertEqual(ticket["observations"]["image"]["provider"], "sample")
            self.assertEqual(
                [e["stage"] for e in ticket["history"] if e["event"] == "completed"],
                ["image", "search", "merge"],
            )
            self.assertTrue(ticket["outcome"]["matched_sops"])

    def test_empty_and_fake_image(self):
        self.assertEqual(self.post({"description": " "}).status_code, 422)
        self.assertEqual(
            self.client.post(
                "/v1/tickets",
                files={
                    "description": (None, "گزارش"),
                    "image": ("x.png", b"bad", "image/png"),
                },
            ).status_code,
            415,
        )
        self.assertIsNone(queue.claim())

    def test_upload_limit(self):
        from uuid import uuid4

        from fastapi.testclient import TestClient

        from snaptriage.api import app

        with TestClient(app, headers=self.headers["alice"], client=(str(uuid4()), 8000)) as client:
            png = (ROOT / "web/public/samples/network-clock.png").read_bytes()
            files = {
                "description": (None, "مثال"),
                "image": ("x.png", png, "image/png"),
            }
            with ThreadPoolExecutor(6) as pool:
                codes = sorted(
                    pool.map(
                        lambda _: client.post("/v1/tickets", files=files).status_code,
                        range(6),
                    )
                )
            self.assertEqual(codes, [202] * 5 + [429])

    def test_fleet_idempotency_history_and_isolation(self):
        values = {
            "description": "پنل خطای ۵۰۰ می‌دهد",
            "device_serial": "rt-01",
            "province_ambassador": "کرمان",
        }
        with ThreadPoolExecutor(3) as pool:
            urls = list(pool.map(lambda _: self.post(values).json()["url"], range(3)))
        self.assertEqual(len(set(urls)), 1)
        self.assertEqual(self.post(values | {"device_serial": "rt-02"}).status_code, 409)
        self.post({"description": "گزارش بدون سریال"}, "two")
        self.drain()
        listing = self.client.get(
            "/v1/tickets?device_serial=rt-01&route_category=platform_tech"
        ).json()["items"]
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0]["device_serial"], "RT-01")
        self.assertEqual(self.client.get(urls[0], headers=self.headers["bob"]).status_code, 404)
        self.assertEqual(
            self.client.get("/v1/metrics?days=30", headers=self.headers["dana"]).json()["finished"],
            2,
        )

    def test_checklist_and_issue_receipt(self):
        url = self.submit_sample("regional_repair")
        ticket = self.client.get(url).json()
        item = ticket["outcome"]["required_safeguards"][0]
        self.assertEqual(
            self.client.put(url + "/safeguards", json={"item": item, "checked": True}).status_code,
            200,
        )
        self.assertEqual(self.client.get(url).json()["checked_safeguards"], [item])
        self.assertEqual(
            self.client.put(
                url + "/safeguards", json={"item": "other", "checked": True}
            ).status_code,
            422,
        )
        endpoint = url + "/github-issue"
        with patch.dict(
            "os.environ",
            DEMO_MODE="false",
            SNAPTRIAGE_GITHUB_REPO="fixture/rubi",
            SNAPTRIAGE_GITHUB_MODE="connector",
        ):
            info = self.client.get(endpoint).json()
            self.assertTrue(info["eligible"])
            self.assertNotIn(ticket["province_ambassador"], info["payload"]["body"])
            with ThreadPoolExecutor(3) as pool:
                states = list(
                    pool.map(
                        lambda _: self.client.post(
                            endpoint, json={"digest": info["digest"]}
                        ).json()["state"],
                        range(3),
                    )
                )
            self.assertEqual(states, ["queued"] * 3)
            row = github.claim()
            self.assertIsNone(github.claim())
            issue = {
                "number": 7,
                "html_url": "https://github.com/fixture/rubi/issues/7",
                "body": row["payload"]["body"],
                "labels": row["payload"]["labels"],
            }
            with httpx.Client(
                transport=httpx.MockTransport(lambda req: httpx.Response(201, json=issue))
            ) as client:
                github.dispatch(row, client)
            self.assertEqual(
                self.client.post(endpoint, json={"digest": info["digest"]}).json()["state"],
                "published",
            )
            self.assertIsNone(github.claim())

    def test_expired_worker_checkpoint(self):
        url = self.post({"description": "لپ تاپ گم شده است"}).json()["url"]
        abandoned = queue.claim()
        with db.connection() as cur:
            cur.execute("UPDATE jobs SET lease_until=now()-interval '1 second'")
        self.drain()
        self.assertFalse(queue.finish(abandoned, {}))
        self.assertEqual(self.client.get(url).json()["outcome"]["route_category"], "asset_recovery")

    def test_followup_conflict_idempotency_and_confirmed_deflection(self):
        url = self.post({"description": "مرورگر خطای اتصال امن دارد"}).json()["url"]
        self.drain()

        def metrics():
            return self.client.get("/v1/metrics?days=30", headers=self.headers["dana"]).json()[
                "self_fix"
            ]

        self.assertEqual(metrics(), 0)
        first = {"state": "resolved", "note": "سفیر رفع مشکل را تأیید کرد.", "last_event": 0}
        event = self.client.post(url + "/followups", json=first).json()
        self.assertEqual(self.client.post(url + "/followups", json=first).json(), event)
        self.assertEqual(metrics(), 1)
        self.assertEqual(
            self.client.post(
                url + "/followups", json=first | {"note": "یادداشت قدیمی"}
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                url + "/followups", headers=self.headers["bob"], json=first
            ).status_code,
            404,
        )
        self.client.post(
            url + "/followups",
            json={"state": "referred", "note": "مشکل دوباره تکرار شد", "last_event": event["id"]},
        ).raise_for_status()
        self.assertEqual(metrics(), 0)
        self.assertEqual(len(self.client.get(url).json()["followups"]), 2)

    def test_operational_mode_requires_login(self):
        from fastapi.testclient import TestClient

        from snaptriage.api import app

        with TestClient(app) as visitor, patch.dict("os.environ", DEMO_MODE="false"):
            self.assertEqual(visitor.get("/v1/tickets").status_code, 401)
            self.assertEqual(visitor.post("/v1/demo-session").status_code, 404)
            self.assertEqual(visitor.get("/v1/config").json(), {"demo": False})
            self.assertEqual(visitor.get("/v1/rubi/scenarios").json(), {})
