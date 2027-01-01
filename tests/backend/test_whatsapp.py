"""Phase 2 tests for free WhatsApp ingestion (Meta Cloud API, Chat Export, WAHA bridge)."""

import hashlib
import hmac
import io
import json
from zipfile import ZipFile

from pydantic import SecretStr

from backend import voice, whatsapp
from backend.config import settings
from backend.models import Customer, WhatsAppInboundEvent
from tests.backend.test_conversations import decide, item, simulate
from tests.backend.test_inventory import isolated_shop


def _sign_meta(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _sign_waha(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha512).hexdigest()


def test_meta_webhook_challenge_and_hmac_verification(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "whatsapp_verify_token", SecretStr("verify-secret-123"))
        monkeypatch.setattr(settings, "whatsapp_app_secret", SecretStr("app-secret-456"))

        # GET verification challenge
        ok = shop.get(
            "/api/integrations/whatsapp/meta/webhook",
            params={"hub.mode": "subscribe", "hub.verify_token": "verify-secret-123", "hub.challenge": "99887766"},
        )
        assert ok.status_code == 200
        assert ok.text == "99887766"
        assert ok.headers["content-type"].startswith("text/plain")

        bad = shop.get(
            "/api/integrations/whatsapp/meta/webhook",
            params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "99887766"},
        )
        assert bad.status_code == 403

        shop.post("/api/integrations/whatsapp/bind", json={}).raise_for_status()

        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "WABA_1",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "100200"},
                                "statuses": [{"id": "wamid.status1", "status": "delivered"}],
                                "contacts": [
                                    {"wa_id": "919876543210", "profile": {"name": "Ananya"}},
                                    {"user_id": "bsuid_user_77", "profile": {"name": "Username Only Kavya"}},
                                ],
                                "messages": [
                                    {
                                        "id": "wamid.msg1",
                                        "from": "919876543210",
                                        "timestamp": "1798800000",
                                        "type": "text",
                                        "text": {"body": "2 chocolate cupcakes tomorrow 5 pm"},
                                    },
                                    {
                                        "id": "wamid.bsuid1",
                                        "from_user_id": "bsuid_user_77",
                                        "timestamp": "1798800010",
                                        "type": "interactive",
                                        "interactive": {"button_reply": {"id": "btn1", "title": "1 classic brownie"}},
                                    },
                                ],
                            },
                        }
                    ],
                }
            ],
        }
        raw = json.dumps(payload).encode("utf-8")

        # Missing or tampered signature rejected
        assert shop.post("/api/integrations/whatsapp/meta/webhook", content=raw).status_code == 401
        assert (
            shop.post(
                "/api/integrations/whatsapp/meta/webhook",
                content=raw,
                headers={"X-Hub-Signature-256": "sha256=deadbeef"},
            ).status_code
            == 403
        )

        # Valid signature ingests batch + BSUID user and respects wamid idempotency
        simulate(monkeypatch, "order", [item("cupcake", "2 chocolate cupcakes", 2)])
        sig = _sign_meta(raw, "app-secret-456")
        resp = shop.post(
            "/api/integrations/whatsapp/meta/webhook",
            content=raw,
            headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ingested_count"] == 2
        assert body["statuses_logged"] == 1

        # Replay exact webhook -> duplicate ignored, zero duplicate events or proposals
        replay = shop.post(
            "/api/integrations/whatsapp/meta/webhook",
            content=raw,
            headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
        ).raise_for_status().json()
        assert replay["ingested_count"] == 0
        assert replay["duplicates_ignored"] == 2

        events = shop.get("/api/integrations/whatsapp/events").raise_for_status().json()
        assert len(events) == 2
        by_id = {e["external_message_id"]: e for e in events}
        assert by_id["wamid.msg1"]["sender_phone_normalized"] == "919876543210"
        assert by_id["wamid.bsuid1"]["sender_phone_normalized"] is None
        assert by_id["wamid.bsuid1"]["sender_external_id"] == "bsuid_user_77"
        assert by_id["wamid.bsuid1"]["sender_display_name"] == "Username Only Kavya"
        captured = []
        def queue(**data):
            captured.append(data)
            return {"inbox_id": 8, "replayed": False}

        monkeypatch.setattr(whatsapp.qumi_bridge, "forward", queue)
        text = by_id["wamid.msg1"]
        shop.post(f"/api/integrations/whatsapp/events/{text['id']}/qumi",
                  json={"transcript": text["raw_text"]}).raise_for_status()
        assert captured[0]["source_id"].endswith(":wamid.msg1")
        assert captured[0]["phone"] == "+919876543210"
        assert captured[0]["transcript"] == text["raw_text"]
        # Orders remain empty until explicit owner approval
        assert shop.get("/api/bakery").json()["orders"] == []

        # Status endpoint never leaks secrets
        status_text = shop.get("/api/integrations/whatsapp/status").text
        assert "verify-secret-123" not in status_text
        assert "app-secret-456" not in status_text


def test_meta_audio_download_refresh_and_transcription(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "whatsapp_app_secret", SecretStr("audio-secret"))
        monkeypatch.setattr(settings, "whatsapp_access_token", SecretStr("meta-token-xyz"))
        monkeypatch.setattr(settings, "groq_api_key", SecretStr("groq-synth"))
        monkeypatch.setattr(whatsapp, "MEDIA_ROOT", (tmp_path / "wa_media").resolve())
        shop.post("/api/integrations/whatsapp/bind", json={}).raise_for_status()

        calls = {"dl": 0}

        class FakeResp:
            def __init__(self, status_code, json_data=None, content=b""):
                self.status_code = status_code
                self._json = json_data
                self.content = content

            def json(self):
                return self._json

        def fake_get(url, headers=None, timeout=10, follow_redirects=False):
            if "graph.facebook.com" in url:
                return FakeResp(200, {"url": "https://cdn.example.invalid/media1", "mime_type": "audio/ogg; codecs=opus"})
            calls["dl"] += 1
            if calls["dl"] == 1:
                return FakeResp(403)  # expired URL triggers one refresh
            return FakeResp(200, content=b"OggS" + b"\x00" * 200)

        monkeypatch.setattr(whatsapp.httpx, "get", fake_get)
        monkeypatch.setattr(
            voice,
            "transcribe",
            lambda audio, cats=(): voice.TranscriptResult(transcript="3 brownies tomorrow 6 pm"),
        )
        simulate(monkeypatch, "order", [item("brownie", "3 brownies", 3)])

        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "contacts": [{"wa_id": "9880011223", "profile": {"name": "Noor"}}],
                                "messages": [
                                    {
                                        "id": "wamid.audio1",
                                        "from": "9880011223",
                                        "timestamp": "1798800100",
                                        "type": "audio",
                                        "audio": {"id": "MEDIA_99", "mime_type": "audio/ogg; codecs=opus"},
                                    }
                                ],
                            },
                        }
                    ]
                }
            ],
        }
        raw = json.dumps(payload).encode("utf-8")
        resp = shop.post(
            "/api/integrations/whatsapp/meta/webhook",
            content=raw,
            headers={"X-Hub-Signature-256": _sign_meta(raw, "audio-secret")},
        )
        assert resp.status_code == 200
        assert calls["dl"] == 2
        ev = shop.get("/api/integrations/whatsapp/events").json()[0]
        assert ev["transcript_text"] == "3 brownies tomorrow 6 pm"
        assert ev["media_mime_type"] == "audio/ogg"
        assert ev["sender_phone_normalized"] == "919880011223"

        from backend import qumi_bridge

        reviewed = {}

        def capture(**data):
            reviewed.update(data)
            return {"inbox_id": 42, "replayed": False}

        monkeypatch.setattr(qumi_bridge, "forward", capture)
        result = shop.post(
            f"/api/integrations/whatsapp/events/{ev['id']}/qumi",
            json={"transcript": "One fewer brownie, please."},
        ).raise_for_status().json()
        assert result["inbox_id"] == 42
        assert reviewed["source_id"].endswith(":wamid.audio1")
        assert reviewed["phone"] == "+919880011223"
        assert reviewed["transcript"] == "One fewer brownie, please."


