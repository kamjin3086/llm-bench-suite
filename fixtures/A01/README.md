# Bugfix: pagination cursor

## 任务说明

修复分页游标逻辑：输出游标之后的记录，按 (ts,id) 稳定排序并遵守 limit。找不到游标时从开头开始，而不是跳过第一条。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
