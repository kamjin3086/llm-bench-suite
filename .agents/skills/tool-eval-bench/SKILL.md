---
name: tool-eval-bench
description: Run independent external tool-eval-bench tool-calling benchmark against the configured local LLM. Use when user requests native tool-call quality, function calling benchmark, or upstream TC scenarios; do not confuse with LLM Bench 70-case suite.
---

# Tool-eval-bench · standalone Pi workflow

This is an optional external benchmark **separate** from the main 70-case Quality Suite. The bridge is `scripts/tool_eval_bridge.py`; documentation is in `TOOL_EVAL_INTEGRATION.md`. Use the shared `config.json` and NEVER change the main 70-case suite, existing scores, or its HTML reports. Do not invoke the cloud judge for this benchmark; tool-eval-bench grades mock-tool scenarios deterministically.

## Workflow

1. Work from this project root. Run `python3 scripts/tool_eval_bridge.py check` to show endpoint, model ID and planned configuration.
2. If upstream is not installed, explain that `python3 scripts/tool_eval_bridge.py install` will install third-party code and dependencies from GitHub. Get user's approval before installation.
3. Run `python3 scripts/tool_eval_bridge.py probe --check-tools`. If this fails, inspect the inference server's tool-call template/parser settings. Do not pass off an invalid tool-call parser as low model intelligence.
4. For a first trial, run `python3 scripts/tool_eval_bridge.py run --suite smoke`, which runs 15 native tool-call tests. Use `standard` (69), `hard` (104) or `zh` (translated 26) only when explicitly appropriate.
5. Read the `summary.json` of the newly created folder under `results/tool-eval-bench/<run-id>/` to report status, score, scenario count, safety warnings and paths. For failure inspect only that run's `run.log`. Avoid reading full per-scenario traces unless the user asks for diagnosis.

## Hard constraints

- Do not call Pi's cloud model to judge these scenarios. Only use the cloud Pi as a launcher if asked.
- Do not edit the upstream scenario definitions or replay judged answers to improve the score.
- Do not merge tool-eval-bench's score into the primary LLM Bench score, because they measure different capabilities and use different scales.
- Never expose the API key from config.json; the bridge passes it through a subprocess environment rather than the CLI command arguments.
- For comparisons, keep weights, `generation.reasoning_effort`, seed, sampling, server parser/template and tool-eval-bench version consistent. If `model.id` is `auto`, recommend pinning it to one concrete server model ID.
- Do not run long modes automatically. Be aware that smoke and standard tests make actual model calls, and Hard Mode may be costly on slow local inference.

## Existing results

For web comparisons or publishing final score snapshots to Git, follow the unified `/skill:benchmark` section 「历史对比与 Git 归档」 and the repository-root `benchmark-history/README.md`. Do not rerun for export or commit `result.json`, logs or the upstream database.

## Commands

```bash
python3 scripts/tool_eval_bridge.py check
python3 scripts/tool_eval_bridge.py probe --check-tools
python3 scripts/tool_eval_bridge.py run --suite smoke
python3 scripts/tool_eval_bridge.py run --suite standard
python3 scripts/tool_eval_bridge.py run --suite hard
python3 scripts/tool_eval_bridge.py run --suite zh
```

If the bridge reports a missing upstream binary, `install` is a user-approved change. The output for each run is isolated under `results/tool-eval-bench/`. For official meaning of fields, rely on upstream's own JSON output in `result.json`.
