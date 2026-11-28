# Multi-step: log aggregation

## 任务说明

实现日志状态聚合：每个请求 id 取 ts 最大的状态，相同 ts 时取最后到达的记录。返回每种状态计数及失败 id 升序列表；补充测试。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
