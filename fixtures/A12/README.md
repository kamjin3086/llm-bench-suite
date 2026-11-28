# CLI settings transformation

## Task

Implement precedence for command-line settings as documented: defaults < config < CLI. Return final config. For `enabled` parse string true/false case-insensitively; other values preserve types. Unknown keys are preserved. Add tests.

**Contract:** Modify this repository in place. Preserve `app.solve(data)` which accepts a JSON-compatible dict and returns a JSON-compatible result. Work only inside this folder.

## Local check

`python -m unittest -v test_public.py`

The evaluator uses additional hidden behavioral checks that are not in this workspace.
