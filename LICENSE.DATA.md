# Benchmark data license (CC BY 4.0)

The benchmark content of this repository is released under
[Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/legalcode.en):

- `cases/quality-v1.jsonl` — the 70 task prompts, prompts' scoring metadata,
  expected answers, reference answers and rubrics
- `hidden/*.json` — hidden behavioural tests for the 16 agent tasks
- `fixtures/A01..A16/` — agent task workspaces, including the long-context
  fixture `fixtures/A16/README.md`

Everything else (Python, JavaScript, HTML, CSS, shell, container files and
documentation) is MIT licensed — see `LICENSE`.

You may copy, redistribute and adapt the task set, including for commercial
use, as long as you give attribution:

> LLM Bench · Quality Suite v1.0, Copyright (c) 2026 Kamjin,
> https://github.com/kamjin3086/llm-bench-suite

If you publish results, state the suite version and any task you changed, so
numbers stay comparable.

## Answer keys ship with the suite

Task prompts, hidden tests, expected values, reference answers and rubrics are
all published, because the runner grades open-ended answers locally and needs
them. That is a deliberate trade: scores are reproducible, but the v1.0 task set
is fully visible to the model under test. If you need unseen evaluation, hold
back a private copy of the answer keys, or build a v2 task set.
