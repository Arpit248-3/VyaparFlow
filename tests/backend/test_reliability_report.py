import json

import pytest

from scripts import reliability_report


@pytest.mark.parametrize("challenge,missing,skipped,exit_code", [
    (False, False, False, 0),
    (False, False, True, 1),
    (True, True, False, 1),
])
def test_live_gate_records_incomplete_runs(tmp_path, monkeypatch, challenge, missing, skipped, exit_code):
    runs = range(1, 4 if challenge else 2)
    per_run = 7 if challenge else 24
    rows = [
        {"case": str(case), "status": "passed", "run": attempt}
        for attempt in runs for case in range(per_run)
    ]
    if missing:
        rows.pop()
    if skipped:
        rows[-1]["status"] = "skipped"
    output = tmp_path / "results.json"
    arguments = ["reliability_report.py", str(output)]
    if challenge:
        arguments.append("--challenge")
    monkeypatch.setattr(reliability_report.sys, "argv", arguments)
    monkeypatch.setattr(reliability_report, "run_cases", lambda _: (rows, 0))

    with pytest.raises(SystemExit) as stopped:
        reliability_report.main()

    report = json.loads(output.read_text(encoding="utf-8"))
    assert stopped.value.code == exit_code
    assert report["planned_cases"] == len(runs) * per_run
    assert report["outcomes"]["skipped"] == int(skipped)
    assert report["gate_passed"] is (exit_code == 0)
