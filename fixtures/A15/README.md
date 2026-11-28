# Recovery: failing test suite

## 任务说明

测试失败是因为去重丢掉了 0、False、空字符串等有效值。先运行现有测试，定位错误，修复保持每个 id 的第一次记录，并补充真实回归用例。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
