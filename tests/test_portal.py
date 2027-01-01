from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from snaptriage import auth, db, model_triage, usage
from snaptriage.api import app
from snaptriage.rubi_schema import SCENARIOS
from tests.support import ApiDatabaseCase


class PortalTests(ApiDatabaseCase):
    def hosted_report(self, responses, *, image=False):
        files = {"description": (None, "پنل خطای ۵۰۰ می‌دهد")}
        if image:
            sample = Path(__file__).resolve().parents[1] / "web/public/samples/bsod-battery.png"
            files["image"] = ("test.png", sample.read_bytes(), "image/png")
        with (
            patch.dict(
                "os.environ",
                DEMO_MODE="false",
                RUBI_INLINE_JOBS="1",
                SNAPTRIAGE_TRIAGE="gemini",
                SNAPTRIAGE_VISION="gemini",
                SNAPTRIAGE_GEMINI_MODEL="gemini-3.1-flash-lite",
                SNAPTRIAGE_PRICES_JSON='{"gemini-3.1-flash-lite":{"input":0.25,"cached":0.025,"output":1.5,"version":"test"}}',
                RUBI_AI_USD_TOTAL="0.30",
            ),
            patch("snaptriage.vision.provider_key", return_value=uuid4().hex),
            patch("httpx.HTTPTransport.handle_request", side_effect=responses) as send,
        ):
            response = self.client.post("/v1/tickets", files=files)
            response.raise_for_status()
        # Disable hosted processing before reading: no polling should be necessary.
        ticket = self.client.get(response.json()["url"]).json()
        assert ticket["workflow"] == "support"
        assert send.call_count == len(responses)
        assert send.call_args_list[0].args[0].extensions["timeout"]["read"] == 10
        return ticket

    def test_hosted_timeout_retries_once_without_polling(self):
        answer = httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": '{"review":true,"question":"خطا چه زمانی رخ داد؟"}'}]
                        }
                    }
                ],
                "usageMetadata": {"promptTokenCount": 105, "totalTokenCount": 131},
            },
        )
        ticket = self.hosted_report([httpx.ReadTimeout("late"), answer])
        assert ticket["outcome"]["decision_source"] == "model"
        rows = [r for r in usage.details("local-demo", ticket["id"]) if r["tariff"] == "test"]
        assert [r["error_code"] for r in rows] == ["ReadTimeout", None]
        assert rows[0]["cost_usd"] is None and rows[1]["cost_usd"] > 0

    def test_hosted_image_timeout_preserves_text_attempt_and_local_result(self):
        ticket = self.hosted_report(
            [httpx.ReadTimeout("late"), httpx.ConnectTimeout("slow")], image=True
        )
        assert ticket["has_image"] and ticket["observations"]["image"]["state"] == "unavailable"
        assert ticket["outcome"]["route_category"] == "platform_tech"
        assert ticket["outcome"]["provider_error"] == "vision_transport"
        rows = [r for r in usage.details("local-demo", ticket["id"]) if r["tariff"] == "test"]
        assert [r["stage"] for r in rows] == ["image", "merge"]

    def test_provider_backoff_does_not_block_hosted_ticket(self):
        ticket = self.hosted_report(
            [httpx.Response(503, headers={"Retry-After": "120"})], image=True
        )
        assert ticket["outcome"]["provider_error"] == "provider_backoff"
        assert ticket["outcome"]["decision_source"] == "local"

    def member(self):
        name, password = uuid4().hex, uuid4().hex
        body = {"role": "ambassador", "username": name, "password": password}
        self.client.post("/v1/members", json=body, headers=self.headers["dana"]).raise_for_status()
        return name, password, {"Authorization": "Bearer " + auth.login(name, password)}

    def test_scoped_conversation_and_queue(self):
        _, _, owner = self.member()
        _, _, other = self.member()
        urls = []
        for route in ("self_fix", "asset_recovery"):
            res = self.client.post(
                "/v1/tickets",
                headers=owner,
                files={"description": (None, SCENARIOS[route]["description"])},
            )
            res.raise_for_status()
            urls.append(res.json()["url"])
        self.drain()
        url = urls[0]
        ticket = self.client.get(url, headers=owner).json()
        assert ticket["workflow"] == "ambassador"
        assert [m["sender"] for m in ticket["messages"]] == ["system"]
        assert not {"outcome", "observations", "followups", "history"} & ticket.keys()
        assert self.client.get(urls[1], headers=owner).json()["messages"] == []
        assert self.client.get("/v1/tickets", headers=other).json()["items"] == []
        assert self.client.get(url, headers=other).status_code == 404
        for path in (
            "/v1/members",
            "/v1/activity",
            "/v1/metrics",
            url + "/github-issue",
            url + "/usage",
            "/v1/guides",
        ):
            assert self.client.get(path, headers=owner).status_code == 403
        path = url + "/conversation"
        assert (
            self.client.post(
                path, json={"action": "reply", "body": "x", "revision": 0}, headers=owner
            ).status_code
            == 403
        )
        action = {"action": "escalate", "revision": 0}
        assert self.client.post(path, json=action, headers=other).status_code == 404
        self.client.post(path, json=action, headers=owner).raise_for_status()
        self.client.post(
            path, json={"action": "reply", "body": "پاسخ تأییدشده", "revision": 1}
        ).raise_for_status()
        assert self.client.post(path, json=action, headers=owner).status_code == 409
        self.client.post(
            path, json={"action": "resolve", "revision": 2}, headers=owner
        ).raise_for_status()
        final = self.client.get(url, headers=owner).json()
        assert final["workflow"] == "closed" and len(final["messages"]) == 4
        queue = self.client.get("/v1/tickets?workflow=support").json()["items"]
        assert [str(row["id"]) for row in queue] == [urls[1].split("/")[-1]]
        with db.connection() as cur:
            cur.execute("SELECT count(*) AS n FROM jobs")
            assert cur.fetchone()["n"] == 0

    def test_model_template_sender_activity_and_resolution_metric(self):
        _, _, owner = self.member()
        body = {
            "description": (None, "سایت گوگل در مرورگر باز نمی‌شود"),
            "device_serial": (None, "RT-TEST-02"),
        }
        url = self.client.post("/v1/tickets", files=body, headers=owner).json()["url"]
        with (
            patch.dict("os.environ", SNAPTRIAGE_TRIAGE="gemini"),
            patch(
                "snaptriage.vision.generate",
                return_value=model_triage.Answer(template="web_access"),
            ) as generate,
        ):
            self.drain()
        generate.assert_called_once()
        row = self.client.get(url, headers=owner).json()
        assert row["messages"][0]["sender"] == "model" and row["workflow"] == "ambassador"
        self.client.post(
            url + "/conversation", headers=owner, json={"revision": 0, "action": "resolve"}
        ).raise_for_status()
        lead = self.headers["dana"]
        events = self.client.get("/v1/activity", headers=lead).json()
        assert [e["action"] for e in events if e["target"] == row["id"]] == [
            "resolve",
            "model_reply",
            "submitted",
        ]
        assert all(
            e["device_serial"] == "RT-TEST-02" and e["workflow"] == "closed"
            for e in events
            if e["target"] == row["id"]
        )
        assert self.client.get("/v1/metrics?days=30", headers=lead).json()["auto_resolved"] == 1

    def test_full_activity_history_and_stable_pages(self):
        lead = self.headers["dana"]
        with db.connection() as cur:
            cur.execute("""INSERT INTO portal_activity(environment,actor,action,target)
                SELECT 'local-demo','dana','created_member','user-'||i FROM generate_series(1,54) i""")
            cur.execute("""INSERT INTO portal_activity(environment,actor,action,target)
                SELECT 'local-demo','dana','enabled_member','user-1' FROM generate_series(1,60)""")
        url = "/v1/activity/groups"
        first = self.client.get(url, headers=lead).json()
        assert len(first["items"]) == 50 and first["next_offset"] == 50
        with db.connection() as cur:
            cur.execute(
                "INSERT INTO portal_activity(environment,actor,action,target) VALUES ('local-demo','dana','created_member','newest')"
            )
        second = self.client.get(
            url, params={"offset": 50, "until": first["until"]}, headers=lead
        ).json()
        assert len(second["items"]) == 4 and second["next_offset"] is None
        assert len({g["target"] for g in first["items"] + second["items"]}) == 54
        filtered = self.client.get(
            url, params={"action": "enabled_member", "q": "USER-1"}, headers=lead
        ).json()
        assert [x["target"] for x in filtered["items"]] == ["user-1"]
        route = "/v1/activity/history?kind=account&target=user-1"
        assert len(self.client.get(route, headers=lead).json()) == 61
        assert self.client.get(route, headers=self.headers["bob"]).json() == []
        assert self.client.get(url).status_code == 403

    def test_private_attachment_scope(self):
        _, _, owner = self.member()
        _, _, other = self.member()
        data = (
            Path(__file__).resolve().parents[1] / "web/public/samples/network-clock.png"
        ).read_bytes()
        files = {"description": (None, "test image"), "image": ("image.png", data, "image/png")}
        url = self.client.post("/v1/tickets", files=files, headers=owner).json()["url"]
        assert self.client.get(url, headers=owner).json()["has_image"]
        for headers in (owner, self.headers["dana"]):
            result = self.client.get(url + "/attachment", headers=headers)
            assert result.headers["content-type"] == "image/png" and result.content.startswith(
                b"\x89PNG"
            )
        for headers in (other, self.headers["bob"]):
            assert self.client.get(url + "/attachment", headers=headers).status_code == 404

    def test_login_role_cookie_and_revocation(self):
        name, pw, headers = self.member()
        params = {"username": name, "password": pw, "role": "lead"}
        ajax = {"X-Rubi-Request": "portal"}
        assert self.client.post("/v1/auth/session", json=params, headers=ajax).status_code == 401
        result = self.client.post(
            "/v1/auth/session", json={"username": name, "password": pw}, headers=ajax
        )
        assert result.status_code == 200
        assert result.json() == {"role": "ambassador", "username": name}
        cookie = result.headers["set-cookie"].lower()
        assert all(v in cookie for v in ("httponly", "secure", "samesite=strict"))
        assert (
            self.client.patch(
                "/v1/members/" + name, json={"active": False}, headers=headers
            ).status_code
            == 403
        )
        self.client.patch(
            "/v1/members/" + name, json={"active": False}, headers=self.headers["dana"]
        ).raise_for_status()
        assert self.client.get("/v1/me", headers=headers).status_code == 401
        assert auth.login(name, pw) is None
        for username, password, expected in (
            (uuid4().hex, pw, "وجود ندارد"),
            (name, pw, "مدیر دسترسی این حساب را غیرفعال"),
            (name, pw + "x", "رمز عبور درست نیست"),
        ):
            denied = self.client.post(
                "/v1/auth/session", json={"username": username, "password": password}, headers=ajax
            )
            assert denied.status_code == 401 and expected in denied.json()["message"]
        actions = self.client.get("/v1/activity", headers=self.headers["dana"]).json()
        assert actions[0]["action"] == "disabled_member"

    def test_report_and_model_reservations(self):
        with patch.dict("os.environ", RUBI_REPORTS_PER_HOUR="1"):
            payload = {"description": "test"}
            first = self.post(payload)
            assert (
                first.status_code == 202 and self.post(payload).json()["id"] == first.json()["id"]
            )
            assert self.post(payload, key="other").status_code == 429
        job = {"ticket_id": first.json()["id"], "stage": "merge", "attempts": 1}

        def reserve(_):
            token = usage.current_job.set(job)
            try:
                usage.remote_start("fixture", 1600)
                return True
            except usage.BudgetLimit:
                return False
            finally:
                usage.current_job.reset(token)

        with patch.dict(
            "os.environ",
            SNAPTRIAGE_PRICES_JSON='{"fixture":{"input":1,"cached":1,"output":2,"version":"test"}}',
            RUBI_AI_USD_24H="5",
        ):
            with ThreadPoolExecutor(5) as pool:
                assert sum(pool.map(reserve, range(5))) == 2
            job["ticket_id"] = self.post({"description": "second"}, key="other").json()["id"]
            with patch.dict("os.environ", RUBI_AI_CALLS_24H="2"):
                assert not reserve(None)
            with patch.dict("os.environ", RUBI_AI_USD_24H="2.5"):
                assert not reserve(None)
            assert reserve(None)

    def test_inline_worker_only_processes_requested_ticket(self):
        body = {"description": SCENARIOS["self_fix"]["description"]}
        first = self.post(body).json()["url"]
        with patch.dict("os.environ", RUBI_INLINE_JOBS="1"):
            second = self.post(body, key="second").json()["url"]
        assert self.client.get(second).json()["workflow"] != "processing"
        assert self.client.get(first).json()["workflow"] == "processing"

    def test_unknown_charge_keeps_its_reservation(self):
        ticket = self.post({"description": "billing"}).json()["id"]
        job = {"ticket_id": ticket, "stage": "merge", "attempts": 1}
        tariff = '{"fixture":{"input":1,"cached":0.5,"output":2,"version":"test"}}'
        token = usage.current_job.set(job)
        self.addCleanup(usage.current_job.reset, token)
        with patch.dict("os.environ", SNAPTRIAGE_PRICES_JSON=tariff, RUBI_AI_USD_24H="2"):
            call = usage.remote_start("fixture", 1600)
            usage.remote_end(call, {"promptTokenCount": 100, "totalTokenCount": 80})
            with pytest.raises(usage.BudgetLimit):
                usage.remote_start("fixture", 1600)
            with patch.dict("os.environ", RUBI_AI_USD_24H="3"):
                with patch.dict("os.environ", RUBI_AI_USD_TOTAL="2"):
                    with pytest.raises(usage.BudgetLimit):
                        usage.remote_start("fixture", 1600)
                call = usage.remote_start("fixture", 1600)
                usage.remote_end(
                    call,
                    {
                        "promptTokenCount": 100,
                        "cachedContentTokenCount": 40,
                        "totalTokenCount": 125,
                    },
                )
        report = usage.report("local-demo", 30)
        assert report["unknown_calls"] == 1
        assert report["remote_tokens"] == 125
        assert report["known_usd"] == Decimal("0.00013")

    def test_login_throttle(self):
        with patch("snaptriage.auth._password_hash", return_value=b"x"):
            for _ in range(10):
                assert (
                    self.client.post(
                        "/v1/auth/login", data={"username": "missing", "password": "bad"}
                    ).status_code
                    == 401
                )
            assert (
                self.client.post(
                    "/v1/auth/login", data={"username": "missing", "password": "bad"}
                ).status_code
                == 429
            )

    def test_cookie_write_and_logout(self):
        name, pw, _ = self.member()
        ajax = {"X-Rubi-Request": "portal"}
        with TestClient(app, base_url="https://testserver") as browser:
            body = {"username": name, "password": pw, "role": "ambassador"}
            assert browser.post("/v1/auth/session", json=body).status_code == 403
            browser.post("/v1/auth/session", json=body, headers=ajax).raise_for_status()
            assert browser.get("/v1/me").json()["username"] == name
            assert browser.post("/v1/auth/logout").status_code == 403
            assert browser.post("/v1/auth/logout", headers=ajax).status_code == 204
            assert browser.get("/v1/me").status_code == 401

    def test_legacy_password_upgrade(self):
        name, pw, _ = self.member()
        salt = b"a" * 16
        with db.connection() as cur:
            cur.execute(
                "UPDATE operators SET salt=%s,password_hash=%s,hash_n=32768 WHERE username=%s",
                (salt, auth._password_hash(pw, salt, 32768), name),
            )
        assert auth.login(name, pw)
        with db.connection() as cur:
            cur.execute("SELECT hash_n FROM operators WHERE username=%s", (name,))
            assert cur.fetchone()["hash_n"] == auth.SCRYPT_N


@pytest.mark.parametrize("tariff", ["{", "null", "[]", '{"fixture": {"input": "bad"}}'])
def test_invalid_tariffs_block_model_calls(tariff):
    with patch.dict("os.environ", SNAPTRIAGE_PRICES_JSON=tariff):
        token = usage.current_job.set({"ticket_id": "test"})
        try:
            with pytest.raises(usage.BudgetLimit):
                usage.remote_start("fixture", 1600)
        finally:
            usage.current_job.reset(token)


def test_conflicting_image_signal_blocks_automatic_reply():
    job = {
        "reporter": "s",
        "description": SCENARIOS["self_fix"]["description"],
        "log_text": "",
        "observations": {
            "search": [{"doc_id": "R2"}],
            "image": {"state": "readable", "findings": [{"quote": "POWER_STATE_FAILURE"}]},
        },
    }
    assert model_triage.approved_reply(job, *model_triage.offline(job)) is None
