from __future__ import annotations

from pathlib import Path

from barge_local.dashboard import build_dashboard
from barge_local.fixtures import load_scenarios
from barge_local.runner import init_demo, run_suite, verify_outputs
from barge_local.scorer import score_scenario, wer


def test_wer_and_drift_detection() -> None:
    assert wer("i want to discuss my bill", "i want to cancel") > 0.3
    scenario = load_scenarios()[0]
    score = score_scenario(scenario)
    assert score.retraction_recall == 1.0
    assert any(finding.root_cause == "partial_asr_drift" for finding in score.findings)


def test_clean_crm_case_has_correct_tool() -> None:
    scenario = next(item for item in load_scenarios() if item.id == "sales-crm-lookup")
    score = score_scenario(scenario)
    assert score.tool_correctness == 1.0
    assert score.retraction_recall == 1.0


def test_end_to_end_run_and_verify() -> None:
    init_demo(force=True)
    summary = run_suite(iterations=12)
    report = verify_outputs()
    assert summary.result_count >= 60
    assert summary.retraction_recall >= 0.95
    assert report["passed"] is True


def test_regression_yaml_generated() -> None:
    init_demo(force=True)
    run_suite(iterations=12)
    files = list((Path(__file__).resolve().parents[1] / "outputs" / "regression_tests").glob("*.yaml"))
    assert len(files) >= 5


def test_dashboard_contains_timeline() -> None:
    init_demo(force=True)
    run_suite(iterations=12)
    html = Path(build_dashboard()).read_text(encoding="utf-8")
    assert "Diagnostic Timeline" in html
    assert "Verification passed" in html
