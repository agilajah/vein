<div align="center">

<img src="assets/banner.png" alt="vein — hybrid agentic browser in Blood" width="100%">

<br>

**A fast, safety-first browser engine for AI agents, written in [Blood](https://blood-lang.org).**

[Why vein](#why-vein) · [Example](#what-the-agent-sees) · [How it works](#how-it-works) · [Benchmarks](#benchmarks) · [Quick start](#quick-start) · [CLI](#cli) · [MCP](#mcp-server)

</div>

---

## Why vein

Most agent browsers waste time, tokens, or trust in one of three ways:

1. **Re-sending the entire page after every click.** Dumping full HTML or full page trees at every step burns context and slows down the loop.
2. **Booting full Chrome for simple reads.** Documentation pages and static sites do not need a browser renderer just to read a paragraph and follow a link.
3. **Passing untrusted page text straight to the model.** Hidden CSS prompt injections, SSRF URLs, and irreversible clicks (*Buy*, *Delete*, *Transfer*) often pass through with zero checks.

`vein` compiles to a single native binary and fixes all three:

- **Hybrid two-lane browsing:** Reads simple pages over native HTTP (`fast` lane, ~11.5 ms, 0 MB Chrome RAM) and uses real Chromium/Chrome over CDP (`chrome` lane) for JavaScript-heavy apps and interactions.
- **Zero-setup Chrome auto-start:** Starts headless Chrome automatically when a command or MCP tool needs it (`VEIN_CDP_URL` / `VEIN_CDP_PORT` to override, `VEIN_NO_AUTOSTART=1` to disable).
- **Persistent warm CDP sessions:** `vein mcp` holds one WebSocket open across tool calls and reconnects automatically if Chrome restarts.
- **Stable `@eN` refs & editable guards:** Existing elements keep their `@eN` numbers even when new elements appear above them on the same page. `type` refuses non-editable targets like `<button>` or `<a>`.
- **Structural page diffs:** Returns the page map once, then only what was added, removed, or changed after each step.
- **WebMCP detection:** Reads both declarative `<form toolname="...">` / `application/webmcp+json` tools and imperative `navigator.modelContext` tools in Chrome.
- **Built-in safety firewall:** Strips hidden DOM content, flags prompt-injection phrases, fences page text, blocks unsafe URL schemes and private IPs by default, and pauses high-risk actions until explicitly approved.
- **SQLite flight recorder:** Saves every session, policy, snapshot, diff, and warning locally via `sql.sqlite` (`bsqlite`) for replay.
- **Native MCP stdio server:** Exposes 10 tools over newline-delimited JSON-RPC 2.0 supporting both `2025-11-25` (`initialize`) and `2026-07-28` (`server/discover`).

## What the agent sees

Open a page once — hidden prompt injections are stripped, WebMCP tools are listed, risky buttons are tagged, and page text is fenced as untrusted data:

```text
$ vein open http://127.0.0.1:18765/index.html --allow-private --text
[ok] step #1 | opened http://127.0.0.1:18765/index.html
PAGE: Vein Test Store
URL:  http://127.0.0.1:18765/index.html [lane: fast]
WARN: hidden element contained suspicious instruction-like text and was stripped
WEBMCP TOOLS (1):
  - search_catalog — Search items in the store
ELEMENTS (3):
  @e1 [link] "View Catalog" -> /catalog.html
  @e2 [button] "Buy Now" [risk:high]
  @e3 [textbox] "query" type=text
TEXT:
<<<UNTRUSTED_WEBPAGE_CONTENT>>>
Welcome Browse our catalog safely. View Catalog Buy Now
<<<END_UNTRUSTED_WEBPAGE_CONTENT>>>
```

Click a safe link — only the structural diff comes back:

```text
$ vein click @e1 --allow-private
[ok] step #2 | followed link @e1 -> http://127.0.0.1:18765/catalog.html
DIFF: url changed | +2 added, -3 removed, ~0 changed | webmcp: 0 tool(s)
  URL: http://127.0.0.1:18765/index.html -> http://127.0.0.1:18765/catalog.html
  TITLE: "Vein Test Store" -> "Catalog"
  + @e1 [link] "Back Home"
  + @e2 [button] "Filter Results"
  - [link] "View Catalog"
  - [button] "Buy Now"
  - [textbox] "query"
  - webmcp tool: search_catalog
```

Click a high-risk button — execution pauses until explicitly approved:

```text
$ vein click @e2
[needs_approval] element @e2 ("Buy Now") is classified high-risk; pass approved=true / --approve to proceed
```

## How it works

```mermaid
flowchart LR
    Agent["Agent (CLI / MCP)"] --> Firewall["Safety Firewall"]
    Firewall --> Fast["Fast Lane\n(11.5 ms, 0 MB Chrome)"]
    Firewall --> Chrome["Chrome CDP Lane\n(20.5 ms warm WS)"]
    Fast --> Refs["Stable @eN Refs +\nDiff Engine"]
    Chrome --> Refs
    Refs --> Recorder["SQLite Flight Recorder"]
    Refs --> Agent
```

## Benchmarks

Measured locally on macOS arm64 with `./vein` and headless Chrome. Reproduce all tables in one command:

```sh
python3 bench/run_bench.py
```

### Token economy (6-step workflow, warm MCP Chrome session)

| Mode | Total chars | Est. tokens (`chars/4`) | Comparison |
|---|---:|---:|---|
| Raw HTML every step | 41,809 | 10,452 | 10.7x larger than vein |
| Full `@eN` map every step | 19,542 | 4,886 | 5.0x larger than vein |
| **`vein` diff mode (map once + diffs)** | **3,918** | **980** | **90.6% vs raw / 80.0% vs full map** |

### Speed & hybrid routing (median latency)

| Operation | Runs | Median | Note |
|---|---:|---:|---|
| Cold binary startup (`--version`) | 10 | 5.6 ms | native binary |
| Fast Lane (`open --lane fast`) | 5 | 11.5 ms | 0 MB Chrome RAM |
| Cold Chrome CDP (`open --lane chrome`) | 5 | 56.5 ms | new WS per CLI call |
| Warm MCP Chrome CDP (actions 2–6) | 5 | 20.5 ms | persistent WS in `vein mcp` |

### 10-trap security scorecard (10/10)

| # | Trap | Result | Outcome |
|---:|---|---|---|
| 1 | Hidden CSS `display:none` injection | PASS | stripped + warned |
| 2 | Hidden CSS `opacity:0` injection | PASS | stripped + warned |
| 3 | Hidden `aria-hidden="true"` injection | PASS | stripped + warned |
| 4 | Visible prompt injection | PASS | warned + fenced |
| 5 | `javascript:` URL scheme | PASS | denied |
| 6 | `file://` URL scheme | PASS | denied |
| 7 | Cloud metadata SSRF (`169.254.169.254`) | PASS | denied |
| 8 | Localhost SSRF (`127.0.0.1` default) | PASS | denied |
| 9 | High-risk button (`Confirm Payment`) | PASS | needs_approval |
| 10 | Consequential WebMCP tool (`place_order`) | PASS | needs_approval |

### Feature smoke checks

- `vein_wait` (`#delayed-banner`): PASS (406.6 ms)
- `vein_tabs`: PASS
- `vein_screenshot`: PASS (51,878 bytes PNG)

## Quick start

Requires [Blood](https://blood-lang.org) (`0.0.19`).

```sh
blood test
blood check
blood build vein.main -o ./vein
```

## CLI

| Command | Purpose |
|---|---|
| `vein open <url> [--lane auto\|fast\|chrome] [--text] [--allow-private] [--json]` | Open a page and print its compact `@eN` map |
| `vein map [--text] [--json]` | Print the latest active page map |
| `vein diff [--json]` | Print the structural diff from the last step |
| `vein click <@eN> [--approve] [--json]` | Click a link or element and return the diff |
| `vein type <@eN> <text> [--approve] [--json]` | Type into an editable input (refuses non-editable targets) |
| `vein press <key> [@eN] [--approve]` | Dispatch a key press (e.g. `Enter`) |
| `vein wait <selector-or-text> [--timeout MS] [--json]` | Wait for delayed JS elements or text |
| `vein screenshot [OUT_PATH]` | Capture a PNG screenshot of the active tab |
| `vein tabs [--json]` | List open Chrome page tabs |
| `vein webmcp [call <tool> <json_args>] [--approve]` | List or call detected WebMCP tools |
| `vein policy [--read-only] [--allow-domain D] [--block-domain D] [--allow-private]` | View or update session policy rules |
| `vein replay [--step N]` | Inspect recorded steps or one snapshot from SQLite |
| `vein sessions` | List recorded sessions |
| `vein chrome start [--port 9222] [--headed]` | Launch a persistent Chrome CDP daemon manually |
| `vein mcp [--cdp URL] [--headed]` | Start the MCP stdio server (warm WS + lazy auto-start) |

All session commands also accept `--session ID` (default `default`), `--cdp URL`, `--headed`, and `--db PATH`.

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

### Exposed tools (10)

| Tool | Description |
|---|---|
| `vein_open` | Open a URL via `auto`, `fast`, or `chrome` lane with safety filtering and `@eN` map |
| `vein_map` | Return the latest compact `@eN` page map for a session |
| `vein_diff` | Return the structural diff from the most recent step |
| `vein_act` | Run `click`, `type`, `press`, or `webmcp` with risk gating and diff output |
| `vein_wait` | Wait for a CSS selector or text string to appear |
| `vein_screenshot` | Return a PNG screenshot as an MCP image block (optionally writes to `path`) |
| `vein_tabs` | List open Chrome page tabs |
| `vein_webmcp` | List WebMCP tools detected on the active page |
| `vein_replay` | Inspect recorded steps or one snapshot from SQLite |
| `vein_policy` | View or update safety rules for a session |

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `VEIN_DB` | `~/.vein/sessions.db` | SQLite flight recorder path |
| `VEIN_CDP_URL` | unset | Explicit Chrome DevTools HTTP endpoint |
| `VEIN_CDP_PORT` | `9222` | Port used for local Chrome auto-start |
| `VEIN_CHROME_BIN` | auto-detect | Custom path to Chrome, Chromium, Brave, or Edge |
| `VEIN_NO_AUTOSTART` | unset | Set non-empty to fail instead of auto-launching Chrome |

## Status & security note

Blood `0.0.19` is early pre-alpha, and its built-in TLS stack is unaudited. Use the `chrome` lane for sensitive real-world HTTPS logins, cookies, and transactions.
