# TESTING.md — where the testing stands, and what is left

**Started 2026-09-04. Last measured 2026-09-05; folder 6, §5.1 and §6.11 re-measured
2026-09-23.** This file is a handover. It says exactly what was tested, with which model, and
what happened — so the next person does not repeat work or trust a claim that was never
measured.

Where a result is missing, it says **not tested** rather than guessing.

- **§2** is **the exact versions** everything was measured on. Read it first.
- **§5** is **every bug we are facing and have NOT fixed.**
- **§6** is **every bug we fixed, and how.**

## If you are picking this up cold

You do not need the conversation that produced this file. Everything is here. Work like this:

1. **Read §2 and compare it with what is running now.** Most entries below are version-bound.
   A bug measured on LiteLLM 1.99.1 or an aigw image from 2026-08-28 may simply be gone.

   ```bash
   podman exec ai-gateway-litellm-1 sh -lc 'ls -d /app/.venv/lib/python3.13/site-packages/litellm-*.dist-info'
   podman exec ai-gateway-agent-router-agent-router-1 /app version
   podman image inspect docker.io/envoyproxy/ai-gateway-cli:v1.3.0 --format 'created={{.Created}} digest={{.Digest}}'
   ```

2. **Every §5 entry ends with "WHAT A FUTURE AGENT SHOULD DO".** Start there. Each one names
   the upstream issues to re-check, the one-command reproduction, and the workaround if there
   is one.

3. **Re-check the upstream issue states before trusting any of them.** They were checked on
   the date each entry names, and **a closed issue does not mean the bug is fixed for us** —
   §6.1 is the worked example: two issues had closed before the bug was even measured, and
   neither fixed it. `gh issue view <n> --repo <owner>/<repo> --json state,title,closedAt`.

4. **When you find something new, add it here** in the same shape: symptom, a reproduction
   someone can paste, cause, the upstream issues with their state and the date you checked,
   what you tried that did NOT work, and what the next person should do. **Record the
   versions.** An entry without a version cannot be retired by anyone.

5. **Do not delete an entry when it is fixed — move it from §5 to §6** and say how it was
   fixed. The failed attempts are worth as much as the fix; they are what stops the next
   person spending an evening on a dead end.

---

## 1. What the suite is

Two standalone gateways, each with its own `tests/` directory of **seven folders**, one per
way of calling the gateway:

| Folder | Scenarios | Drives the gateway with |
|:--|--:|:--|
| `1_http_client` | 1 (`run.py`) | `urllib` — no dependencies at all |
| `2_openai_client` | **8** | the `openai` client — chat, tools, vision, the contract, thinking, embeddings, rerank |
| `3_langchain_langgraph` | 1 (`run.py`, three demos) | `ChatOpenAI(base_url=…)`, the same loop by hand, then a tool from `/mcp` |
| `4_deepagents` | **8** | a DeepAgents deep agent |
| `5_claude_agent_sdk` | **8** | the Anthropic Messages API |
| `6_codex_sdk` | **5** | the OpenAI Responses API |
| `7_opencode_sdk` | **6** | OpenCode's HTTP server API |
| **total** | **37 per gateway · 74 across both** | |

```
2_openai_client     01_simple_call 02_tools_call 03_multimodal 04_gateway_contract 05_reasoning_effort
                    06_thinking_off 07_embeddings 08_rerank
4_deepagents        01_query 02_todos 03_filesystem 04_tools 05_mcp 06_subagent 07_skill 08_gateway_mcp
5_claude_agent_sdk  01_query 02_session 03_sdk_mcp 04_stdio_mcp 05_subagent 06_skill 07_thinking 08_gateway_mcp
6_codex_sdk         01_query 02_session 03_structured 04_mcp 05_gateway_mcp
7_opencode_sdk      01_query 02_session 03_agent 04_mcp 05_structured 06_gateway_mcp
```

**The `gateway_mcp` scenarios, and folder 3's demo `mcp`, reach an MCP server only through
the gateway's `/mcp`** (since 2026-10-07). Each starts its folder's `mcp_server.py` over HTTP
on the port the gateway's config names — 24090 for LiteLLM, 26090 for Agent Router — and gives the
agent nothing else. §3 § The MCP gateway run has the results.

In every folder each script is **byte-identical between `litellm/` and `agent-router/`**. Since
2026-09-30 the one Python file that differs is the folder's own `settings.py` — the file allowed
to know which gateway it is talking to, and the one to edit when the folder is copied. Each
folder also has a `run_benchmark.py` and a `RESULTS.md`: the same three-turn task per model, with
the first token, decode speed and cached tokens of every request.

---

## 2. Versions, and which model each alias is

### The exact versions everything below was measured on

**Record these with every bug. A future reader's first question is "is this still true on a
newer build", and none of it can be answered without them.**

| Component | Identifier | Notes |
|:--|:--|:--|
| **LiteLLM** | **1.108.0** | image `ghcr.io/berriai/litellm:main-stable`, built **2026-11-04**, digest `sha256:b3d32691…`. Upgraded from 1.99.1 (built 2026-09-02, digest `sha256:2d0f1079…`) on 2026-11-04, so GPT 6 takes `max_tokens`; the old image is kept as `:rollback-1.99.1`. Before that, from 1.95.0 on 2026-09-05 |
| **Agent Router** | **v1.3.0** | image `docker.io/envoyproxy/ai-gateway-cli:v1.3.0`, built **2026-11-18**, digest `sha256:b3aaf3a0…`, pinned on 2026-12-06 because `:latest` was a v1.4.0 dev build. Agent Router is the Envoy AI Gateway, renamed upstream 2026-09-10; the image kept its name. **Every Agent Router entry dated before 2026-12-06 was measured on `:latest` built 2026-08-28** (`sha256:f5702fe9…`, `dev`, nearest release v1.1.0) |
| Prometheus · Grafana | **v3.16.0** · **13.3.2** | Agent Router's usage view, added 2026-12-06 — `agent-router/README.md` § Usage per project |
| `claude` CLI | whatever npm has | `npm install -g @anthropic-ai/claude-code` |
| **TEI** | **1.9.4** | Homebrew `text-embeddings-inference`, native on the host for Metal, started by each gateway's `tei` provider service — `tei/README.md`. Installed **2026-10-08** on an M5 Max |
| `openai-codex` | **0.155.1** | upgraded from 0.147.0 on 2026-09-21, with `mcp` 2.1.1 → 2.2.0; folder 6 is 4/4 on both gateways. PyPI has 7 releases and **no 0.116.x** — see §5.1 |
| `opencode` | **2.3.1** | updated ITSELF on 2026-11-18. Folder 7 is 0/6 on both gateways since — §5.9 |
| Unsloth Studio | **2026.11.13** | reads Codex's `namespace` tool — §5.1 |

> **A tagged image prints its release; `:latest` prints `dev`.** `:latest` is built from
> `main`, so the binary cannot say which release it is — that is why the image is pinned. The
> CLI still calls itself by the old name.
>
> ```bash
> podman exec ai-gateway-agent-router-agent-router-1 /app version          # -> "Envoy AI Gateway CLI: v1.3.0"
> podman image inspect docker.io/envoyproxy/ai-gateway-cli:v1.3.0 \
>   --format 'digest={{.Digest}} created={{.Created}}'
> ```
>
> `/app` **is** the binary, not a directory — `/app/aigw` does not exist, and there is no
> shell in the image.

The LiteLLM upgrade took a `pg_dump` first; Prisma reported **"No pending migrations to
apply"**, so there was no schema change, and **4 virtual keys and 3048 spend rows survived
unchanged**.

