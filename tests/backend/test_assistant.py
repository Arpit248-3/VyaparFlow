from base64 import b64encode
from io import BytesIO
from wave import open as open_wav

import pytest
from pydantic import SecretStr

from backend import voice
from backend.config import settings
from tests.backend.test_inventory import isolated_shop


def clip(seconds=1):
    stream = BytesIO()
    with open_wav(stream, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", ""))
        audio.writeframes(b"\x01\x02" * 8000 * seconds)
    return {"mime": "audio/wav", "audio": b64encode(stream.getvalue()).decode(), "language": "ta-IN"}


@pytest.mark.parametrize(("outcome", "status", "calls"), [
    ("valid", 200, 1), ("empty", 422, 1), ("invalid", 503, 1), ("timeout", 200, 2), ("quota", 200, 2),
])
def test_speech_provider_boundary(tmp_path, monkeypatch, outcome, status, calls):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "speech_provider", "whisper")
        monkeypatch.setattr(settings, "gemini_speech_fallback", True)
        monkeypatch.setattr(settings, "groq_api_key", SecretStr("synthetic"))
        monkeypatch.setattr(settings, "gemini_api_key", SecretStr("synthetic"))
        seen = []

        def post(url, headers, payload, timeout, **kwargs):
            seen.append(url)
            if len(seen) == 1:
                assert url.endswith("/audio/transcriptions")
                assert payload["language"] == "ta"
                assert kwargs["files"]["file"][2] == "audio/wav"
                if outcome == "timeout":
                    raise voice.Transient
                if outcome == "quota":
                    raise voice.Unavailable
                if outcome == "invalid":
                    return {}
                return {"text": "" if outcome == "empty" else "மூன்று கேக்"}
            assert "generativelanguage.googleapis.com" in url
            return {"candidates": [{"finishReason": "STOP", "content": {"parts": [
                {"text": '{"transcript":"மூன்று கேக்"}'}
            ]}}]}

        monkeypatch.setattr(voice, "post", post)
        before = shop.get("/api/bakery").json()
        response = shop.post("/api/voice/transcribe", json=clip())
        assert response.status_code == status and len(seen) == calls
        if status == 200:
            assert response.json()["transcript"] == "மூன்று கேக்"
        assert shop.get("/api/bakery").json() == before
        assert shop.post("/api/voice/transcribe", json=clip(16)).status_code == 422
        assert len(seen) == calls


