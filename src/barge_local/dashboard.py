from __future__ import annotations

from pathlib import Path

import duckdb
from jinja2 import Environment, select_autoescape

from barge_local.models import RunSummary, project_root
from barge_local.runner import verify_outputs

TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Voice Replay Diagnostics</title>
  <style>
    :root { color-scheme: light dark; --bg:#f8fafc; --panel:#fff; --ink:#172033; --muted:#64748b; --line:#dbe3ef; --blue:#2563eb; --green:#0e9f6e; --red:#c2410c; --amber:#d97706; }
    @media (prefers-color-scheme: dark) { :root { --bg:#10141c; --panel:#171e2b; --ink:#eef4ff; --muted:#9aa8bc; --line:#2a3446; --blue:#7aa2ff; --green:#38c989; --red:#ff9363; --amber:#f6b955; } }
    * { box-sizing:border-box; }
    body { margin:0; background:var(--bg); color:var(--ink); font-family:Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
    main { max-width:1180px; margin:0 auto; padding:32px 20px 48px; }
    header { display:flex; justify-content:space-between; align-items:flex-end; gap:20px; margin-bottom:24px; }
    h1 { margin:0 0 8px; font-size:28px; letter-spacing:0; }
    h2 { font-size:18px; margin:0 0 14px; }
    p { margin:0; color:var(--muted); }
    .grid { display:grid; gap:16px; }
    .metrics { grid-template-columns:repeat(4, minmax(0, 1fr)); }
    .charts { grid-template-columns:1fr 1fr; margin-top:16px; }
    .panel { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:18px; box-shadow:0 14px 28px rgba(15,23,42,.06); }
    .metric strong { display:block; font-size:26px; line-height:1.1; }
    .metric span { color:var(--muted); font-size:13px; }
    .lane { display:grid; grid-template-columns:150px 1fr; gap:10px; align-items:center; margin:10px 0; }
    .timeline { height:18px; border-radius:999px; background:var(--line); overflow:hidden; position:relative; }
    .segment { position:absolute; height:100%; border-radius:999px; left:var(--left); width:var(--width); background:var(--blue); }
    .segment.bad { background:var(--red); }
    table { width:100%; border-collapse:collapse; margin-top:8px; font-size:14px; }
    th, td { text-align:left; padding:10px 8px; border-bottom:1px solid var(--line); }
    th { color:var(--muted); font-weight:600; }
    .pass { color:var(--green); font-weight:700; }
    .fail { color:var(--red); font-weight:700; }
    @media (max-width:780px) { header { display:block; } .metrics, .charts { grid-template-columns:1fr; } }
  </style>
</head>
<body>
<main>
  <header><div><h1>Voice Replay Diagnostics</h1><p>Run {{ summary.run_id }} · partial ASR drift, tool commitment, jitter, and regression tests.</p></div><p class="{{ 'pass' if verification.passed else 'fail' }}">{{ 'Verification passed' if verification.passed else 'Verification failed' }}</p></header>
  <section class="grid metrics">
    <div class="panel metric"><strong>{{ summary.result_count }}</strong><span>scenario replays</span></div>
    <div class="panel metric"><strong>{{ summary.finding_count }}</strong><span>findings</span></div>
    <div class="panel metric"><strong>{{ '%.0f'|format(summary.retraction_recall * 100) }}%</strong><span>retraction recall</span></div>
    <div class="panel metric"><strong>{{ summary.p95_replay_jitter_ms }}ms</strong><span>p95 replay jitter</span></div>
  </section>
  <section class="grid charts">
    <div class="panel">
      <h2>Diagnostic Timeline</h2>
      {% for row in timelines %}
        <div class="lane"><strong>{{ row.scenario_id }}</strong><div class="timeline"><div class="segment {{ 'bad' if row.findings else '' }}" style="--left: {{ row.left }}%; --width: {{ row.width }}%"></div></div></div>
      {% endfor %}
    </div>
    <div class="panel">
      <h2>Root Causes</h2>
      <table><thead><tr><th>Root Cause</th><th>Count</th></tr></thead><tbody>{% for row in causes %}<tr><td>{{ row.root_cause }}</td><td>{{ row.count }}</td></tr>{% endfor %}</tbody></table>
    </div>
  </section>
  <section class="panel" style="margin-top:16px">
    <h2>Verification Gates</h2>
    <table><tbody>{% for key, value in verification.checks.items() %}<tr><td>{{ key }}</td><td class="{{ 'pass' if value else 'fail' }}">{{ value }}</td></tr>{% endfor %}</tbody></table>
  </section>
</main>
</body>
</html>
"""


def dashboard_data() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    db_path = project_root() / "runs" / "latest" / "barge.duckdb"
    conn = duckdb.connect(str(db_path), read_only=True)
    timelines = [
        {"scenario_id": row[0], "left": 5, "width": min(float(row[1]) * 40 + 10, 95), "findings": int(row[2])}
        for row in conn.execute(
            "select scenario_id, avg(intent_drift), (select count(*) from findings f where f.scenario_id = s.scenario_id) from scores s group by scenario_id order by scenario_id"
        ).fetchall()
    ]
    causes = [
        {"root_cause": row[0], "count": int(row[1])}
        for row in conn.execute("select root_cause, count(*) from findings group by root_cause order by 2 desc").fetchall()
    ]
    conn.close()
    return timelines, causes


def build_dashboard() -> Path:
    root = project_root()
    summary_path = root / "outputs" / "summary.json"
    if not summary_path.exists():
        raise FileNotFoundError("Run `uv run barge-local run` first.")
    summary = RunSummary.model_validate_json(summary_path.read_text(encoding="utf-8"))
    timelines, causes = dashboard_data()
    html = Environment(autoescape=select_autoescape(["html", "xml"])).from_string(TEMPLATE).render(
        summary=summary,
        verification=verify_outputs(),
        timelines=timelines,
        causes=causes,
    )
    target = root / "outputs" / "dashboard.html"
    target.write_text(html, encoding="utf-8")
    return target


def benchmark_summary() -> dict[str, float]:
    db_path = project_root() / "runs" / "latest" / "barge.duckdb"
    conn = duckdb.connect(str(db_path), read_only=True)
    row = conn.execute("select count(*), avg(asr_wer), avg(tool_correctness), avg(replay_jitter_ms) from scores").fetchone()
    conn.close()
    return {"rows": float(row[0]), "avg_asr_wer": float(row[1]), "avg_tool_correctness": float(row[2]), "avg_jitter_ms": float(row[3])}
