# 可提交的评测历史

这里保存已完成评测的精简快照。即使没有本地 `results/`，运行 `python3 bench.py serve`，也可在网页「历史报告」中查看和对比这些记录。同一类型、同一 run ID 有本地结果时优先显示本地结果；质量报告链接也仅在本地原始报告存在时提供。

## 导出与提交

1. 从仓库根目录用 `python3 scripts/bench_operator.py inspect` 找到实际 run ID；用 `python3 scripts/bench_operator.py summary RUN_ID` 核验质量结果，工具结果在同一命令后加 `--kind tool`。只归档已完成且有最终分数的记录；运行中、待裁判、失败或缺总分的结果不导出。
2. 执行 `python3 scripts/export_benchmark_history.py RUN_ID`，可在命令末尾追加更多实际 run ID。相同 ID 下符合条件的质量、工具结果会各生成一个 JSON，分别写入 `benchmark-history/quality/` 和 `benchmark-history/tool/`。此命令不重跑、不改分，也不会自动提交或推送。
3. 检查命令列出的 JSON，尤其是运行 ID、模型 ID 和实验标签是否适合公开。只暂存本次审核过的 JSON，用 `git diff --cached` 核对暂存内容，再提交或推送。不要把其他本地改动混进归档提交。

`scope` 是比较测试范围与评分口径用的指纹，不是设置快照。已确认复测的快照还会携带 `repeat_spec` 和 `repeat_protocol`；导出前也要确认规格里的权重、环境及别名备注适合公开。只有同规格且口径指纹匹配的完结评测会计入同一均值。`results/` 继续由 Git 忽略；不要强制添加该目录，也不要提交原始回答、工具日志、HTML 报告、SQLite 或完整配置。
