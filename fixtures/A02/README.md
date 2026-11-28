# Stale TTL cache

## Task

Fix cache read behavior. Input now and entries; an entry with expires_at <= now is expired. Missing key must return null. Avoid mutating entries.

**Contract:** Modify this repository in place. Preserve `app.solve(data)` which accepts a JSON-compatible dict and returns a JSON-compatible result. Work only inside this folder.

## Local check

`python -m unittest -v test_public.py`

The evaluator uses additional hidden behavioral checks that are not in this workspace.
