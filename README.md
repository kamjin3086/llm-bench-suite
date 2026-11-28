# LLM Bench · Quality Suite v1.0

![tests](https://github.com/kamjin3086/llm-bench-suite/actions/workflows/ci.yml/badge.svg?branch=main)

一个可本地运行的轻量 LLM 质量评测工具。**不是空壳**：包含 70 道有明确评分方式的测试用例、16 个可操作的独立 Agent 代码任务、自动隐藏行为测试、云端 Pi 裁判、Web 配置台、静态 HTML 报告。全部 Python 标准库实现，无需 pip 安装依赖。

**本仓库只发布评测集、评分器与 Web 评测台，不附带任何跑分结果。**

**特别说明：** 本地运行链路和模拟接口测试已覆盖；你的推理服务端与本机 Pi 的真实版本、登录态、推理参数，需要在你自己的机器上用 Smoke 校验。题库是个人场景 v1，非成熟第三方基准；题目难度不保证对所有模型都有显著区分力。


## 统一 Pi Skill（推荐从这里开始）

现在使用一个统一入口 `/skill:benchmark` 管理配置、质量评测、原生工具调用测试、云端裁判、历史结果。可见原件在 `skills/benchmark/SKILL.md`，自动发现副本在 `.pi/skills/benchmark/SKILL.md`，根目录 `AGENTS.md` 引导 Pi 加载。安装/验证及示例请看 [BENCHMARK_SKILL_GUIDE.md](BENCHMARK_SKILL_GUIDE.md)。

```bash
python3 install_skill.py
python3 scripts/bench_operator.py inspect
# 然后在此项目目录启动 pi，输入：/skill:benchmark 检查环境并运行 Smoke
```

如果在其他目录启动 Pi，可执行 `python3 install_skill.py --global`（仅在明确需要时使用）。

---

## 系统要求

- Python 3.10+（推荐 Python 3.11+）
- 任意 OpenAI 兼容推理服务（llama.cpp llama-server、llama-swap、vLLM 或云端 API），需暴露 `/v1/models` 与 `/v1/chat/completions`
- Node.js（5 道 JavaScript 客观编码题需要）
- Pi CLI（16 个真实 Agent 测试和 17 道开放题云端评分需要）
- Linux（Python/Node 客观题使用 Linux 资源限制；未在 macOS / Windows 验证）

## 首次启动（4 步）

```bash
git clone https://github.com/<your-fork>/llm-bench-suite.git
cd llm-bench-suite
cp config.example.json config.json
python3 bench.py doctor
```

编辑 `config.json`（由 `config.example.json` 复制而来），或在项目根目录执行 `./run.sh` 一键启动网页后访问 http://127.0.0.1:18765，设置模型服务 URL / 模型 ID / 推理参数。网页服务在前台运行，按 `Ctrl+C` 停止；可传 `--host 127.0.0.1` 限制为本机访问，或用 `--port` 更换端口。如果 `/v1/models` 只列出一个模型，`id=auto` 能自动识别；**但真实 Pi Agent 需要运行下一步写入具体 ID**。

```bash
python3 bench.py pi-setup
```

该命令只在 Pi 默认目录 `~/.pi/agent/models.json` 增加或更新 `llm-bench-local` provider；若原文件存在，先备份为 `models.json.bak-时间戳`。并且不会删除其他 provider / cloud 登录信息。已有同名 provider 时需显式传 `--yes`。

```bash
python3 bench.py run --suite smoke       # 12 题，先测通链路
python3 bench.py run --suite standard    # 完整 70 题
./run.sh                                # 默认 0.0.0.0:18765；允许局域网访问
```

报告始终生成在 `results/<run-id>/report.html`，**双击可离线打开**。历史记录一项一个独立文件夹。CLI 和 Web 使用同一个 `config.json` 和同一个 Runner。

### 云端裁判（推荐开启）

先在你自己的 Pi 中确认云端模型可用：

```bash
pi --list-models
```

然后在 `config.json` 或网页「模型与裁判配置」中设置：

```json
"judge": {
  "enabled": true,
  "provider": "填写 pi --list-models 显示的 provider",
  "model": "填写相应模型 ID",
  "thinking": "medium",
  "timeout_seconds": 180,
  "max_batch_chars": 11000,
  "max_cases_per_batch": 4
}
```

启用后：直接 API 和 Agent 回答先本地保存；53 道客观为主的任务自动评分；17 道开放任务组批交由 **另一个独立 Pi 云端模型进程** 按 `.agents/skills/llm-bench/judge_protocol.md` 评分。每批 4 题以内、约 11K 字符封顶、只传必要题面/答案/评分锚点，避免完整工具日志。若裁判尚未开启，后续可运行：

```bash
python3 bench.py judge latest
```

如果云端裁判失败，该批标记为待评分，不会把缺失分数算成 0；错误写入 `results/<run-id>/judge/*.error.json`。同样的裁判批次支持缓存。不同裁判模型的评分不宜直接当作完全同标尺。

### 在 Pi 中调用本项目 Skill

在项目根目录启动已登录强力云端模型的 Pi。Pi 会发现 `.agents/skills/llm-bench/SKILL.md`。对它说：

```text
/skill:llm-bench 先执行 doctor，若环境正常运行 smoke，等待完成并汇报报告路径、缺失分数和主要失败案例。不要自己重新打分。
```

一切准备好后：

```text
/skill:llm-bench 运行 standard 完整评测，使用已经配置好的云端裁判，最后总结六个分类分数以及三项最值得关注的失败。
```

云端 Pi 作为“发起者”的运行 token 取决于它本身的执行/等待行为；自动裁判通过独立的短提示进程进行，脚本负责等待、解析和文件归档。不要让发起者自己读取所有 70 道原始回答再重新评分。

## 题库结构

| 类型 | 数量 | 评分方法 | 类别权重 |
|---|---:|---|---:|
| 编码与技术 | 22 | 15 可执行函数 + 4 JSON 根因诊断 + 3 云端裁判 | 30% |
| 真实 Agent | 16 | 16 独立可修改工作目录 + 隐藏测试；其中 2 道加 15% 代码质量裁判 | 25% |
| 逻辑推理和决策 | 16 | 11 精确 JSON + 5 云端裁判 | 25% |
| 指令可靠性 | 5 | 精确 JSON | 7% |
| 长上下文 | 5 | 4 精确 JSON + 1 云端裁判 | 7% |
| 聊天表达 | 6 | 6 云端裁判 | 6% |

70% 通用任务、30% 个人场景；49 道中文主任务、21 道英文主任务；6 易、32 中、32 难。Agent 每题单独重置 `fixtures/Axx`，工作区在该运行目录下，隐藏测试位于 `hidden/Axx.json`。**注意：有明确的评分依据不等于评测已经得到外部效度验证。**

## 参数和公平性

- 每道普通测试新建独立 API 请求，统一 system instruction。
- Agent 每道使用独立 Pi `--no-session` / 独立工作目录，强制使用专用的本地 provider；不允许继承随意的 extensions/skills/MCP 工具。
- 量化对比时保持 API、模板、seed、temperature、reasoning effort、max tokens、Pi 环境相同；只修改权重/模型 ID。
- 每题质量分归一化为 0–100，再按固定分类权重汇总。任何题目缺失（包括裁判未完成、系统错误、Agent 跳过）都 **不提供** 综合分。
- Agent 中 2 道混合评分为 85% 运行测试 / 15% 云端代码质量。
- 答案很长时不能靠随意总结代替原回答；批处理按字符长度动态减少题目。需要更低 token，可调整 judge.max_batch_chars。
- 此版暂不提供统计置信区间或速度压测；在 `responses` 中保留原始耗时和 usage，供后续升级。

## CLI 速查

```bash
python3 bench.py doctor
python3 bench.py pi-setup
python3 bench.py list
python3 bench.py run --suite smoke --skip-agent --skip-judge
python3 bench.py run --suite standard --only CODE-001,CODE-011
python3 bench.py run --suite smoke --run-id test-001
python3 bench.py run --suite smoke --run-id test-001 --resume
python3 bench.py judge latest
python3 bench.py report latest
python3 bench.py serve
python3 -m unittest discover -s tests -v
```

`--resume` 需要与原来同一模型、同一套 case ID/运行参数；它会跳过已经写盘的响应。若更改了测试集或模型参数，请新建一次运行，不要续跑。

## 历史报告与多次评测对比

在本地评测台打开「历史报告」，勾选 2–6 条记录，点击「生成对比」。对比页可切换「模型质量」与「tool-eval-bench」，并选择「总分」条形图、「折线图」或「分类图」。每种图表下方都显示分类明细，点击「明细表」可直接跳到表格。总分视图支持基准差值；折线图按运行时间等距排列，仅连接可比的相邻记录；分类图用多条折线对比各模型的指标得分，横轴为指标、纵轴为百分比。工具得分是上游 `final_score`，不是场景通过率，也不会与质量分合成。没有分数的结果显示为 `—`；套件范围或评分口径不一致时不计算差值。

同一 run ID、模型 ID 和实验名称的两类结果会并列在一条记录里；其余单独显示，避免把同名模型的不同次运行误配。可以单独打开工具详情或原始质量 HTML 报告。页面只读取已有归档，不启动评测或重新评分。

[评测历史](benchmark-history/README.md)保存可随 Git 发布的最终得分快照；本仓库不发布任何作者跑分，导出与提交口径同样适用于你自己的结果。

## 目录结构

```text
bench.py                         # CLI 入口
benchcore/                       # API、Pi、判分、报告、Web 后端
config.json                      # 由 config.example.json 复制；已被 Git 忽略
config.example.json                # 配置模板
cases/quality-v1.jsonl           # 固定 70 道题（题面/测试元数据）
fixtures/A01..A16/              # Agent 任务工作区模板
hidden/A01..A16.json            # Agent 隐藏行为测试（勿交给被测模型）
.agents/skills/llm-bench/        # Pi Skill + 云端裁判输入输出协议
web/index.html                   # 本地评测台
results/<run-id>/                # 每次运行独立归档
    manifest.json                # 模型、参数快照、题库哈希
    responses/                   # 每题回答与评分
    generated/                   # 被测模型生成的代码
    agent_events/                # Pi Agent JSON 事件（本地保存）
    workspaces/                  # 被测 Agent 实际修改后的工作目录
    judge/                       # 输入输出批次、错误、元信息
    results.json                 # 聚合结果
    report.html                  # 静态报告
```

## 复测：按规格汇总

打开 **历史报告 → 按规格汇总**。模型质量与工具调用分别显示有效运行数、均值和最低–最高分；只有一轮时显示「单轮」。展开分数可查每轮日期、分数与报告。未确认规格、无完整分数或缺必要口径的记录不会计入均值。同一规格若改变套件、客户端生成配置、裁判或工具评分版本，也会拆开统计。网页仍保留「逐轮记录」和原有对比功能。

先为每套**实际运行**的配置写一份规格文件，例如 `my-qwen-spec.json`（以下是字段示例，不代表你机器上的配置；不要填凭据）：

```json
{
  "id": "qwen-v2-ht4-quality",
  "label": "Qwen Flash Next · v2 + ht4",
  "model_id": "Qwen3.8-Flash-Next",
  "weights": "v2 · 量化与权重版本/校验值",
  "draft": "ht4 · 版本/校验值，或 none",
  "backend": "引擎名与版本",
  "template": "模板版本/校验值",
  "sampling": "实际生效的 temperature、top_p、top_k、thinking 等",
  "environment": "硬件、Agent 镜像、Pi 版本等"
}
```

只有确认旧轮使用了这份规格，才补标；无法确认的留在「待确认规格」。在配置不变的复测中重复使用同一份文件：

```bash
# 已有基线，不重跑、不修改分数。必要时加 --kind quality 或 --kind tool。
python3 scripts/mark_repeat.py OLD_RUN_ID --spec my-qwen-spec.json
# 新完整轮次：先确认 config.json 指向正确模型。
python3 scripts/isolated_quality.py run --suite standard --with-tool-eval --repeat-spec my-qwen-spec.json
```

新的标记随运行记录保存在 `results/.repeat-specs/`；之后可随完成结果导出到 Git 历史。早期仅有归档摘要、缺少原始评测口径的记录，即使补了规格也不会自动计入均值。工具单条记录的内部 `trials` 不会被展开成独立的网页复测轮次。

## 安全边界（认真看）

**宿主运行不提供沙箱。** Pi 能执行 shell，部分自动评分也会执行模型生成的代码。推荐使用 [评测执行环境指南](BENCHMARK_ENVIRONMENT.md) 中的 rootless Podman 脚本：一次构建，离线运行质量标准套件，再顺序运行 tool-eval-bench，结果仍沿用现有裁判流程。指南也说明 Docker、Toolbox 和 VM 的取舍及隔离边界。

网页服务默认监听 `0.0.0.0:18765`。局域网（IPv4 私有网段）可通过 `http://<宿主机IPv4>:18765` 查看与对比报告、修改配置和启动评测；本机还可用 `http://localhost:18765`。**服务没有登录认证，仅用于可信局域网，不要暴露到公网。** 使用 `--host 127.0.0.1` 可禁用远程监听，使用 `--port` 可另选端口。若只在本机监听，也可用 `ssh -L 18765:127.0.0.1:18765 host` 转发访问。

公开仓库的持续集成只运行标准库单元测试，不连接模型端点；真实模型 / Pi 端到端请在你的实际配置下通过 Smoke 核验。遇到问题时保存 `results/<run-id>/` 中的错误信息（分享前删除私人内容或 token）。

## 可选：tool-eval-bench 原生工具调用评测

新增独立脚本 `scripts/tool_eval_bridge.py`，直接复用 `config.json`，结果单独放在 `results/tool-eval-bench/`，暂不混入原 70 题报告。安装与用法详见 [TOOL_EVAL_INTEGRATION.md](TOOL_EVAL_INTEGRATION.md)。

```bash
python3 scripts/tool_eval_bridge.py install
python3 scripts/tool_eval_bridge.py probe --check-tools
python3 scripts/tool_eval_bridge.py run --suite smoke
```

## 本仓库不包含跑分结果

`benchmark-history/` 只有说明文件，`results/` 被 Git 忽略：所有分数都来自你自己的运行。
`cases/quality-v1.jsonl` 的 `expected` / `reference` / `rubric` 和 `hidden/*.json` 是本地判分必需的公开答案键，
所以 v1.0 题库对被测模型完全可见（取舍见 `LICENSE.DATA.md`）。需要「未见题」评测时，
自己保留一份答案键副本，或另建 v2 题集。

## 运行你自己的评测

```bash
cp config.example.json config.json    # 填你的 OpenAI 兼容端点与模型 ID
python3 bench.py doctor               # 端点、Node.js、Pi 是否就绪
python3 bench.py run --suite smoke    # 12 题链路预检
python3 bench.py run --suite standard # 完整 70 题
./run.sh                              # Web 评测台 http://127.0.0.1:18765
```

`config.json` 已被 Git 忽略，改它不会污染工作树。

## 许可协议

- 代码与文档：MIT，见 `LICENSE`
- 评测数据（`cases/`、`hidden/`、`fixtures/`）：CC BY 4.0，见 `LICENSE.DATA.md`

## 与作者工作副本的关系

这份公开仓库由作者工作仓库里的 `scripts/export_public.py` 按白名单生成：本地跑分历史、
`results/` 原始产物与实机配置不会发布（公开仓的 `AGENTS.md` 是写给这里的贡献者的，与工作仓那份不同）。
`.public-manifest.json` 记录生成清单，已被忽略。fork 后直接改这份公开仓库即可，不必回到工作仓库。