| Alias | Model | Provider prefix | Engine |
|:--|:--|:--|:--|
| `lms-gemma4-e4b` | `google/gemma-4-e4b` | `lm_studio/` | LM Studio, host :1234 |
| `lms-gemma4-26b` | `google/gemma-4-26b-a4b-qat` | `lm_studio/` | LM Studio |
| `lms-nomic-embed` | `text-embedding-nomic-embed-text-v1.5` | `lm_studio/` | LM Studio |
| `unsloth-gemma4-e4b` | `unsloth/gemma-4-E4B-it-qat-GGUF` | `openai/` | Unsloth Studio, host :8888 |
| `unsloth-gemma4-26b` | `unsloth/gemma-4-26B-A4B-it-qat-GGUF` | `openai/` | Unsloth Studio |
| `unsloth-nomic-embed` | `second-state/Nomic-embed-text-v1.5-Embedding-GGUF` | `openai/` | Unsloth Studio |
| `ollama-gemma4-e4b` | `gemma4:e4b` | `openai/` | Ollama, host :11434 |
| `ollama-gemma4-26b` | `gemma4:26b` | `openai/` | Ollama |
| `ollama-nomic-embed` | `nomic-embed-text` | `openai/` | Ollama |
| `tei-nomic-embed` | `nomic-ai/nomic-embed-text-v1.5` | `openai/` | TEI, host :27000 |
| `tei-bge-reranker-m3` | `BAAI/bge-reranker-v2-m3` | `huggingface/` | TEI, host :27001 — **LiteLLM only**, §5.8 |
| `openrouter-gemma4-26b` | `google/gemma-4-26b-a4b-it` | `openrouter/` | OpenRouter — **paid** |
| `openai-gpt6-luna` | `gpt-6-luna` | `openai/` | OpenAI — **paid**, since 2026-11-04 |
| `openai-gpt61-terra` | `gpt-6.1-terra` | `openai/` | OpenAI — **paid**, since 2026-11-04 |
| `openai-embed3-small` | `text-embedding-3-small` | `openai/` | OpenAI — **paid** |

**THE PROVIDER PREFIX COLUMN IS NOT DECORATION.** LiteLLM routes on it, and `/v1/messages`
behaves differently for `openai/` than for the others — §6.1.

**`<alias>-anthropic` variants exist on Agent Router only** (`lms-*`, `unsloth-*`, `ollama-*`).
`5_claude_agent_sdk` requires one and refuses to run without it.

---

## 3. Coverage matrix — what has actually been run

`✅` = every folder in scope passed. `❌` = **not tested**.

| Engine | LiteLLM 24000 | Agent Router 26000 | Alias | Scope | Measured |
|:--|:--|:--|:--|:--|:--|
| **lms** | ✅ **7/7** | ✅ **7/7** | `lms-gemma4-e4b` | all seven folders | 2026-09-05 00:06 |
| **ollama** | ✅ **7/7** | ✅ **7/7** | `ollama-gemma4-e4b` | all seven folders | 2026-09-05 00:11 |
| **unsloth** | ✅ **7/7** | ✅ **7/7** | `unsloth-gemma4-e4b` | all seven folders | 2026-09-05 00:21 |
| **openrouter** | ✅ **7/7** | ✅ **7/7** | `openrouter-gemma4-26b` | all seven folders | 2026-09-05 02:05 |
| **openai** | ✅ **7/7** | **5/7** — §5.2 and §5.3 | `openai-gpt54-mini` | all seven folders | 2026-09-05 02:10 |

**The latest run is Agent Router v1.3.0, 2026-12-07: 6/7** on `unsloth-qwen4-35b` — an alias
no tracked Agent Router config holds, served through a temporary copy of `all.yaml`, because LMStudio and
Ollama were not installed and Unsloth held that model. Folders 1–6 passed; folder 7 is §5.9, a
client break, the same on LiteLLM. The rows above were not re-run.

`openai-gpt54-mini` was removed on 2026-11-04, so the `openai` row is history. The GPT 6 aliases
that replaced it have not been through the seven folders — `litellm/config/openai.yaml` has what
was measured.

**THE LOCAL MATRIX IS COMPLETE AND GREEN — six cells, 7/7 each, 42 folder-runs**, in one
uninterrupted pass on LiteLLM 1.99.1, 00:06 to 00:27, with nothing else touching the machine.

**ALL SEVEN FOLDERS RUN ON BOTH PAID ENGINES. LiteLLM IS 7/7 ON BOTH, AND SO IS AGENT ROUTER ON
OPENROUTER.** Only two cells are red, both on Agent Router + OpenAI, and both are upstream:

| Cell | Why |
|:--|:--|
| `openai` + Agent Router, folder 5 | **§5.2** — Agent Router forwards Anthropic's `thinking` to OpenAI, which rejects it. `MAX_THINKING_TOKENS=0` gives 6/7; not wired in, so the gap stays visible |
| `openai` + Agent Router, folder 7 | **§5.3** — OpenCode sends `max_tokens`, which GPT-5.x rejects, and Agent Router does not rewrite it. An OPEN OpenCode bug |

**`3_langchain_langgraph` was the last gap and is now closed** — it had never been run on
either paid engine. PASS on all four combinations, 2026-09-05.

Both paid engines were also verified with **`GATEWAY_DISCOVERY=true`** left on, which is the
case §6.6 fixed. **That variable no longer exists** — auto-discovery was removed on 2026-09-06
— so §6.6 is history rather than a live constraint.

**What the paid runs cost:** OpenRouter **$0.051635** for the whole session
(2.337468 → 2.389103), agent loops included. OpenAI has no equivalent cheap endpoint; the runs
were a few hundred small `gpt-5.4-mini` requests. **Neither engine cost more than a few
cents**, which is worth knowing before anyone avoids testing them again.

### The MCP gateway run — every agent, 2026-10-07

One scenario per agent folder, the tool behind `/mcp`, `lms-gemma4-e4b` unless named.

| Folder | LiteLLM 24000 | Agent Router 26000 |
|:--|:--|:--|
| `3_langchain_langgraph`, demo `mcp` | ✅ 3.1 s | ✅ (whole `run.py` 6.3 s) |
| `4_deepagents/08_gateway_mcp` | ✅ 12.0 s | ✅ 3.4 s |
| `5_claude_agent_sdk/08_gateway_mcp` | ✅ 8.0 s | ✅ 5.3 s |
| `6_codex_sdk/05_gateway_mcp`, `unsloth-gemma4-26b` | ✅ listed, **not called** — §5.1 | ✅ listed, **not called** — §5.1 |
| `6_codex_sdk/05_gateway_mcp`, `openrouter-gemma4-26b`, one paid run | **called** | listed, **not called** — §5.7 |
| `7_opencode_sdk/06_gateway_mcp` | ✅ 4.4 s | ✅ 4.1 s |

Every called tool carried the gateway's name — `bench_hardware-bench_serial` on LiteLLM,
`bench-hardware__bench_serial` on Agent Router — and every reply carried `SN-4417-QX`. **Folder 6 ran
on `unsloth-gemma4-26b`** because `lms-gemma4-e4b` was JIT-loaded at 8192 context, and through
LiteLLM every folder-6 scenario overflows it: `The number of tokens to keep from the initial
prompt is greater than the context length`. Agent Router ran the same folder on the same load, 5/5.
LiteLLM's `lm_studio/` route rebuilds `/v1/responses` as a chat call, which adds ~2 300 prompt
tokens (§5.1) — the likely difference, not measured.

### The cache run — every agent, 2026-09-30

`tests/run_cache.py` in both projects — replaced the same day by each folder's
`run_benchmark.py` — one live session per agent (8, Claude twice), at `medium`, both gateways on
`all`. Results and the reading of them: `COMPARISON.md` § Does the prompt cache hold.

| Alias | LiteLLM | Agent Router |
|:--|:--|:--|
| `lms-gemma4-26b` | ✅ 8/8 | ✅ 8/8 |
| `lms-qwen38-27b` | ✅ 8/8 — Codex after §6.12 | ✅ 8/8 |
| `unsloth-gemma4-26b` | ✅ 8/8 | ✅ 8/8 |
| `unsloth-qwen38-27b` | ✅ 8/8 | ✅ 8/8 |
| `openrouter-gemma4-26b` | ✅ 8/8 | ✅ 8/8 |
| `openrouter-qwen38-27b` | ✅ 8/8 | ✅ 8/8 |

Plus the whole LiteLLM suite, 7/7, on `lms-qwen38-27b` after its provider moved (§6.12). Versions:
the Claude SDK's bundled CLI 2.1.259 (not the `claude` on PATH, 2.1.285), openai-codex
0.155.1, opencode 1.18.30.

### Why the 2026-09-04 cells could not be trusted — discard them

A `matrix.sh` left running by the previous session kept `sed`-ing both `.env` files and
restarting both gateways **mid-run**, so suites died with "gateway is not answering", and one
folder called `lms-gemma4-e4b` against a gateway just switched to `ollama`. Its parent Claude session
was still alive and **relaunched the script twice after it was killed**. The whole session
tree had to be killed before a trustworthy matrix was possible. See the first house rule
in §10.

---

## 4. Spot checks worth not repeating