def test_grounded_questions_and_unsupported_promises(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        shop.post("/api/demo/sessions?sample_week=true").raise_for_status()
        original = shop.get("/api/bakery").json()
        pending = shop.post("/api/questions", json={"text": "Which orders are pending?"}).json()
        assert [row["customer"] for row in pending["rows"]] == ["Riya"]
        for text in (
            "कौन से ऑर्डर बाकी हैं?",
            "ಯಾವ ಆರ್ಡರ್‌ಗಳು ಬಾಕಿಯಿವೆ?",
            "எந்த ஆர்டர்கள் நிலுவையில் உள்ளன?",
            "ఏ ఆర్డర్లు పెండింగ్‌లో ఉన్నాయి?",
        ):
            assert shop.post("/api/questions", json={"text": text}).json() == pending
        summary = shop.post("/api/questions", json={"text": "Aaj ka summary"}).json()
        assert summary["day"] == original["day"]
        assert shop.post("/api/questions", json={"text": "Delete all orders"}).json()["kind"] == "unknown"
        issues = shop.post("/api/replies/check", json={
            "text": "Guaranteed delivery, nut-free and paid in full. Refund sent. Confirmed."
        }).json()["issues"]
        assert set(issues) == {"guarantee", "delivery", "allergy", "payment", "refund", "confirmation"}
        riya = next(order for order in original["orders"] if order["customer"] == "Riya")
        draft = {
            "text": "Your order is confirmed",
            "order_id": riya["id"],
            "revision": riya["revision"],
            "outstanding_paise": 30000,
        }
        assert shop.post("/api/replies/check", json=draft).json()["issues"] == []
        for text, expected in (
            ("Peanut-free and safe for children", "allergy"),
            ("Pickup at 6 for sure", "guarantee"),
            ("We deliver to your door", "delivery"),
            ("You get 15% off", "discount"),
            ("We have cupcakes available", "stock"),
            ("Your payment is confirmed for ₹900", "payment"),
            ("No balance left", "payment"),
        ):
            result = shop.post("/api/replies/check", json={**draft, "text": text})
            assert expected in result.raise_for_status().json()["issues"]
        safe = "Could you confirm your preferred time and quantity?"
        assert shop.post("/api/replies/check", json={"text": safe}).json()["issues"] == []
        for change in ({"revision": riya["revision"] + 1}, {"outstanding_paise": 0}):
            assert shop.post("/api/replies/check", json={**draft, **change}).status_code == 409
        assert shop.get("/api/bakery").json() == original


def test_preference_and_slip_revision(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        shop.post("/api/demo/sessions?sample_week=true").raise_for_status()
        order = next(o for o in shop.get("/api/bakery").json()["orders"] if o["customer"] == "Riya")
        pref = shop.post("/api/threads/" + order["thread_id"] + "/preference",
                         json={"note": "No ribbon", "request_key": "p1"}).raise_for_status().json()
        assert pref["note"] == "No ribbon"
        path = "/api/orders/" + order["id"] + "/acknowledge"
        assert shop.post(path, json={"revision": order["revision"] + 1, "request_key": "bad"}).status_code == 409
        data = {"revision": order["revision"], "request_key": "ack"}
        result = shop.post(path, json=data).raise_for_status().json()
        assert shop.post(path, json=data).json() == result
        state = shop.get("/api/bakery").json()
        assert next(o for o in state["orders"] if o["id"] == order["id"]) == order
        assert [row["kind"] for row in state["history"]].count("acknowledge") == 1


def test_transcription_validation_and_manual_recovery(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        before = shop.get("/api/bakery").json()
        data = {"audio": "not valid", "mime": "audio/wav", "language": "hi-IN"}
        assert shop.post("/api/voice/transcribe", json=data).status_code == 422
        data["audio"] = b64encode(b"RIFF" + bytes(200)).decode()
        assert shop.post("/api/voice/transcribe", json=data).status_code == 503
        assert shop.get("/api/bakery").json() == before


def test_manual_followups_still_require_scoped_owner_actions(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        shop.post("/api/demo/sessions?sample_week=true").raise_for_status()
        initial = shop.get("/api/bakery").json()
        order = next(row for row in initial["orders"] if row["customer"] == "Riya")
        other = next(row for row in initial["orders"] if row["customer"] != "Riya")
        followup = {"customer": "Riya", "thread_id": order["thread_id"]}
        claim = shop.post("/api/messages", json={
            **followup, "source": "Paid a hundred", "review_as": "claim", "import_key": "claim",
        }).raise_for_status().json()
        record_claim = {
            "message_id": claim["id"], "amount_paise": 10000, "reference": "voice-claim",
            "request_key": "record-claim",
        }
        recorded = shop.post(f"/api/orders/{order['id']}/claims", json=record_claim).raise_for_status()
        assert recorded.json()["status"] == "reported"
        assert shop.get("/api/bakery").json()["day"]["outstanding_paise"] == initial["day"]["outstanding_paise"]

        cancellation = shop.post("/api/messages", json={
            **followup, "source": "Please cancel my pickup", "review_as": "cancel", "import_key": "cancel",
        }).raise_for_status().json()
        cancel = {"action": "cancel", "message_id": cancellation["id"], "request_key": "voice-cancel"}
        wrong_order = shop.post(f"/api/orders/{other['id']}/stage", json={**cancel, "revision": other["revision"]})
        assert wrong_order.status_code == 422
        path = f"/api/orders/{order['id']}/stage"
        assert shop.post(path, json={**cancel, "revision": order["revision"] + 1}).status_code == 409
        data = {**cancel, "revision": order["revision"]}
        receipt = shop.post(path, json=data).raise_for_status().json()
        assert receipt["status"] == "cancelled"
        assert shop.post(path, json=data).json() == receipt
        final = shop.get("/api/bakery").json()
        assert [event["kind"] for event in final["history"]].count("cancel") == 1
        assert {claim["id"], cancellation["id"]}.isdisjoint(draft["id"] for draft in final["drafts"])


def test_whisper_prompt_budget_temperature_and_hinglish_autodetect(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "speech_provider", "whisper")
        monkeypatch.setattr(settings, "groq_api_key", SecretStr("synthetic"))
        captured = []

        def fake_post(url, headers, payload, timeout, **kwargs):
            captured.append(payload)
            return {"text": "Do Yatine Chocolate Cupcakes Chahi, ₹5000 advance aaj evening 5 baje"}

        monkeypatch.setattr(voice, "post", fake_post)
        hinglish_clip = {**clip(), "language": "hinglish"}
        res = shop.post("/api/voice/transcribe", json=hinglish_clip).raise_for_status().json()
        assert captured[-1]["temperature"] == "0"
        assert "language" not in captured[-1]
        prompt = captured[-1]["prompt"]
        assert voice.estimate_whisper_tokens(prompt) < 224
        for term in ("eggless", "cupcakes", "INR", "UPI", "aaj", "kal", "parso", "do ya teen"):
            assert term in prompt
        assert "Eggless chocolate cake" in prompt
        warning_kinds = {w["kind"] for w in res["warnings"]}
        assert {"ambiguous_quantity", "currency_claim", "pickup_timing"}.issubset(warning_kinds)
        assert shop.get("/api/bakery").json()["orders"] == []

        hindi_clip = {**clip(), "language": "hi-IN"}
        shop.post("/api/voice/transcribe", json=hindi_clip).raise_for_status()
        assert captured[-1]["language"] == "hi"
        assert captured[-1]["temperature"] == "0"


def test_r5_status_flags_and_speech_runner_dry_run(tmp_path, monkeypatch):
    from scripts import speech_evaluation

    with isolated_shop(tmp_path, monkeypatch) as shop:
        public_status = shop.get("/api/speech/status").raise_for_status().json()["items"]
        bakery_status = shop.get("/api/bakery").raise_for_status().json()["speech_status"]
        assert public_status == bakery_status
        by_key = {row["key"]: row for row in public_status}
        assert len(by_key) == 6
        assert by_key["voice_provider_integration"]["status"] == "VERIFIED"
        assert by_key["english_synthetic_transcription"]["status"] == "VERIFIED"
        assert by_key["hinglish_ambiguity_handling"]["status"] == "SAFEGUARD_IMPLEMENTED"
        assert by_key["regional_language_speech_accuracy"]["status"] == "PENDING"
        assert by_key["physical_microphone_testing"]["status"] == "PENDING"
        assert by_key["native_speaker_validation"]["status"] == "PENDING"

    labels_dir = tmp_path / "multilingual"
    labels_dir.mkdir()
    labels_dir.joinpath("labels.json").write_text(
        '[{"file": "hinglish.wav", "language": "Hinglish", "reference": "Riya ke order mein do ya teen brownies add kar do", "expected": "CLARIFICATION_REQUIRED"}]',
        encoding="utf-8",
    )
    summary = speech_evaluation.dry_run(labels_dir)
    assert summary["mode"] == "dry_run"
    assert summary["prompt_tokens"] < 224
    assert summary["ready_for_live"] is False

    stream = BytesIO()
    with open_wav(stream, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes(b"\x01\x02" * 16000)
    labels_dir.joinpath("hinglish.wav").write_bytes(stream.getvalue())

    monkeypatch.setattr(speech_evaluation, "sleep", lambda *_: None)
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("synthetic"))
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("synthetic"))

    def mocked_transcribe(audio_payload, catalogue_names=()):
        if settings.speech_provider == "whisper":
            return voice.TranscriptResult(
                transcript="Do Yatine Chocolate Cupcakes Chahi, pick up at 5 p.m.",
                warnings=voice.inspect_transcript_guardrails("Do Yatine Chocolate Cupcakes Chahi, pick up at 5 p.m."),
            )
        return voice.TranscriptResult(transcript="Duolingo chocolate cupcakes chahai pick up at 5:00 p.m.")

    monkeypatch.setattr(voice, "transcribe", mocked_transcribe)
    speech_evaluation.evaluate(labels_dir)
    report_files = list(labels_dir.glob("speech-*.json"))
    assert len(report_files) == 1
    assert "Do Yatine" in report_files[0].read_text(encoding="utf-8")
