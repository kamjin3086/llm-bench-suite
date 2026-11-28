# Tree traversal with orphan nodes

## Task

Fix descendant traversal. Nodes are records id,parent; return descendants for requested root as ids in BFS order, sibling order ascending. Orphans and cycles elsewhere must not affect result.

**Contract:** Modify this repository in place. Preserve `app.solve(data)` which accepts a JSON-compatible dict and returns a JSON-compatible result. Work only inside this folder.

## Local check

`python -m unittest -v test_public.py`

The evaluator uses additional hidden behavioral checks that are not in this workspace.
