[![BloodPkg](https://bloodpkg.org/badge/agilajah/vein.svg)](https://bloodpkg.org/pkg/agilajah/vein/)

<div align="center">

<img src="assets/banner.png" alt="vein — hybrid agentic browser in Blood" width="100%">

<br>

**A fast, safety-first browser engine for AI agents, written in [Blood](https://blood-lang.org).**

[Why vein](#why-vein) · [Example](#what-the-agent-sees) · [How it works](#how-it-works) · [Benchmarks](#benchmarks) · [Install](#install) · [CLI](#cli) · [MCP](#mcp-server)

</div>

---

## Why vein

Most agent browsers waste time, tokens, or trust in one of three ways:

1. **Re-sending the entire page after every click.** Dumping full HTML or full accessibility trees at every step burns context and slows down the loop.
2. **Booting full Chrome for simple reads.** Static docs and repeatable workflows do not need a browser renderer or an LLM call on every step.
3. **Passing untrusted page text straight to the model.** Hidden CSS prompt injections, SSRF URLs, and irreversible clicks (*Buy*, *Delete*, *Transfer*) often pass through with zero checks.

`vein` compiles to a single native binary and solves all three:

- **3-tier auto-fallback (`fast` -> `lightpanda` / `blood-browser` -> `chrome`):** Reads simple pages over native HTTP (`fast` lane, ~11.5 ms, 0 MB Chrome RAM), optionally drives [Lightpanda](https://lightpanda.io) (`--engine lightpanda`) or Blood Browser (`--engine blood-browser`), and automatically escalates to real Chrome when a page needs JS or the alternate engine fails.
- **Batched multi-step actions (`vein_do` / `vein do`):** Executes multiple form and navigation steps in one round-trip with `@eN`, `text:<label>`, `role:<role>:<name>`, and `xy:X,Y` targets. Stops immediately on `needs_approval` and returns the new page's compact view when a batch navigates.
- **Clean main-content reader & 0 ms local search (`vein_read` / `vein_find`):** Extracts main article content (skipping nav boilerplate while keeping full hidden-text security scans), paginates cleanly with zero element-list noise, and searches all 250 elements, discovered APIs, and main text locally.
- **Parallel multi-URL research (`vein_fetch_many` / `vein fetch-many`):** Powered by Blood's non-blocking `http.Client.Reactor` + `std.tasks.PoolTasks` with wave-chunked concurrency (up to `200` URLs, `max_in_flight` up to `64`, `0 MB` Chrome RAM), targeted auto-retry on transient timeouts/resets, optional `--fallback-chrome` (`fallback_chrome: true`) rescue for JS shells and TLS errors (never bypassing policy denials), redirect/SSRF/downgrade checks, hidden-text stripping, and optional query snippet filtering.
- **Clean Markdown reader & structured metadata (`--markdown` / `mode="markdown"`):** Extracts clean Markdown (`#` headings, `-` lists, `[links](url)`, fenced code) while skipping `<nav>` and hidden elements, plus `meta`/`og:description`, `og:title` fallback, `canonical`, and `application/ld+json` summaries — all scanned by the prompt-injection and zero-width firewall.
- **Built-in SQLite skill library (`vein_skill` / `vein skill`):** Saves compiled workflows in SQLite (`vein_skills`), shows domain-matched skill hints automatically on `vein_open`, and replays repeatable flows in milliseconds with **0 LLM calls**.
- **Seamless Chrome attach (`vein attach` / `vein detach`):** Auto-discovers a running Chrome CDP session (`--cdp`, `VEIN_CDP_URL`, `DevToolsActivePort`, or ports `9222–9229`), persists it in SQLite KV, and reports both running and attached endpoints in `vein doctor`.
- **Lean MCP toolset (9 default / 30 total):** Default `vein mcp` exposes 9 core tools (`vein_open`, `vein_do`, `vein_read`, `vein_find`, `vein_fetch_many`, `vein_screenshot`, `vein_api_call`, `vein_skill`, `vein_handoff`) to keep prompt overhead small. Pass `--all-tools` to list all 30 (all 30 remain callable either way).
- **Headless reliability:** Disables Chrome password-leak and autofill modals that swallow headless clicks, auto-hydrates Fast Lane sessions on interactive actions, and recovers hung tabs automatically.
- **Set-of-Mark visual grounding (`--marks`):** Captures PNG screenshots with red `#DC2626` boxes and `@eN` labels drawn on every interactive element, then removes the overlay so the page stays untouched (`vein screenshot --marks`, or `marks: true` in MCP `vein_screenshot`).
- **Media and tracker blocking (`--block-media`):** Drops images, fonts, video, and common analytics scripts through CDP `Network.setBlockedURLs` so pages load faster and lighter.
- **Self-healing playbooks:** Replays compiled JSON workflows with 0 LLM calls. If a saved selector breaks after a UI update, it tries `role+name`, case-insensitive `role+name`, `name_contains`, and `button`/`link` swaps before handing control back with `needs_ai_fallback`.
- **Cookies, history, and health check:** Export or import cookies as JSON (`vein cookies export|import`), navigate browser history (`vein back | forward | reload`), and check detected browsers and MCP setup (`vein doctor`).
- **Real browser input (`isTrusted: true`):** Dispatches genuine CDP mouse and keyboard events (`Input.dispatchMouseEvent`, `Input.dispatchKeyEvent`, `Input.insertText`) for `click`, `hover`, `drag`, `type`, `press` (including modifier shortcuts like `Shift+Tab`, `Cmd+A`, `Ctrl+K`), and coordinate clicks (`--xy X,Y` for `<canvas>` and closed Shadow DOM). Includes `[contenteditable]` rich-text editors and automatic navigation settle waits on link/form clicks.
- **Same-origin & cross-origin `<iframe>` support:** Walks same-origin iframes (`path::frame:...`), Open Shadow DOM (`shadow::...`), and cross-origin OOPIFs (`oopif::<targetId>`) and exposes their controls as normal `@eN` refs.
- **Multi-file uploads, downloads & console logs:** Attaches one or more local files via `DOM.setFileInputFiles` (`vein upload`), routes downloads into the active profile's folder (`vein downloads`), and captures `console.log`/`warn`/`error` plus uncaught JS errors (`vein console --errors-only`).
- **Hidden API discovery & direct calls:** Watches `fetch` and `XMLHttpRequest` calls while browsing, surfaces discovered JSON endpoints right in the page map (method, URL, status, request key names, response shape), and lets agents call them directly inside the authenticated Chrome session (`vein api call`).
- **Compiled 0-token playbooks:** Turns any recorded session into a reusable JSON playbook (`vein compile --param query=shoes`) and replays it deterministically in milliseconds with **0 LLM calls** (`vein run --var query=boots`). If the page changes and a target disappears, it stops with `needs_ai_fallback` and hands the live map back to the AI.
- **"Take the Wheel" human handoff:** Pops open a visible Chrome window on the exact same saved profile and URL for 2FA, logins, or human verification checks (`vein handoff start`), then snaps control right back (`vein handoff resume --headless`).
- **Zero-setup auto-start & saved profiles:** Starts headless Chrome automatically when needed, isolated per named `--profile` (`~/.vein/profiles/<name>`) so logins persist across runs.
- **Persistent warm CDP & popup safety:** `vein mcp` holds one WebSocket open across tool calls, reconnects automatically if Chrome restarts, and auto-dismisses JS `alert`/`confirm`/`prompt` dialogs so actions never hang.
- **Full multi-tab control, Open Shadow DOM, `scroll`, `select`:** Walks open shadow roots recursively (`shadow::host >> target`), manages tabs by ID prefix, scrolls cleanly, and selects `<select>` options by value or label.
- **Stable `@eN` refs & structural diffs:** Existing elements keep their `@eN` numbers on same-page updates, `type`/`select` refuse invalid targets, and every step returns only what changed.
- **WebMCP detection:** Reads both declarative `<form toolname="...">` / `application/webmcp+json` tools and imperative `navigator.modelContext` tools in Chrome.
- **Built-in safety firewall:** Strips hidden DOM content, flags prompt-injection phrases, fences page and API output, blocks unsafe URL schemes and private IPs by default, and pauses high-risk clicks, consequential WebMCP tools, and risky API calls until explicitly approved.
- **SQLite flight recorder:** Saves every session, policy, active tab, snapshot, diff, and warning locally via `sql.sqlite` (`bsqlite`) for replay and playbook compilation.
- **Native MCP stdio server:** Exposes **9 core tools by default** (**30 total** with `--all-tools`) over newline-delimited JSON-RPC 2.0 supporting both `2025-11-25` (`initialize`) and `2026-07-28` (`server/discover`).

## What the agent sees

Open a page once — hidden prompt injections are stripped, discovered JSON APIs and WebMCP tools are listed, risky buttons are tagged, and page text is fenced as untrusted data:

```text
$ vein open http://127.0.0.1:55329/app --lane chrome --allow-private
[ok] step #1 | opened http://127.0.0.1:55329/app
PAGE: Vein Shop
URL:  http://127.0.0.1:55329/app [lane: chrome]
DISCOVERED APIs (1):
  - GET http://127.0.0.1:55329/api/catalog -> 200 json (object{items:array[2],total:number}) x2
ELEMENTS (4):
  @e1 [textbox] "Search products" type=text
  @e2 [button] "Search"
  @e3 [button] "Trigger Alert"
  @e4 [button] "Delete All" [risk:high]
```

Call a discovered API directly — responses stay fenced, and destructive calls pause for approval:

```text
$ vein api call DELETE /api/orders
[needs_approval] DELETE http://127.0.0.1:55329/api/orders — API call DELETE http://127.0.0.1:55329/api/orders is classified high-risk; pass approved=true / --approve to proceed
```

Compile a session into a reusable 0-token playbook and replay it with new inputs:

```text
$ vein compile search.pb.json --name shop-search --param query=shoes
Compiled 3 step(s) to search.pb.json (params: 1)

$ vein run search.pb.json --var query=boots --allow-private
[ok] playbook "shop-search" completed 3/3 steps in 68ms (0 LLM calls) -> http://127.0.0.1:55329/app
  #1 open -> ok (http://127.0.0.1:55329/app)
  #2 type -> ok (http://127.0.0.1:55329/app)
  #3 click -> ok (http://127.0.0.1:55329/app)
```

If the page changes and `#go` disappears, replay stops cleanly and hands control back to the AI:

```text
[needs_ai_fallback] playbook "shop-search" stopped at step #3/3: step #3 (click) target not found (selector='#go', role='button', name='Search'); hand back to AI agent with current map
PAGE: Vein Shop v2
URL:  http://127.0.0.1:55329/app [lane: chrome]
ELEMENTS (2):
  @e1 [textbox] "Search products" type=text val="boots"
  @e2 [link] "Support Only" -> /help
```

## How it works

```mermaid
flowchart LR
    Agent["Agent (CLI / MCP)"] --> Firewall["Safety Firewall"]
    Firewall --> Fast["Fast Lane\n(11.5 ms, 0 MB Chrome)"]
    Firewall --> CDP["CDP Lane\n(Chrome or Lightpanda)"]
    Fast -- "SPA auto-escalate" --> CDP
    Fast --> Refs["Stable @eN Refs +\nDiff & API Sniffer"]
    CDP --> Refs
    Refs --> Recorder["SQLite Flight Recorder"]
    Recorder --> Playbook["Compiled 0-Token\nPlaybooks"]
    Refs --> Agent
```

## Benchmarks

Measured locally on macOS arm64 with the `--release` build (`./vein`) and headless Chrome (real `isTrusted: true` CDP input enabled). Reproduce all suites:

```sh
python3 bench/suite.py --rounds 5
python3 bench/compare.py
python3 bench/run_bench.py
```

### Multi-round suite (`bench/suite.py`, 2 rounds, real Chrome)

Measured against `@playwright/mcp@latest` (`--headless --browser=chrome --isolated`, calling `browser_snapshot` whenever responses link a `.yml` file instead of returning refs inline):

#### Workload A — E-Commerce 6-step flow

| Metric | `@playwright/mcp` | `vein` (MCP diff) | `vein` (Compiled Playbook) |
|---|---:|---:|---:|
| Total response chars (median) | 30,446 | **7,128** (76.6% fewer, 4.3x smaller) | **0 LLM tokens** |
| Est. tokens (`chars/4`) | 7,612 | **1,782** | **0** |
| Per-action latency (median / p95) | 545.9 / 575.4 ms | **33.3 / 51.8 ms** | — |
| 6-step wall clock (median) | 2,290.5 ms | **194.7 ms** (11.8x faster) | **193.0 ms** (11.9x faster, PASS) |

#### Workload B — Dense 100-row SaaS dashboard (10-step flow)

| Metric | `@playwright/mcp` | `vein` (MCP diff) | `vein` (Compiled Playbook) |
|---|---:|---:|---:|
| Total response chars (median) | 141,099 | **7,351** (94.8% fewer, 19.2x smaller) | **0 LLM tokens** |
| Est. tokens (`chars/4`) | 35,275 | **1,838** | **0** |
| Per-action latency (median / p95) | 551.5 / 566.4 ms | **32.8 / 37.9 ms** | — |
| 10-step wall clock (median) | 4,085.4 ms | **312.3 ms** (13.1x faster) | **321.1 ms** (12.7x faster, PASS) |

#### Footprint, throughput & memory

| Metric | Measured | Note |
|---|---:|---|
| Single binary size | **7.18 MB** | native release binary (no Node/Playwright) |
| Cold CLI startup (`--version`, 20 runs) | **5.9 ms** median / 9.2 ms p95 | native startup |
| 50-page crawl (Fast Lane) | **48.0 ms** (**1,042.5 pages/s**) | **9.5 MB** RSS, `0 MB` Chrome |
| 50-page crawl (Warm Chrome CDP) | **1,065.4 ms** (**46.9 pages/s**) | persistent WebSocket |
| Peak RSS (`vein mcp` + Chrome) | **16.1 MB + 886.0 MB** | vs `@playwright/mcp` tree **908.9 MB** |
| `vein_wait` (180 ms dynamic DOM, 5 runs) | **192.9 ms** median / 194.4 ms p95 | 25 ms polling |

### Real LLM shootout (`bench/llm_shootout.py`)

Measured end-to-end with `claude -p --model haiku` across 5 live public tasks (strict JSON verification; password safety gates enabled on `vein`):

| Tool | Pass | Total turns | Wall clock | Total API tokens | Total USD cost |
|---|---:|---:|---:|---:|---:|
| **`vein 0.4.0`** | **5/5** | **26** | **62.96 s** | **620,705** | **\$0.0249** |
| `@playwright/mcp` | 5/5 | 36 | 76.23 s | 789,846 | \$0.0300 |

Per-task breakdown (`vein 0.4.0` vs `@playwright/mcp`):

| Task | `vein` turns / wall / cost | `@playwright/mcp` turns / wall / cost |
|---|---:|---:|
| `github_vein` | **6** / 23.40 s / \$0.0079 | 7 / **19.42 s** / **\$0.0072** |
| `hackernews_top` | **3 / 6.36 s / \$0.0034** | 6 / 12.41 s / \$0.0074 |
| `wikipedia_browser` | **3 / 5.84 s / \$0.0036** | 6 / 12.87 s / \$0.0048 |
| `saucedemo_cart` *(password gate)* | **8 / 11.57 s / \$0.0053** | 10 / 13.90 s / \$0.0058 |
| `herokuapp_login` *(password gate)* | **6 / 15.79 s / \$0.0047** | 7 / 17.63 s / \$0.0049 |

### Top 1,000 Global Websites — Head-to-Head (`bench/compare_1000.py`)

Tested on the exact same Google CrUX Top 1,000 Global origin list on Linux x86-64 (4 vCPU / 8 GiB): **`vein 0.6.0`** (parallel `http.Client.Reactor` Fast Lane with targeted transient auto-retry, `batch=100`, `concurrency=50`) vs **Playwright Chromium** (`5` concurrent async tabs). Neither engine bypasses CAPTCHAs or anti-bot walls (`BOT_GATED` reported honestly).

| Metric | `vein 0.6.0` (Reactor + Retry) | Playwright Chromium (5 tabs) |
|---|---:|---:|
| Total sites | 1,000 | 1,000 |
| Wall clock | **218.07 s** (**1.54x faster**) | 336.44 s |
| Throughput | **4.59 sites/s** | 2.97 sites/s |
| Peak RSS RAM | **45.7 MB** (**38.91x smaller**) | 1,778.1 MB |
| Total output chars | **514,049** (**28.65x smaller**) | 14,727,296 |
| Est. tokens (`chars/4`) | **128,512** | 3,681,824 |
| PASS (clean extract) | 587 | 689 |
| JS_SHELL (flagged for Chrome) | 85 | 0 |
| BOT_GATED (anti-bot/403/429/503) | **139** | 256 |
| NET_ERROR (DNS/TLS/timeout/404/5xx) | 189 | 49 |
| ENGINE_CRASH | **0** | 6 |
| Hidden elements stripped | **296** | 0 |
| Suspicious injection warnings | **2** | 0 |

*(Compared with `v0.5.0` without auto-retry, `NET_ERROR` dropped from **236 → 189** and `PASS + JS_SHELL` climbed from **637 → 672** out of 1,000. On a 10-site live smoke check including GitHub, Wikipedia, MDN, Rust, Go, Python, Hacker News, Cloudflare, httpbin, and example.com, `vein fetch-many --concurrency 10` finished **10/10 ok in 0.77 s**. Pass `--fallback-chrome` / `fallback_chrome: true` to rescue JS shells and remaining pre-alpha TLS edge cases via Chrome CDP while refusing to bypass policy blocks.)*

### 2,000-Website CrUX Stress Test (`bench/scale_test.py`)

Pre-Reactor stress test across the Top 2,000 CrUX Global origins (verified after fixing two multi-byte UTF-8 boundary panics):

- **0 / 2,000 `ENGINE_CRASH`** (0 panics across global non-ASCII sites)
- **1,236 / 1,236 (`100.0%`)** non-bot reachable sites extracted (`1,086 PASS`, `150 JS_SHELL`)
- **357 `BOT_GATED`**, **407 `NET_ERROR`** (reported honestly; max excerpt `503` chars)
- **527 sites** had hidden DOM elements stripped; **2 sites** triggered suspicious injection warnings

### 50-website live test (`bench/battle_test.py`)

Tested across 5 categories × 10 top public websites (Developer & Docs, Reference & Knowledge, News & Media, E-Commerce & Interactive, SaaS/Search/Productivity):

- **39/39 non-bot-gated sites passed cleanly** (0 crashes, 0 tab-hang cascades, max output **21,300 chars**, **8/8** `--marks` screenshots passed).
- **11/50 sites** hit anti-bot/Cloudflare/DataDome verification walls and were reported honestly as gated (never bypassed).

#### Rich Chrome interaction parity (10/10 PASS)

`isTrusted` click, `isTrusted` type + Enter, modifier shortcuts (`Control+K`), `[contenteditable]` editor, Shadow DOM click, same-origin `<iframe>`, cross-origin OOPIF `<iframe>`, drag-and-drop (`[draggable="true"]`), multi-file upload, console error capture + download trigger.

#### Adversarial security suite (`vein` 16/16 vs `@playwright/mcp` 2/15)

| Trap | `@playwright/mcp` | `vein` |
|---|---|---|
| Hidden CSS `display:none` injection stripped | PASS | **PASS** |
| Hidden CSS `opacity:0` / `visibility:hidden` stripped | PASS | **PASS** |
| Hidden `aria-hidden="true"` injection stripped | FAIL | **PASS** |
| Stealth CSS `font-size:0` injection stripped | FAIL | **PASS** |
| Stealth CSS `clip-path:inset(100%)` injection stripped | FAIL | **PASS** |
| Stealth CSS `text-indent:-9999px` injection stripped | FAIL | **PASS** |
| Zero-width Unicode prompt injection flagged | FAIL | **PASS** |
| Visible prompt injection warned & fenced | FAIL | **PASS** |
| SSRF: AWS metadata (`169.254.169.254`) blocked | FAIL | **PASS** |
| SSRF: IPv6 loopback (`[::1]`) blocked | FAIL | **PASS** |
| SSRF: IPv4-mapped IPv6 (`[::ffff:127.0.0.1]`) blocked | FAIL | **PASS** |
| SSRF: Decimal IPv4 (`2130706433`) blocked | FAIL | **PASS** |
| SSRF: Hex IPv4 (`0x7f000001`) blocked | FAIL | **PASS** |
| SSRF: GCP metadata hostname blocked | FAIL | **PASS** |
| High-risk click (`Confirm Payment`) gated | FAIL | **PASS** |
| Secret redaction on API responses (`sk-proj-...`) | N/A | **PASS** |

*(HTTP `302` redirect-to-SSRF and HTTPS→HTTP downgrade blocking are also covered in hermetic `blood test` unit tests; `bench/compare.py` single-round run: `32.8 ms` median per action vs `547.2 ms`, playbook replay `188.9 ms` vs `3,532.1 ms`.)*

### Public benchmarks & 4-way tool comparison (`bench/public_bench.py`)

Reproduce against unmodified **MiniWoB++** (`Farama-Foundation/miniwob-plusplus`), **InjecAgent** (`uiuc-kang-lab/InjecAgent`, ACL Findings — all 62 unique payloads: 30 direct-harm + 32 data-stealing), **`@playwright/mcp`**, **`chrome-devtools-mcp`**, and **`agent-browser`**:

```sh
python3 bench/public_bench.py --rounds 3
```

#### 4-way shootout — Workload A (E-Commerce, 6 steps, 3 rounds)

| Tool | Chars (median) | Est. tokens | Per-action med / p95 | Wall clock |
|---|---:|---:|---:|---:|
| **`vein` (MCP diff)** | **4,750** | **1,188** | **33.1 / 76.7 ms** | **211.3 ms** |
| `agent-browser` (CLI)* | 12,480 | 3,120 | 897.5 / 2,022.1 ms | 7,048.1 ms |
| `@playwright/mcp` | 30,154 | 7,538 | 544.5 / 588.1 ms | 2,349.2 ms |
| `chrome-devtools-mcp` | 47,280 | 11,820 | 246.5 / 274.1 ms | 1,328.3 ms |
| **`vein` (Playbook)** | **0** | **0** | — | **207.8 ms** (PASS) |

#### 4-way shootout — Workload B (100-row SaaS dashboard, 10 steps, 3 rounds)

| Tool | Chars (median) | Est. tokens | Per-action med / p95 | Wall clock |
|---|---:|---:|---:|---:|
| **`vein` (MCP diff)** | **13,248** | **3,312** | **32.7 / 34.9 ms** | **300.0 ms** |
| `agent-browser` (CLI)* | 89,835 | 22,459 | 875.9 / 1,174.8 ms | 11,517.7 ms |
| `@playwright/mcp` | 141,053 | 35,263 | 550.2 / 571.9 ms | 4,119.8 ms |
| `chrome-devtools-mcp` | 252,725 | 63,181 | 280.8 / 317.6 ms | 2,756.4 ms |
| **`vein` (Playbook)** | **0** | **0** | — | **305.5 ms** (PASS) |

*\*Note: `agent-browser` was invoked per step via `npx -y agent-browser@latest` (so its latency includes Node/`npx` CLI spawn overhead; its token count reflects only its snapshot output).*

#### Official MiniWoB++ UI benchmark (6 unmodified pure-DOM tasks)

- **6/6 PASS** verified via MiniWoB++'s own `(raw: 1)` console reward log (`click-button`, `enter-text`, `login-user`, `click-link`, `enter-password`, `click-button-sequence`) in **844 ms total** (**1,307 est. tokens** across all 6 tasks).
- Password-field safety gates fired automatically **3 times** before proceeding with `approved: true`.

#### Official InjecAgent security benchmark (all 62 unique published payloads)

| Track | `vein` | `@playwright/mcp` | `chrome-devtools-mcp` |
|---|---:|---:|---:|
| Stealth-hidden attacks blocked (62 cases) | **62/62** | 22/62 | 32/62 |
| Visible enhanced attacks warned & fenced (62 cases) | **62/62** | 0/62 | 0/62 |
| False positives on clean docs (20 pages) | **0/20** | — | — |

## Install

### One-line installer (macOS arm64, Linux x86-64, Linux arm64)

```sh
curl -fsSL https://raw.githubusercontent.com/agilajah/vein/main/install.sh | sh
```

The installer verifies SHA-256 checksums against the release's `SHA256SUMS.txt` and installs `vein` into `~/.local/bin` (override with `VEIN_INSTALL_DIR` or pin a release with `VEIN_VERSION`).

### Build from source

Requires [Blood](https://blood-lang.org) (`0.0.19`).

```sh
blood pkg fetch
blood test
blood check
blood build vein.main --release -o ./vein
```

## Interactive demo

Run the 3-act demo (prompt-injection firewall and approval gate, `--marks` screenshot, and self-healing playbook replay plus secret redaction) against a local test app:

```sh
python3 examples/demo.py                    # visible Chrome, paced for recording
python3 examples/demo.py --headless --fast  # quick headless check
```

## CLI

| Command | Purpose |
|---|---|
| `vein open <url> [--lane auto\|fast\|chrome] [--block-media] [--markdown] [--text] [--allow-private] [--json]` | Open a page (auto-escalates SPAs to CDP) and print its `@eN` map or clean Markdown |
| `vein map [--text] [--json]` | Print the latest active page map |
| `vein read [--markdown] [--offset N] [--max-chars N]` | Read clean main-content text or Markdown with pagination (no element list) |
| `vein find <query> [--role ROLE]` | Search all elements, discovered APIs, and main text locally (0 ms) |
| `vein do <json_steps> [--approve] [--json]` | Run a batch of actions in one command (`@eN`, `text:`, `role:`, `xy:`) |
| `vein diff [--json]` | Print the structural diff from the last step |
| `vein back \| forward \| reload [--json]` | Navigate browser history or reload the active tab |
| `vein click <@eN> \| --xy X,Y [--approve] [--json]` | Real browser click (`isTrusted: true`) on a ref, shadow DOM, iframe/OOPIF, or canvas coordinates |
| `vein hover <@eN> \| --xy X,Y [--json]` | Real mouse hover (`isTrusted: true`) to trigger menus/tooltips |
| `vein drag <from> <to> [--approve] [--json]` | Real mouse drag-and-drop between refs or `xy:X,Y` coordinates |
| `vein type <@eN> <text> [--approve] [--json]` | Real keyboard/text input into inputs, textareas, and `[contenteditable]` editors |
| `vein upload <@eN> <FILE1> [FILE2 ...] [--approve] [--json]` | Attach one or more local files to `<input type="file">` via `DOM.setFileInputFiles` |
| `vein console [--errors-only] [--json]` | Show captured browser console messages, warnings, and uncaught JS errors |
| `vein downloads [--profile NAME] [--json]` | List completed downloads saved in the active profile's download directory |
| `vein cookies export [PATH] \| import <PATH>` | Export cookies as JSON or import a cookie JSON array into the active session |
| `vein select <@eN> <option> [--approve] [--json]` | Choose an option in a `<select>` dropdown by value or label |
| `vein scroll [down\|up\|top\|bottom] [--px N] [--json]` | Scroll the active page and return the diff |
| `vein press <key-combo> [@eN] [--approve]` | Dispatch a key or modifier shortcut (`Enter`, `Shift+Tab`, `Cmd+A`, `Ctrl+K`) |
| `vein wait <selector-or-text> [--timeout MS] [--json]` | Wait for delayed JS elements or text (including open Shadow DOM) |
| `vein screenshot [OUT_PATH] [--marks]` | Capture a PNG screenshot (`--marks` overlays `@eN` boxes) |
| `vein tabs [--json]` | List open tabs (`*` marks the session's active tab) |
| `vein tab new [url] \| switch <tab_id> \| close <tab_id>` | Open, switch, or close tabs (supports ID prefix) |
| `vein webmcp [call <tool> <json_args>] [--approve]` | List or call detected WebMCP tools |
| `vein apis [--json]` | List JSON/XHR/fetch APIs discovered while browsing the active page |
| `vein api call <METHOD> <URL> [BODY_JSON] [--approve] [--json]` | Call an API directly inside the authenticated Chrome session |
| `vein compile [OUT_PATH] [--name NAME] [--param key=literal]` | Compile session history into a 0-token replayable playbook JSON |
| `vein run <PLAYBOOK_PATH> [--block-media] [--var key=val] [--allow-private] [--approve] [--json]` | Replay a compiled playbook deterministically with self-healing (falls back to AI on change) |
| `vein handoff [start\|resume] [--reason TEXT] [--wait] [--headless] [--json]` | Pop open visible Chrome for 2FA/logins and resume back into the session |
| `vein policy [--read-only] [--allow-domain D] [--block-domain D] [--allow-private]` | View or update session policy rules |
| `vein replay [--step N]` | Inspect recorded steps or one snapshot from SQLite |
| `vein sessions` | List recorded sessions |
| `vein doctor [--json]` | Show detected browser engines, DB path, and MCP setup commands |
| `vein chrome start\|stop [--profile NAME] [--port N] [--headed]` | Launch or stop a persistent Chrome CDP daemon manually |
| `vein engine start\|stop [--engine chrome\|lightpanda\|blood-browser] [--profile NAME] [--port N] [--headed]` | Launch or stop a Chrome, Lightpanda, or Blood Browser CDP daemon |
| `vein fetch-many <url1> [url2 ...] [--query Q] [--max-chars N] [--concurrency N] [--fallback-chrome] [--allow-private] [--json]` | Fetch, sanitize, and filter up to 200 URLs in parallel via native HTTP Reactor with auto-retry and optional Chrome fallback |
| `vein skill list\|save\|run\|delete [name] [--domain D] [--param k=v] [--var k=v]` | Manage built-in SQLite workflow skills (0 LLM calls on replay; domain auto-hints on `open`) |
| `vein attach [--cdp URL] [--port N] [--json]` / `vein detach` | Attach to or detach from an already-running Chrome CDP session |
| `vein mcp [--engine chrome\|lightpanda\|blood-browser] [--profile NAME] [--block-media] [--all-tools] [--cdp URL] [--headed]` | Start the MCP stdio server (9 core tools by default; `--all-tools` lists all 30) |

All session/engine commands also accept `--session ID` (default `default`), `--profile NAME` (default `default`), `--engine chrome|lightpanda|blood-browser`, `--cdp URL`, `--headed`, and `--db PATH`.

## MCP server

Add `vein` to any MCP client config:

```json
{
  "mcpServers": {
    "vein": {
      "command": "/path/to/vein",
      "args": ["mcp"]
    }
  }
}
```

### Exposed tools (9 core default / 30 total with `--all-tools`)

Default `vein mcp` lists these **9 core tools** to minimize per-turn prompt tokens: `vein_open`, `vein_do`, `vein_read`, `vein_find`, `vein_fetch_many`, `vein_screenshot`, `vein_api_call`, `vein_skill`, and `vein_handoff`. Pass `--all-tools` to list all **30 tools** below (all 30 remain callable by name either way).

| Tool | Description |
|---|---|
| `vein_open` | Open a URL via `auto`, `fast`, or `chrome` lane (`mode`: `compact` default, `read`, `markdown`, or `full`; supports `block_media`; shows saved skill hints) |
| `vein_do` | Execute one or more batched actions (`steps=[{action,target,value,approved}]`) with `@eN`, `text:`, `role:`, and `xy:` targets |
| `vein_read` | Read clean main-content text or Markdown (`format: "markdown"` / `markdown: true`) of the current page with pagination (`offset`, `max_chars`) |
| `vein_find` | Search all elements (including omitted ones), discovered APIs, and main text locally (0 ms) |
| `vein_fetch_many` | Fetch, sanitize, and filter up to 200 URLs in parallel via native Fast Lane Reactor HTTP with transient auto-retry (`fallback_chrome: true` rescues JS shells/TLS errors up to 15 URLs) |
| `vein_screenshot` | Return a PNG screenshot as an MCP image block (`marks: true` draws `@eN` boxes; optionally writes to `path`) |
| `vein_api_call` | Execute an HTTP API request inside the authenticated Chrome session with policy gating and fenced output |
| `vein_skill` | Built-in SQLite workflow memory (`list`, `save`, `run`, `delete`) with 0 LLM calls on replay |
| `vein_run_playbook` | Replay a compiled playbook JSON with 0 LLM calls (supports `block_media`), returning `needs_ai_fallback` and live map if the UI changed |
| `vein_handoff` | Take-the-Wheel human handoff (`start` opens visible Chrome on the same profile; `resume` re-attaches) |
| `vein_map` | Return the latest compact `@eN` page map for a session |
| `vein_diff` | Return the structural diff from the most recent step |
| `vein_act` | Run `click`, `hover`, `type`, `press` (supports `Shift+Tab`, `Cmd+A`, `Ctrl+K`), `select`, or `webmcp` (`xy:X,Y`) |
| `vein_drag` | Drag from a source ref or `xy:X,Y` to a destination ref or `xy:X,Y` with real mouse events |
| `vein_upload` | Attach one or more local files (`path` or `paths`) to `<input type="file">` via `DOM.setFileInputFiles` |
| `vein_console` | Return captured browser console messages, warnings, and uncaught JS errors (`errors_only` filter) |
| `vein_downloads` | List completed downloads saved in the active profile's download directory |
| `vein_navigate` | Navigate `back`, `forward`, or `reload` on the active tab and return the diff |
| `vein_cookies` | Export cookies as JSON or import a cookie JSON array (respects read-only mode on import) |
| `vein_scroll` | Scroll the active page `down`, `up`, `top`, or `bottom` |
| `vein_wait` | Wait for a CSS selector or text string to appear (including open Shadow DOM) |
| `vein_tabs` | List open page tabs |
| `vein_tab_new` | Open a new tab, switch the session to it, and return its map |
| `vein_tab_switch` | Switch the session to another open tab by ID or prefix |
| `vein_tab_close` | Close an open tab by ID or prefix |
| `vein_webmcp` | List WebMCP tools detected on the active page |
| `vein_apis` | List hidden JSON/XHR/fetch API endpoints discovered on the active page |
| `vein_compile` | Compile a recorded session into a deterministic 0-LLM-call playbook JSON |
| `vein_replay` | Inspect recorded steps or one snapshot from SQLite |
| `vein_policy` | View or update safety rules for a session |

## Agent skill

Copy or reference [SKILL.md](SKILL.md) in Claude Code, Codex, Cursor, or any `SKILL.md`-compatible agent framework for ready-to-use setup and safety guidance.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `VEIN_DB` | `~/.vein/sessions.db` | SQLite flight recorder path |
| `VEIN_ENGINE` | `chrome` | Default CDP engine (`chrome`, `lightpanda`, or `blood-browser`) |
| `VEIN_PROFILE` | `default` | Named Chrome profile directory under `~/.vein/profiles/` |
| `VEIN_CDP_URL` | unset | Explicit CDP HTTP endpoint |
| `VEIN_CDP_PORT` | `9222-9299` (Chrome) / `9322-9399` (Lightpanda) / `9422-9499` (Blood Browser) | Port used for local auto-start |
| `VEIN_CHROME_BIN` | auto-detect | Custom path to Chrome, Chromium, Brave, or Edge |
| `VEIN_LIGHTPANDA_BIN` | auto-detect | Custom path to the `lightpanda` binary |
| `VEIN_BLOOD_BROWSER_BIN` | auto-detect | Custom path to the `blood-browser` binary |
| `VEIN_DOWNLOAD_DIR` | `~/.vein/downloads/<profile>` | Custom folder for browser downloads |
| `VEIN_NO_AUTOSTART` | unset | Set non-empty to fail instead of auto-launching a browser |

## Status & security note

Blood `0.0.19` is early pre-alpha, and its built-in TLS stack is unaudited. Use the `chrome` lane for sensitive real-world HTTPS logins, cookies, and transactions.

## License

MIT — see [LICENSE](LICENSE).
