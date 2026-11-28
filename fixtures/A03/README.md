# Bugfix: retry idempotency

## 任务说明

修复事件幂等逻辑：同一 event_id 最多处理一次，第一条记录即使失败也要记为已处理。扣款不能使余额为负；不得修改输入。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
