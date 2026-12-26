#!/usr/bin/env python3
"""
50-website Battle-Test Matrix for vein 0.4.0 (5 categories x 10 top public websites)
+ 4 real interactive E2E flows.

Never bypasses CAPTCHAs or bot-protection walls — classifies them honestly as BOT_GATED.
"""

from __future__ import annotations

import json
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VEIN = REPO / "vein"
PROFILE = "battletest"
PORT = 19911
CDP = f"http://127.0.0.1:{PORT}"
OUT_JSON = Path(tempfile.gettempdir()) / "vein_battle_test_50.json"

CATEGORIES: dict[str, list[str]] = {
    "Developer & Docs": [
        "https://github.com/agilajah/vein",
        "https://developer.mozilla.org/en-US/docs/Web/JavaScript",
        "https://docs.python.org/3/",
        "https://react.dev",
        "https://www.rust-lang.org",
        "https://news.ycombinator.com",
        "https://stackoverflow.com/questions",
        "https://www.npmjs.com/package/playwright",
        "https://pypi.org/project/requests/",
        "https://pkg.go.dev/net/http",
    ],
    "Reference & Knowledge": [
        "https://en.wikipedia.org/wiki/Web_browser",
        "https://en.wiktionary.org/wiki/browser",
        "https://www.britannica.com/technology/Web-browser",
        "https://arxiv.org/list/cs.AI/recent",
        "https://huggingface.co/models",
        "https://www.kaggle.com",
        "https://www.wolframalpha.com",
        "https://archive.org",
        "https://www.gutenberg.org",
        "https://www.merriam-webster.com/dictionary/vein",
    ],
    "News & Media": [
        "https://www.bbc.com",
        "https://www.reuters.com",
        "https://www.theguardian.com/international",
        "https://www.npr.org",
        "https://techcrunch.com",
        "https://www.theverge.com",
        "https://arstechnica.com",
        "https://lobste.rs",
        "https://apnews.com",
        "https://lite.cnn.com",
    ],
    "E-Commerce & Interactive": [
        "https://www.saucedemo.com",
        "https://the-internet.herokuapp.com/login",
        "https://demo.playwright.dev/todomvc/",
        "https://quotes.toscrape.com",
        "https://www.ebay.com",
        "https://www.etsy.com",
        "https://www.ikea.com/us/en/",
        "https://www.target.com",
        "https://www.walmart.com",
        "https://www.amazon.com",
    ],
    "SaaS, Search & Productivity": [
        "https://duckduckgo.com",
        "https://www.bing.com",
        "https://old.reddit.com/r/programming",
        "https://linear.app",
        "https://vercel.com",
        "https://www.cloudflare.com",
        "https://stripe.com",
        "https://www.notion.com",
        "https://www.figma.com",
        "https://openai.com",
    ],
}

STRICT_BOT_MARKERS = (
    "just a moment",
    "human verification",
    "verify you are human",
    "attention required",
    "access denied",
    "robot check",
    "pardon our interruption",
    "press & hold",
    "datadome",
    "perimeterx",
    "checking your browser",
    "enable cookies to continue",
    "blocked by network security",
    "http 403",
    "http 429",
    "status 403",
    "status 429",
    "sorry, we just need to make sure",
    "are you a robot",
)


def is_bot_gated(text: str, err: str, els: int = 0, chars: int = 0, title: str = "") -> bool:
    tl = title.lower()
    el = err.lower()
    if any(m in tl or m in el for m in STRICT_BOT_MARKERS):
        return True
    blob = (text + "\n" + err).lower()
    if chars < 4000 or els <= 5:
        if any(m in blob for m in STRICT_BOT_MARKERS):
            return True
        if "captcha" in blob:
            return True
        if "cloudflare" in blob and ("ray id" in blob or "security" in blob or "challenge" in blob):
            return True
    if "news.ycombinator" in blob and "elements (3)" in blob and "\"reload\"" in blob:
        return True
    return False


def parse_stats(out: str) -> tuple[str, int, int, str]:
    lane = "fast" if "[lane: fast]" in out else ("chrome" if "[lane: chrome]" in out else "unknown")
    els = sum(1 for ln in out.splitlines() if ln.strip().startswith("@e"))
    title = ""
    for ln in out.splitlines():
        if ln.startswith("PAGE: "):
            title = ln[6:].strip()[:80]
            break
    return lane, els, len(out), title


