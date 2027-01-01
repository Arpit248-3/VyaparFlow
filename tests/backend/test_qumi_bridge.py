import json
from datetime import date

import httpx

from backend import qumi_bridge


def test_review_uses_qumi_catalogue_and_retries_without_regenerating(monkeypatch):
    monkeypatch.setattr(qumi_bridge.settings, "qumi_voice_bridge", True)
    monkeypatch.setattr(qumi_bridge.settings, "app_env", "test")
    actual_client = httpx.Client
    saved = {}
    generations = []

    class Provider:
        def generate(self, prompt, transcript, schema):
            assert "Order cake" in prompt and "314" in prompt
            assert transcript == "One fewer cake"
            assert "intent" in schema["properties"]
            generations.append(transcript)
            return json.dumps(
                {
                    "intent": "change",
                    "summary_en": transcript,
                    "items": [{"op": "subtract", "dish_id": 314, "quantity": 1}],
                }
            )

    def route(request):
        assert request.headers["X-Qumi"] == "1"
        if request.url.path == "/api/catalog":
            return httpx.Response(
                200,
                json={"dishes": [{"dish_id": 314, "name": "Order cake"}], "slots": []},
            )
        payload = json.loads(request.content)
        assert payload["source_id"].endswith(":wamid.original")
        if request.url.path == "/api/inbox/review-status":
            return (
                httpx.Response(200, json={"inbox_id": 7, "replayed": True})
                if saved
                else httpx.Response(200, content=b"null")
            )
        assert request.url.path == "/api/inbox"
        saved.update(payload)
        return httpx.Response(200, json={"inbox_id": 7, "replayed": False})

    monkeypatch.setattr(qumi_bridge, "with_provider", lambda call: call(Provider(), 1))
    monkeypatch.setattr(
        qumi_bridge.httpx,
        "Client",
        lambda **args: actual_client(**args, transport=httpx.MockTransport(route)),
    )
    args = {
        "phone": "+919876543210",
        "source_id": "whatsapp:meta_cloud_api:shop:wamid.original",
        "transcript": "One fewer cake",
        "received_date": date(2027, 1, 30),
    }
    assert qumi_bridge.forward(**args) == {"inbox_id": 7, "replayed": False}
    assert qumi_bridge.forward(**args) == {"inbox_id": 7, "replayed": True}
    assert len(generations) == 1
    assert saved["proposal"]["items"] == [
        {"op": "subtract", "dish_id": 314, "quantity": 1}
    ]
