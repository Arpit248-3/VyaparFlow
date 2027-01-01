"""Opt-in comparison of configured providers on labelled fictional recordings."""

import argparse
import json
import sys
from base64 import b64encode
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from statistics import median
from time import monotonic, sleep
from unicodedata import category, normalize
from wave import open as open_wav

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import voice
from backend.config import settings
from backend.orders import CATALOGUE
from backend.sample import EXTRA

CATALOGUE_NAMES = [name for _, name, _ in CATALOGUE + EXTRA]


def pcm_clip(raw: bytes) -> bytes:
    """Convert 48 kHz stereo PCM to the app's bounded 16 kHz mono input."""
    with open_wav(BytesIO(raw)) as source:
        if source.getnframes() > source.getframerate() * 15 or not source.getnframes():
            raise ValueError("Expected a nonempty clip of at most 15 seconds")
        if len(raw) <= 1048576:
            return raw
        if (source.getframerate(), source.getnchannels(), source.getsampwidth()) != (
            48000,
            2,
            2,
        ):
            raise ValueError("Expected 48 kHz stereo 16-bit PCM for large fixtures")
        frames = source.readframes(source.getnframes())
    output = BytesIO()
    with open_wav(output, "wb") as target:
        target.setparams((1, 2, 16000, 0, "NONE", ""))
        samples = memoryview(frames).cast("h")
        target.writeframes(
            b"".join(
                (sum(samples[i : i + 6]) // 6).to_bytes(2, "little", signed=True)
                for i in range(0, len(samples), 6)
            )
        )
    return output.getvalue()


def dry_run(directory: Path, hints: bool = False) -> dict:
    """Validate labels.json, Whisper prompt budget and local WAV availability without calling providers."""
    labels_path = directory / "labels.json"
    cases = json.loads(labels_path.read_text(encoding="utf-8"))
    if not cases:
        raise ValueError("Expected at least one labelled clip")
    prompt = voice.build_whisper_prompt(CATALOGUE_NAMES)
    prompt_tokens = voice.estimate_whisper_tokens(prompt)
    if prompt_tokens >= voice.WHISPER_PROMPT_TOKEN_LIMIT:
        raise ValueError(f"Whisper prompt exceeded token limit: {prompt_tokens}")
    entries = []
    for case in cases:
        for required in ("file", "language", "reference", "expected"):
            if not case.get(required):
                raise ValueError(f"Missing required field {required} in {case}")
        hint = case.get("hint", "auto") if hints else "auto"
        if not voice.valid_hint(hint):
            raise ValueError(f"Unsupported hint {hint}")
        wav_path = directory / case["file"]
        entries.append(
            {
                "file": case["file"],
                "language": case["language"],
                "hint_used": hint,
                "wav_present": wav_path.is_file(),
                "bytes": wav_path.stat().st_size if wav_path.is_file() else 0,
                "reference": case["reference"],
                "expected": case["expected"],
            }
        )
    return {
        "mode": "dry_run",
        "prompt_tokens": prompt_tokens,
        "prompt_limit": voice.WHISPER_PROMPT_TOKEN_LIMIT,
        "cases": entries,
        "ready_for_live": all(entry["wav_present"] for entry in entries),
    }


def evaluate(directory: Path, hints: bool = False):
    cases = json.loads((directory / "labels.json").read_text(encoding="utf-8"))
    fixtures = [(case, (directory / case["file"]).read_bytes()) for case in cases]
    if not fixtures:
        raise ValueError("Expected at least one labelled clip")
    output = directory / f"speech-{datetime.now(UTC):%Y%m%d-%H%M%S-%f}.json"
    observations = []
    settings.gemini_speech_fallback = False
    settings.wispr_speech_fallback = "none"
    providers = [
        (provider, model)
        for provider, model, key in [
            ("whisper", settings.whisper_model, settings.groq_api_key),
            ("gemini", settings.gemini_model, settings.gemini_api_key),
            ("wispr", "Wispr Flow", settings.wispr_flow_api_key),
        ]
        if key and key.get_secret_value().strip()
    ]
    if not providers:
        raise ValueError("Configure at least one speech provider.")
    for case, raw in fixtures:
        hint = case.get("hint", "auto") if hints else "auto"
        clip = voice.Audio(
            audio=b64encode(pcm_clip(raw)).decode(), mime="audio/wav", language=hint
        )
        for provider, model in providers:
            settings.speech_provider = provider
            started = monotonic()
            warnings = []
            try:
                result = voice.transcribe(clip, CATALOGUE_NAMES)
                transcript = result.transcript
                warnings = [warning.model_dump() for warning in result.warnings]
                status = 200
            except HTTPException as error:
                status, transcript = error.status_code, None
            row = {
                **case,
                "sha256": sha256(raw).hexdigest(),
                "provider": provider,
                "model": model,
                "status": status,
                "transcript": transcript,
                "warnings": warnings,
                "hint_used": hint,
                "ms": round((monotonic() - started) * 1000),
                "word_error_rate": word_error_rate(case["reference"], transcript)
                if transcript
                else None,
                "entity_review": None,
            }
            observations.append(row)
            output.write_text(
                json.dumps(observations, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(case["file"], provider, status, row["ms"], flush=True)
            sleep(2)


REVIEW_FIELDS = (
    "product",
    "weight",
    "quantity",
    "amount",
    "date",
    "time",
    "intent",
    "fallback_success",
    "invalid_execution",
)


def word_error_rate(reference, result):
    def words(value):
        value = normalize("NFKC", value).casefold()
        return "".join(
            char if category(char)[0] in "LMN" else " " for char in value
        ).split()

    expected, actual = words(reference), words(result)
    if not expected:
        return None
    previous = list(range(len(actual) + 1))
    for index, word in enumerate(expected, 1):
        current = [index]
        for column, candidate in enumerate(actual, 1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (word != candidate),
                )
            )
        previous = current
    return round(previous[-1] / len(expected), 4)


def summarize(scores):
    groups = {}
    for row in scores:
        groups.setdefault((row["provider"], row["language"]), []).append(row)
    results = []
    for (provider, language), rows in sorted(groups.items()):
        good = [row for row in rows if row["status"] == 200]
        rates = [
            row["word_error_rate"]
            for row in good
            if row.get("word_error_rate") is not None
        ]
        reviewed = [
            row["entity_review"]
            for row in rows
            if isinstance(row.get("entity_review"), dict)
        ]
        metrics = {}
        for field in REVIEW_FIELDS:
            checks = [
                review[field] for review in reviewed if type(review.get(field)) is bool
            ]
            metrics[field] = (
                {"count": sum(checks), "total": len(checks)} if checks else None
            )
        results.append(
            {
                "provider": provider,
                "language": language,
                "clips": len(rows),
                "transcribed": len(good),
                "wer": round(sum(rates) / len(rates), 4) if rates else None,
                "median_ms": round(median(row["ms"] for row in good)) if good else None,
                "metrics": metrics,
            }
        )
    return {"measured_at": datetime.now(UTC).isoformat(), "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory",
        type=Path,
        help="Private folder with labels.json and fictional WAVs",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Compare configured providers on authorized fictional recordings",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate labels, prompt budget and WAV presence without network calls",
    )
    parser.add_argument(
        "--hints",
        action="store_true",
        help="Use each label's optional speech language hint",
    )
    parser.add_argument(
        "--summarize",
        type=Path,
        help="Create a shareable aggregate from a reviewed run",
    )
    parser.add_argument(
        "--report", type=Path, help="Destination for the Reliability Lab aggregate"
    )
    args = parser.parse_args()
    if args.summarize:
        if not args.report:
            parser.error("--summarize requires --report")
        rows = json.loads(args.summarize.read_text(encoding="utf-8"))
        args.report.write_text(json.dumps(summarize(rows), indent=2), encoding="utf-8")
    elif args.dry_run:
        print(
            json.dumps(
                dry_run(args.directory, args.hints), indent=2, ensure_ascii=False
            )
        )
    elif args.live:
        labels = json.loads(
            (args.directory / "labels.json").read_text(encoding="utf-8")
        )
        if not labels or any(case.get("authorized") is not True for case in labels):
            parser.error(
                "Mark each recording authorized only after obtaining consent for provider processing."
            )
        evaluate(args.directory, args.hints)
    else:
        parser.error("Live evaluation requires explicit --live or --dry-run")
