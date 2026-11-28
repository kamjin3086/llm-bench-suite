# Refactor: parsing pipeline

## 任务说明

重构简单 key:value 解析流水线，拆分验证与解析辅助函数；支持注释、空行、两侧空格及值中的冒号。重复键取最后一项，无效行忽略；补充测试。

**接口约束：** 在当前工作目录直接修改代码，保留 `app.solve(data)` 函数，输入和输出必须兼容 JSON。必要时修改 `test_public.py` 并验证。不得访问当前任务目录之外的文件。

## 本地验证

`python -m unittest -v test_public.py`

评分器还会使用工作目录之外的行为测试；这些测试不会提前提供。
