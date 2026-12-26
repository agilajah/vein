#!/usr/bin/env python3
"""
Head-to-head Top 1,000 global website comparison:
  vein 0.5.0 (parallel Fast Lane fetch-many)
  vs Playwright Chromium (async, 5 concurrent browser tabs)

Uses the exact same Google CrUX Top Global origin list for both engines.
Never bypasses CAPTCHAs or anti-bot walls — classifies them honestly as BOT_GATED.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import gzip
import io
import json
import os
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections import Counter
from pathlib import Path

CRUX_URL = "https://raw.githubusercontent.com/zakird/crux-top-lists/main/data/global/current.csv.gz"

BOT_MARKERS = (
    "just a moment",
    "attention required",
    "access denied",
    "verify you are human",
    "human verification",
    "robot check",
    "datadome",
    "perimeterx",
    "cf-browser-verification",
    "checking your browser",
    "pardon our interruption",
    "enable cookies",
    "captcha",
    "blocked",
)

BOT_HTTP_WARNINGS = ("401", "403", "429", "503")
NET_HTTP_WARNINGS = ("404", "410", "500", "502", "504")


def load_crux_origins(count: int) -> list[str]:
    req = urllib.request.Request(CRUX_URL, headers={"User-Agent": "vein-compare/0.5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw_gz = resp.read()
    text = gzip.decompress(raw_gz).decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    origins: list[str] = []
    seen: set[str] = set()
    for row in reader:
        origin = (row.get("origin") or "").strip()
        if not (origin.startswith("https://") or origin.startswith("http://")):
            continue
        if origin in seen:
            continue
        seen.add(origin)
        origins.append(origin)
        if len(origins) >= count:
            break
    return origins


def has_any(text: str, markers: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(m in low for m in markers)


def classify_common(ok: bool, status_code: int, title: str, excerpt: str, error: str, needs_js: bool = False) -> str:
    if not ok:
        err_low = error.lower()
        if any(m in err_low for m in ("403", "429", "captcha", "access denied", "cloudflare")):
            return "BOT_GATED"
        return "NET_ERROR"
    sc_str = str(status_code) if status_code else ""
    if sc_str in BOT_HTTP_WARNINGS:
        return "BOT_GATED"
    if has_any(title, BOT_MARKERS):
        return "BOT_GATED"
    if len(excerpt.strip()) < 600 and has_any(excerpt, BOT_MARKERS):
        return "BOT_GATED"
    if sc_str in NET_HTTP_WARNINGS:
        return "NET_ERROR"
    if needs_js:
        return "JS_SHELL"
    return "PASS"


def _linux_proc_tree_rss_mb(root_pid: int) -> float:
    """Sum VmRSS across root_pid and all descendant processes on Linux."""
    if not Path("/proc").exists():
        return 0.0
    children: dict[int, list[int]] = {}
    rss_kb: dict[int, int] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            stat_txt = (entry / "status").read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        ppid = 0
        rss = 0
        for line in stat_txt.splitlines():
            if line.startswith("PPid:"):
                try:
                    ppid = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
            elif line.startswith("VmRSS:"):
                try:
                    rss = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
        children.setdefault(ppid, []).append(pid)
        rss_kb[pid] = rss

    total_kb = 0
    stack = [root_pid]
    seen: set[int] = set()
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        total_kb += rss_kb.get(cur, 0)
        stack.extend(children.get(cur, ()))
    return total_kb / 1024.0


class PeakRssSampler:
    def __init__(self, root_pid: int, interval: float = 1.5) -> None:
        self.root_pid = root_pid
        self.interval = interval
        self.peak_mb = 0.0
        self._stop = threading.Event()
        self._thr = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            mb = _linux_proc_tree_rss_mb(self.root_pid)
            if mb > self.peak_mb:
                self.peak_mb = mb
            self._stop.wait(self.interval)

    def start(self) -> None:
        self._thr.start()

    def stop(self) -> float:
        mb = _linux_proc_tree_rss_mb(self.root_pid)
        if mb > self.peak_mb:
            self.peak_mb = mb
        self._stop.set()
        self._thr.join(timeout=3)
        return round(self.peak_mb, 1)


def run_vein(origins: list[str], vein_bin: str, batch_size: int, concurrency: int, max_chars: int) -> dict:
    print(f"\n=== [1/2] vein 0.5.0 (batch={batch_size}, concurrency={concurrency}) ===", flush=True)
    counts: Counter[str] = Counter()
    batch_ms: list[float] = []
    crash_samples: list[dict] = []
    total_chars = 0
    hidden_stripped = 0
    injection_warns = 0
    peak_rss_mb = 0.0
    tmpdir = Path(tempfile.mkdtemp(prefix="vein-cmp1000-"))
    db_path = str(tmpdir / "cmp.db")
    t0 = time.perf_counter()

    try:
        total_batches = (len(origins) + batch_size - 1) // batch_size
        for bi in range(total_batches):
            chunk = origins[bi * batch_size : (bi + 1) * batch_size]
            cmd = [
                vein_bin, "fetch-many", *chunk,
                "--max-chars", str(max_chars),
                "--concurrency", str(concurrency),
                "--json",
                "--db", db_path,
            ]
            tb0 = time.perf_counter()
            proc = subprocess.Popen(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            sampler = PeakRssSampler(proc.pid, interval=0.5)
            sampler.start()
            timed_out = False
            try:
                stdout, stderr = proc.communicate(timeout=90)
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate()
                rc = -9
                timed_out = True
            finally:
                b_peak = sampler.stop()
                if b_peak > peak_rss_mb:
                    peak_rss_mb = b_peak
            batch_ms.append((time.perf_counter() - tb0) * 1000.0)

            if timed_out or rc != 0:
                err_txt = "timeout_90s" if timed_out else f"rc={rc}: {(stderr or stdout)[:240]}"
                counts["ENGINE_CRASH"] += len(chunk)
                if len(crash_samples) < 5:
                    crash_samples.append({"batch": bi + 1, "err": err_txt, "urls": chunk[:3]})
                print(f"  [vein] CRASH batch {bi + 1}: {err_txt}", flush=True)
            else:
                total_chars += len(stdout)
                try:
                    items = json.loads(stdout.strip())
                    if not isinstance(items, list):
                        raise ValueError("not a list")
                    for idx, u in enumerate(chunk):
                        if idx >= len(items):
                            counts["ENGINE_CRASH"] += 1
                            continue
                        it = items[idx]
                        warnings = it.get("warnings") or []
                        warn_txt = " | ".join(str(w) for w in warnings)
                        warn_low = warn_txt.lower()
                        if "stripped" in warn_low:
                            hidden_stripped += 1
                        if "suspicious" in warn_low or "prompt-injection" in warn_low:
                            injection_warns += 1
                        sc = 0
                        for tok in ("HTTP status 401", "HTTP status 403", "HTTP status 429", "HTTP status 503", "HTTP status 404", "HTTP status 410", "HTTP status 500", "HTTP status 502", "HTTP status 504"):
                            if tok in warn_txt:
                                sc = int(tok.split()[-1])
                                break
                        st = classify_common(
                            bool(it.get("ok")),
                            sc,
                            str(it.get("title") or ""),
                            str(it.get("excerpt") or ""),
                            str(it.get("error") or ""),
                            bool(it.get("needs_js_hint")),
                        )
                        counts[st] += 1
                except Exception as exc:
                    counts["ENGINE_CRASH"] += len(chunk)
                    if len(crash_samples) < 5:
                        crash_samples.append({"batch": bi + 1, "err": f"bad_json: {exc}"})

            done = min((bi + 1) * batch_size, len(origins))
            if (bi + 1) % 2 == 0 or (bi + 1) == total_batches:
                print(
                    f"  [vein {done}/{len(origins)}] {time.perf_counter() - t0:.1f}s "
                    f"PASS={counts['PASS']} JS={counts['JS_SHELL']} BOT={counts['BOT_GATED']} "
                    f"NET={counts['NET_ERROR']} CRASH={counts['ENGINE_CRASH']} rss={peak_rss_mb:.1f}MB",
                    flush=True,
                )
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    wall_s = time.perf_counter() - t0
    if peak_rss_mb == 0.0:
        ru = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        peak_rss_mb = (ru / 1024.0) if sys.platform == "linux" else (ru / (1024.0 * 1024.0))

    bt_sorted = sorted(batch_ms)
    p50 = statistics.median(bt_sorted) if bt_sorted else 0.0
    p95 = bt_sorted[min(len(bt_sorted) - 1, int(0.95 * len(bt_sorted)))] if bt_sorted else 0.0
    return {
        "engine": "vein 0.5.0 (Fast Lane)",
        "total": len(origins),
        "wall_s": round(wall_s, 2),
        "sites_per_sec": round(len(origins) / wall_s, 2) if wall_s > 0 else 0.0,
        "peak_rss_mb": round(peak_rss_mb, 1),
        "total_output_chars": total_chars,
        "est_tokens": total_chars // 4,
        "batch_p50_ms": round(p50, 1),
        "batch_p95_ms": round(p95, 1),
        "pass": counts["PASS"],
        "js_shell": counts["JS_SHELL"],
        "bot_gated": counts["BOT_GATED"],
        "net_error": counts["NET_ERROR"],
        "engine_crash": counts["ENGINE_CRASH"],
        "hidden_stripped_sites": hidden_stripped,
        "injection_warn_sites": injection_warns,
        "crash_samples": crash_samples,
    }


async def _run_playwright_async(origins: list[str], concurrency: int) -> dict:
    from playwright.async_api import async_playwright

    print(f"\n=== [2/2] Playwright Chromium (concurrency={concurrency}) ===", flush=True)
    counts: Counter[str] = Counter()
    total_chars = 0
    crash_samples: list[dict] = []
    done = 0
    lock = asyncio.Lock()
    t0 = time.perf_counter()
    sampler = PeakRssSampler(os.getpid(), interval=1.5)
    sampler.start()

    async def process_chunk(pw, chunk: list[str]) -> None:
        nonlocal done, total_chars
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        sem = asyncio.Semaphore(concurrency)

        async def visit(url: str) -> None:
            nonlocal done, total_chars
            async with sem:
                ctx = None
                page = None
                try:
                    ctx = await browser.new_context(ignore_https_errors=False)
                    page = await ctx.new_page()
                    resp = await page.goto(url, wait_until="domcontentloaded", timeout=10000)
                    sc = resp.status if resp else 0
                    data = await page.evaluate(
                        """() => {
                            const title = document.title || '';
                            const text = (document.body && document.body.innerText) ? document.body.innerText : '';
                            const refs = document.querySelectorAll('a[href],button,input,textarea,select,[role="button"],[role="link"]').length;
                            return { title, text_len: text.length, excerpt: text.slice(0, 600), refs };
                        }"""
                    )
                    title = str(data.get("title") or "")
                    excerpt = str(data.get("excerpt") or "")
                    # Representative agent payload size: visible text + ~60 chars per interactive ref
                    est_chars = int(data.get("text_len") or 0) + int(data.get("refs") or 0) * 60 + len(title)
                    st = classify_common(True, sc, title, excerpt, "", False)
                    async with lock:
                        counts[st] += 1
                        total_chars += est_chars
                        done += 1
                        if done % 100 == 0 or done == len(origins):
                            print(
                                f"  [pw {done}/{len(origins)}] {time.perf_counter() - t0:.1f}s "
                                f"PASS={counts['PASS']} BOT={counts['BOT_GATED']} "
                                f"NET={counts['NET_ERROR']} CRASH={counts['ENGINE_CRASH']} rss={sampler.peak_mb:.1f}MB",
                                flush=True,
                            )
                except Exception as exc:
                    msg = str(exc)
                    low = msg.lower()
                    if any(k in low for k in ("err_", "timeout", "ssl", "cert", "dns", "connection", "aborted", "unreachable", "protocol")):
                        st = "NET_ERROR"
                    else:
                        st = "ENGINE_CRASH"
                    async with lock:
                        counts[st] += 1
                        if st == "ENGINE_CRASH" and len(crash_samples) < 5:
                            crash_samples.append({"url": url, "err": msg[:200]})
                        done += 1
                        if done % 100 == 0 or done == len(origins):
                            print(
                                f"  [pw {done}/{len(origins)}] {time.perf_counter() - t0:.1f}s "
                                f"PASS={counts['PASS']} BOT={counts['BOT_GATED']} "
                                f"NET={counts['NET_ERROR']} CRASH={counts['ENGINE_CRASH']} rss={sampler.peak_mb:.1f}MB",
                                flush=True,
                            )
                finally:
                    if page:
                        try:
                            await page.close()
                        except Exception:
                            pass
                    if ctx:
                        try:
                            await ctx.close()
                        except Exception:
                            pass

        try:
            await asyncio.gather(*(visit(u) for u in chunk))
        finally:
            try:
                await browser.close()
            except Exception:
                pass

    try:
        async with async_playwright() as pw:
            # Restart Chromium every 250 URLs to keep memory clean and fair
            for start in range(0, len(origins), 250):
                await process_chunk(pw, origins[start : start + 250])
    finally:
        peak_rss_mb = sampler.stop()

    wall_s = time.perf_counter() - t0
    return {
        "engine": f"Playwright Chromium ({concurrency} tabs)",
        "total": len(origins),
        "wall_s": round(wall_s, 2),
        "sites_per_sec": round(len(origins) / wall_s, 2) if wall_s > 0 else 0.0,
        "peak_rss_mb": peak_rss_mb,
        "total_output_chars": total_chars,
        "est_tokens": total_chars // 4,
        "pass": counts["PASS"],
        "js_shell": 0,
        "bot_gated": counts["BOT_GATED"],
        "net_error": counts["NET_ERROR"],
        "engine_crash": counts["ENGINE_CRASH"],
        "hidden_stripped_sites": 0,
        "injection_warn_sites": 0,
        "crash_samples": crash_samples,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--vein-batch", type=int, default=100)
    parser.add_argument("--vein-concurrency", type=int, default=50)
    parser.add_argument("--pw-concurrency", type=int, default=5)
    parser.add_argument("--max-chars", type=int, default=500)
    parser.add_argument("--vein", default=str(Path(__file__).resolve().parent.parent / "vein"))
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "vein_compare_1000.json"))
    args = parser.parse_args()

    print(f"Downloading CrUX Top Global list (target={args.count}) ...", flush=True)
    origins = load_crux_origins(args.count)
    print(f"Loaded {len(origins)} unique origins.", flush=True)

    vein_res = run_vein(origins, str(Path(args.vein).resolve()), args.vein_batch, args.vein_concurrency, args.max_chars)
    pw_res = asyncio.run(_run_playwright_async(origins, args.pw_concurrency))

    speedup = round(pw_res["wall_s"] / vein_res["wall_s"], 2) if vein_res["wall_s"] > 0 else 0.0
    ram_ratio = round(pw_res["peak_rss_mb"] / vein_res["peak_rss_mb"], 2) if vein_res["peak_rss_mb"] > 0 else 0.0
    tok_ratio = round(pw_res["est_tokens"] / vein_res["est_tokens"], 2) if vein_res["est_tokens"] > 0 else 0.0

    report = {
        "count": len(origins),
        "vein": vein_res,
        "playwright": pw_res,
        "ratios": {
            "speedup_x": speedup,
            "ram_smaller_x": ram_ratio,
            "tokens_smaller_x": tok_ratio,
        },
    }
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n## Top 1,000 Global Websites — Head-to-Head Comparison")
    print("| Metric | `vein 0.5.0` (Fast Lane) | Playwright Chromium |")
    print("|---|---:|---:|")
    print(f"| Total sites | {len(origins):,} | {len(origins):,} |")
    print(f"| Wall clock | **{vein_res['wall_s']} s** ({speedup}x faster) | {pw_res['wall_s']} s |")
    print(f"| Throughput | **{vein_res['sites_per_sec']} sites/s** | {pw_res['sites_per_sec']} sites/s |")
    print(f"| Peak RSS RAM | **{vein_res['peak_rss_mb']} MB** ({ram_ratio}x smaller) | {pw_res['peak_rss_mb']} MB |")
    print(f"| Total output chars | **{vein_res['total_output_chars']:,}** ({tok_ratio}x smaller) | {pw_res['total_output_chars']:,} |")
    print(f"| Est. tokens (`chars/4`) | **{vein_res['est_tokens']:,}** | {pw_res['est_tokens']:,} |")
    print(f"| PASS (clean extract) | {vein_res['pass']:,} | {pw_res['pass']:,} |")
    print(f"| JS_SHELL (flagged for Chrome) | {vein_res['js_shell']:,} | 0 |")
    print(f"| BOT_GATED (anti-bot/403/429/503) | {vein_res['bot_gated']:,} | {pw_res['bot_gated']:,} |")
    print(f"| NET_ERROR (DNS/TLS/timeout/404/5xx) | {vein_res['net_error']:,} | {pw_res['net_error']:,} |")
    print(f"| ENGINE_CRASH | **{vein_res['engine_crash']:,}** | {pw_res['engine_crash']:,} |")
    print(f"| Hidden elements stripped | **{vein_res['hidden_stripped_sites']:,}** | 0 |")
    print(f"| Suspicious injection warnings | **{vein_res['injection_warn_sites']:,}** | 0 |")
    print(f"\nSaved {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
