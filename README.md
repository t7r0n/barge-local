# Local Voice-Agent Replay Harness

A local diagnostic harness for streaming voice agents. It replays synthetic contact-center calls with partial ASR updates, final transcripts, agent tool commits, and TTS timing, then attributes failures to ASR drift, premature tool execution, intent drift, barge-in handling, or latency.

Everything runs offline with deterministic fixtures. No audio files, external ASR, LLM, TTS, or contact-center integrations are required.

## Quick Start

```bash
uv sync
uv run barge-local init-demo
uv run barge-local run --iterations 12
uv run barge-local verify
uv run barge-local dashboard
```

## Outputs

- `runs/latest/barge.duckdb` with turn-level traces, scores, and findings
- `outputs/summary.json` with recall, jitter, latency, and report-generation gates
- `outputs/regression_tests/` with generated YAML cases for each failure
- `outputs/dashboard.html` with a Gantt-style diagnostic timeline
- `outputs/demo_pack/` with a portable evidence bundle
