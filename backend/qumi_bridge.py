"""Send reviewed voice requests to the local Qumi owner inbox."""

import json
from datetime import date
from hashlib import sha256

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.config import settings
from backend.interpretation import with_provider
from backend.providers import InvalidOutput, Transient, Unavailable
from backend.quantities import AMBIGUOUS_COUNT


class ReviewedTranscript(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    transcript: str = Field(min_length=1, max_length=1600)


def enabled():
    return settings.app_env != "production" and settings.qumi_voice_bridge


def extract(transcript, catalogue, received_date, *, context=None):
    # The optional local desk files are not needed by standalone VyaparFlow.
    from backend.qumi_contract import HANDOFF, generation_schema, validate_proposal

    match = AMBIGUOUS_COUNT.search(transcript)
    if match:
        options = match.choices
        question = "How many items would you like?"
        if options:
            alternatives = " or ".join(map(str, options))
            question = f"Did you mean {alternatives} items, or another quantity?"
        if match.adjacent:
            question = "Multiple numbers were heard together. " + question
        return validate_proposal(
            {
                "intent": "clarify",
                "summary_en": "Ambiguous quantity.",
                "question": question,
            },
            catalogue,
        )

    handoff = (HANDOFF / "ai-handoff.md").read_text(encoding="utf-8")
    prompt = handoff.split("```text\n", 1)[1].split("```", 1)[0]
    schema = generation_schema()
    context = {
        **(context or {}),
        "message_date": received_date.isoformat(),
        "timezone": "Asia/Kolkata",
        "dishes": catalogue["dishes"],
        "slots": [
            {
                key: slot[key]
                for key in ("id", "production_date", "start_hour", "end_hour")
            }
            for slot in catalogue["slots"]
        ],
    }
    prompt += (
        "\nUse only explicit Qumi order numbers. For required but unused fields use null, "
        "items=[] and clear_slot=false. In any language or mixed script, alternatives, "
        "ranges, uncertain speech or multiple possible counts require clarify. Never choose "
        "an endpoint. Distinguish explicit corrections from alternatives. "
        "Separate dates and clock hours from item counts. When resolved_pickup_ist "
        "has a value, use its date for pickup_date. Keep the pickup hour out of "
        "item quantities, finishing slots and inscription notes. For unsupported "
        "requests including payments ask for clarification. Summarize only the requested "
        "operations in English for owner review. Catalogue and date context: "
        + json.dumps(context)
    )

    def generate(provider, attempts):
        instruction = prompt
        for _ in range(attempts):
            try:
                raw = provider.generate(instruction, transcript, schema)
                if raw is None:
                    return None
                return validate_proposal(json.loads(raw), catalogue)
            except Transient:
                continue
            except (HTTPException, InvalidOutput, ValueError, KeyError, IndexError, TypeError):
                # Retry from the original message, never feed invalid output back as instructions.
                instruction = prompt + (
                    "\nThe previous response failed validation. Return a single schema-valid "
                    "proposal using only the listed identifiers. If uncertain, use clarify."
                )
        raise Unavailable("Qumi generation exhausted its validation or retry budget.")

    try:
        value = with_provider(generate)
    except Unavailable:
        value = None
    if value is None:
        raise HTTPException(503, "Could not extract a Qumi proposal. Try again.")
    return value


def qumi_request(client, method, path, data=None):
    try:
        response = client.request(method, path, json=data)
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(
            503, "Qumi is unavailable. Retry the same reviewed transcript."
        ) from None
    if response.status_code in (409, 422):
        raise HTTPException(
            response.status_code, payload.get("detail", "Qumi rejected the proposal.")
        )
    if not response.is_success:
        raise HTTPException(503, "Qumi is unavailable or needs the updated bridge API.")
    return payload


def forward(*, phone: str, source_id: str, transcript: str, received_date: date):
    if not enabled():
        raise HTTPException(404, "The local Qumi voice bridge is disabled.")
    review = {
        "phone": phone,
        "source_id": source_id,
        "review_digest": sha256(
            json.dumps([received_date.isoformat(), transcript]).encode()
        ).hexdigest(),
    }
    with httpx.Client(
        base_url=f"http://127.0.0.1:{settings.qumi_port}",
        headers={"X-Qumi": "1"},
        timeout=10,
        trust_env=False,
    ) as client:
        existing = qumi_request(client, "POST", "/api/inbox/review-status", review)
        if existing:
            return existing
        catalogue = qumi_request(client, "GET", "/api/catalog")
        proposal = extract(transcript, catalogue, received_date)
        return qumi_request(
            client, "POST", "/api/inbox", {**review, "proposal": proposal}
        )
