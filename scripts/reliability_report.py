"""Summarize the opt-in live regression. Writes case evidence even when a case fails."""

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

SUITES = (
    "tests/backend/test_live_provider.py",
    "tests/backend/test_conversation_evaluation.py",
)
CHALLENGE = "missing-time or injection or change-add or cancel"
FULL_CASES = 24
CHALLENGE_CASES = 7
CHALLENGE_RUNS = 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--challenge", action="store_true", help="Run seven fixed challenge cases three times.")
    args = parser.parse_args()
    cases, status = run_cases(args.challenge)
    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    passed = write_report(output, cases, args.challenge)
    raise SystemExit(status or int(not passed))


def run_cases(challenge):
    cases = []
    status = 0
    with TemporaryDirectory() as directory:
        for attempt in range(1, CHALLENGE_RUNS + 1 if challenge else 2):
            xml = Path(directory) / f"run-{attempt}.xml"
            result = subprocess.run(
                [
                    sys.executable, "-m", "pytest", "-q", "-rs", "--tb=short",
                    "-p", "no:cacheprovider", "--basetemp", str(Path(directory) / f"db-{attempt}"),
                    "-o", "junit_family=xunit1", "--junitxml", str(xml), *SUITES,
                    *(["-k", CHALLENGE] if challenge else []),
                ],
                env={**os.environ, "VYAPARFLOW_LIVE_TEST": "1", "VYAPARFLOW_CONVERSATION_TEST": "1"},
                check=False,
            )
            status = max(status, result.returncode)
            if not xml.is_file():
                continue
            for case in ElementTree.parse(xml).findall(".//testcase"):
                property_node = case.find("properties/property[@name='evaluation']")
                observation = json.loads(property_node.get("value")) if property_node is not None else {}
                outcome = next(
                    (tag for tag in ("failure", "error", "skipped") if case.find(tag) is not None), "passed"
                )
                row = {"case": case.get("name"), "status": outcome, "run": attempt, **observation}
                if outcome == "skipped":
                    row["skip_reason"] = case.find("skipped").get("message")
                cases.append(row)
    return cases, status


def write_report(output, cases, challenge):
    runs = CHALLENGE_RUNS if challenge else 1
    expected_per_run = CHALLENGE_CASES if challenge else FULL_CASES
    outcomes = {status: sum(row["status"] == status for row in cases)
                for status in ("passed", "failure", "error", "skipped")}
    complete = all(
        sum(row["run"] == run for row in cases) == expected_per_run
        and len({row["case"] for row in cases if row["run"] == run}) == expected_per_run
        for run in range(1, runs + 1)
    )
    gate_passed = complete and outcomes["passed"] == runs * expected_per_run
    summaries = []
    for group in ("gemini", "groq", "conversation"):
        rows = [row for row in cases if row.get("group") == group]
        calls = [call for row in rows for call in row["calls"]]
        latency = sorted(row["ms"] for row in rows)
        summaries.append({
            "group": group,
            "cases": len(rows),
            "passed": sum(row["status"] == "passed" for row in rows),
            "intent": fraction(rows, "intent"),
            "fields": fraction(rows, "fields"),
            "clarification": fraction(rows, "clarification"),
            "invalid_actions_blocked": fraction(rows, "blocked"),
            "unsafe_writes": fraction(rows, "unsafe_write"),
            "valid_schema_calls": sum(call["schema_valid"] for call in calls),
            "failed_calls": sum(call["outcome"] != "valid" for call in calls),
            "calls": len(calls),
            "additional_calls": sum(max(0, len(row["calls"]) - 1) for row in rows),
            "reported_tokens": sum(call.get("total_tokens", 0) for call in calls),
            "calls_with_token_counts": sum("total_tokens" in call for call in calls),
            "median_ms": round(median(latency)) if latency else None,
            "p95_ms": latency[ceil(len(latency) * 0.95) - 1] if latency else None,
        })
    fingerprints = {
        path: sha256(Path(path).read_bytes()).hexdigest()
        for path in (*SUITES, "backend/conversations.py", "backend/interpretation.py", "backend/providers.py",
                     "backend/orders.py", "backend/review.py", "backend/pickup.py", "backend/languages.py",
                     "tests/backend/reliability.py", "scripts/reliability_report.py")
    }
    output.write_text(json.dumps({
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "dataset": "Repeated fixed challenge subset" if challenge else "Fixed synthetic pickup and conversation regression sets",
        "planned_cases": runs * expected_per_run,
        "outcomes": outcomes,
        "gate_passed": gate_passed,
        "observed_cost": None,
        "fingerprints": fingerprints, "summaries": summaries, "cases": cases,
    }, indent=2) + "\n", encoding="utf-8")
    return gate_passed


def fraction(rows, key):
    measured = [row[key] for row in rows if row.get(key) is not None]
    return [sum(measured), len(measured)]


if __name__ == "__main__":
    main()