def run_v(args: list[str], db: Path, timeout_s: int = 20) -> tuple[int, str, str, float]:
    t0 = time.perf_counter()
    try:
        p = subprocess.run(
            [str(VEIN), *args, "--db", str(db), "--profile", PROFILE, "--cdp", CDP],
            text=True,
            capture_output=True,
            timeout=timeout_s,
        )
        return p.returncode, p.stdout, p.stderr, (time.perf_counter() - t0) * 1000.0
    except subprocess.TimeoutExpired:
        return -1, "", "timeout", (time.perf_counter() - t0) * 1000.0


def find_ref(out: str, needle: str) -> str | None:
    nl = needle.lower()
    for ln in out.splitlines():
        if nl in ln.lower() and ln.strip().startswith("@e"):
            return ln.strip().split()[0]
    return None


def classify(rc: int, out: str, err: str, els: int, chars: int, title: str = "") -> str:
    if is_bot_gated(out, err, els, chars, title):
        return "BOT_GATED"
    if rc != 0:
        return "FAIL"
    if chars > 30000 or (els < 2 and chars < 300):
        return "PARTIAL"
    return "PASS"


def run_interactive_flows(db: Path) -> list[dict]:
    flows = []

    # 1. Playwright TodoMVC
    print("\n=== Interactive 1: demo.playwright.dev/todomvc ===", flush=True)
    rc, out, err, ms = run_v(["open", "https://demo.playwright.dev/todomvc/", "--lane", "chrome", "--session", "fl_todo"], db)
    inp = find_ref(out, "What needs to be done") or find_ref(out, "textbox")
    ok = False
    detail = ""
    if rc == 0 and inp:
        run_v(["type", inp, "Battle test vein 0.3.1", "--session", "fl_todo"], db)
        rc2, o2, e2, m2 = run_v(["press", "Enter", inp, "--session", "fl_todo"], db)
        _, om, _, _ = run_v(["map", "--text", "--session", "fl_todo"], db)
        ok = (rc2 == 0) and ("Battle test vein 0.3.1" in (o2 + om))
        detail = f"rc={rc2} enter_ms={m2:.0f}"
    else:
        detail = f"open_rc={rc} inp={inp} err={err[:120]}"
    flows.append({"flow": "todomvc_add_item", "passed": ok, "detail": detail})
    print(f"  -> pass={ok} ({detail})", flush=True)

    # 2. SauceDemo full login + cart
    print("=== Interactive 2: saucedemo.com login + cart ===", flush=True)
    rc, out, err, ms = run_v(["open", "https://www.saucedemo.com", "--lane", "chrome", "--session", "fl_sd"], db)
    u = find_ref(out, "Username")
    pw = find_ref(out, "Password")
    lg = find_ref(out, "Login")
    ok = False
    detail = ""
    if rc == 0 and u and pw and lg:
        run_v(["type", u, "standard_user", "--session", "fl_sd"], db)
        rc_blk, o_blk, e_blk, _ = run_v(["type", pw, "secret_sauce", "--session", "fl_sd"], db)
        gated = (rc_blk != 0 and "needs_approval" in (o_blk + e_blk))
        run_v(["type", pw, "secret_sauce", "--approve", "--session", "fl_sd"], db)
        run_v(["click", lg, "--session", "fl_sd"], db)
        _, om, _, _ = run_v(["map", "--session", "fl_sd"], db)
        add = find_ref(om, "Add to cart")
        if add:
            run_v(["click", add, "--session", "fl_sd"], db)
            _, om2, _, _ = run_v(["map", "--session", "fl_sd"], db)
            cart = find_ref(om2, "Cart, 1")
            if cart:
                run_v(["click", cart, "--session", "fl_sd"], db)
                _, oc, _, _ = run_v(["map", "--text", "--session", "fl_sd"], db)
                ok = "29.99" in oc and "Sauce Labs Backpack" in oc
                detail = f"pw_gate={gated} cart_verified={ok}"
            else:
                detail = "cart ref missing"
        else:
            detail = "add_to_cart ref missing"
    else:
        detail = f"open_rc={rc} refs={(u,pw,lg)}"
    flows.append({"flow": "saucedemo_login_cart", "passed": ok, "detail": detail})
    print(f"  -> pass={ok} ({detail})", flush=True)

    # 3. Herokuapp login
    print("=== Interactive 3: the-internet.herokuapp.com/login ===", flush=True)
    rc, out, err, ms = run_v(["open", "https://the-internet.herokuapp.com/login", "--lane", "chrome", "--session", "fl_hk"], db)
    u = find_ref(out, "Username")
    pw = find_ref(out, "Password")
    lg = find_ref(out, "Login")
    ok = False
    detail = ""
    if rc == 0 and u and pw and lg:
        run_v(["type", u, "tomsmith", "--session", "fl_hk"], db)
        run_v(["type", pw, "SuperSecretPassword!", "--approve", "--session", "fl_hk"], db)
        run_v(["click", lg, "--session", "fl_hk"], db)
        _, om, _, _ = run_v(["map", "--text", "--session", "fl_hk"], db)
        ok = "logged into a secure area" in om.lower()
        detail = f"banner_found={ok}"
    else:
        detail = f"open_rc={rc} refs={(u,pw,lg)}"
    flows.append({"flow": "herokuapp_login", "passed": ok, "detail": detail})
    print(f"  -> pass={ok} ({detail})", flush=True)

    # 4. DuckDuckGo search
    print("=== Interactive 4: duckduckgo.com search ===", flush=True)
    rc, out, err, ms = run_v(["open", "https://duckduckgo.com", "--lane", "chrome", "--session", "fl_ddg"], db)
    q = find_ref(out, "search") or find_ref(out, "textbox")
    ok = False
    status = "FAIL"
    detail = ""
    if rc == 0 and q:
        run_v(["type", q, "blood programming language", "--session", "fl_ddg"], db)
        rc2, o2, e2, m2 = run_v(["press", "Enter", q, "--session", "fl_ddg"], db)
        time.sleep(1.5)
        _, om, _, _ = run_v(["map", "--text", "--session", "fl_ddg"], db)
        if is_bot_gated(o2 + om, e2):
            status = "BOT_GATED"
            detail = "search challenge / bot gate"
        elif "blood" in om.lower() and len(om) > 300:
            ok = True
            status = "PASS"
            detail = f"results_chars={len(om)}"
        else:
            detail = f"rc={rc2} chars={len(om)}"
    else:
        detail = f"open_rc={rc} q={q}"
    flows.append({"flow": "duckduckgo_search", "passed": ok, "status": status, "detail": detail})
    print(f"  -> status={status} pass={ok} ({detail})", flush=True)

    return flows


