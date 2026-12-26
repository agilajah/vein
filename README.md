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
- **Native MCP stdio server:** Exposes **25 tools** over newline-delimited JSON-RPC 2.0 supporting both `2025-11-25` (`initialize`) and `2026-07-28` (`server/discover`).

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

### Multi-round suite (`bench/suite.py`, 5 rounds, real Chrome)

Measured against `@playwright/mcp@latest` (`--headless --browser=chrome --isolated`, calling `browser_snapshot` whenever responses link a `.yml` file instead of returning refs inline):

#### Workload A — E-Commerce 6-step flow

| Metric | `@playwright/mcp` | `vein` (MCP diff) | `vein` (Compiled Playbook) |
|---|---:|---:|---:|
| Total response chars (median) | 30,451 | **4,799** (84.2% fewer, 6.3x smaller) | **0 LLM tokens** |
| Est. tokens (`chars/4`) | 7,613 | **1,200** | **0** |
| Per-action latency (median / p95) | 551.9 / 590.9 ms | **33.5 / 63.4 ms** | — |
| 6-step wall clock (median) | 2,315.7 ms | **203.3 ms** (11.4x faster) | **202.4 ms** (11.4x faster, PASS) |

#### Workload B — Dense 100-row SaaS dashboard (10-step flow)

| Metric | `@playwright/mcp` | `vein` (MCP diff) | `vein` (Compiled Playbook) |
|---|---:|---:|---:|
| Total response chars (median) | 144,052 | **13,248** (90.8% fewer, 10.9x smaller) | **0 LLM tokens** |
| Est. tokens (`chars/4`) | 36,013 | **3,312** | **0** |
| Per-action latency (median / p95) | 557.8 / 624.3 ms | **33.6 / 53.1 ms** | — |
| 10-step wall clock (median) | 4,133.9 ms | **328.6 ms** (12.6x faster) | **338.7 ms** (12.2x faster, PASS) |

#### Footprint, throughput & memory

| Metric | Measured | Note |
|---|---:|---|
| Single binary size | **7.04 MB** | native release binary (no Node/Playwright) |
| Cold CLI startup (`--version`, 20 runs) | **9.0 ms** median / 10.2 ms p95 | native startup |
| 50-page crawl (Fast Lane) | **60.5 ms** (**827.1 pages/s**) | **9.6 MB** RSS, `0 MB` Chrome |
| 50-page crawl (Warm Chrome CDP) | **1,405.0 ms** (**35.6 pages/s**) | persistent WebSocket |
| Peak RSS (`vein mcp` + Chrome) | **6.6 MB + 572.2 MB** | vs `@playwright/mcp` tree **894.1 MB** |
| `vein_wait` (180 ms dynamic DOM, 5 runs) | **188.6 ms** median / 221.5 ms p95 | 25 ms polling |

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
| `vein open <url> [--lane auto\|fast\|chrome] [--block-media] [--text] [--allow-private] [--json]` | Open a page (auto-escalates SPAs to CDP) and print its `@eN` map |
| `vein map [--text] [--json]` | Print the latest active page map |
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
| `vein mcp [--engine chrome\|lightpanda\|blood-browser] [--profile NAME] [--block-media] [--cdp URL] [--headed]` | Start the MCP stdio server (warm WS + lazy auto-start) |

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

### Exposed tools (25)

| Tool | Description |
|---|---|
| `vein_open` | Open a URL via `auto`, `fast`, or `chrome` lane (auto-escalates SPAs, supports `block_media`) with safety filtering and `@eN` map |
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
| `vein_screenshot` | Return a PNG screenshot as an MCP image block (`marks: true` draws `@eN` boxes; optionally writes to `path`) |
| `vein_tabs` | List open page tabs |
| `vein_tab_new` | Open a new tab, switch the session to it, and return its map |
| `vein_tab_switch` | Switch the session to another open tab by ID or prefix |
| `vein_tab_close` | Close an open tab by ID or prefix |
| `vein_webmcp` | List WebMCP tools detected on the active page |
| `vein_apis` | List hidden JSON/XHR/fetch API endpoints discovered on the active page |
| `vein_api_call` | Execute an HTTP API request inside the authenticated Chrome session with policy gating and fenced output |
| `vein_compile` | Compile a recorded session into a deterministic 0-LLM-call playbook JSON |
| `vein_run_playbook` | Replay a compiled playbook with 0 LLM calls (supports `block_media`), returning `needs_ai_fallback` and live map if the UI changed |
| `vein_handoff` | Take-the-Wheel human handoff (`start` opens visible Chrome on the same profile; `resume` re-attaches) |
| `vein_replay` | Inspect recorded steps or one snapshot from SQLite |
| `vein_policy` | View or update safety rules for a session |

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
