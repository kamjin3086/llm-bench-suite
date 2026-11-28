---
name: llm-bench
description: Run and judge local model quality benchmarks in this project. Use when the user wants to benchmark the configured local model or another OpenAI-compatible model, compare weights, view the latest HTML report, or ask Pi to run and complete a judge pass.
---

# LLM Bench — Pi workflow skill

This skill operates the **local** benchmark Runner. Read the project README for the initial setup if necessary. Work from this repository root. Never invent scores, replace hidden tests, or claim that a run completed without checking `results/<run-id>/report.html` and its `results.json`.

## Start a benchmark

1. Run `python bench.py doctor`. Confirm endpoint, model ID, Node.js and Pi.
2. If the local Pi provider is not set up, tell the user to run `python bench.py pi-setup`; this modifies only `~/.pi/agent/models.json`, creating a backup. Don't overwrite existing providers without consent.
3. For first time: `python bench.py run --suite smoke`; otherwise `python bench.py run --suite standard`. Runner waits for each API and Agent execution and saves each case independently.
4. If `judge.enabled` and a cloud provider/model are configured in `config.json`, the Runner automatically starts a **separate** cloud Pi process to judge the 17 open-ended cases. **Do not manually reason over all 70 answers.**
5. If the report says `awaiting_judge`, and the user has configured cloud credentials and model, run `python bench.py judge latest`. This judges only pending cases and reuses saved batches.
6. Read `results/<run-id>/results.json` to summarize: score only if summary.overall is non-null; mention missing or failing tasks and exact path to report.html. Keep summary concise.

## Cloud judge protocol

The exact short instruction sent to the cloud Pi subprocess is in [judge_protocol.md](judge_protocol.md). It includes the `llm-bench.judge.v1` input / `llm-bench.judge-result.v1` output contract. The subprocess is launched with no tools, no extensions, no other skills, a pinned provider and model, and a fresh session. Its only task is to assign rubric scores. The script validates scores, persists batch files, and renders HTML. Do not copy the whole repository into a cloud prompt.

## Do not bias the evaluation

- Do not modify the tests, expected values, or hidden oracles while running comparisons.
- Do not use the same cloud model as the target being tested.
- Do not let the cloud judge fix evaluated answers, execute tests, or summarize the whole run.
- For Agent tasks, Pi **must be pinned to the local model provider** registered through `pi-setup`. No subagents or external providers should intervene.
- Each test is run from a clean input. Old run folders are immutable historical evidence (except subsequent judge scores).
- Never call the cloud judge repeatedly to monitor progress. The Runner handles waiting, retry boundaries, and caching.

## Diagnostics

- `python bench.py list` lists all 70 cases.
- `python bench.py report latest` rebuilds HTML without rerunning tests.
- `python bench.py run --suite smoke --skip-agent --skip-judge` tests only the direct API path.
- `python bench.py run --suite standard --only CODE-001,CODE-011` runs selected case IDs (subset is **not** comparable to full-suite scores).
- `python bench.py serve` listens on `0.0.0.0:18765` for trusted LAN access (no login). Use `--host 127.0.0.1` for local-only access or `--port` to override the port.

## Existing results

For web comparisons or publishing final score snapshots to Git, follow the unified `/skill:benchmark` section 「历史对比与 Git 归档」 and the repository-root `benchmark-history/README.md`. Do not rerun or rejudge for export, and do not commit raw reports.

## Important security limitation

Agent test tasks use separate temporary **working directories** and subprocess limits for grading, but do not implement a hardened OS/container sandbox for the Pi shell tool. Run on a trusted, non-sensitive host or inside a disposable container/VM. The benchmark does not grant permission for arbitrary system-wide changes.
