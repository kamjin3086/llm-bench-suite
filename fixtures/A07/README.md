# Refactor cache with compatibility

## Task

Refactor the cache for maintainability while preserving public function `solve`. Handle explicit None cached values using membership rather than get(); return total cache hit count and outputs. Add at least two meaningful regression tests in test_public.py.

**Contract:** Modify this repository in place. Preserve `app.solve(data)` which accepts a JSON-compatible dict and returns a JSON-compatible result. Work only inside this folder.

## Local check

`python -m unittest -v test_public.py`

The evaluator uses additional hidden behavioral checks that are not in this workspace.