| Check | Result |
|:--|:--|
| `OPENAI_API_KEY` | **works** — `GET https://api.openai.com/v1/models` → 200, 170 models |
| `OPENROUTER_API_KEY` | **works** — paid tier, **$2.337691** used at 2026-09-05 01:10, no limit |
| Both keys' source | already exported into the shell by `~/Projects/.envrc`; nothing to decrypt |
| `response_format: json_schema` on the OpenAI route | honoured by **both** gateways with `unsloth-gemma4-e4b`, 3/3 each |
| Agent Router `/v1/responses` | works with Codex 0.147 and 0.155.1 (folder 6 passes, re-run 2026-09-21) |
| `openrouter-gemma4-26b` through Codex | called an MCP tool correctly on the first try — Agent Router 2026-09-04; **both gateways 2026-09-23**, with the §6.11 key, asserted by `04_mcp.py` |
| LiteLLM upgrade 1.95.0 → 1.99.1 | no pending migrations, no data loss, **did not fix §6.1 on its own** |
| LiteLLM upgrade 1.99.1 → 1.108.0, 2026-11-04 | 63 migrations (157 → 220), no data loss — 9 keys and 46565 spend rows before and after, every provider key the same. **Fixed GPT 6**: chat `max_tokens`, `/v1/messages` with `thinking`, and OpenCode, all 400 on 1.99.1. `run_all.py` 6/7 on `lms-gemma4-e4b`: folder 6 hit LMStudio's 8192 JIT context — the SAME engine error on 1.99.1, measured on a copy of the folder — and passed on `unsloth-gemma-4-26b-qat` |

---

## 5. OPEN — bugs we are facing and have NOT fixed

### 5.1 Codex cannot call MCP tools on a LOCAL engine — STILL OPEN, and the cause is now measured

**The approval half of this entry is fixed and moved to §6.11.** What is left is the shape
Codex sends. Re-checked with `gh` on 2026-09-21, codex **0.155.1**:

