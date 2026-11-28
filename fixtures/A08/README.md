# Refactor: module separation

## 任务说明

重构 solve，提取独立的验证辅助函数，同时保持对外行为：只允许非负整数，布尔值不属于整数；返回总和与拒绝数量，并增加回归测试。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
