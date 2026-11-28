# tool-eval-bench 轻量接入说明

第三方项目：<https://github.com/SeraphimSerapis/tool-eval-bench>（MIT）。**独立补充模块**，与本项目原有 70 道题、Pi 云端裁判、HTML 报告完全分开。未来再考虑汇总展示。

## 一次安装

请在 `llm-bench-starter/` 根目录执行：

```bash
python3 scripts/tool_eval_bridge.py install
```

脚本优先使用 `uv tool install`；若没有 `uv`，则尝试在本项目 `.tools/tool-eval-bench/` 创建独立 Python venv。上游目前要求 Python >=3.11。安装需要联网，桥接脚本本身不依赖新 Python 包。

建议以后多次比较量化时**不要随意升级 tool-eval-bench**，保持同一版；有需要可在安装时指定上游 tag 或 commit：

```bash
python3 scripts/tool_eval_bridge.py install --ref <已验证的上游commit或tag>
```

`<...>` 是占位符，不要照抄。每次运行会记录实际 `tool_eval_bench_version`。

## 连接模型服务，并检查解析器

桥接脚本直接读取原来的 `config.json` 中 `model.base_url`、`model.id`、`model.api_key`，以及 `generation.temperature`、`seed`、`timeout_seconds`、`reasoning_effort`。无需配置第二遍。

```bash
python3 scripts/tool_eval_bridge.py check
python3 scripts/tool_eval_bridge.py probe --check-tools
```

`probe --check-tools` 会发送一个小型工具调用，验证模型服务是否返回结构化 `tool_calls`。如果输出表明 `unparsed_tool_call` 或模型把 `<tool_call>` 等原始标记写入 `content`，应先检查推理服务的工具调用模板/解析器；否则分数可能测的是推理服务器的解析配置错误，而不只是权重差异。

提示：配置中 `model.id=auto` 时，上游会在无交互模式选择 `/v1/models` 的第一个模型。为了确保每次测试同一个权重，强烈建议将 `model.id` 改为具体值。

## 执行

```bash
# 首先做 15 个工具调用场景的 smoke（不会调用 Pi，也不需要云端裁判）
python3 scripts/tool_eval_bridge.py run --suite smoke

# 然后完整 69 个标准场景
python3 scripts/tool_eval_bridge.py run --suite standard

# 35 个 Hard Mode 附加场景：总计 104 个
python3 scripts/tool_eval_bridge.py run --suite hard

# 中文本地化支持的 26 个场景（独立跑，不是 69 题中文版）
python3 scripts/tool_eval_bridge.py run --suite zh

# 确认会执行什么，但不实际运行
python3 scripts/tool_eval_bridge.py run --suite smoke --preview

# 显式关闭思考做另一组对照
python3 scripts/tool_eval_bridge.py run --suite smoke --no-think
```

**重要区别：** `--suite standard` 是 tool-eval-bench 的 69 题，不是本项目原有的 70 题。原项目还是用 `python3 bench.py run --suite standard`。

## 输出目录

每次运行自动建立独立目录，例如：

```text
results/
├── 20261119-.../                      # 原有 LLM Bench 70 题评测
└── tool-eval-bench/
    └── smoke-20261119-.../
        ├── manifest.json             # 配置快照，不含 API key
        ├── result.json               # 上游 JSON 结果，含场景评分
        ├── summary.json              # 本桥接脚本提取的摘要
        ├── run.log                   # 上游进度/诊断日志
        ├── data/benchmarks.sqlite    # 上游自己的运行历史
        └── runs/YYYY/MM/*.md         # 上游 Markdown 详细报告
```

上游自己的目录内容可能随版本略有变化；至少本桥接脚本总是写入 `manifest.json`、`run.log`、`summary.json`，成功时还有 `result.json`。原项目 Web 目前不会展示这些结果，这是刻意设计的。

## 评分与可比性

- 上游的评分通常按场景 0/1/2 分，再汇总为工具调用能力评分；不等同本项目的个人综合能力分。
- 标准场景以模拟工具调用协议与确定性判据为主，不测真正的 Pi 工程 Agent 能力；**没有必要消耗 Pi 云端裁判 Token**。
- 尽量固定推理服务的模板、解析器、权重、思考预算、seed、temperature、上游 benchmark 版本，才有可比性。不同上游版本的题量和评分规则可能变化。
- 当前脚本把 `generation.reasoning_effort` 转成上游的 `--backend-kwargs '{"reasoning_effort":"medium"}'`；若值为 `none` 或命令带 `--no-think`，则使用上游 `--no-think`。这是 OpenAI 兼容 API 参数方式，并不保证不同后端对思考预算的实现完全一致。
- 评测是否可运行取决于当前安装的上游 CLI 与推理服务的工具调用兼容性。请以 `probe --check-tools` 实际输出为准。

## Pi Skill 里调用

在项目根目录使用云端 Pi：

```text
/skill:tool-eval-bench 先检查模型服务的工具调用解析，再运行 15 题 Smoke，并汇报工具调用评分、版本和结果目录。不要调用云端模型二次打分。
```

脚本负责等待。Pi 发起任务即可；不用让 Pi 逐题人工判断。