| Issue | State |
|:--|:--|
| [openai/codex#19871](https://github.com/openai/codex/issues/19871) — MCP invocation regressed for custom providers since 0.117.0 | **OPEN** |
| [openai/codex#26234](https://github.com/openai/codex/issues/26234) — flatten MCP namespace tools for custom providers. **The fix #19871 is waiting for**; both PRs, #28271 and #29602, were closed unmerged | **OPEN** |
| [theagentrouter/agent-router#2586](https://github.com/theagentrouter/agent-router/issues/2586) — Agent Router 400s Codex 0.116's payload | **CLOSED 2026-08-26** |

**Symptom.** `04_mcp.py` prints `tool really called: False` on every local alias. The model
shells out, or reads the serial number out of `mcp_server.py`; `unsloth-gemma4-e4b` says *"I don't
have a tool named `bench_serial` available."*

**Cause, measured.** From 0.117.0 Codex sends a whole MCP server as ONE tool of type
`namespace`. One `/v1/responses` call per shape, **no Codex in the path**, `unsloth-gemma4-26b`, the
same on 24000 and 26000:

| The same tool, sent as | What came back |
|:--|:--|
| `{"type":"namespace","name":"mcp__hardware","tools":[…]}` — what Codex sends | a plain message, **no call** |
| a flat `{"type":"function","name":"mcp__hardware__bench_serial",…}` | `function_call {"appliance":"atlas"}` |

So neither gateway nor the engine is at fault. The OpenRouter route understands the shape —
§6.11 — and no local engine did, until Unsloth Studio 2026.11.13.

**Re-measured 2026-12-07: UNSLOTH NOW UNDERSTANDS IT.** The same two shapes, no Codex in the
path, `unsloth/Qwen4-35B-A3B-GGUF` on 8888 direct and through 26000: BOTH got a
`function_call`, the `namespace` one carrying `"namespace":"mcp__hardware"`. Codex 0.155.1
then printed `tool really called: True` in `04_mcp.py` and `05_gateway_mcp.py`, on both
gateways. The engine moved, not Codex — #19871 is still open. LMStudio and Ollama were not
installed that day, so they are unmeasured. No local alias is in `CALLS_THE_TOOL`: the model
measured has no tracked alias, and `unsloth-gemma4-*` were not re-run.

**One local route DOES call the tool: LiteLLM on an `lm_studio/` alias** (2026-09-30, codex
0.155.1, `lms-gemma4-26b`): `tool really called: True` 5 runs of 5, against `False` 2 of 2 on
the same alias through Agent Router. LiteLLM has no native `/v1/responses` for that provider, so it
rebuilds the call as a chat completion and writes each MCP tool as a flat `function` — the
flattening #26234 asks for, done by the gateway's own translator, not by a shim here. The same
translation costs that route its streamed tokens, about 2 300 extra prompt tokens and its cache
count (`COMPARISON.md` § Per client and per model). `lms-qwen38-27b` is on `openai/` (§6.12)
and does not get it.

**Tried on 2026-09-21, and none of it helps:**

| Tried | Result |
|:--|:--|
| codex 0.155.1, the newest on PyPI, both gateways, `unsloth-gemma4-e4b` and `unsloth-gemma4-26b` | tool never ran |
| `model_providers.<id>` in the config schema of 0.155.1 and of 0.156.0-alpha.16 | no capability key for it |
| `features.non_prefixed_mcp_tool_names = true` | renames the namespace to `hardware`; still a `namespace`, tool never ran |
| an empty `CODEX_HOME` — 13 tools in the request instead of ~108 | tool never ran, so the crowd was never the cause |
| codex-cli **0.116.0**, 2026-09-04 | **the tool ran** — it sent flat tools |

**The fixes that "work" are proxies** — Swobu, `codex-ollama-proxy`, a gist on #26234, one
hosted endpoint. Each flattens the tools on the way out and restores the names on the way
back. That is a shim between Codex and the gateway, and this repo does not build one.

**Pinning 0.116.0 is still not an option.** The aigw image already carries the #2586 fix, so
Agent Router would accept its payload — but **PyPI has no 0.116.x**. `openai-codex` has seven
releases: `0.1.0b1`, `0.1.0b2`, `0.1.0b3`, `0.144.4`, `0.147.0`, `0.154.0`, `0.155.1`. The
Python SDK cannot drive that runtime.

**THE GATEWAY DOES NOT CHANGE IT** (2026-10-07). `05_gateway_mcp.py` hands Codex the
gateway's `/mcp` instead of a server of its own. The gateway renames the tools and does not
flatten them, so Codex still builds one `namespace` tool, and a local model calls nothing —
on both gateways, `unsloth-gemma4-26b`. The scenario asserts the listing instead: its server
writes `.mcp_tools_listed`, and neither gateway lists in the background or caches the list.

**WHAT A FUTURE AGENT SHOULD DO.** Open #19871 and #26234. If either is closed, upgrade
folder 6 and run `uv run 04_mcp.py` and `uv run 05_gateway_mcp.py` on a **local** alias. When it prints
`tool really called: True` there, turn that line into an assertion, delete the note in
`04_mcp.py` and in the folder README, and move this entry to §6.

### 5.2 Agent Router sends Anthropic's `thinking` straight to OpenAI, which rejects it

**Affects:** Agent Router 26000 + any `openai-*` alias + any Anthropic-protocol client
(`tests/5_claude_agent_sdk`, and Claude Code itself).
**Does NOT affect:** LiteLLM, which is **7/7** on the same folder and alias. Nor Agent Router with
`openrouter-*` or the three local engines — those reach a backend that speaks Anthropic
natively, so nothing is translated. See §6.9.

**Symptom.** Every scenario in folder 5 fails in about a second:

```
API Error: 400 Unknown parameter: 'thinking'.
```

**Reproduce it in one call** (Agent Router on `GATEWAY_ENGINE=openai`):

```bash
curl -sX POST http://localhost:26000/anthropic/v1/messages \
  -H 'Content-Type: application/json' -H 'anthropic-version: 2023-06-01' \
  -d '{"model":"openai-gpt54-mini-anthropic","max_tokens":2048,
       "thinking":{"type":"disabled"},
       "messages":[{"role":"user","content":"What is 17*23?"}]}'
```

**All three forms fail, `disabled` included** — measured 2026-09-05:
`{"type":"enabled","budget_tokens":1024}`, `{"type":"adaptive"}`, `{"type":"disabled"}`.
That is what makes it a translator gap rather than a bad parameter value.

**Cause, and it is a deliberate upstream design decision, not an oversight.** Agent Router's
Anthropic→OpenAI translator **passes the `thinking` field through verbatim**. From the merged
PR that added it, [theagentrouter/agent-router#2099](https://github.com/theagentrouter/agent-router/pull/2099)
(merged **2026-06-02**, shipped in **v0.7.0**), describing the request direction
`/v1/messages` → `/v1/chat/completions`:

> "Pass through thinking config (enabled/disabled/adaptive) to the backend"

That is correct for a vLLM- or SGLang-style backend that understands such a field. **It is
wrong for api.openai.com**, whose Chat Completions API has no `thinking` parameter at all —
its equivalent is `reasoning_effort` — so the request is rejected outright.

**Upstream issue status, checked 2026-09-05:**

| Issue | State | Relevance |
|:--|:--|:--|
| [#2098](https://github.com/theagentrouter/agent-router/issues/2098) — Translator: reasoning and image support for `/v1/messages` → `/v1/chat/completions` | **CLOSED** 2026-05-03, fixed by #2099 | this is what INTRODUCED the pass-through behaviour |
| [#2099](https://github.com/theagentrouter/agent-router/pull/2099) | **MERGED** 2026-06-02 | the PR whose description states the pass-through decision |
| [#2277](https://github.com/theagentrouter/agent-router/issues/2277) — translate reasoning config (`thinking`/`reasoning_effort`) to vLLM / OpenAI-compatible backends | **OPEN** since 2026-06-23, no assignee, no PR, no milestone | **closest match, but not the same case** — it is about the OpenAI→OpenAI passthrough translator and self-hosted vLLM, not Anthropic→api.openai.com |

**NO UPSTREAM ISSUE DESCRIBES OUR EXACT SYMPTOM.** Searched 2026-09-05 across all states for
`Unknown parameter`, `api.openai.com anthropic messages`, `thinking field backend openai
reject`, `anthropic thinking request translation openai` — **zero results**. So this is very
likely **unreported**, and filing it is a reasonable next step. If you file it, the one-call
repro above plus the #2099 quote is the whole report.

**Measured workaround.** `MAX_THINKING_TOKENS=0` stops the Claude CLI sending the field, and
the repo already documents that variable for Claude Code in
[`litellm/README.md`](litellm/README.md) § Use it from Claude Code:

```bash
cd agent-router/tests && MAX_THINKING_TOKENS=0 uv run run_all.py --only 5_claude_agent_sdk --model openai-gpt54-mini
```

**0/7 → 6/7.** The one that still fails is `05_subagent` — "the subagent ran but its answer
did not survive the join into the parent conversation" — which looks like `gpt-5.4-mini`
behaviour rather than a gateway fault and has **not** been investigated.
`07_thinking` PASSES under the workaround, and honestly: it reports that the route produces
no reasoning to carry (§6.8).

**The workaround is NOT wired in.** Folder 5 is left failing on Agent Router + `openai-gpt54-mini` so the
gap stays visible, per this repo's rule — *prove a gap, never shim it*. Wiring it in is a
one-line change to `agent-router/tests/5_claude_agent_sdk/common.py` if you decide the green row is
worth more than the visible gap.

**WHAT A FUTURE AGENT SHOULD DO, in order:**

1. **Check the versions** in §2 against what is running now. If the aigw image is newer,
   re-run the one-call repro above before reading any further — it may simply be fixed.
2. **Re-check #2277's state**, and search again for our symptom; someone may have filed it.
3. If still broken and still unreported, **file it** with the repro above.
4. Re-read the [release notes](https://aigateway.envoyproxy.io/release-notes/) for any
   mention of `thinking`, `reasoning_effort` or Anthropic→OpenAI translation.

### 5.3 Agent Router + `openai-*` breaks any client that sends `max_tokens` — OpenCode does

**Affects:** Agent Router 26000 + any `openai-*` alias + a client that sends `max_tokens` on
`/v1/chat/completions`. Today that is `tests/7_opencode_sdk`.
**Does NOT affect:** LiteLLM — the same folder is **green** there on the same alias.

**Symptom.** All five scenarios in folder 7 fail:

```
400 Unsupported parameter: 'max_tokens' is not supported with this model.
    Use 'max_completion_tokens' instead.
```

**Cause.** OpenAI's reasoning-model family (GPT-5.x, o1, o3, o4) **renamed the parameter**.
Two independent halves:

1. **OpenCode sends the old name.** Its bundled `@ai-sdk/openai-compatible` provider emits
   `max_tokens` for an OpenAI-compatible endpoint, and OpenCode cannot tell that the endpoint
   is really api.openai.com behind a proxy.
2. **Agent Router does not rewrite it.** It is a pass-through: OpenAI schema in, OpenAI schema out,
   no translation, so the body reaches OpenAI unchanged. **LiteLLM rewrites it and you never
   see the problem** — which is exactly why this only shows up on one of the two gateways.

**Upstream issue status, checked 2026-09-05 — it is OPEN and it is OpenCode's:**

| Issue | State | Note |
|:--|:--|:--|
| [anomalyco/opencode#40885](https://github.com/anomalyco/opencode/issues/40885) — "OpenAI-compatible GPT-5.x models still send `max_tokens` on AI SDK fallback path" | **OPEN** since 2026-08-06 | **the live one**, and "still" says earlier fixes missed this path |
| [anomalyco/opencode#25096](https://github.com/anomalyco/opencode/issues/25096) — openai-compatible adapter sends `max_tokens` to GPT-5/o-series | CLOSED 2026-04-30 | did not cover the fallback path |
| [anomalyco/opencode#5421](https://github.com/anomalyco/opencode/issues/5421) — `@ai-sdk/openai-compatible` max_tokens error for GPT 5.x | CLOSED 2025-12-12 | the original |
| [vercel/ai#11828](https://github.com/vercel/ai/issues/11828) | see issue | same class, AI SDK side |

Fixes proposed upstream: detect reasoning models by id prefix (`gpt-5*`, `o1*`, `o3*`, `o4*`)
and switch the parameter, or expose a per-provider `max_tokens_param` config knob. **Neither
has landed**, so there is nothing to configure in `7_opencode_sdk/common.py` today.

**Not worked around, deliberately.** Our own scripts WERE adapted — §6.5 made Agent Router's
`body_extras()` send `max_completion_tokens` for `openai-*` (in each folder's `settings.py`
since 2026-09-30), which is why folders 1 and 2 pass. **OpenCode is a third-party client and there is nothing on our side to change**,
and adapting the test would hide a limitation that a real user hits the moment they point an
agent at Agent Router with a hosted OpenAI model. *Prove a gap, never shim it.*

**WHAT A FUTURE AGENT SHOULD DO:**

1. **Re-check #40885.** If it closed, upgrade OpenCode and re-run
   `cd agent-router/tests && uv run run_all.py --only 7_opencode_sdk --model openai-gpt54-mini`.
2. **Check whether OpenCode gained a per-provider parameter knob** — if it did, set it in
   `agent-router/tests/7_opencode_sdk/common.py` § `config_for`, which is where the provider block
   is built.
3. **Or check whether Agent Router gained request body mutation** —
   [theagentrouter/agent-router#1985](https://github.com/theagentrouter/agent-router/issues/1985) ("Support
   JSON merging request body mutation … and dynamic value mutation", **OPEN** since
   2026-03-25) is the feature that would let the gateway rename the field itself. That would
   fix it for every client at once.

### 5.4 Unsloth returns a 500 on some vision calls — engine side, do not chase

`The model produced output that does not match the expected peg-gemma4 format`, from
`2_openai_client/03_multimodal.py`. Passed 3/3 on retry when it appeared on 2026-09-04, and
**did not reappear anywhere in the 2026-09-05 runs.** Re-run first; only investigate if it
repeats.

### 5.5 Some of Claude Code's levels are lost through LiteLLM — the route default now catches them

Found 2026-09-30 by a live session per agent, reading the level each prompt carries in
`lms log stream`. On `lms-qwen38-27b` through LiteLLM, Claude's side calls arrived at `medium` and its
conversation turns at `xhigh`, with `CLAUDE_CODE_EFFORT_LEVEL=medium` set. LiteLLM's
`/v1/messages` delivers the level only when the body carries `thinking: {type: adaptive}` next
to `output_config.effort`; `output_config.effort` alone is dropped, and a `thinking` budget is
mapped to a level of its own (`litellm/README.md` § Provider × route). Agent Router's `-anthropic`
alias does not translate and does not have it. **Nothing fails** — the turn is only slower, so
`run_all.py` stays green.

**The `xhigh` is gone since the same day.** Both Qwen routes store `reasoning_effort: medium`,
which LiteLLM applies when the caller's level is absent or dropped, and a level that does
arrive still wins. Re-run with live Claude sessions: at `medium` all 6
engine requests arrived at `medium`; at `--effort low`, 2 of 3 arrived at `low` and the first
at the default. **Still open:** one of Claude's request forms loses its level, and now gets
`medium` in place of what was asked. Next step: record that request's body, then decide on an
upstream report.

### 5.6 LMStudio puts Qwen 3.8's structured output in `reasoning_content` — engine side

Measured 2026-09-29 against LMStudio on 1234, **no gateway in the path**:

| Call to `qwen/qwen3.8-27b` | Result |
|:--|:--|
| `/v1/chat/completions` + `response_format: json_schema` | `content: ''`, the JSON in `reasoning_content` |
| `/v1/responses` + `text.format: json_schema` | the JSON in the `message` item |
| Unsloth's `unsloth/Qwen3.8-27B-GGUF`, chat + `json_schema` | the JSON in `content` — correct |

**Any caller asking `lms-qwen38-27b` for a JSON schema over chat completions gets empty
content, on either gateway** — the first row again through LiteLLM on `openai/`, 2026-09-30.
Do not shim it: use `unsloth-qwen38-27b`, or read `reasoning_content`.

Found through Codex: `6_codex_sdk/03_structured.py` failed 4 runs in 4 on LiteLLM
(`the reply carries no JSON object`) while the alias was on `lm_studio/`, which turns
`/v1/responses` into a chat call and so hits the first row. Agent Router forwards `/v1/responses` as
sent and hits the second. **Codex is no longer affected**: §6.12 moved the alias to `openai/`,
whose `/v1/responses` is native, and the scenario passed 2 runs in 2 on LiteLLM (2026-09-30).

### 5.7 Codex drops Agent Router's MCP tool list — GONE ON v1.3.0

**Fixed upstream, re-measured 2026-12-07.** Agent Router v1.3.0's `tools/list` result carries
`"ttlMs":0,"cacheScope":"public"`, and Codex 0.155.1 lists AND calls the tool through it:
`05_gateway_mcp.py --model unsloth-qwen4-35b` printed `tools listed … True` and `tool really
called: True`. Not re-run against a fake server, so which values Codex keeps now is unmeasured.
The record below is what the image before v1.3.0 did.

**Symptom.** `6_codex_sdk/05_gateway_mcp.py --model openrouter-gemma4-26b`: through LiteLLM
the model called the tool, through Agent Router it answered *"I cannot call the `bench_serial`
tool"* (one paid run each, 2026-10-07, $0.0015 for LiteLLM's). Folders 3, 4, 5 and 7 call
the same tool through the same Agent Router route.

**Cause, measured without a paid call.** With `AIGW_DEBUG=true`, the request Codex sent
after listing Agent Router's tools held **no `mcp__gateway` namespace at all**. The listing itself
worked — the server's marker was written. Agent Router's `tools/list` result carries two fields
LiteLLM's does not, `"ttlMs":0,"cacheScope":""`. A fake MCP server, Codex talking to it
directly with no gateway in the path:

| The fake server's `tools/list` result carries | Codex offers the tool |
|:--|:--|
| nothing extra | **yes** |
| `ttlMs: 0` | **yes** |
| `cacheScope: ""` | no |
| `ttlMs: 0, cacheScope: ""` — what Agent Router sends | no |
| `ttlMs: 0, cacheScope: "thisServer"` | no |
| `ttlMs: 0, cacheScope: "allServers"` | no |

**Not the cause:** the tool name. `bench-hardware__bench_serial`, with a `__` inside Codex's
own `mcp__<server>__` prefix, reached the model over stdio.

**So:** `agent-router/tests/6_codex_sdk/settings.py` asserts the call on no alias, and says why.
The Python, TypeScript and Claude SDK clients read the same list without complaint. **Do
not proxy the field away** — that is a shim. Re-check when Codex or the aigw image moves.

### 5.8 Agent Router cannot route a rerank to TEI — upstream, on both sides

**Still so on v1.3.0** (2026-12-07): `08_rerank.py` passed by proving the absence.

**Symptom.** `tei-bge-reranker-m3` answers on 24000 and does not exist on 26000.
`agent-router/tests/2_openai_client/08_rerank.py` passes by checking that absence, and its
`settings.py` declares `reranks: False`.

**The cause is measured, 2026-10-08, aigw `:latest`, TEI 1.9.4.** Three routes were tried
against the same TEI on 27001, and `agent-router/config/tei.yaml` keeps the record:

| Route | Result |
|:--|:--|
| `/cohere/v2/rerank` on a `Cohere`-schema backend, Cohere body | TEI's own **422** `missing field texts` — the path reached `/rerank`, the body is not TEI's |
| the same route, TEI's body (`texts`) | Agent Router **500** `failed to unmarshal body: Mismatch type cohere.RerankV2Response with value array` |
| a plain `HTTPRoute` `/tei/rerank`, then the same on a second listener | **404** `unsupported path` from the AI filter, which covers every listener. A second Gateway: `multiple gateways are not supported` |

The translator, `internal/translator/cohere_rerank_v2.go`, passes the request through and
decodes every reply into Cohere's object. TEI replies with a bare array. **Neither side is
wrong by its own spec**, so nothing here is a gateway bug to fix.

**Not a fix: a Lua or ExtProc filter that rewrites `documents` and `texts`.** That is a shim,
and this repo proves a gap rather than faking past it.

**What would close it:** TEI serving a Cohere-shaped rerank —
huggingface/text-embeddings-inference#683, open, PR #797 open, milestone v1.10.0. **To
re-check**, upgrade TEI, put the rule and the `Cohere` backend from `agent-router/config/tei.yaml`'s
comment back, and call `/cohere/v2/rerank`. If it answers, flip `reranks` in Agent Router's
`settings.py` and `08_rerank.py` will check the ranking instead.

---

### 5.9 OpenCode 2.3.1 broke folder 7 — on both gateways, client side

**Symptom.** Every scenario in `7_opencode_sdk` fails in under a second, on both gateways:
`HTTPStatusError: Client error '405 Method Not Allowed' for url 'http://127.0.0.1:<port>/session'`
(2026-12-07, `unsloth-qwen4-35b`; `03_agent.py` fails as `JSONDecodeError` on the same reply).

**Cause.** The `405` comes from OpenCode's OWN local server — the port `common.py` starts it on —
before any request reaches a gateway. The `opencode` binary updated itself to **2.3.1** on
2026-11-18, and the folder was last green before that. The HTTP routes `common.py` calls changed;
which ones, and to what, is not measured.

**WHAT A FUTURE AGENT SHOULD DO.** Read the 2.3.x server API, move `common.py` to it in BOTH
`tests/7_opencode_sdk/` (the file is byte-identical), then run the folder on both ports. Do not
pin an old `opencode` binary: it updates itself.

## 6. FIXED — what was wrong, and how

### 6.1 LiteLLM dropped reasoning on `/v1/messages` — and NOT because of the issues that closed

**The fix is one line** in `litellm/config/settings.yaml`, carrying the full four-field
header:

```yaml
use_chat_completions_url_for_anthropic_messages: true
```

**Cause.** `/v1/messages` picks its upstream path by **provider**, from one frozen set in
`llms/anthropic/experimental_pass_through/messages/handler.py`:

```python
_RESPONSES_API_PROVIDERS: Final = frozenset({"openai"})
```

A provider in that set is bridged through the **Responses API**, and that bridge does not
carry `reasoning_content`. Our aliases split exactly on that line — `lms-*` is `lm_studio/`
and was never affected; `ollama-*`, `unsloth-*` and `openai-*` are `openai/` and were. That
is why it looked engine-specific for a month.

**Measurements**, LiteLLM 1.99.1, `unsloth-gemma4-e4b`:

| Path | Before | After |
|:--|:--|:--|
| `/v1/chat/completions` | 5/5 carried `reasoning_content`, 985–1701 chars | unchanged |
| `/v1/messages`, non-streaming | **0/5** | **4/5** |
| `/v1/messages`, streaming — what the SDK uses | **0/5** | **6/6** |
| `07_thinking.py` through the real SDK | failed | **3/3 PASS** |

**THE TWO CLOSED ISSUES ARE NOT THE CURE.**
[#29518](https://github.com/BerriAI/litellm/issues/29518) closed 2026-07-29 and
[#27946](https://github.com/BerriAI/litellm/issues/27946) closed 2026-08-24 — both **before**
this was measured. #29518's fix already shipped in 1.95.0, where the bug still reproduced
0/5. The adapter's `reasoning_content` fallback was proven **correct in isolation** first,
which is how the search narrowed from translation to routing.

**Tried and rejected:** the image upgrade on its own (0/5), and
`model_info.supports_reasoning: true` (0/3).

**Guard.** `5_claude_agent_sdk/common.py` now declares a flat `THINKING_REACHES_CLIENT = True`
on both gateways — the per-engine table is gone, it was a symptom. Delete the config line and
the `ollama` and `unsloth` rows go red on the next run.

### 6.2 `6_codex_sdk/03_structured` was flaky

The local engines do not enforce `text.format` on `/v1/responses`, so the model's decoration
varies run to run: a bare object, a ```` ```json ```` fence, or a sentence first. A
fence-only strip was **intermittent** — it passed 6 runs out of 6 by hand and still failed
inside the matrix.

**Fix.** `03_structured.py` now **searches the reply for its first JSON object** instead of
requiring the reply to be one. Nine reply shapes were unit-tested, including the two that
must still fail: prose-only and empty. A gateway that drops `output_schema` returns a
sentence with no object, and that still fails — so the scenario still proves what it exists
to prove.

### 6.3 "gpt-5.4-mini has no vision" was FALSE, and it made the openai engine untestable

`tests/gateway.py` mapped `"openai": None` on that belief. The `None` made the module raise
**at import time**, so every folder died in 0.0 s and the engine could not be tested at all.

**`gpt-5.4-mini` has vision.** `03_multimodal.py` passes against it 4/4 — and that scenario
sends a real base64 PNG of a red circle and requires both `"red"` and a round-shape word
back, so a model ignoring the image cannot pass it.

**Fix.** `"openai": "openai-gpt54-mini"` in both `gateway.py` files, and the now-dead `is None`
branch deleted.

### 6.4 `--model` was ignored on any engine whose default alias was `None`

The error message told you to "pass `--model openai-gpt54-mini` explicitly" — but `gateway.py`
resolves the alias at **import** time, before any scenario's argparse runs, so the `--model`
it recommended had already been ignored. The message contradicted itself.

**Fix, two parts.** `tests/run_all.py` now exports `AI_GATEWAY_TEST_MODEL` into the child
environment whenever `--model` is given — that is the one hook `gateway.py` reads first, so
`--model` now works exactly as documented. And the error message names both forms honestly,
including the env var needed when running a single scenario directly.

### 6.5 Agent Router + `openai-gpt54-mini` returned 400 on every call — parameter naming

```
400 Unsupported parameter: 'max_tokens' is not supported with this model.
    Use 'max_completion_tokens' instead.
```

OpenAI's newer models reject `max_tokens`. **LiteLLM renames it upstream and you never see
this; Agent Router is a pass-through and does not** — so the caller must send what the upstream
actually accepts. That is a real difference in the calling contract, not a bug in either
gateway.

**Fix.** `agent-router/tests/gateway.py` builds `BODY_EXTRAS` from the alias —
`max_completion_tokens` for `openai-*`, `max_tokens` otherwise — and
`04_gateway_contract.py` gains a `ceiling()` helper that reads the key out of
`gateway.body_extras` rather than hardcoding a name. **No scenario branches on the gateway's
name**; the difference stays in the declared contract, as the repo's rules require.
Regression-checked on `unsloth-gemma4-e4b`: 4/4 on both gateways afterwards.

### 6.6 `GATEWAY_DISCOVERY` set + a PAID engine crash-looped LiteLLM

> **OBSOLETE since 2026-09-06 — auto-discovery was removed entirely.** The service, the module,
> the variable and the generated files are gone, so neither this bug nor its fix can recur. The
> record stays because the *shape* of the failure is still worth knowing: compose built a
> filename from a variable, and the thing that was supposed to create that file declined. Any
> future generated config would have the same trap. Root `README.md` § What was removed has the
> reasoning for the removal.

**Symptom.** With `GATEWAY_DISCOVERY=true` — the value in this repo's `.env` — and
`GATEWAY_ENGINE=openrouter` or `openai`, LiteLLM never came up. Every suite then failed in
0.0 s with "the gateway is not answering", which reads as a dead proxy rather than a config
problem.

```
ai-gateway-discover-1   Exited (2)
litellm-1  | Exception: Config file not found: /app/config/discovered-openrouter.yaml
```

**Cause.** Discovery refuses paid engines by name — money is never discovered, and that part
was right. But it refused by **exiting 2**, so the file was never written, while `compose.yml`
had already built `--config .../discovered-<engine>.yaml` from
`${GATEWAY_DISCOVERY:+discovered-}`, which only reacts to the variable being non-empty. The
proxy was pointed at a file that was deliberately not created.

**Fix.** `discover/gateway_discovery.py` gains a `PAID_ENGINES` tuple and a
`render_passthrough()`. A paid engine is now a **no-op, not an error**: nothing is
enumerated, and a pass-through `discovered-<engine>.yaml` is written that includes
`settings.yaml` and the hand-written `<engine>.yaml` and adds no models. Discovery decides
WHAT is served, never WHETHER the gateway runs.

**Verified 2026-09-05, with `GATEWAY_DISCOVERY=true` throughout:**

| Check | Result |
|:--|:--|
| `openrouter` — `discover` exit code | **0** (was 2) |
| `openrouter` — aliases served | `openrouter-gemma4-26b`, `openrouter-gemma4-26b-free` |
| `openrouter` — real call, `1_http_client` | **PASS** |
| `openai` — `discover` exit code | **0** |
| `openai` — aliases served | `openai-gpt54-mini`, `openai-embed3-small` |
| `openai` — real call, `1_http_client` | **PASS** |
| `unsloth` — regression, discovery still ADDS | 24 discovered aliases, all 3 hand-written kept |

The master key still resolves on the pass-through, which proves `settings.yaml` is loaded —
the failure mode the repo warns about when an included file carries its own `include:`.

### 6.7 Codex could not use `openrouter-gemma4-26b` on LiteLLM — our own pin, not OpenRouter

**Symptom.** All four `6_codex_sdk` scenarios failed in about a second with
`429 Too Many Requests`, on LiteLLM only. Agent Router was green with the same alias.

**THE SYMPTOM LIES.** The 429 came from LiteLLM's own router, not OpenRouter:
`No deployments available for selected model ... cooldown_list=[...]`. The FIRST call had
failed with a 404, which put the deployment into cooldown, and every call for the next few
seconds then reported a rate limit that did not exist. **Read the first failure, never the
repeat.**

**The real error**, from `https://openrouter.ai/api/v1/responses`:

```
404 No endpoints found that can handle the requested parameters
    routing_funnel: Initial Endpoints 9 -> Filter by Tool Compatibility 7
    failed_routing_step: "Filter by Parameters"
```

**Cause, isolated by calling OpenRouter directly** (2026-09-05, `google/gemma-4-26b-a4b-it`):

| Request | Result |
|:--|:--|
| plain | 200 |
| `tools` | 200 |
| `tools` + `provider.require_parameters` | 200 |
| `tools` + `parallel_tool_calls` | 200 |
| `tools` + `parallel_tool_calls` + `require_parameters` | **404** |

Codex sends `parallel_tool_calls` on every call; **no** OpenRouter provider for these weights
supports it; and **our own** `require_parameters: true` turns "cannot honour it" into a hard
refusal instead of dropping it. Agent Router was unaffected because it has no `extra_body`, so it
never sends the pin — the one time that documented gap helped.

**Fix.** `additional_drop_params: ["parallel_tool_calls"]` on the `openrouter-gemma4-26b` deployment
in `config/openrouter.yaml`, carrying the four-field header. It is **per-alias, not global**,
and it **keeps the pin** — the pin is what stops a provider returning tool calls as raw text,
and dropping one unsupported parameter is much the smaller price. `6_codex_sdk` went 0/4 → 4/4.

### 6.8 `07_thinking` called "the model does not reason" a gateway bug

`THINKING_REACHES_CLIENT` was a flat declaration, so the scenario could not tell a gateway
that **lost** the reasoning from a model that **never produced any**. `openrouter-gemma4-26b` is the
second — 0 characters of `reasoning_content` on `/v1/chat/completions` too — and the row went
red as though the gateway had dropped something.

**Fix.** `07_thinking.py` now measures its own baseline first: it asks the OpenAI route what
that route produces, and only then asserts. If the baseline is 0 there is nothing to carry
and nothing to assert; if it is non-zero, the assertion runs and its failure message names
the config flag from §6.1. **No table, no per-engine list** — the test calibrates itself, so
a new alias needs no declaration. The file stays byte-identical across both projects.

Verified 2026-09-05: `openrouter-gemma4-26b` PASS with "this route produces no reasoning at all",
`unsloth-gemma4-e4b` still PASS with the assertion live, folder 5 green on both.

### 6.9 Agent Router served no `-anthropic` alias for either paid engine

**Symptom.** `tests/5_claude_agent_sdk` exited immediately on Agent Router for both paid engines:
`'openrouter-gemma4-26b-anthropic' is not among the aliases this gateway serves.` The folder
resolves `<alias>-anthropic` at runtime and refuses to run without one — by design, because
on the three local engines a missing route means an unfinished config file.

**Cause.** The `-anthropic` pass-through aliases had only ever been written for the three
LOCAL engines. Nobody had checked whether the paid ones could have them.

**They can, and the two needed OPPOSITE shapes** — which is the part worth remembering:

| Alias | Backend schema | Why |
|:--|:--|:--|
| `openrouter-gemma4-26b-anthropic` | **`Anthropic`** — a second `AIServiceBackend`, `prefix: /api/v1` | **OpenRouter serves the Anthropic Messages API natively** at `POST /api/v1/messages`, which it calls the "Anthropic skin". Nothing is translated, exactly like the local engines |
| `openai-gpt54-mini-anthropic` | **`OpenAI`** — the existing backend, no new one | **api.openai.com serves no Anthropic route at all**, so translation is the only option. The route takes Anthropic in (the input schema comes from the PATH) and Agent Router translates onto the OpenAI schema |

**Proof the OpenRouter one really is a pass-through**: the reply carries OpenRouter's own
Anthropic response shape, which Agent Router could not have assembled —
`{"id":"gen-1788565552-…","usage":{"output_tokens_details":{"thinking_tokens":0}}}`.

**A trap that cost a 401 in testing.** OpenRouter's `BackendSecurityPolicy` targets
`AIServiceBackend` by name, so the NEW backend had to be added to `targetRefs`. Miss it and
the `-anthropic` alias gets 401 while the plain alias beside it works — which reads as a
broken alias, not a missing target. There is now a comment in the file saying so.

**Result.** **Agent Router + OpenRouter went from 6/7 to 7/7.** Agent Router + OpenAI resolves the alias
and then hits §5.2, which is a different, upstream problem.

**Sources for the two facts that made this possible** (found by web search 2026-09-05, after
a month of assuming paid engines simply could not have these aliases):

- OpenRouter's Anthropic endpoint —
  <https://openrouter.ai/docs/api/api-reference/anthropic-messages/create-messages>
- Agent Router's Anthropic→OpenAI translation, shipped in v0.7.0 —
  <https://aigateway.envoyproxy.io/release-notes/>

---

### 6.10 One merged `AIGatewayRoute` crash-looped Agent Router — the rule cap is 16

**Symptom.** `agent-router/config/all.yaml`, built by merging the five engine files into a single
`AIGatewayRoute` with all 20 alias rules, never served anything. The container reported `Up`
and restarted in a loop; `26000/v1/models` returned nothing at all.

```
exiting on provider runner error: failed to load resources from file
  .../envoy-ai-gateway-resources/config.yaml: local validation error:
  HTTPRoute.gateway.networking.k8s.io "aigw-run" is invalid:
  [spec.rules: Too many: 21: must have at most 16 items, ...]
```

**Cause.** An `AIGatewayRoute` is translated into a Gateway API `HTTPRoute`, and
`HTTPRoute.spec.rules` is capped at **16 items by the CRD itself**. aigw adds one rule of its
own, so **one route carries at most 15 aliases**. 20 aliases became 21 rules. Nothing in the
AIGatewayRoute schema mentions this — the limit only appears when the translated resource is
validated, which is after the config parses cleanly.

**Fix.** Five routes instead of one: `aigw-run-lms`, `aigw-run-unsloth`, `aigw-run-ollama`,
`aigw-run-openrouter`, `aigw-run-openai`, all attached to the same `Gateway` through
`parentRefs`. Several `HTTPRoute`s on one `Gateway` is ordinary Gateway API; every match here
is an exact `x-ai-eg-model` value and all 20 are distinct, so nothing is ambiguous. Each
engine's route is carried into `all.yaml` whole, with only `metadata.name` changed — which also
keeps the file diffable against the five it came from.

**Verified 2026-09-06:**

| Check | Result |
|:--|:--|
| `26000/v1/models` on `all.yaml` | **20 aliases**, all five engines |
| `lms-gemma4-e4b` completion on 26000 | **PASS** — `OK26000`, `finish_reason: stop` |
| `ollama-gemma4-e4b` on the SAME gateway | **HTTP 200** — a second engine through one config |
| `24000/v1/models` on LiteLLM's `all.yaml` | **13 aliases**, all five engines |
| `lms-gemma4-e4b` then `ollama-gemma4-e4b` on 24000 | **PASS** both |
| isolation: `GATEWAY_ENGINE=unsloth` | 5 aliases on 26000, 3 on 24000 |
| isolation: `lms-gemma4-e4b` under `unsloth` | **404** on 26000, **400** on 24000 |

**Watch the ceiling per route, not per file.** Five engines at 15 aliases each is fine; one
engine at 16 is not. `agent-router/config/<engine>.yaml` has 5 rules at most today, so only `all.yaml`
was ever near it.

### 6.11 Codex rejected every MCP call in a headless run — one per-server key

**Moved from §5.1 on 2026-09-21.** Upstream
[openai/codex#24135](https://github.com/openai/codex/issues/24135) is **still OPEN** — it asks
for a CLI flag — so this is a fix for us, not a fix upstream.

**Symptom, 2026-09-04, codex 0.147.0.** A frontier model called the MCP tool correctly through
the gateway and Codex answered *"This action was rejected due to unacceptable risk."* Nobody
is there to approve a call in a headless run.

**What did NOT work**, all silently ignored: `approval_policy="never"`,
`tools_require_approval`, `trusted_mcp_servers`, a per-server `approval_policy`.

**The fix** is a key on the MCP server itself, set by `04_mcp.py` in both projects:

```toml
[mcp_servers.hardware]
default_tools_approval_mode = "approve"   # auto | prompt | writes | approve
```

A single tool can carry the same thing: `mcp_servers.<name>.tools.<tool>.approval_mode`.
It covers that server's tools only; the sandbox and `deny_all` still hold for everything else.

**Measured 2026-09-23 with `04_mcp.py` itself, on BOTH gateways** — codex **0.155.1**,
`openrouter-gemma4-26b`, approval policy `never` (the SDK's `deny_all`), read-only sandbox, an empty
`CODEX_HOME`:

```text
items=userMessage,mcpToolCall,agentMessage   status=completed
mcpToolCall: server=hardware tool=bench_serial arguments={"appliance":"atlas"} error=null
tool really called: True        <- the SERVER's marker file, not the answer
PASS  envoy       2.8s          PASS  litellm     2.4s
```

So LiteLLM passes Codex's `namespace` tools through `/v1/responses` to OpenRouter intact.

**Guarded by** `04_mcp.py`, which now ASSERTS the call on `openrouter-gemma4-26b` (`CALLS_THE_TOOL`).
Delete the key and that run goes red — but it is a paid run, so `run_all.py` on a free alias
does not prove the key is still there.

**NOT measured, because it bills a real account:** the same run on 0.155.1 *without* the key,
so the version and the key are not separated. Upstream
[openai/codex#29857](https://github.com/openai/codex/issues/29857) reports that `codex exec`
ignores this key — the SDK drives the app-server, not `codex exec`, and there it works.

**It does not make a LOCAL alias call the tool.** That is §5.1, a different bug in the same
scenario.

### 6.12 LiteLLM dropped Qwen's thinking level — and the fix broke Codex until the provider moved

**Symptom, 2026-09-30.** Every caller's `reasoning_effort` vanished on `lms-qwen38-27b` and
`unsloth-qwen38-27b`, and Qwen ran its default, `xhigh` — one agent step took 693 s. Qwen writes
the level into its system prompt, so the prompt size shows it: 62 tokens at `xhigh`, 24 at
`medium`, and 62 / 62 through LiteLLM.

**Fix 1:** `allowed_openai_params: ["reasoning_effort"]` on both routes — `drop_params` had
removed the field. Guarded by `2_openai_client/05_reasoning_effort.py`, red before, green after.

**Fix 1 broke Codex on `lms-qwen38-27b`**, found by a live Codex session: `400 'reasoning_effort'
must be a string` in 0.5 s. Codex sends `reasoning: {effort, summary}`; `lm_studio/` has no
native Responses config, so LiteLLM makes the call a chat call and, because `summary` is set,
passes the whole object. `unsloth-qwen38-27b` was already on `openai/` and passed.

**Fix 2:** `lms-qwen38-27b` moved to `openai/` against the same LMStudio, so `/v1/responses`
reaches LMStudio's own Responses route, which takes the object and applies the level (54 / 12
tokens). The whole LiteLLM suite passed 7/7 on it at `medium`, and Codex now also reports its
cached tokens (80% over a session, against 0 before).

**Tried and rejected:** a second deployment for `/v1/responses` only. LiteLLM's router does not
pick a deployment by `model_info.supported_endpoints`, so it would load-balance Codex onto the
broken one at random.

### 6.13 OpenCode waited forever for an approval nobody could give

**Symptom, 2026-10-02.** `7_opencode_sdk/run_benchmark.py` on `lms-gemma-4-31b` through Agent Router
sat for 25 minutes after its second request. LMStudio had answered; OpenCode never sent the
next one. Its own API said why: the session was `busy` on a `read` of **`/order.json`** — the
disk root, not the working directory — and `GET /permission` held one pending
`external_directory` request. Its default is `ask`, and a headless run has nobody to answer, so
the run would have ended only at the 3600 s request timeout. The same model, the same client,
through LiteLLM a minute earlier, used the relative path and passed.

**Fix:** `"external_directory": "deny"` beside `bash` and `edit` in `common.py`'s `permission`,
both projects. Denied, `read` returns an error the model can recover from; the re-run passed in
77 s. The scenarios get it too, because they build the same config.

## 7. How config fixes are kept straight

Added 2026-09-05, after a global flag was set for one client with no record of who it was
for. Three parts; the rule is in
[`.claude/rules/05-implement.md`](.claude/rules/05-implement.md) § Settings that exist for
one client.

1. **Every non-obvious setting carries a four-field header** — `WHY`, `SCOPE`,
   `GLOBAL BECAUSE`, `PROVEN` / **`GUARDED BY`**. `GUARDED BY` names the test that goes red
   if the line is deleted, and it is not optional.
2. **[`litellm/README.md`](litellm/README.md) § Provider × route is the memory** — one small
   table, provider against route, plus a *tried and rejected* list.
3. **Never revert a fix to make another client pass.** Measure both directions, record both,
   keep both assertions. If a client genuinely needs the opposite, give it its own alias with
   `model_info.supported_endpoints: ["/v1/messages"]` — that lever *is* per-alias, and it is
   the same shape as Agent Router's `<alias>-anthropic` aliases.

The caller-facing answer stays in one place: the alias table in [`README.md`](README.md)
§ The aliases carries **Provider** and **Gateways** columns, so "what do I call, where, and
on whose bill" is one table.

---

## 8. What is left to do

1. **`openai-embed3-small` and the embedding routes** are untested everywhere. No folder covers
   embeddings.
2. **Re-check openai/codex#19871 and #26234** whenever folder 6 comes up — §5.1. The
   approval bug, #24135, is worked around — §6.11.
3. **Assert the Codex MCP call on `unsloth-qwen4-35b`** — §5.1. Unsloth 2026.11.13 understands
   the `namespace` shape. The user's choice (2026-12-07): wait until that alias is tracked on BOTH
   gateways, then run `04_mcp.py` and `05_gateway_mcp.py` on it on both ports and add it to
   `CALLS_THE_TOOL` and `GATEWAY_MCP_CALLS_THE_TOOL`. Not on `unsloth-gemma4-*`: that run would
   swap out the model Unsloth holds. §5.7 needs no report: v1.3.0 fixed it.
4. **Decide whether §5.2 and §5.3 matter to you.** Both are Agent Router + hosted OpenAI, both are
   upstream, and both have a clear next action written into their entries. If Agent Router plus a
   hosted OpenAI model is a real use case for you, §5.2 is worth filing upstream — it looks
   unreported.
5. **File §5.2 upstream** if it is still unreported. The one-call reproduction and the #2099
   quote are the whole bug report.

---

## 9. How to run things

```bash
cd <gateway>/tests && uv run run_all.py          # all seven folders
uv run run_all.py --only 5_claude_agent_sdk      # one folder
uv run run_all.py --model openai-gpt54-mini            # every folder, one alias — now works
cd <gateway>/tests/<folder> && uv run run_all.py # the folder's own scenarios
AI_GATEWAY_MODEL=openai-gpt54-mini uv run 01_simple_call.py        # ONE scenario, non-default alias
cd <gateway>/tests/<folder> && uv run run_benchmark.py --aliases lms-gemma4-26b --no-write  # cache + speed
```

- **Podman, not Docker.** Each runtime keeps its own volumes and containers. Docker's daemon
  was not even running on 2026-09-05.
- **No `uv sync` step.** `uv run --directory` builds whichever venv is missing.
- Health: LiteLLM `24000/health/readiness`, Agent Router **`26000/v1/models`** — never
  `26064/health`, which goes green before the data plane accepts a connection.

---

## 10. House rules the next agent should keep

- **NEVER RUN TWO ENGINE-SWITCHING JOBS AT ONCE, and check for leftovers before starting
  one.** Both projects share one pair of `.env` files and one pair of containers. Two matrix
  runs overlapping produced a page of convincing nonsense — `Invalid model name passed in
  model=lms-gemma4-e4b` while the gateway was on ollama, `No matching route found`,
  `ollama-gemma4-e4b-anthropic may not exist`. **None of it was real.** Run
  `pgrep -fl 'matrix|run_all'` first. A background job survives the session that started it,
  and a still-live session will relaunch it.
- **`podman compose up -d` does NOT reload `config/settings.yaml`.** It is a bind mount, so
  an unchanged compose spec leaves the old process running with the old config. A config fix
  measured 0/5 against a container that had never restarted and was nearly written off.
  **Use `podman compose restart litellm` after a config edit**, and check the container's
  uptime before believing a result.
- **A failure in 0.0 s is an import error, not a test result.** Read the captured output
  before drawing any conclusion from a red row — §6.3 and §6.4 both hid behind one.
- **Assert that the feature was USED, not that the answer is right.** A 26B model answered
  `SN-4417-QX` correctly having read it out of the MCP server's own source with a shell
  command. The marker files caught it; an answer check would have passed.
- **Do not add a SKIP for something flaky. Fix the flake** — §6.2 is the worked example.
- **Assert on values, never on wording.** `Transcript.says()` strips commas and Markdown bold.
- **Isolate from ambient config.** `setting_sources=[]` for the Claude SDK; an EMPTY
  `CODEX_HOME` for Codex, plus `features.plugins=false`. `mcp_servers={}` plus `plugins={}` was
  the Codex guard until 2026-09-23 and had stopped working: `~/.codex/config.toml` handed the
  model **~108 tools** and ran its hooks inside every test. The fresh home cuts it to **13**.
- **Every dependency floor is the version that was proven**, not a historical minimum.
- **`podman compose restart` does NOT clear a container's log.** Use `--since`.

---

## 11. State to restore when you finish

Both projects on **`GATEWAY_ENGINE=unsloth`**, both gateways healthy — **restored and verified
2026-09-06**. Also:

- **LiteLLM now serves 3 aliases on `unsloth`, not ~15.** It ran `discovered-unsloth.yaml`
  until 2026-09-06; auto-discovery was removed, so the hand-written `unsloth.yaml` is the whole
  list. Set `GATEWAY_ENGINE=all` in `litellm/.env` for all 13, and in `agent-router/.env` for all 20.
  **`all` is the new default**, but an explicit `unsloth` in each `.env` still wins.

- `litellm/.env` carries a **`GATEWAY_DISCOVERY=true`** line that is now **inert** — compose
  stopped reading it on 2026-09-06 when auto-discovery was removed. Delete the line.
- `agent-router/.env` must keep **`AIGW_DEBUG=false`**. `true` dumps every prompt and reply.
- A pre-upgrade database dump sits in this session's scratchpad as
  `litellm-before-upgrade.sql` (170 MB). Only needed if the 1.99.1 upgrade has to be rolled
  back, and that upgrade applied no migrations.
- **Nothing has been committed.** `git status` shows the whole rebuild as uncommitted work.
