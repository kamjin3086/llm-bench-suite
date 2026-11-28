#!/usr/bin/env python3
"""Standalone tool-eval-bench adapter for the LLM Bench starter package.

Preserves bench.py / original 70 tasks. Installs upstream separately via uv.
Upstream writes its own SQLite/Markdown reports under results/tool-eval-bench/.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "results" / "tool-eval-bench"
PINNED_COMMIT = "38a95a05f030c0c9a113fa6a83aefc6058ad58a3"
REPO = "https://github.com/SeraphimSerapis/tool-eval-bench.git"


def config() -> dict:
    with (ROOT / "config.json").open(encoding="utf-8") as f:
        return json.load(f)


def installed_tool() -> str:
    tool = shutil.which("tool-eval-bench")
    if not tool:
        raise RuntimeError("未找到 tool-eval-bench。先运行: python3 scripts/tool_eval_bench.py install")
    return tool


def model_for_run(cfg: dict, explicit: str | None, *, dry_run: bool) -> str | None:
    if explicit:
        return explicit
    chosen = str(cfg["model"].get("id", "auto")).strip()
    if chosen and chosen.lower() != "auto":
        return chosen
    if dry_run:
        return None  # Don't contact a server just to print a command.
    # Require unique model ID; upstream otherwise silently picks first on multi-model servers.
    sys.path.insert(0, str(ROOT))
    from benchcore.client import model_id
    return model_id(cfg)


def endpoint_config(cfg: dict, args: argparse.Namespace, *, dry_run: bool) -> tuple[list[str], dict, dict]:
    url = args.base_url or cfg["model"]["base_url"]
    mid = model_for_run(cfg, args.model, dry_run=dry_run)
    cmd = ["--base-url", url]
    if mid:
        cmd += ["--model", mid]
    env = os.environ.copy()
    # Prevent a stale .env or caller's named provider from redirecting the run.
    env.pop("TOOL_EVAL_PROVIDER", None)
    env["TOOL_EVAL_BASE_URL"] = url
    if mid:
        env["TOOL_EVAL_MODEL"] = mid
    else:
        env.pop("TOOL_EVAL_MODEL", None)
    key = str(cfg["model"].get("api_key", "") or "")
    if key:
        env["TOOL_EVAL_API_KEY"] = key  # Never embed in command line or manifest.
    else:
        env.pop("TOOL_EVAL_API_KEY", None)
    return cmd, env, {"base_url": url, "model": mid or "auto"}


def get_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Standalone Tool Eval Bench adapter (original 70 tasks unaffected)")
    s = p.add_subparsers(dest="action", required=True)
    s.add_parser("install", help="Install pinned upstream with uv (external dependency)")
    s.add_parser("doctor", help="Show configuration, installed version, and test parser support")

    probe = s.add_parser("probe", help="Check endpoint and structured tool_calls")
    probe.add_argument("--base-url")
    probe.add_argument("--model")

    run = s.add_parser("run", help="Run independent tool-eval-bench benchmark")
    run.add_argument("--suite", choices=["smoke", "standard", "hard", "hard-only", "zh"], default="smoke")
    run.add_argument("--base-url", help="Overrides config.json model.base_url")
    run.add_argument("--model", help="Overrides config.json model.id")
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--trials", type=int, default=1)
    run.add_argument("--temperature", type=float, help="Overrides config.json generation.temperature")
    run.add_argument("--timeout", type=int, help="Overrides config.json generation.timeout_seconds")
    run.add_argument("--no-think", action="store_true", help="Disable reasoning for this test (upstream flag)")
    run.add_argument("--locale", choices=["de", "es", "zh", "ja"], help="Localized 26-case subset")
    run.add_argument("--pressure", type=float, help="Context fill fraction (0.0–1.0)")
    run.add_argument("--context-size", type=int, help="Explicit context window under pressure")
    run.add_argument("--dry-run", action="store_true", help="Use upstream's dry-run (no inference requests)")
    run.add_argument("--print-command", action="store_true", help="Only print command; no dependencies/server required")

    compare = s.add_parser("compare", help="Compare two tool-eval-bench runs (not 70-case runs)")
    compare.add_argument("run_a")
    compare.add_argument("run_b")
    s.add_parser("history", help="Show third-party run history")
    s.add_parser("leaderboard", help="Show third-party model leaderboard")
    s.add_parser("serve", help="Launch tool-eval-bench's own optional local web UI")
    return p


def command_for_run(a: argparse.Namespace, cfg: dict) -> tuple[list[str], dict, dict]:
    connection, env, public = endpoint_config(cfg, a, dry_run=a.dry_run or a.print_command)
    gen = cfg.get("generation", {})
    temperature = a.temperature if a.temperature is not None else gen.get("temperature", 0)
    timeout = a.timeout if a.timeout is not None else gen.get("timeout_seconds", 120)
    if not 0 <= float(temperature) <= 2:
        raise ValueError("--temperature must be in [0,2]")
    if int(timeout) < 1:
        raise ValueError("--timeout must be >= 1")
    cmd = ["tool-eval-bench", "run", *connection, "--seed", str(a.seed),
           "--temperature", str(temperature), "--timeout", str(timeout)]
    if a.no_think:
        cmd.append("--no-think")
    if a.suite == "smoke":
        cmd.append("--short")
    elif a.suite == "hard":
        cmd.append("--hardmode")
    elif a.suite == "hard-only":
        cmd.append("--hardmode-only")
    if a.suite == "zh":
        if a.locale and a.locale != "zh":
            raise ValueError("--suite zh 只支持 --locale zh")
        cmd += ["--locale", "zh"]
    elif a.locale:
        cmd += ["--locale", a.locale]
    if a.trials < 1:
        raise ValueError("--trials must be >= 1")
    if a.trials != 1:
        cmd += ["--trials", str(a.trials)]
    if a.pressure is not None:
        if not 0 < a.pressure <= 1:
            raise ValueError("--pressure must be in (0,1]")
        cmd += ["--context-pressure", str(a.pressure)]
    if a.context_size is not None:
        if a.pressure is None:
            raise ValueError("--context-size requires --pressure")
        if a.context_size < 20000:
            raise ValueError("--context-size is too small for context pressure")
        cmd += ["--context-size", str(a.context_size)]
    if a.dry_run:
        cmd.append("--dry-run")
    return cmd, env, public


def run_external(command: list[str], env: dict | None = None) -> int:
    STORE.mkdir(parents=True, exist_ok=True)
    path = command[0]
    if path == "tool-eval-bench":
        command = [installed_tool(), *command[1:]]
    print("执行:", shlex.join(command), flush=True)
    result = subprocess.run(command, cwd=STORE, env=env, check=False)
    return result.returncode


def main(argv: list[str] | None = None) -> int:
    parser = get_parser()
    a = parser.parse_args(argv)
    try:
        if a.action == "install":
            uv = shutil.which("uv")
            if not uv:
                raise RuntimeError("缺少 uv。Fedora 可先安装 uv（https://docs.astral.sh/uv/）。")
            requirement = f"tool-eval-bench[web] @ git+{REPO}@{PINNED_COMMIT}"
            print("安装固定上游 revision:", PINNED_COMMIT)
            return subprocess.run([uv, "tool", "install", requirement], check=False).returncode
        if a.action == "doctor":
            c = config()
            print("上游版本固定 commit:", PINNED_COMMIT)
            print("API:", c["model"]["base_url"])
            print("指定模型:", c["model"].get("id", "auto"))
            print("数据位置:", STORE)
            print("注意：该工具使用上游自己的请求/评分设置，不自动继承原 70 题的 thinking/temperature。")
            tool = shutil.which("tool-eval-bench")
            if not tool:
                print("状态：未安装。运行 python3 scripts/tool_eval_bench.py install")
                return 1
            return subprocess.run([tool, "--version"], cwd=ROOT, check=False).returncode
        if a.action == "probe":
            cfg = config()
            connection, env, _ = endpoint_config(cfg, a, dry_run=False)
            return run_external(["tool-eval-bench", "probe", "--check-tools", *connection], env)
        if a.action == "run":
            cfg = config()
            cmd, env, public = command_for_run(a, cfg)
            if a.print_command:
                print(shlex.join(cmd))
                print("endpoint:", public)
                return 0
            return run_external(cmd, env)
        if a.action == "compare":
            return run_external(["tool-eval-bench", "compare", a.run_a, a.run_b])
        if a.action in {"history", "leaderboard", "serve"}:
            return run_external(["tool-eval-bench", a.action])
    except (OSError, ValueError, RuntimeError) as ex:
        print(f"ERROR: {ex}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
