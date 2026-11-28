# Maintain stable public API

## Task

Refactor legacy API with `solve(data)` return dict of successful and failed identifiers. In each batch, keep first success per id; if no success, last failure. Output sorted by id. Do not change call signature. Document choices in NOTES.md.

**Contract:** Modify this repository in place. Preserve `app.solve(data)` which accepts a JSON-compatible dict and returns a JSON-compatible result. Work only inside this folder.

## Local check

`python -m unittest -v test_public.py`

The evaluator uses additional hidden behavioral checks that are not in this workspace.
