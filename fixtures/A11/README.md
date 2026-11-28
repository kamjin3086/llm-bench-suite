# Multi-step: CSV ingestion

## 任务说明

修复 CSV 导入：输入行含表头 id,amount,status，支持标准引号 CSV。按 status 汇总合法整数金额，跳过非法金额与畸形行，保留零和负数；增加包含引号字段的测试。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
