#!/usr/bin/env python3
"""
Scale battle test for vein across thousands of real websites from Google's
public CrUX Top Global list (https://github.com/zakird/crux-top-lists).

Never bypasses CAPTCHAs or bot-protection walls — classifies them honestly as BOT_GATED.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import statistics
import subprocess
import sys
import tempfile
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

BOT_HTTP_WARNINGS = (
    "HTTP status 401",
    "HTTP status 403",
    "HTTP status 429",
    "HTTP status 503",
)

NET_HTTP_WARNINGS = (
    "HTTP status 404",
    "HTTP status 410",
    "HTTP status 500",
    "HTTP status 502",
    "HTTP status 504",
)


def load_crux_origins(count: int) -> list[str]:
    req = urllib.request.Request(CRUX_URL, headers={"User-Agent": "vein-scale-test/0.5.0"})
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


def classify_item(item: dict) -> str:
    warnings = item.get("warnings") or []
    warn_text = " | ".join(str(w) for w in warnings)
    title = str(item.get("title") or "")
    excerpt = str(item.get("excerpt") or "")
    ok = bool(item.get("ok"))

    if not ok:
        err = str(item.get("error") or "").lower()
        if any(m in err for m in ("403", "429", "captcha", "access denied", "cloudflare")):
            return "BOT_GATED"
        return "NET_ERROR"

    if any(w in warn_text for w in BOT_HTTP_WARNINGS):
        return "BOT_GATED"
    if has_any(title, BOT_MARKERS):
        return "BOT_GATED"
    if len(excerpt.strip()) < 600 and has_any(excerpt, BOT_MARKERS):
        return "BOT_GATED"
    if any(w in warn_text for w in NET_HTTP_WARNINGS):
        return "NET_ERROR"
    if bool(item.get("needs_js_hint")):
        return "JS_SHELL"
    return "PASS"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=2000)
    parser.add_argument("--batch", type=int, default=25)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--max-chars", type=int, default=500)
    parser.add_argument("--vein", default=str(Path(__file__).resolve().parent.parent / "vein"))
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "vein_scale_test.json"))
    args = parser.parse_args()

    batch_size = max(1, min(30, args.batch))
    concurrency = max(1, min(20, args.concurrency))
    vein_bin = str(Path(args.vein).resolve())

    print(f"Downloading CrUX Top Global list (target={args.count}) ...", flush=True)
    origins = load_crux_origins(args.count)
    print(f"Loaded {len(origins)} unique origins. Running batches of {batch_size} (concurrency={concurrency}) ...", flush=True)

    counts: Counter[str] = Counter()
    batch_times_ms: list[float] = []
    records: list[dict] = []
    net_errors: Counter[str] = Counter()
    crash_samples: list[dict] = []
    hidden_stripped_sites = 0
    injection_warn_sites = 0
    max_excerpt_chars = 0

    tmpdir = Path(tempfile.mkdtemp(prefix="vein-scale-"))
    db_path = str(tmpdir / "scale.db")
    t_all0 = time.perf_counter()

    try:
        total_batches = (len(origins) + batch_size - 1) // batch_size
        for bi in range(total_batches):
            chunk = origins[bi * batch_size : (bi + 1) * batch_size]
            cmd = [
                vein_bin, "fetch-many", *chunk,
                "--max-chars", str(args.max_chars),
                "--concurrency", str(concurrency),
                "--json",
                "--db", db_path,
            ]
            tb0 = time.perf_counter()
            try:
                proc = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
                b_ms = (time.perf_counter() - tb0) * 1000.0
                batch_times_ms.append(b_ms)
            except subprocess.TimeoutExpired:
                b_ms = (time.perf_counter() - tb0) * 1000.0
                batch_times_ms.append(b_ms)
                for u in chunk:
                    counts["ENGINE_CRASH"] += 1
                    records.append({"url": u, "status": "ENGINE_CRASH", "err": "batch_timeout_60s"})
                if len(crash_samples) < 10:
                    crash_samples.append({"batch": bi + 1, "urls": chunk[:3], "err": "batch_timeout_60s"})
                if len(crash_samples) <= 3:
                    print(f"CRASH[batch {bi + 1}]: batch_timeout_60s {chunk[:3]}", flush=True)
                proc = None

            if proc is not None and proc.returncode != 0:
                err_txt = (proc.stderr or proc.stdout or "").strip()[:300]
                for u in chunk:
                    counts["ENGINE_CRASH"] += 1
                    records.append({"url": u, "status": "ENGINE_CRASH", "err": f"rc={proc.returncode}: {err_txt}"})
                if len(crash_samples) < 10:
                    crash_samples.append({"batch": bi + 1, "urls": chunk[:3], "err": f"rc={proc.returncode}: {err_txt}"})
                if len(crash_samples) <= 3:
                    print(f"CRASH[batch {bi + 1}]: rc={proc.returncode} {err_txt}", flush=True)
                proc = None

            items = None
            if proc is not None:
                try:
                    parsed = json.loads(proc.stdout.strip())
                    if not isinstance(parsed, list):
                        raise ValueError("expected JSON list")
                    items = parsed
                except Exception as exc:
                    err_txt = f"bad_json: {exc} | head={(proc.stdout or '')[:200]}"
                    for u in chunk:
                        counts["ENGINE_CRASH"] += 1
                        records.append({"url": u, "status": "ENGINE_CRASH", "err": err_txt})
                    if len(crash_samples) < 10:
                        crash_samples.append({"batch": bi + 1, "urls": chunk[:3], "err": err_txt})
                    if len(crash_samples) <= 3:
                        print(f"CRASH[batch {bi + 1}]: {err_txt}", flush=True)

            if items is not None:
                for idx, u in enumerate(chunk):
                    if idx >= len(items):
                        counts["ENGINE_CRASH"] += 1
                        records.append({"url": u, "status": "ENGINE_CRASH", "err": "missing_slot"})
                        if len(crash_samples) < 10:
                            crash_samples.append({"batch": bi + 1, "urls": [u], "err": "missing_slot"})
                        continue
                    it = items[idx]
                    st = classify_item(it)
                    counts[st] += 1
                    warnings = it.get("warnings") or []
                    warn_low = " | ".join(str(w).lower() for w in warnings)
                    if "stripped" in warn_low:
                        hidden_stripped_sites += 1
                    if "suspicious" in warn_low or "prompt-injection" in warn_low:
                        injection_warn_sites += 1
                    ex_len = len(str(it.get("excerpt") or ""))
                    if ex_len > max_excerpt_chars:
                        max_excerpt_chars = ex_len

                    rec: dict = {"url": u, "status": st, "ex_len": ex_len}
                    if st == "NET_ERROR":
                        reason = str(it.get("error") or warn_low or "unknown")[:120]
                        bucket = reason.split(":", 2)[-1].strip() if ":" in reason else reason
                        bucket = bucket[:80]
                        net_errors[bucket] += 1
                        rec["err"] = reason
                    records.append(rec)

            done = (bi + 1) * batch_size
            if (bi + 1) % 10 == 0 or (bi + 1) == total_batches:
                elapsed = time.perf_counter() - t_all0
                print(
                    f"[{min(done, len(origins))}/{len(origins)}] elapsed={elapsed:.1f}s "
                    f"PASS={counts['PASS']} JS_SHELL={counts['JS_SHELL']} "
                    f"BOT_GATED={counts['BOT_GATED']} NET_ERROR={counts['NET_ERROR']} "
                    f"CRASH={counts['ENGINE_CRASH']}",
                    flush=True,
                )
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

    total_wall_s = time.perf_counter() - t_all0
    total = len(origins)
    bt_sorted = sorted(batch_times_ms)
    p50_ms = statistics.median(bt_sorted) if bt_sorted else 0.0
    p95_idx = min(len(bt_sorted) - 1, int(0.95 * len(bt_sorted))) if bt_sorted else 0
    p95_ms = bt_sorted[p95_idx] if bt_sorted else 0.0
    max_ms = bt_sorted[-1] if bt_sorted else 0.0

    reachable_non_bot = max(1, total - counts["BOT_GATED"] - counts["NET_ERROR"])
    clean_denom = max(1, counts["PASS"] + counts["JS_SHELL"] + counts["ENGINE_CRASH"])

    summary = {
        "total": total,
        "pass": counts["PASS"],
        "js_shell": counts["JS_SHELL"],
        "bot_gated": counts["BOT_GATED"],
        "net_error": counts["NET_ERROR"],
        "engine_crash": counts["ENGINE_CRASH"],
        "hidden_stripped_sites": hidden_stripped_sites,
        "injection_warn_sites": injection_warn_sites,
        "max_excerpt_chars": max_excerpt_chars,
        "total_wall_s": round(total_wall_s, 2),
        "sites_per_sec": round(total / total_wall_s, 2) if total_wall_s > 0 else 0.0,
        "batch_p50_ms": round(p50_ms, 1),
        "batch_p95_ms": round(p95_ms, 1),
        "batch_max_ms": round(max_ms, 1),
        "pass_rate_reachable_non_bot_pct": round(100.0 * (counts["PASS"] + counts["JS_SHELL"]) / reachable_non_bot, 2),
        "pass_rate_clean_pct": round(100.0 * counts["PASS"] / clean_denom, 2),
        "top_net_errors": net_errors.most_common(15),
        "crash_samples": crash_samples,
    }

    report = {"summary": summary, "records": records}
    out_path = Path(args.out)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n## Scale Test Summary (CrUX Top Global)")
    print(f"- Total sites tested: **{total:,}**")
    print(f"- Total wall time: **{summary['total_wall_s']} s** (**{summary['sites_per_sec']} sites/s**)")
    print(f"- Batch latency (size={batch_size}, concurrency={concurrency}): p50 **{p50_ms:.1f} ms** / p95 **{p95_ms:.1f} ms** / max **{max_ms:.1f} ms**")
    print(f"- PASS (clean extract): **{counts['PASS']:,}**")
    print(f"- JS_SHELL (flagged for Chrome): **{counts['JS_SHELL']:,}**")
    print(f"- BOT_GATED (anti-bot/403/429/503): **{counts['BOT_GATED']:,}**")
    print(f"- NET_ERROR (DNS/TLS/timeout/404/5xx): **{counts['NET_ERROR']:,}**")
    print(f"- ENGINE_CRASH: **{counts['ENGINE_CRASH']:,}**")
    print(f"- Non-bot reachable success rate: **{summary['pass_rate_reachable_non_bot_pct']}%**")
    print(f"- Hidden elements stripped: **{hidden_stripped_sites:,}** sites | Suspicious injection warnings: **{injection_warn_sites:,}** sites")
    print(f"- Max excerpt chars: **{max_excerpt_chars}**")
    if summary["top_net_errors"]:
        print("\n### Top NET_ERROR reasons")
        for reason, n in summary["top_net_errors"]:
            print(f"- ({n}) {reason}")
    if crash_samples:
        print("\n### ENGINE_CRASH samples")
        for cs in crash_samples:
            print(f"- batch {cs['batch']} {cs['urls']}: {cs['err']}")
    print(f"\nSaved {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
