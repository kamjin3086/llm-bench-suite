# 选择评测执行环境

质量套件会通过 Pi 运行 Agent shell 命令，也会执行模型生成的 Python/JavaScript 来评分。独立工作目录和评分子进程的资源限制**不是**宿主隔离。模型服务可以一直留在宿主机，容器/VM 不需要 GPU 透传。

| 方案 | 何时使用 |
|---|---|
| **一次性 rootless Podman（推荐）** | 日常重复评测。使用下面的脚本；只允许通过专用中继访问本地模型 API。 |
| Docker | 可自行搭出等价的最小权限环境，优先使用 rootless。不要挂宿主家目录或容器管理 socket，也不要使用 `--network=host`、`--privileged`。本项目未验证 Docker 启动路径。 |
| Toolbox / Distrobox | 适合隔离软件依赖，不适合运行不受信任的模型代码：通常与宿主家目录等资源共享。 |
| 一次性 VM | 不希望模型代码与宿主共享内核时使用。VM 只带干净的项目和工具；通过单独、受限的中继访问模型，关闭共享文件夹、凭据同步及不必要的网络。 |
| 直接在宿主机运行 | 仅适用于明确可信、无敏感资源的环境。`bench.py pi-setup` 会注册宿主 Pi provider，不是沙箱工具。 |

## 从零开始：项目 70 题 + tool-eval-bench 69 场景

前置条件：Linux、Git 检出、Python 3.11+、可用的 rootless Podman（不要用 `sudo`）。`config.json` 的 `model.base_url` 需指向宿主回环地址（如 `http://127.0.0.1:8731/v1`），`model.id` 指向实际模型，`agent.enabled` 为 `true`。容器使用本地 Pi 1.5.2 和 Node 24，**不用**配置宿主 Pi 的本地 provider。

```bash
python3 scripts/bench_operator.py inspect
python3 bench.py doctor

# 首次构建镜像会联网拉取 Docker Hub、Debian 和 npm 依赖。
python3 scripts/isolated_quality.py build
python3 scripts/isolated_quality.py check

# 首次安装第三方工具时运行；已有工具则跳过。
python3 scripts/tool_eval_bridge.py install

# 前台运行：预检 tool_calls → 容器内质量标准套件 → 宿主工具标准套件。
# 每次选一个新的 RUN_ID；两个套件使用同一 ID，但写入不同目录。
RUN_ID=qwen-quality-$(date -u +%Y%m%d-%H%M%S)
python3 scripts/isolated_quality.py run --suite standard --with-tool-eval --run-id "$RUN_ID"
```

`check` 核验容器只有回环网卡、使用新建的 Pi HOME、能经中继获取配置的模型、且未授权路径返回 404，不会跑题。若要首次验证实际生成链路，另用 `run --suite smoke --only AGENT-001` 试一题，不将其当作完整评测。只跑质量时省略 `--with-tool-eval`；只跑模拟工具时用 `python3 scripts/tool_eval_bridge.py run --suite standard`，宿主不执行模型提出的真实 shell 命令。

## 使用模型服务的采样默认值

对于确认把缺失或 `null` 采样字段解释为服务端默认值的后端（例如某些模型包 / 量化后端），运行 `python3 scripts/bench_operator.py configure --sampling-policy server-defaults`。隔离质量套件的中继会剥离 API 和 Pi 请求中的 `temperature`、`top_p`、`top_k`、`min_p`；工具桥通过 `null` 让服务端回退到默认值。seed 和推理强度仍按原链路传递，不属于这个开关。重新切换其他后端时，请核对其 API 语义；用 `--sampling-policy client` 恢复原来的客户端采样。对比时记录实际生效的采样值和模板版本，不要只比较客户端配置。

## 评分与结果

容器总是跳过独立云裁判。质量运行结束后，用当前主 Pi 会话按 [判分协议](.agents/skills/llm-bench/judge_protocol.md) 做开放题评分：

```bash
python3 scripts/session_judge.py prepare "$RUN_ID"
python3 scripts/session_judge.py status "$RUN_ID"
python3 scripts/session_judge.py show "$RUN_ID" batch-001
# 主 Pi 填写 verdict.json 后，逐批导入，再检查 status。
python3 scripts/session_judge.py submit "$RUN_ID" batch-001 --file verdict.json
python3 scripts/bench_operator.py summary "$RUN_ID"
python3 scripts/bench_operator.py summary "$RUN_ID" --kind tool
```

质量报告在 `results/<run-id>/report.html`；工具报告在 `results/tool-eval-bench/<run-id>/summary.json`。两套分数不要合并。质量运行中在终端看进度，结果在容器退出并检查产物后才发布；没有容器续跑接口。中断后用新 ID 重跑。若质量已经正常完成、只是工具评测失败，单独重跑工具，不必重做质量。比较性能时记录镜像 ID、Pi/Node 版本和上游工具版本；Pi 版本固定，但镜像基础标签和部分依赖会随重新构建变化。

## 隔离边界

- 运行期 `--network=none`；容器内 loopback 把请求送到一次性 Unix socket。宿主中继只接收 `GET /v1/models` 和 `POST /v1/chat/completions`，不转发重定向、代理请求头或其他路径。真实 API key 留在宿主，中继负责添加鉴权。模型 API 仍可被容器调用并消耗推理资源。
- 容器没有挂载宿主 HOME、Git 元数据、宿主 Pi 登录态或容器管理 socket。只读输入为基准所需的 Git 已跟踪文件副本，输出是独立目录。容器无额外 capabilities、禁止提权、有进程和内存上限；退出后发布时拒绝符号链接、硬链接和特殊文件。
- **它保护的是宿主的常规文件和网络访问，不是反作弊系统。** 评测代码、隐藏测试和模型执行处在同一个容器；恶意输出可能读取隐藏测试、污染本轮产物、利用本地存储或消耗磁盘。不要把产物当成可信代码运行。对抗性评测需要隔离评分器和被测代码，并考虑移到一次性 VM；rootless 容器也仍共享宿主内核。
- 脚本不修改模型服务监听地址、DNS、防火墙或 Docker 服务。若 rootless、SELinux 或中继检查失败，排查失败环节，不要改用 `--privileged` 或 `--network=host` 绕过。
