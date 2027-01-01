"""Run the handoff examples against an isolated Qumi inbox without calling an AI."""

import json
import secrets
import sys
from hashlib import sha256
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from backend.qumi_contract import HANDOFF, validate_proposal


def main():
    sys.path.insert(0, str(HANDOFF.parents[1] / "qumi-app"))
    from qumi.api import create_app

    examples = json.loads((HANDOFF / "inbox-examples.json").read_text(encoding="utf8"))
    with TemporaryDirectory() as folder:
        app = create_app(f"sqlite:///{folder}/desk.db", secrets.token_bytes(32))
        with TestClient(app, headers={"X-Qumi": "1"}) as client:
            catalogue = client.get("/api/catalog").raise_for_status().json()
            # Recreate the sample slot IDs in the isolated database.
            last_slot = max(row["proposal"].get("slot_id", 0) for row in examples)
            for hour in range(last_slot):
                client.put(
                    "/api/capacity-slots",
                    json={
                        "production_date": catalogue["today"],
                        "start_hour": hour,
                        "end_hour": hour + 1,
                        "units": 1,
                    },
                ).raise_for_status()
            catalogue = client.get("/api/catalog").raise_for_status().json()
            before = client.get("/api/desk").raise_for_status().json()["orders"]
            for example in examples:
                proposal = validate_proposal(example["proposal"], catalogue)
                review = {
                    "source_id": example["source_id"],
                    "phone": example["phone"],
                    "review_digest": sha256(json.dumps(example).encode()).hexdigest(),
                }
                payload = {**review, "proposal": proposal}
                result = (
                    client.post("/api/inbox", json=payload).raise_for_status().json()
                )
                assert not result["replayed"]
                expected = {**result, "replayed": True}
                assert client.post("/api/inbox", json=payload).json() == expected
                assert (
                    client.post("/api/inbox/review-status", json=review).json()
                    == expected
                )
                conflict = {**review, "review_digest": secrets.token_hex(32)}
                assert (
                    client.post("/api/inbox/review-status", json=conflict).status_code
                    == 409
                )
                if proposal["intent"] == "clarify":
                    url = f"/api/inbox/{result['inbox_id']}/draft"
                    assert client.post(url, json={}).status_code == 409
            assert len(client.get("/api/inbox").json()) == len(examples)
            assert client.get("/api/desk").json()["orders"] == before
            print(
                f"{len(examples)} proposals queued and replayed, conflicts blocked, orders unchanged"
            )


if __name__ == "__main__":
    main()
