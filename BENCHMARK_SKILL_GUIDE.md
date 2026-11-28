# Pi Benchmark Skill — parent session judging

In the repository root, run `pi` and invoke `/skill:benchmark`. Pi loads `.pi/skills/benchmark/SKILL.md`, an installed copy of the tracked source `skills/benchmark/SKILL.md`; after editing the source, run `python3 install_skill.py` to refresh it.

Suggested request:

> 请完整评测当前配置的本地模型：项目 70 题 + tool-eval-bench 69 场景。执行阶段优先交给支持完成通知/唤醒主 Pi 的一个 Subagent，顺序执行避免争夺本地模型资源；开放题由当前主 Pi 会话选用的云端模型直接评审，不要换成另一个模型或默默放入无法通知的后台。最后给两套分数、问题和报告。

Subagent wake depends on the installed extension and active parent session. When unavailable, run in foreground and wait synchronously. For Agent and generated-code grading, prefer the [rootless Podman workflow](BENCHMARK_ENVIRONMENT.md). It runs quality and tool-eval sequentially and leaves semantic grading to the parent Pi. The host commands below require a trusted, non-sensitive environment; Agent folder isolation is not OS sandboxing.

## 权重与量化对比：一轮筛选，三轮确认

| 目的 | 默认轮次 |
|---|---|
| 了解能力、建立初始基线 | 跑 1 轮完整套件。单次失分是排查线索，不是稳定缺陷。 |
| 初筛同一模型的多个权重或量化配置 | 每套先跑 1 轮。质量明显更差、速度或显存又无补偿优势的候选，不必补跑。 |
| 在接近的配置间做最终选择 | 若差距很小、关键分项互有胜负，或首轮结论会影响长期选型，保留各自首轮，给双方各补 2 轮。有条件时在同一台机器上交替顺序跑 A → B → A → B，不并行。 |

对比前明确哪个差距会改变选择，优先关注实际任务。**每次只改一个变量**：比主权重／量化时固定 draft 头，比 draft 头时固定主权重。固定评测套件、模板与工具解析器、推理参数（包括 seed）、运行环境和裁判口径；每轮用独立 run ID，并标记实际权重、量化和 draft 头。只有设置一致、完整并已判分的首轮才计入复跑统计；smoke、子集或失败轮次不能充作完整轮次。固定 seed 与 `temperature=0` 不等于整个链路完全可复现。

质量和工具调用**分开**列出各轮原始分、均值和最小–最大值，同时逐题或逐场景看退化是否反复出现；按需要并列实际耗时和显存，不合成总分。三轮只是估计波动，不证明小差异显著。若领先不稳定或差距与轮间波动相当，报告「本次未分出质量胜负」，可再按速度与显存选型。

## 对比已有记录与发布 Git 归档

不必重跑评测。在本地评测台进入「历史报告」，勾选 2–6 条运行后点击「生成对比」，可切换质量和 tool-eval-bench 两个视图。

如果要让仓库的其他使用者也能查看这些结果，按 [评测历史归档说明](benchmark-history/README.md) 核验实际 run ID、导出已完成且有最终分数的快照、检查内容，再仅提交生成的 JSON。待裁判结果和 `results/` 下的原始产物留在本地。

## 手动排查命令

```bash
python3 scripts/bench_operator.py inspect
python3 scripts/bench_operator.py launch quality --suite smoke --judge-mode session
python3 scripts/bench_operator.py wait ACTUAL_JOB_ID --timeout 90
python3 scripts/session_judge.py prepare ACTUAL_QUALITY_RUN_ID
python3 scripts/session_judge.py show ACTUAL_QUALITY_RUN_ID batch-001
# Parent Pi scores the shown case(s) and writes a complete JSON verdict file.
python3 scripts/session_judge.py submit ACTUAL_QUALITY_RUN_ID batch-001 --file results/ACTUAL_QUALITY_RUN_ID/judge/session-batch-001.draft.json --model-label ACTUAL_PI_MODEL
python3 scripts/session_judge.py status ACTUAL_QUALITY_RUN_ID
```

All capitalized IDs above are placeholders. Use values returned by scripts.

No `judge.provider` or `judge.model` setup is needed for **current-session** judging; the configured dedicated judge mode remains available when explicitly requested. Full suite is not automatically downgraded to smoke. Scores from the two suites remain independent.