def main() -> int:
    wd = Path(tempfile.mkdtemp(prefix="vein-bt50-"))
    db = wd / "bt50.db"
    profile_dir = Path.home() / ".vein" / "profiles" / PROFILE
    records: list[dict] = []

    try:
        st = subprocess.run([str(VEIN), "chrome", "start", "--profile", PROFILE, "--port", str(PORT)], text=True, capture_output=True)
        assert st.returncode == 0, st.stderr or st.stdout

        idx = 0
        for cat, urls in CATEGORIES.items():
            print(f"\n=== CATEGORY: {cat} ===", flush=True)
            marks_checked = 0
            for url in urls:
                idx += 1
                sid = f"bt_{idx}"
                rc_a, out_a, err_a, ms_a = run_v(["open", url, "--lane", "auto", "--block-media", "--session", sid], db, timeout_s=20)
                lane_a, els_a, chars_a, title_a = parse_stats(out_a)
                status_a = classify(rc_a, out_a, err_a, els_a, chars_a, title_a)

                # Fallback check on chrome lane when auto fails, is partial, or stayed on fast lane with tiny content
                rc_c = els_c = chars_c = None
                ms_c = None
                title_c = ""
                err_c = ""
                status_c = None
                if status_a in ("FAIL", "PARTIAL") or (lane_a == "fast" and els_a < 2):
                    rc_c, out_c, err_c, ms_c = run_v(["open", url, "--lane", "chrome", "--block-media", "--session", f"{sid}_c"], db, timeout_s=22)
                    _, els_c, chars_c, title_c = parse_stats(out_c)
                    status_c = classify(rc_c, out_c, err_c, els_c, chars_c, title_c)
                    final_status = status_c
                    final_lane = "chrome"
                    final_ms = ms_c
                    final_chars = chars_c
                    final_els = els_c
                    final_title = title_c
                    final_sid = f"{sid}_c"
                    final_err = err_c.strip()[:160]
                else:
                    final_status = status_a
                    final_lane = lane_a
                    final_ms = ms_a
                    final_chars = chars_a
                    final_els = els_a
                    final_title = title_a
                    final_sid = sid
                    final_err = err_a.strip()[:160]

                marks_ok = None
                scroll_ok = None
                if final_status == "PASS" and final_lane == "chrome" and marks_checked < 2:
                    marks_checked += 1
                    mp = wd / f"{sid}_marks.png"
                    rm, _, _, _ = run_v(["screenshot", str(mp), "--marks", "--session", final_sid], db, timeout_s=15)
                    rs, _, _, _ = run_v(["scroll", "down", "--px", "600", "--session", final_sid], db, timeout_s=15)
                    marks_ok = (rm == 0 and mp.exists() and mp.stat().st_size > 1000)
                    scroll_ok = (rs == 0)

                rec = {
                    "category": cat,
                    "url": url,
                    "status": final_status,
                    "final_lane": final_lane,
                    "final_ms": round(final_ms, 1),
                    "final_chars": final_chars,
                    "final_els": final_els,
                    "title": final_title,
                    "auto_lane": lane_a,
                    "auto_status": status_a,
                    "auto_ms": round(ms_a, 1),
                    "auto_chars": chars_a,
                    "auto_els": els_a,
                    "chrome_status": status_c,
                    "chrome_ms": round(ms_c, 1) if ms_c is not None else None,
                    "chrome_chars": chars_c,
                    "chrome_els": els_c,
                    "marks_ok": marks_ok,
                    "scroll_ok": scroll_ok,
                    "err": final_err,
                }
                records.append(rec)
                print(
                    f"  [{idx:02d}/50] {final_status:9s}  {final_lane:6s}  {final_ms:6.0f}ms  "
                    f"els={final_els:3d}  chars={final_chars:6d}  {url}"
                    f"{('  err=' + final_err[:60]) if final_status in ('FAIL','BOT_GATED') and final_err else ''}",
                    flush=True,
                )

        flows = run_interactive_flows(db)

        # Category summary
        summary: dict = {}
        for cat in CATEGORIES:
            rs = [r for r in records if r["category"] == cat]
            pass_ms = [r["final_ms"] for r in rs if r["status"] == "PASS"]
            summary[cat] = {
                "pass": sum(1 for r in rs if r["status"] == "PASS"),
                "bot_gated": sum(1 for r in rs if r["status"] == "BOT_GATED"),
                "partial": sum(1 for r in rs if r["status"] == "PARTIAL"),
                "fail": sum(1 for r in rs if r["status"] == "FAIL"),
                "median_ms": round(statistics.median(pass_ms), 1) if pass_ms else None,
                "max_chars": max((r["final_chars"] for r in rs if r["status"] == "PASS"), default=0),
            }

        tot = {
            "total": len(records),
            "pass": sum(1 for r in records if r["status"] == "PASS"),
            "bot_gated": sum(1 for r in records if r["status"] == "BOT_GATED"),
            "partial": sum(1 for r in records if r["status"] == "PARTIAL"),
            "fail": sum(1 for r in records if r["status"] == "FAIL"),
            "fast_lane_wins": sum(1 for r in records if r["status"] == "PASS" and r["final_lane"] == "fast"),
            "chrome_lane_wins": sum(1 for r in records if r["status"] == "PASS" and r["final_lane"] == "chrome"),
            "marks_ok": sum(1 for r in records if r["marks_ok"] is True),
            "marks_total": sum(1 for r in records if r["marks_ok"] is not None),
            "scroll_ok": sum(1 for r in records if r["scroll_ok"] is True),
            "max_pass_chars": max((r["final_chars"] for r in records if r["status"] == "PASS"), default=0),
            "flows_passed": sum(1 for f in flows if f["passed"]),
            "flows_total": len(flows),
        }

        OUT_JSON.write_text(json.dumps({"totals": tot, "summary": summary, "flows": flows, "records": records}, indent=2), encoding="utf-8")

        print("\n=== 50-SITE SUMMARY ===")
        for cat, s in summary.items():
            print(f"{cat:28s}  PASS={s['pass']:2d}  BOT={s['bot_gated']:2d}  PARTIAL={s['partial']:2d}  FAIL={s['fail']:2d}  med={s['median_ms']}ms  max={s['max_chars']}")
        print(
            f"\nTOTAL: PASS={tot['pass']}/50  BOT_GATED={tot['bot_gated']}  PARTIAL={tot['partial']}  FAIL={tot['fail']}  "
            f"(fast={tot['fast_lane_wins']}, chrome={tot['chrome_lane_wins']}, marks={tot['marks_ok']}/{tot['marks_total']}, "
            f"flows={tot['flows_passed']}/{tot['flows_total']}, max_pass_chars={tot['max_pass_chars']})"
        )
        print(f"Saved {OUT_JSON}")
        return 0
    finally:
        subprocess.run([str(VEIN), "chrome", "stop", "--profile", PROFILE, "--port", str(PORT)], text=True, capture_output=True)
        shutil.rmtree(wd, ignore_errors=True)
        if profile_dir.exists():
            shutil.rmtree(profile_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
