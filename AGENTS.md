# LLM Bench (public suite) — agent onboarding

Contributor/agent notes for this repository. The task set, grader and web
dashboard are published here; the author's own scores are not.

Start with:

```bash
python3 -m unittest discover -s tests -q   # stdlib only, no pip installs, no model endpoint
python3 bench.py list                       # loads the 70-case bank
python3 bench.py doctor                     # needs config.json and a live endpoint
```

## Ground rules

- Do not edit `cases/quality-v1.jsonl` expected values, `reference`/`rubric`
  entries or `hidden/*.json` to make a run pass. Those are the answer keys, and
  changing them changes the suite version — scores stop being comparable.
- `config.json` is git-ignored and holds the live endpoint; `config.example.json`
  is the tracked template. Never commit credentials into either.
- `results/` is git-ignored raw output. Only reviewed, completed snapshots belong
  in `benchmark-history/` (see its README and `scripts/export_benchmark_history.py`).
- The Pi skill source of truth is `skills/benchmark/SKILL.md`;
  `.pi/skills/benchmark/SKILL.md` is an installed copy. Edit the source, then run
  `python3 install_skill.py` so the copies match — a test enforces this.
- Agent task workspaces (`fixtures/Axx`) and generated model code are executed
  with host privileges. Folder isolation is **not** an OS sandbox; see
  `BENCHMARK_ENVIRONMENT.md` for the rootless Podman path.
- The web dashboard has no authentication and binds `0.0.0.0:18765` by default.

## Layout

`benchcore/` holds the runner, client, scoring, judge and web backend;
`scripts/` holds the operator CLI, the isolated (Podman) runner, the session
judge and the optional tool-eval-bench bridge; `tests/` runs with
`unittest`. `scripts/tool_eval_bridge.py` passes `--backend halogen` to the
upstream MIT tool-eval-bench — that string is the upstream adapter name, not a
model name.

## Licensing

Code and docs are MIT (`LICENSE`); the task data in `cases/`, `hidden/` and
`fixtures/` is CC BY 4.0 (`LICENSE.DATA.md`).
