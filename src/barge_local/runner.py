from __future__ import annotations

import shutil
import time
import uuid
from pathlib import Path
from typing import Any

import duckdb

from barge_local.fixtures import load_scenarios
from barge_local.models import RunSummary, ScenarioScore, TurnFinding, project_root
from barge_local.scorer import score_scenario


def init_demo(force: bool = False) -> dict[str, str]:
    root = project_root()
    for name in ("data", "runs", "outputs"):
        path = root / name
        if force and path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True, exist_ok=True)
    return {"fixtures": str(root / "fixtures" / "calls.json"), "outputs": str(root / "outputs")}


def connect_store(path: Path) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(path))
    conn.execute(
        """
        create table if not exists scores (
          run_id varchar,
          scenario_id varchar,
          asr_wer double,
          intent_drift double,
          tool_correctness double,
          time_to_first_token_ms integer,
          retraction_recall double,
          replay_jitter_ms double
        )
        """
    )
    conn.execute(
        """
        create table if not exists findings (
          run_id varchar,
          scenario_id varchar,
          utterance_id varchar,
          root_cause varchar,
          severity varchar,
          detail varchar,
          patch varchar
        )
        """
    )
    return conn


def persist_score(conn: duckdb.DuckDBPyConnection, run_id: str, score: ScenarioScore) -> None:
    conn.execute(
        "insert into scores values (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            run_id,
            score.scenario_id,
            score.asr_wer,
            score.intent_drift,
            score.tool_correctness,
            score.time_to_first_token_ms,
            score.retraction_recall,
            score.replay_jitter_ms,
        ],
    )
    finding_rows = [
        (run_id, item.scenario_id, item.utterance_id, item.root_cause, item.severity, item.detail, item.patch)
        for item in score.findings
    ]
    if finding_rows:
        conn.executemany("insert into findings values (?, ?, ?, ?, ?, ?, ?)", finding_rows)


def write_regression_tests(findings: list[TurnFinding]) -> Path:
    target = project_root() / "outputs" / "regression_tests"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)
    for index, finding in enumerate(findings, start=1):
        body = "\n".join(
            [
                f"id: {finding.scenario_id}-{finding.utterance_id}-{index}",
                f"root_cause: {finding.root_cause}",
                f"severity: {finding.severity}",
                f"assertion: {finding.detail}",
                f"patch: {finding.patch}",
                "",
            ]
        )
        (target / f"{index:03d}_{finding.root_cause}.yaml").write_text(body, encoding="utf-8")
    return target


def summarize(run_id: str, scores: list[ScenarioScore], report_seconds: float) -> RunSummary:
    findings = [finding for score in scores for finding in score.findings]
    retraction = sum(score.retraction_recall for score in scores) / len(scores)
    tool = sum(score.tool_correctness for score in scores) / len(scores)
    jitters = sorted(score.replay_jitter_ms for score in scores)
    p95_jitter = jitters[int(len(jitters) * 0.95) - 1] if jitters else 0.0
    return RunSummary(
        run_id=run_id,
        scenario_count=len({score.scenario_id for score in scores}),
        result_count=len(scores),
        finding_count=len(findings),
        retraction_recall=round(retraction, 4),
        avg_tool_correctness=round(tool, 4),
        p95_replay_jitter_ms=round(p95_jitter, 4),
        report_generation_seconds=round(report_seconds, 4),
        pass_gates=retraction >= 0.95 and p95_jitter <= 200 and report_seconds < 30 and len(findings) >= 5,
    )


def run_suite(iterations: int = 12) -> RunSummary:
    init_demo()
    started = time.perf_counter()
    root = project_root()
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    run_dir = root / "runs" / "latest"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    conn = connect_store(run_dir / "barge.duckdb")
    scenarios = load_scenarios()
    scores: list[ScenarioScore] = []
    for _ in range(iterations):
        for scenario in scenarios:
            score = score_scenario(scenario)
            persist_score(conn, run_id, score)
            scores.append(score)
    conn.close()
    summary = summarize(run_id, scores, time.perf_counter() - started)
    outputs = root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    (outputs / "summary.json").write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    write_regression_tests([finding for score in scores[: len(scenarios)] for finding in score.findings])
    return summary


def verify_outputs() -> dict[str, Any]:
    root = project_root()
    summary_path = root / "outputs" / "summary.json"
    regression_dir = root / "outputs" / "regression_tests"
    db_path = root / "runs" / "latest" / "barge.duckdb"
    if not summary_path.exists() or not regression_dir.exists() or not db_path.exists():
        raise FileNotFoundError("Run `uv run barge-local run` before verification.")
    summary = RunSummary.model_validate_json(summary_path.read_text(encoding="utf-8"))
    conn = duckdb.connect(str(db_path), read_only=True)
    scores = conn.execute("select count(*) from scores").fetchone()[0]
    findings = conn.execute("select count(*) from findings").fetchone()[0]
    high = conn.execute("select count(*) from findings where severity = 'high'").fetchone()[0]
    conn.close()
    regression_files = len(list(regression_dir.glob("*.yaml")))
    checks = {
        "required_outputs_present": summary_path.exists() and regression_dir.exists() and db_path.exists(),
        "result_count_at_least_60": scores >= 60,
        "finding_rows_present": findings >= 5,
        "high_severity_partial_asr_findings": high >= 2,
        "retraction_recall_at_least_0_95": summary.retraction_recall >= 0.95,
        "replay_jitter_under_200ms": summary.p95_replay_jitter_ms <= 200,
        "report_generation_under_30s": summary.report_generation_seconds < 30,
        "regression_yaml_generated": regression_files >= 5,
    }
    return {"run_id": summary.run_id, "summary": summary.model_dump(), "checks": checks, "passed": all(checks.values())}


def export_demo_pack() -> Path:
    root = project_root()
    pack = root / "outputs" / "demo_pack"
    if pack.exists():
        shutil.rmtree(pack)
    pack.mkdir(parents=True, exist_ok=True)
    for name in ("summary.json", "dashboard.html"):
        source = root / "outputs" / name
        if source.exists():
            shutil.copy2(source, pack / name)
    shutil.copytree(root / "outputs" / "regression_tests", pack / "regression_tests")
    shutil.copy2(root / "fixtures" / "calls.json", pack / "calls.json")
    return pack
