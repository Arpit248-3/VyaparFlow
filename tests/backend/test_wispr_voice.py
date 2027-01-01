import asyncio
import json
from base64 import b64encode
from datetime import datetime
from io import BytesIO
from wave import open as open_wav

import pytest
from pydantic import SecretStr

from backend import voice, wispr
from backend.config import settings
from backend.conversations import AMBIGUOUS_COUNT, LineChange, supported_line
from backend.pickup import IST, resolve_pickup
from backend.providers import Transient
from tests.backend.test_inventory import isolated_shop


def clip(language="hinglish"):
    data = BytesIO()
    with open_wav(data, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", ""))
        out.writeframes(bytes(32000))
    return {
        "audio": b64encode(data.getvalue()).decode(),
        "mime": "audio/wav",
        "language": language,
    }


def test_wispr_rest_auth_language_and_one_provider(tmp_path, monkeypatch):
    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "speech_provider", "wispr")
        monkeypatch.setattr(settings, "wispr_flow_api_key", SecretStr("synthetic"))
        calls = []

        def post(url, headers, payload, timeout):
            assert url == "https://platform-api.wisprflow.ai/api/v1/dash/api"
            assert (
                headers["Authorization"]
                == "Bearer " + settings.wispr_flow_api_key.get_secret_value()
            )
            calls.append(payload)
            return {"text": "Do Yatine cupcakes", "detected_language": "hi"}

        monkeypatch.setattr(wispr, "post", post)
        result = (
            shop.post("/api/voice/transcribe", json=clip()).raise_for_status().json()
        )
        assert calls[0]["language"] == ["hi", "en"] and len(calls) == 1
        assert result["provider"] == "wispr" and result["detected_language"] == "hi"
        assert result["warnings"][0]["kind"] == "ambiguous_quantity"
        for language, expected in [("auto", None), ("ml-IN", ["ml"]), ("fr", ["fr"])]:
            shop.post("/api/voice/transcribe", json=clip(language)).raise_for_status()
            assert calls[-1].get("language") == expected
        assert shop.get("/api/bakery").json()["orders"] == []


def test_wispr_uses_only_one_explicit_fallback(monkeypatch):
    monkeypatch.setattr(settings, "speech_provider", "wispr")
    monkeypatch.setattr(settings, "wispr_speech_fallback", "whisper")
    monkeypatch.setattr(settings, "wispr_flow_api_key", SecretStr("synthetic"))
    calls = []

    def unavailable(*args):
        calls.append("wispr")
        raise Transient

    def whisper(*args):
        calls.append("whisper")
        return voice.Transcript(transcript="One cake")

    monkeypatch.setattr(wispr, "transcribe", unavailable)
    monkeypatch.setattr(voice, "whisper", whisper)
    assert voice.transcribe(voice.Audio(**clip())).provider == "whisper"
    assert calls == ["wispr", "whisper"]


def test_stream_relays_partial_and_final_without_business_write(monkeypatch):
    messages = asyncio.Queue()
    sent = []
    replies = []

    class Upstream:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def send(self, raw):
            msg = json.loads(raw)
            sent.append(msg)
            if msg["type"] == "auth":
                await messages.put({"status": "auth"})
            if msg["type"] == "append":
                await messages.put(
                    {"status": "text", "final": False, "body": {"text": "Two"}}
                )
            if msg["type"] == "commit":
                await messages.put(
                    {"status": "text", "final": True, "body": {"text": "Two cakes"}}
                )

        async def recv(self):
            return json.dumps(await messages.get())

        def __aiter__(self):
            return self

        async def __anext__(self):
            return await self.recv()

    class Browser:
        async def receive(self):
            if not any(row["type"] == "append" for row in sent):
                return {"type": "websocket.receive", "bytes": bytes(32000)}
            if any(row["type"] == "commit" for row in sent):
                await asyncio.Event().wait()
            return {"type": "websocket.receive", "text": "commit"}

        async def send_json(self, msg):
            replies.append(msg)

    monkeypatch.setattr(wispr, "key", lambda: "synthetic")
    monkeypatch.setattr(wispr, "connect", lambda *args, **kwargs: Upstream())
    asyncio.run(wispr.relay(Browser(), "hinglish", [], voice.wispr_result))
    assert [entry["type"] for entry in replies] == ["ready", "partial", "final"]
    assert sent[1]["position"] == 0 and sent[2]["total_packets"] == 1
    assert replies[-1]["transcript"] == "Two cakes"


@pytest.mark.parametrize(
    "text",
    [
        "Didi kal evening five baje one kg chocolate cake chahiye.",
        "मुझे कल शाम पाँच बजे एक किलो चॉकलेट केक चाहिए।",
        "ನಾಳೆ ಸಂಜೆ ಐದು ಗಂಟೆಗೆ ಒಂದು ಕೆಜಿ ಚಾಕೊಲೇಟ್ ಕೇಕ್ ಬೇಕು.",
        "நாளை மாலை ஐந்து மணிக்கு ஒரு கிலோ சாக்லேட் கேக் வேண்டும்.",
        "రేపు సాయంత్రం ఐదు గంటలకు ఒక కిలో చాక్లెట్ కేక్ కావాలి.",
        "আগামীকাল বিকেল পাঁচটায় এক কেজি চকলেট কেক চাই।",
        "मला उद्या संध्याकाळी पाच वाजता एक किलो चॉकलेट केक हवा आहे.",
    ],
)
def test_multilingual_transcript_resolves_same_pickup_and_variant(text):
    reference = datetime(2027, 1, 1, 12, tzinfo=IST)
    assert resolve_pickup(text, reference).value == "2027-01-02T17:00"
    item = LineChange(sku="cake-1", operation="set", quantity=1, quote=text)
    assert supported_line(item, text, {"cake-1": "Chocolate cake · 1 kg"})


def test_transcription_guardrails():
    assert AMBIGUOUS_COUNT.search("Do Yatine cupcakes")
    assert {
        w.kind
        for w in voice.inspect_transcript_guardrails(
            "One kilo cake and paanch sau rupaye advance"
        )
    } >= {"weight", "currency_claim"}
    assert (
        resolve_pickup(
            "aaj shaam paanch baje", datetime(2027, 1, 1, 12, tzinfo=IST)
        ).value
        == "2027-01-01T17:00"
    )


def test_stream_route_requires_same_origin_and_keeps_review_only(tmp_path, monkeypatch):
    from starlette.websockets import WebSocketDisconnect

    with isolated_shop(tmp_path, monkeypatch) as shop:
        monkeypatch.setattr(settings, "speech_provider", "wispr")
        monkeypatch.setattr(settings, "wispr_flow_api_key", SecretStr("synthetic"))

        async def relay(socket, language, terms, normalize):
            assert language == "hinglish" and any(
                "cake" in word.lower() for word in terms
            )
            await socket.send_json(
                {"type": "final", **normalize({"text": "Two cakes"}).model_dump()}
            )

        monkeypatch.setattr(wispr, "relay", relay)
        path = "/api/voice/stream?language=hinglish"
        with (
            pytest.raises(WebSocketDisconnect) as denied,
            shop.websocket_connect(path, headers={"origin": "http://other.test"}),
        ):
            pytest.fail("cross-origin socket was accepted")
        assert denied.value.code == 1008
        with shop.websocket_connect(
            path, headers={"origin": "http://testserver"}
        ) as socket:
            assert socket.receive_json()["transcript"] == "Two cakes"
        assert not shop.get("/api/bakery").json()["orders"]