def test_whatsapp_chat_export_txt_zip_dedup_and_zip_slip(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(whatsapp, "MEDIA_ROOT", (tmp_path / "wa_media").resolve())

        txt_content = (
            "\u200e01/01/27, 9:00\u202fam - Messages and calls are end-to-end encrypted.\n"
            "01/01/27, 10:15 am - Riya: Need 2 chocolate cupcakes tomorrow 5 pm\n"
            "Please write Happy Birthday.\n"
            "[01/01/2027, 18:05:10] +91 98765 43210: We added 1 brownie for tomorrow 6 pm\n"
            "01/01/27, 18:10 - Priya: <Media omitted>\n"
        ).encode("utf-8")

        first = shop.post(
            "/api/integrations/whatsapp/import-chat",
            files={"file": ("chat.txt", txt_content, "text/plain")},
        ).raise_for_status().json()
        assert first["imported_count"] == 3
        assert first["duplicates_ignored"] == 0
        assert shop.get("/api/bakery").json()["orders"] == []

        # Deterministic deduplication on re-upload
        second = shop.post(
            "/api/integrations/whatsapp/import-chat",
            files={"file": ("chat.txt", txt_content, "text/plain")},
        ).raise_for_status().json()
        assert second["imported_count"] == 0
        assert second["duplicates_ignored"] == 3

        # Analyze imported message -> proposal -> explicit approval
        events = shop.get("/api/integrations/whatsapp/events").json()
        riya_ev = next(e for e in events if e["sender_display_name"] == "Riya")
        assert "Happy Birthday" in riya_ev["raw_text"]
        simulate(monkeypatch, "order", [item("cupcake", "2 chocolate cupcakes", 2)], notes="Happy Birthday")
        analyzed = shop.post(f"/api/integrations/whatsapp/events/{riya_ev['id']}/analyze").raise_for_status().json()
        assert analyzed["proposal"]["total_paise"] == 16000
        assert shop.get("/api/bakery").json()["orders"] == []

        # Patch pickup explicitly to future 2030 and approve
        edited = shop.patch(
            f"/api/proposals/{analyzed['proposal']['id']}",
            json={
                "sku": "cupcake",
                "quantity": 2,
                "pickup": "2030-05-05T17:00",
                "notes": "Happy Birthday",
                "version": analyzed["proposal"]["version"],
            },
        ).raise_for_status().json()
        order = decide(shop, edited).raise_for_status().json()
        assert order["total_paise"] == 16000

        # Zip export with attached .opus voice note
        zip_buf = io.BytesIO()
        with ZipFile(zip_buf, "w") as zf:
            zf.writestr("_chat.txt", "02/01/27, 11:00 am - Meera: PTT-20270102-WA0001.opus (file attached)\n")
            zf.writestr("PTT-20270102-WA0001.opus", b"OggS" + b"\x00" * 150)
        zip_res = shop.post(
            "/api/integrations/whatsapp/import-chat",
            files={"file": ("export.zip", zip_buf.getvalue(), "application/zip")},
        ).raise_for_status().json()
        assert zip_res["imported_count"] == 1
        assert zip_res["events"][0]["message_type"] == "audio"
        assert zip_res["events"][0]["media_local_path"]

        # Zip-Slip path traversal must be rejected
        evil_buf = io.BytesIO()
        with ZipFile(evil_buf, "w") as zf:
            zf.writestr("../../escape.txt", "evil")
        evil = shop.post(
            "/api/integrations/whatsapp/import-chat",
            files={"file": ("evil.zip", evil_buf.getvalue(), "application/zip")},
        )
        assert evil.status_code == 422


def test_waha_bridge_disabled_by_default_and_hmac_sha512(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        shop.post("/api/integrations/whatsapp/bind", json={"waha_session": "bakery-sim"}).raise_for_status()
        envelope = {
            "id": "evt_waha_1",
            "event": "message",
            "session": "bakery-sim",
            "payload": {
                "id": "msg_1",
                "from": "1234567890@lid",
                "fromMe": False,
                "body": "2 brownies tomorrow 5 pm",
                "timestamp": 1798800200,
                "_data": {"notifyName": "LID Customer"},
            },
        }
        raw = json.dumps(envelope).encode("utf-8")

        # Disabled by default -> 403
        assert shop.post("/api/integrations/whatsapp/bridge/waha", content=raw).status_code == 403

        monkeypatch.setattr(settings, "whatsapp_unofficial_bridge_enabled", True)
        monkeypatch.setattr(settings, "waha_webhook_secret", SecretStr("waha-secret-512"))

        # Missing / invalid / wrong-algorithm HMAC rejected
        assert shop.post("/api/integrations/whatsapp/bridge/waha", content=raw).status_code == 401
        assert (
            shop.post(
                "/api/integrations/whatsapp/bridge/waha",
                content=raw,
                headers={"X-Webhook-Hmac": "bad", "X-Webhook-Hmac-Algorithm": "sha512"},
            ).status_code
            == 403
        )
        assert (
            shop.post(
                "/api/integrations/whatsapp/bridge/waha",
                content=raw,
                headers={"X-Webhook-Hmac": _sign_waha(raw, "waha-secret-512"), "X-Webhook-Hmac-Algorithm": "sha256"},
            ).status_code
            == 403
        )

        # Valid HMAC-SHA512 ingests @lid sender cleanly
        sig = _sign_waha(raw, "waha-secret-512")
        res = shop.post(
            "/api/integrations/whatsapp/bridge/waha",
            content=raw,
            headers={"X-Webhook-Hmac": sig, "X-Webhook-Hmac-Algorithm": "sha512"},
        ).raise_for_status().json()
        assert res["status"] == "ok"
        assert res["event"]["sender_phone_normalized"] is None
        assert res["event"]["sender_external_id"] == "1234567890@lid"

        # Replay envelope id -> duplicate ignored
        dup = shop.post(
            "/api/integrations/whatsapp/bridge/waha",
            content=raw,
            headers={"X-Webhook-Hmac": sig, "X-Webhook-Hmac-Algorithm": "sha512"},
        ).raise_for_status().json()
        assert dup["status"] == "duplicate_ignored"

        # fromMe == True echoes ignored
        echo = {
            **envelope,
            "id": "evt_waha_echo",
            "payload": {**envelope["payload"], "fromMe": True},
        }
        echo_raw = json.dumps(echo).encode("utf-8")
        echo_res = shop.post(
            "/api/integrations/whatsapp/bridge/waha",
            content=echo_raw,
            headers={"X-Webhook-Hmac": _sign_waha(echo_raw, "waha-secret-512"), "X-Webhook-Hmac-Algorithm": "sha512"},
        ).raise_for_status().json()
        assert echo_res == {"status": "ignored", "reason": "from_me"}


def test_local_dev_signed_webhook_self_test(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        res = shop.post(
            "/api/integrations/whatsapp/test-webhook",
            json={
                "customer_name": "Dev Test Priya",
                "sender_phone": "9880099887",
                "message_text": "1 kg cake tomorrow 5 pm",
            },
        ).raise_for_status().json()
        assert res["local_dev_test"] is True
        assert res["hmac_verified"] is True
        assert res["ingested_count"] == 1
        assert res["events"][0]["sender_phone_normalized"] == "919880099887"
        assert shop.get("/api/bakery").json()["orders"] == []
        from sqlalchemy.orm import Session

        from backend import database
        with Session(database.engine) as db:
            assert db.query(Customer).count() == 1
            assert db.query(WhatsAppInboundEvent).count() == 1
