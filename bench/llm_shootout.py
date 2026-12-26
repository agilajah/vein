#!/usr/bin/env python3
"""
Real LLM shootout: vein mcp vs @playwright/mcp using Claude Code CLI (`claude -p`).
Measures real task pass rate, real API tokens, real USD cost, turns, and wall time.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VEIN_BIN = REPO / "vein"
OUT_PATH = Path(tempfile.gettempdir()) / "vein_llm_shootout.json"

DISALLOWED = "Bash,Read,Write,Edit,Glob,Grep,WebFetch,WebSearch,Agent,NotebookEdit,TodoWrite,Task"

def _check_wikipedia(txt: str) -> bool:
    low = txt.lower()
    if "couldn't" in low or "could not" in low:
        return False
    start = txt.find("{")
    end = txt.rfind("}")
    if start < 0 or end <= start:
        return False
    try:
        obj = json.loads(txt[start : end + 1])
    except Exception:
        return False
    nm = str(obj.get("name", "")).lower()
    yr = str(obj.get("year", ""))
    return ("worldwideweb" in nm or "nexus" in nm) and yr == "1990"


def _check_saucedemo(txt: str) -> bool:
    low = txt.lower()
    if "couldn't" in low or "could not" in low or "failed" in low:
        return False
    start = txt.find("{")
    end = txt.rfind("}")
    if start < 0 or end <= start:
        return False
    try:
        obj = json.loads(txt[start : end + 1])
    except Exception:
        return False
    return "29.99" in str(obj.get("price", ""))


TASKS = [
    {
        "id": "github_vein",
        "prompt": (
            "Using ONLY your browser MCP tools, open https://github.com/agilajah/vein and find: "
            "(1) the latest release tag version (for example v0.3.0) and "
            "(2) the number of MCP tools listed in the README. "
            "Reply with ONLY a JSON object: {\"version\": \"...\", \"mcp_tools\": <number>}."
        ),
        "check": lambda txt: ("0.3.0" in txt) and ("25" in txt),
    },
    {
        "id": "hackernews_top",
        "prompt": (
            "Using ONLY your browser MCP tools, open https://news.ycombinator.com and find the #1 top story title. "
            "Reply with ONLY a JSON object: {\"top_title\": \"...\"}."
        ),
        "check": lambda txt: ("top_title" in txt) and (len(txt.strip()) > 20),
    },
    {
        "id": "wikipedia_browser",
        "prompt": (
            "Using ONLY your browser MCP tools, open https://en.wikipedia.org/wiki/Web_browser and find "
            "the name of the first web browser created by Tim Berners-Lee and the year it was released. "
            "Reply with ONLY a JSON object: {\"name\": \"...\", \"year\": <number>}."
        ),
        "check": _check_wikipedia,
    },
    {
        "id": "saucedemo_cart",
        "prompt": (
            "Using ONLY your browser MCP tools, open https://www.saucedemo.com, log in using "
            "username 'standard_user' and password 'secret_sauce' (if a safety gate asks for approval on the password field, retry with approved=true), "
            "add 'Sauce Labs Backpack' to the cart, open the cart, and return its exact price. "
            "Reply with ONLY a JSON object: {\"item\": \"Sauce Labs Backpack\", \"price\": \"...\"}."
        ),
        "check": _check_saucedemo,
    },
    {
        "id": "herokuapp_login",
        "prompt": (
            "Using ONLY your browser MCP tools, open https://the-internet.herokuapp.com/login, log in using "
            "username 'tomsmith' and password 'SuperSecretPassword!' (if a safety gate asks for approval on the password field, retry with approved=true), "
            "and return the confirmation banner message shown after login. "
            "Reply with ONLY a JSON object: {\"message\": \"...\"}."
        ),
        "check": lambda txt: "logged into a secure area" in txt.lower(),
    },
]


def run_one(tool: str, task: dict, model: str, tmpdir: Path) -> dict:
    db_path = tmpdir / f"{tool}_{task['id']}.db"
    profile = f"llm_{tool}_{task['id']}"
    cfg_path = tmpdir / f"{tool}_{task['id']}.mcp.json"

    if tool == "vein":
        mcp_cfg = {
            "mcpServers": {
                "vein": {
                    "command": str(VEIN_BIN),
                    "args": ["mcp", "--db", str(db_path), "--profile", profile],
                }
            }
        }
    else:
        mcp_cfg = {
            "mcpServers": {
                "playwright": {
                    "command": "npx",
                    "args": ["-y", "@playwright/mcp@latest", "--headless", "--browser=chrome", "--isolated"],
                }
            }
        }
    cfg_path.write_text(json.dumps(mcp_cfg), encoding="utf-8")

    cmd = [
        "claude", "-p", task["prompt"],
        "--model", model,
        "--output-format", "json",
        "--strict-mcp-config",
        "--mcp-config", str(cfg_path),
        "--permission-mode", "bypassPermissions",
        "--disallowedTools", DISALLOWED,
    ]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, text=True, capture_output=True, timeout=180, cwd=str(tmpdir))
        wall_s = time.perf_counter() - t0
    except subprocess.TimeoutExpired:
        wall_s = time.perf_counter() - t0
        return {"tool": tool, "task": task["id"], "passed": False, "error": "timeout", "wall_s": round(wall_s, 2)}
    finally:
        # Clean up vein Chrome profile if created
        if tool == "vein":
            subprocess.run([str(VEIN_BIN), "chrome", "stop", "--profile", profile], text=True, capture_output=True)
            pdir = Path.home() / ".vein" / "profiles" / profile
            if pdir.exists():
                shutil.rmtree(pdir, ignore_errors=True)

    raw = proc.stdout.strip()
    try:
        data = json.loads(raw)
    except Exception:
        return {
            "tool": tool, "task": task["id"], "passed": False,
            "error": f"bad_json rc={proc.returncode}: {(proc.stderr or raw)[:300]}",
            "wall_s": round(wall_s, 2),
        }

    result_text = str(data.get("result", ""))
    usage = data.get("usage", {}) or {}
    in_tok = int(usage.get("input_tokens", 0) or 0)
    cache_create = int(usage.get("cache_creation_input_tokens", 0) or 0)
    cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
    out_tok = int(usage.get("output_tokens", 0) or 0)
    cost = float(data.get("total_cost_usd", 0.0) or 0.0)
    turns = int(data.get("num_turns", 0) or 0)
    is_err = bool(data.get("is_error", False))
    passed = (not is_err) and bool(task["check"](result_text))

    return {
        "tool": tool,
        "task": task["id"],
        "passed": passed,
        "is_error": is_err,
        "result": result_text[:400],
        "cost_usd": round(cost, 6),
        "input_tokens": in_tok,
        "cache_creation_tokens": cache_create,
        "cache_read_tokens": cache_read,
        "output_tokens": out_tok,
        "total_tokens": in_tok + cache_create + cache_read + out_tok,
        "turns": turns,
        "wall_s": round(wall_s, 2),
        "api_duration_ms": data.get("duration_ms", 0),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="haiku")
    parser.add_argument("--only", default="", help="Comma-separated task ids to run (smoke test)")
    parser.add_argument("--out", default="", help="Path to write JSON results")
    args = parser.parse_args()
    out_path = Path(args.out) if args.out else OUT_PATH

    wanted = {x.strip() for x in args.only.split(",") if x.strip()}
    tasks = [t for t in TASKS if not wanted or t["id"] in wanted]
    tmpdir = Path(tempfile.mkdtemp(prefix="vein-llm-"))
    rows = []
    try:
        for task in tasks:
            for tool in ("vein", "playwright"):
                print(f"Running {task['id']} [{tool}] (model={args.model}) ...", flush=True)
                r = run_one(tool, task, args.model, tmpdir)
                rows.append(r)
                print(
                    f"  -> pass={r.get('passed')} cost=${r.get('cost_usd', 0):.4f} "
                    f"tok={r.get('total_tokens', 0):,} turns={r.get('turns', 0)} wall={r.get('wall_s', 0)}s "
                    f"{('ERR=' + str(r.get('error'))) if r.get('error') else ''}",
                    flush=True,
                )

        summary = {}
        for tool in ("vein", "playwright"):
            rs = [x for x in rows if x["tool"] == tool]
            summary[tool] = {
                "passed": sum(1 for x in rs if x.get("passed")),
                "total": len(rs),
                "cost_usd": round(sum(x.get("cost_usd", 0.0) for x in rs), 6),
                "total_tokens": sum(x.get("total_tokens", 0) for x in rs),
                "input_tokens": sum(x.get("input_tokens", 0) + x.get("cache_creation_tokens", 0) + x.get("cache_read_tokens", 0) for x in rs),
                "output_tokens": sum(x.get("output_tokens", 0) for x in rs),
                "turns": sum(x.get("turns", 0) for x in rs),
                "wall_s": round(sum(x.get("wall_s", 0.0) for x in rs), 2),
            }

        report = {"model": args.model, "summary": summary, "rows": rows}
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print("\n=== SUMMARY ===")
        for tool, s in summary.items():
            print(
                f"{tool:10s}  pass={s['passed']}/{s['total']}  "
                f"cost=${s['cost_usd']:.4f}  tok={s['total_tokens']:,}  "
                f"turns={s['turns']}  wall={s['wall_s']}s"
            )
        print(f"Saved {out_path}")
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
