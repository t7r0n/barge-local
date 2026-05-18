# Local Voice-Agent Replay Harness

A local diagnostic harness for streaming voice agents. It replays synthetic contact-center calls with partial ASR updates, final transcripts, agent tool commits, and TTS timing, then attributes failures to ASR drift, premature tool execution, intent drift, barge-in handling, or latency.

Everything runs offline with deterministic fixtures. No audio files, external ASR, LLM, TTS, or contact-center integrations are required.

## Operating question

Local partial-ASR replay and voice-agent diagnostic harness.

## Core mechanics

- Builds a compact fixture set around local partial-asr replay and voice-agent diagnostic harness.
- Separates signal, failure, and reporting code so `Local Voice-Agent Replay Harness` can be audited without a live integration.
- Writes `barge-local` structured outputs before rendering the dashboard, which keeps the UI honest.
- Uses the `barge-local` lockfile and local commands as the reproducibility contract.

## Try it

```bash
uv sync
uv run barge-local init-demo
uv run barge-local run --iterations 12
uv run barge-local verify
uv run barge-local dashboard
```

## Generated evidence

- `runs/latest/barge.duckdb` with turn-level traces, scores, and findings
- `outputs/summary.json` with recall, jitter, latency, and report-generation gates
- `outputs/regression_tests/` with generated YAML cases for each failure
- `outputs/dashboard.html` with a Gantt-style diagnostic timeline
- `outputs/demo_pack/` with a portable evidence bundle

## Regression gate

```bash
uv run ruff check .
uv run pytest -q
uv run barge-local verify
```

## Scope

The `barge-local` public surface is source, tests, lockfile, and docs. It does not need credentials, browser state, customer records, or hosted services.
