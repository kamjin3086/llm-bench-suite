# Multi-step: service health

## 任务说明

修复服务健康诊断：任一关键探针 down 为 failed；非关键探针 down 或 latency_ms>=threshold 为 degraded；否则 healthy。返回状态与失败探针 ID 排序列表，新增 NOTES.md 说明设计。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
