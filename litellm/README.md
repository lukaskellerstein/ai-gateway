# litellm — the primary gateway, on port 24000

A standalone compose project. Run it from **this** directory; nothing above it is read, and
nothing here reads `../agent-router`.

```bash
cp .env.example .env      # the default serves EVERY engine at once
podman compose up -d      # first boot takes ~60 s: LiteLLM runs schema migrations

curl -fsS http://localhost:24000/health/readiness   # -> {"status":"healthy","db":"connected"}
```

`podman compose` works identically — the two are drop-in replacements here.

**This is the gateway your projects should call.** It is the only one with virtual keys, spend
logs, budget ceilings, `/v1/messages` and an admin UI. The alias names are shared with
`../agent-router`; the table of what they point at is in [`../README.md`](../README.md).

Two services: `postgres` (keys, spend, ceilings — no published port) and `litellm` itself.

> **Do not rename this compose project.** `name: ai-gateway` in `compose.yml` is what keeps it
> attached to the `ai-gateway_postgres_data` volume. Change the word and compose creates a new
> empty one, LiteLLM migrates a fresh schema, and every virtual key ever issued stops working.
> Nothing errors — it just comes up empty.

## Call it

Any OpenAI-compatible client works. Point `base_url` at `http://localhost:24000/v1`.

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:24000/v1", api_key="sk-litellm-master")

r = client.chat.completions.create(
    model="lms-gemma4-e4b",                                    # an alias, not a model id
    messages=[{"role": "user", "content": "hi"}],
)
print(r.choices[0].message.content)
```

| Method | Path | Auth | What |
|:--|:--|:--|:--|
| `POST` | `/v1/chat/completions` | any key | the OpenAI route |
| `POST` | `/v1/messages` | any key | the Anthropic route — what Claude Code drives |
| `POST` | `/v1/embeddings` | any key | the running engine's `*-embed` alias |
| `POST` | `/rerank` `/v1/rerank` `/v2/rerank` | any key | Cohere-shaped rerank on `tei-bge-reranker-m3`. **Agent Router has no equivalent** — `../agent-router/config/tei.yaml`. `top_n` is ignored |
| `POST` | `/v1/decisions` | any key | one probability per question about one input. **Hosted providers only** — a local alias gets `Unknown Decisions provider`. `openai-gpt6-luna` answered, 2026-12-07; `tests/2_openai_client/run_decisions.py` makes that one paid call |
| `POST` | `/mcp` | any key, as `x-litellm-api-key` | the MCP servers behind the gateway ([below](#mcp-servers-behind-the-gateway)) |
| `GET` | `/health/readiness` | none | `{"status":"healthy","db":"connected"}` — **the probe to use** |
| `GET` | `/health/liveliness` | none | `"I'm alive!"` — the process is up, nothing more |
| `GET` | `/health` | master key | live per-model check; costs one call to each provider |
| `GET` | `/model/info` | master key | which aliases are actually registered |
| `POST` | `/key/generate` | master key | mint a capped key ([below](#budget-capped-keys)) |
| `GET` | `/key/info` | the key itself | its models, ceiling, spend and expiry |
| `GET` | `/spend/logs` | master key | every request, with `model`, `spend` and `api_base` |
| — | `/ui` | master key | admin UI; the Logs tab carries prompt and response |

## Budget-capped keys

The master key mints other keys and **has no ceiling of its own**, so it is not what a
project should hold. Issue a capped, expiring key instead, and check it with
`curl -H "Authorization: Bearer $KEY" http://localhost:24000/key/info`.

```bash
curl -X POST http://localhost:24000/key/generate \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"models":["lms-gemma4-e4b","lms-nomic-embed"],"max_budget":0.50,"duration":"24h"}'
```

Local routes are **shadow-priced**: free on your machine, but carrying a cloud twin's rate so
spend accrues and a ceiling can actually trip. That figure is "what this workload would cost in
the cloud", not money anyone was billed — anything summing `/spend/logs` has to say which of
the two it reports. Setting both `*_cost_per_token` values to `0` turns it off, at the cost of
ceilings no longer applying locally.

**This is the one feature no other gateway here has.** `../agent-router` checks no caller key at all,
and its budget equivalent — `QuotaPolicy` and token rate limiting — needs Redis and a full
Envoy Gateway install, which is the Kubernetes path this repo does not take.

## Use it from Claude Code

Claude Code speaks the Anthropic Messages API and nothing else. LiteLLM exposes
`/v1/messages` and translates it to whatever the alias points at, so Claude Code can drive
any model here and never learns it is not talking to Anthropic. **This is the simpler of the
two paths** — `../agent-router` serves `/anthropic/v1/messages`, but only on a separate
`<alias>-anthropic` pass-through route, for the reason its README gives.

| Variable | Value | Why |
|:--|:--|:--|
| `ANTHROPIC_BASE_URL` | `http://localhost:24000` | **No `/v1` suffix** — Claude Code appends `/v1/messages` itself |
| `ANTHROPIC_AUTH_TOKEN` | a gateway key | sent as `Authorization: Bearer` |
| `ANTHROPIC_API_KEY` | the same value | sent as `x-api-key`. Set both; which one is used has moved between versions |
| `ANTHROPIC_DEFAULT_SONNET_MODEL` | an alias | what `/model sonnet` resolves to |
| `ANTHROPIC_DEFAULT_OPUS_MODEL` | an alias | what `/model opus` resolves to |
| `ANTHROPIC_DEFAULT_HAIKU_MODEL` | an alias | background work — titles, summaries, suggestions |
| `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS` | `1` | beta headers a non-Anthropic backend does not implement |
| `API_TIMEOUT_MS` | `3600000` | the default expires while a local model is still reading the prompt |
| `CLAUDE_CODE_MAX_CONTEXT_TOKENS` | the alias's `Input` figure | without it Claude Code assumes 200000 for every alias |
| `CLAUDE_CODE_TOTAL_TOKENS_REMINDER` | `off` | it rewrites the system prompt after every tool result — trap 4 |
| `CLAUDE_CODE_ATTRIBUTION_HEADER` | `0` | a per-conversation line at the very top of the system prompt — trap 4 |

```bash
ANTHROPIC_BASE_URL="http://localhost:24000" \
ANTHROPIC_API_KEY="$AI_GATEWAY_KEY" \
ANTHROPIC_AUTH_TOKEN="$AI_GATEWAY_KEY" \
ANTHROPIC_DEFAULT_SONNET_MODEL="lms-gemma4-e4b" \
ANTHROPIC_DEFAULT_OPUS_MODEL="lms-gemma4-e4b" \
ANTHROPIC_DEFAULT_HAIKU_MODEL="lms-gemma4-e4b" \
CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 \
API_TIMEOUT_MS=3600000 \
CLAUDE_CODE_MAX_CONTEXT_TOKENS=122880 \
CLAUDE_CODE_TOTAL_TOKENS_REMINDER=off \
CLAUDE_CODE_ATTRIBUTION_HEADER=0 \
claude
```

The same keys go in a `.claude/settings.json` `env` block if you want them to persist. Two
warnings about that file: **never commit a gateway key into it**, and an `env` block there
silently overrides anything you set on the command line.

Four traps, in the order people hit them:

1. **Set all three model variables.** Leave one unset and Claude Code sends a real Claude
   model id, which this gateway has never heard of:
   `Invalid model name passed in model=claude-...`. It looks like a broken proxy and is just
   an unmapped slot.
2. **Raise both timeouts, or neither matters.** Prompt processing measures ~100 tok/s here
   (17.6k tokens in 173 s), and Claude Code re-sends its system prompt and every tool schema
   each turn — so a real agent turn needs **5–15 minutes before the first token**. The
   gateway already carries `timeout: 3600` on every local route; if the client hangs up
   first, that patience is wasted.
3. **Never pick the `[1m]` variant in `/model`.** It forces a 1.0M window unconditionally and
   ignores `CLAUDE_CODE_MAX_CONTEXT_TOKENS`, so auto-compact never fires in time.
4. **Turn off the two things that rewrite the prompt, or a local engine's cache cannot help.**
   A local engine reuses only the PREFIX its last prompt shares with the new one. After every
   tool result Claude Code writes a new `<total_tokens>` line into its system prompt, which sits
   in front of the tool list and every message — so the whole conversation is recomputed on
   every turn. Measured with one live session per agent on LMStudio, both gateways, 2026-09-30: the
   last turn reused **22% on Gemma 4 26B and 0% on Qwen 3.8 27B as shipped, 76–93% with both
   variables set**. The billing header adds a suffix that changes per conversation
   (`cc_version=2.1.259.994`) at the very top, so without it no two sessions share even the
   system prompt. Codex and OpenCode need neither: 96–98% on the same engines.

**Tool calling works on all three default aliases.** `lms-gemma4-e4b`, `unsloth-gemma4-e4b` and `ollama-gemma4-e4b`
each returned a structured `tool_calls` reply — verified 2026-08-27, and re-verified on
`ollama-gemma4-e4b` 2026-08-31 — not the raw-text tool syntax that makes most local models useless
from an agent. Those runs go through the OpenAI route; `tests/` cannot drive `/v1/messages`,
so check a real Claude Code turn yourself before trusting an alias with agent work.

## MCP servers behind the gateway

`/mcp` is ONE MCP endpoint for every server in `config/settings.yaml` § `mcp_servers`. A
caller is given one URL and one key. The gateway lists each server's tools, renames them
`<server>-<tool>`, and forwards every call, so a server can move without a caller noticing.

```python
MultiServerMCPClient({"gateway": {
    "transport": "streamable_http",
    "url": "http://localhost:24000/mcp",
    "headers": {"x-litellm-api-key": "Bearer sk-..."},
}})
```

| Fact | Here |
|:--|:--|
| the one server today | `bench_hardware` on `host.containers.internal:24090` — the test server, up only while a test runs |
| a server that is down | `/mcp` keeps working: `tools: []`, and `_meta` names the server `unreachable` |
| `allow_all_keys: true` | without it, only the master key sees a config server |
| a server name | no `-` in it, because `-` is the separator |
| caching | none — every client listing reaches the server (2026-10-07) |

Each agent folder in `tests/` calls a tool through it. Codex calls one on a local alias only
where the engine reads its `namespace` tool — openai/codex#19871, the same as without a
gateway. Unsloth does since 2026.11.13 (2026-12-07).

## Configuration

One word in `.env` decides what this gateway serves. Compose interpolates from the **shell
environment first**, then `.env`.

```bash
GATEWAY_ENGINE=all        # the default: every engine at once, 23 aliases
```

**There is no `COMPOSE_PROFILES` line.** It went with the split: the directory you stand in is
now the choice of gateway, and `up -d` here starts this one whether or not `.env` exists.

**Which engine.** One word names one file, `config/<engine>.yaml`. A typo is a clean crash:
the file does not exist and `litellm` exits saying so.

**`all` is the default and serves every engine at once** — 23 aliases from one gateway.
`config/all.yaml` is eight `include:` lines and copies nothing, so the per-engine files stay the
one place an alias is written. **The seven engine words are for isolation**: name one and every
other alias is absent from the running config, not disabled, and a 404 on it is correct.
`GATEWAY_ENGINE=lms` is how you get a gateway that cannot reach a paid provider at all.

There is no separate switch for the cloud — a hosted provider is an engine like any other, and
the alias prefix already says which is which. With `all`, the three paid engines are
**registered**, which costs nothing: only a completion bills, and nothing falls back.

| Variable | Default | Used by |
|:--|:--|:--|
| `GATEWAY_ENGINE` | `all` | **which engine this gateway serves** — `all`, or one of `lms`, `unsloth`, `ollama`, `tei`, `openrouter`, `openai`, `cerebras`. Not a list of your own: `all` is a real file, `config/all.yaml`. It is this project's alone — `../agent-router` has its own, and nothing checks that they agree |
| `LITELLM_MASTER_KEY` | `sk-litellm-master` | the admin credential. **Change it for anything but a laptop** |
| `LM_STUDIO_API_BASE` | `http://host.containers.internal:1234/v1` | every `lms-*` alias |
| `UNSLOTH_API_BASE` | `http://host.containers.internal:8888/v1` | every `unsloth-*` alias |
| `TEI_EMBED_API_BASE` `TEI_RERANK_API_BASE` | `http://host.containers.internal:27000/v1` · `…:27001` | `tei-nomic-embed` · `tei-bge-reranker-m3` — two TEI processes, one model each ([`../tei/`](../tei/README.md)) |
| `UNSLOTH_API_KEY` | *(blank)* | **required** by every `unsloth-*` alias — Unsloth 401s every route without it. Blank keeps the alias and fails at call time |
| `OLLAMA_API_BASE` | `http://host.containers.internal:11434/v1` | every `ollama-*` alias. **There is no `OLLAMA_API_KEY`**: Ollama ignores the header. The config still sets a literal `sk-ollama`, because LiteLLM's `openai/` provider needs some key string |
| `OPENROUTER_API_KEY` | *(blank)* | every `openrouter-*` alias. **Real spend.** Without it the alias stays and 401s at call time |
| `OPENAI_API_KEY` | *(blank)* | every `openai-*` alias. **Real spend**, same failure |
| `CEREBRAS_API_KEY` | *(blank)* | every `cerebras-*` alias. **Real spend**, same failure |
| `DATABASE_URL` | set in `compose.yml` | **required** — without it `/key/generate` fails with `{"error":"No connected db."}` while completions keep working |
| `MAX_STRING_LENGTH_PROMPT_IN_DB` | `100000` | LiteLLM's own default of 2048 clips agent transcripts mid-run |

The defaults name `host.containers.internal`, which is Podman's name. Docker resolves it too
because `compose.yml` declares both — but write `host.docker.internal` if you override these.

The provider keys stay blank in `.env` on purpose when your shell already exports them from an
encrypted store: compose reads the shell first, so no second plaintext copy exists to go stale
after a rotation. Fill them in only if you have no such setup — see
[`.env.example`](.env.example).

## Provider × route

**LiteLLM routes by the `model:` prefix, not by the alias name**, and the three routes do not
behave the same. This table is the memory: read it before chasing anything that looks like a
routing or reasoning bug, and add a row the day you measure one — **including a result that
did not work**, because those are what get re-tried.

The provider for each alias is in the root [`README.md`](../README.md) § The aliases.

| Provider | `/v1/chat/completions` | `/v1/messages` | `/v1/responses` |
|:--|:--|:--|:--|
| `lm_studio/` | works | works — never used the Responses bridge | works |
| `openai/` | works | **needs `use_chat_completions_url_for_anthropic_messages: true`** | works |
| `openrouter/` | works | works — not in the bridge set | works |

**`huggingface/` is a fourth provider with one route of its own: `/rerank`.** It serves only
`tei-bge-reranker-m3`, and it is the reason LiteLLM can rerank where Agent Router cannot. It takes
Cohere's `documents` from the caller, sends TEI's `texts` to `<TEI_RERANK_API_BASE>/rerank`,
and maps TEI's bare `[{index, score}]` back to Cohere's `results`. **It drops `top_n`**: a
caller asking for 2 of 3 got all 3, ranked. `/rerank`, `/v1/rerank` and `/v2/rerank` answered
the same. Measured 2026-10-08, `ghcr.io/berriai/litellm:main-stable`, TEI 1.9.4.

**The one quirk, in full.** `/v1/messages` picks its upstream path from
`_RESPONSES_API_PROVIDERS = frozenset({"openai"})`. Anything on the `openai/` provider is
bridged through the Responses API, and that bridge drops `reasoning_content` — so the Claude
Agent SDK got no thinking blocks at all from `unsloth-*`, `ollama-*` or `openai-*`, while
`lms-*` was fine because it is `lm_studio/`. The flag in
[`config/settings.yaml`](config/settings.yaml) forces the chat-completions path and carries
the full four-field header. Measured 2026-09-05 on 1.99.1, `unsloth-gemma4-e4b`: **6/6
streaming runs carried thinking, against 0/5 before.**

**Tried and rejected, so nobody re-tries them:**

| Attempt | Result |
|:--|:--|
| Upgrade 1.95.0 → 1.99.1 on its own | no effect — 0/5. The bug is routing, not version |
| `model_info.supports_reasoning: true` | no effect — 0/3 |
| Waiting on BerriAI/litellm#29518, #27946 | **both already closed** before this was measured, and neither fixes it; #29518's fix shipped in 1.95.0 where it still reproduced |

**Qwen 3.8 on LMStudio returns empty content for a JSON schema over chat, and the engine does
it.** LMStudio's chat route puts the structured reply in `reasoning_content`; its own
`/v1/responses` does not. So a chat caller gets `content: ''` on either gateway — measured
through this one on 2026-09-30. Codex is not hit since `lms-qwen38-27b` moved to `openai/`
(§ The thinking level, below): its `/v1/responses` now goes native, and the structured scenario
passed 2 in 2 here, against 0 in 4 on `lm_studio/` — [`../TESTING.md`](../TESTING.md) § 5.6.

### The thinking level — `reasoning_effort` is DROPPED unless the alias allows it

Qwen 3.8 writes the level into the TOP of its system prompt, and defaults to `xhigh` —
where one agent step took 693 s and answered nothing. `medium` writes nothing. So the
prompt size is the proof the level arrived: **62 prompt tokens at `xhigh`, 24 at
`medium`, 50 at `low`** on a one-line prompt (2026-09-30, `lms-qwen38-27b`). Gemma 4
ignores the field: 25 tokens at every level.

| Route | What arrives | Measured 2026-09-30 |
|:--|:--|:--|
| `lm_studio/` or `openai/`, `/v1/chat/completions` | **nothing** — `drop_params` drops it | 62 / 62 before the fix; 62 / 24 with `allowed_openai_params: ["reasoning_effort"]`, on both providers |
| `lm_studio/`, `/v1/responses` | LiteLLM makes it a chat call, and passes Codex's `{effort, summary}` **as a whole object** | with the fix, LMStudio answers `400 'reasoning_effort' must be a string` — Codex fails in 0.5 s |
| `openai/`, `/v1/responses` | **native** — the object arrives as sent | 54 / 12 on LMStudio direct; Codex 4/4 through the route |
| `/v1/messages`, `thinking: {type: adaptive}` + `output_config.effort` | the level | 24 at `medium` |
| `/v1/messages`, `output_config.effort` alone | **nothing** — the route default applies | 62 before the default; 24 with it, whatever level was asked |
| `/v1/messages`, `thinking` enabled with a budget | a level from the budget | 1024 → 50 (`low`); 4096 → 62 |
| `openrouter/`, `/v1/chat/completions` | the level | 68 prompt tokens at `low`, 42 at `high` |
| any route, **no level at all** | the route's stored `reasoning_effort: medium` | chat 24, `/v1/messages` 24, `/v1/responses` 23 — 62, 62 and 61 before it was stored |

The fix is per alias, on the two Qwen routes in `config/lms.yaml` and
`config/unsloth.yaml`, each with its four-field header. `tests/2_openai_client/05_reasoning_effort.py`
goes red without it. **`lms-qwen38-27b` is the one `lms-*` alias on `openai/`**, for the
`/v1/responses` rows: with the fix, `lm_studio/` breaks Codex. A second deployment for
`/v1/responses` only was the first idea and does not work — LiteLLM's router does not pick a
deployment by `model_info.supported_endpoints`, so it would send Codex to either at random.
**Unsloth's own `/v1/messages` ignores `output_config.effort` with no gateway in the path**,
so that row is the engine, not LiteLLM. Agent Router passes the field through untouched on every
route.

**Both Qwen routes also store `reasoning_effort: medium`**, the level for a caller who sends
none or whose level is dropped. A level the caller sends still wins: `xhigh` and `low` give 62
and 50 as before. It is what stopped Claude Code's main turns reaching Qwen at `xhigh`
(live Claude sessions, 2026-09-30): at `medium` all 6 engine requests arrived at `medium`, and
at `low` 2 of 3 arrived at `low` and 1 at this default. `05_reasoning_effort.py` checks it
against `default_effort` in `tests/2_openai_client/settings.py`. **Agent Router stores no default** — `../agent-router/README.md` § Send
`reasoning_effort` to a Qwen alias.

### What the client is told about the cache

The engine's own log is the truth — `lms log stream -s runtime` prints `Prompt cache restore:
cached_tokens=N`. What reaches the client depends on the route (measured
2026-09-30):

| Route, on LMStudio | Cached tokens the client sees |
|:--|:--|
| `/v1/chat/completions` | **0**, even on a 98% hit — LMStudio reports none on this route |
| `/v1/messages`, `/v1/responses` on `lm_studio/` | **0** — LiteLLM turns both into chat calls |
| `/v1/responses` on `openai/` | reported — 80% over a Codex session on `lms-qwen38-27b` |

So a budget ceiling on local traffic charges every cached token as a full one here, and
LiteLLM's Logs tab says nothing about the cache. Agent Router reports it on its native routes —
root `COMPARISON.md` § Does the prompt cache hold.

**If a client ever needs the opposite of a global flag, do not flip it.** Give that alias its
own route — `model_info.supported_endpoints: ["/v1/messages"]` is per-alias — and record both
directions here. The rule is in
[`../.claude/rules/05-implement.md`](../.claude/rules/05-implement.md) § Settings that exist
for one client.

## Every alias is hand-written

`config/` is the whole vocabulary of this gateway. Nine tracked files:

| File | Holds |
|:--|:--|
| `settings.yaml` | the three settings blocks, and the facts true of every alias. **No alias lives here** |
| `lms.yaml` `unsloth.yaml` `ollama.yaml` `tei.yaml` `openrouter.yaml` `openai.yaml` `cerebras.yaml` | one engine each: `include: [settings.yaml]` and then its own `model_list` |
| `all.yaml` | eight `include:` lines and nothing else. **It copies no aliases** |

`all.yaml` works because LiteLLM merges an included file key by key and **extends a list**, so
the six `model_list`s join into one while the settings arrive from `settings.yaml`. Add an
alias to `config/lms.yaml` and it appears in `all` on the next `up -d` with no second edit.
Verified 2026-09-29 against `ghcr.io/berriai/litellm:main-stable` — 17 aliases in `/v1/models`,
and `lms-qwen38-27b` calls logged at exactly their configured price (a `cerebras-qwen38-27b`
call did the same on 2026-09-28).

**An OpenRouter call is the exception: it logs OpenRouter's own bill.** OpenRouter puts
`usage.cost` in its reply and LiteLLM records that figure rather than the configured price —
an `openrouter-qwen38-27b` call logged $0.0002397423, OpenRouter's `cost` to the digit
(2026-09-29). The configured price is then only the fallback for a reply without one.

**A cached prompt token logs at the cache-read price, and no local route sets one.** So a
local call whose prompt the engine already holds logs almost nothing: an `unsloth-qwen38-27b`
tool call with 315 of 316 prompt tokens cached logged $0.00011640, against $0.00016365 at the
configured rates (2026-09-29). Budget ceilings on local traffic under-count warm agent loops.

`settings.yaml` is listed **first** on purpose. LiteLLM *replaces* a non-list key, so the last
file to set one wins; the seven engine files set none today, but one added below them that did
would silently win.

**Nothing included may itself carry an `include:` that matters.** LiteLLM does not recurse: the
`include: [settings.yaml]` inside each engine file is merged as data and dropped. That is
harmless in `all.yaml` only because `settings.yaml` is listed directly.

### A personal config that is not committed

`GATEWAY_ENGINE` names **any** file in `config/`, so a gitignored one is how you serve *your*
machine without committing it:

```bash
GATEWAY_ENGINE=lukas          # reads config/lukas.yaml
```

`config/lukas.yaml` is that file on this laptop, and `.gitignore` carries it. It includes
`settings.yaml`, `lms.yaml`, `unsloth.yaml`, `tei.yaml` and `openai.yaml` and then declares every
other model downloaded in LMStudio and Unsloth — **52 aliases**, with the short names (`lms-gemma4-e4b`,
`unsloth-qwen38-27b`, …) still answering because it *includes* those files rather than
replacing them. Since 2026-11-04 it
carries the three `openai-*` aliases, so **it can spend money** — only when a caller names one.

It is not tracked because it describes one disk. On another machine it would be wrong, and a
model list is not something two people can share. Keep the same shape for your own: name it
after yourself, add it to `.gitignore`, and it works with no other change.

**`../agent-router/config/lukas.yaml` is the same vocabulary for the other gateway**, and neither
file reads the other. Add a model in one and add it in the other, or the name answers on
24000 and 404s on 26000.

### Auto-discovery was removed on 2026-09-06

A `discover` one-shot used to ask a local engine over its own HTTP API what it held on disk and
generate `config/discovered-<engine>.yaml`, adding one alias per model. It is gone: the service,
`discover/gateway_discovery.py`, the `GATEWAY_DISCOVERY` variable, and the generated files.

It took three things with it that were worth losing:

- **The only Python in the repo.** Every image is stock and there is still no build step; now
  there is also no code to keep working.
- **`GATEWAY_DISCOVERY=off` turning discovery ON.** compose built the filename with
  `${GATEWAY_DISCOVERY:+discovered-}`, which reacted to the word being *non-empty*, not to its
  meaning, so the module had to catch `off`, `false`, `0` and `no` by hand.
- **A second, generated vocabulary.** What a gateway serves is now readable from the files in
  `config/` alone, on any machine, without running anything.

**Do not propose bringing it back.** `../agent-router` never had it — its config is Kubernetes custom
resources, which needs another renderer, and the aigw image is distroless with no Python to run
one in.

## Tests

`tests/` is **seven folders, one per way of calling this gateway**, ordered by distance from
the wire. Each is its own uv project; `uv run --directory` builds whichever venv is missing,
so a fresh clone needs no `uv sync`.

```bash
cd tests
uv run run_all.py                       # 7 rows against 24000
uv run run_all.py --only 6_codex_sdk    # one folder
uv run run_all.py --model ollama-gemma4-e4b     # any alias, everywhere
```

| Folder | Reaches this gateway through |
|:--|:--|
| `1_http_client` | `urllib` — no dependencies at all |
| `2_openai_client` | `openai` — 4 call kinds plus the contract test |
| `3_langchain_langgraph` | `ChatOpenAI(base_url=…)`, then the same loop built by hand |
| `4_deepagents` | a deep agent. Eight scenarios: query, todos, filesystem, tools, MCP, subagent, skill, gateway MCP |
| `5_claude_agent_sdk` | `ANTHROPIC_BASE_URL` → **`/v1/messages`**, on the plain alias. Eight scenarios: query, session, in-process MCP, stdio MCP, subagent, skill, thinking, gateway MCP |
| `6_codex_sdk` | a `model_providers` override → **`/v1/responses`** |
| `7_opencode_sdk` | an `@ai-sdk/openai-compatible` provider |

**All seven run here, and all seven run on `../agent-router` too.** They run differently: folder 5
there needs an `<alias>-anthropic` pass-through route, because Agent Router translates the Anthropic
body and this gateway does not.

It drives **this gateway only**. `2_openai_client/04_gateway_contract.py` asserts the five
claims `common.py` makes about how to call it — that a bad key gets 401, that `/models` lists
the aliases, that `response.model` echoes the alias, that `/model/info` exposes each route's
stored ceiling, and that this Mac's network address refuses the port. `../agent-router/tests/`
declares its own five, and two of them match.

Each folder's own `settings.py` holds its URL, key, default alias and thinking level — the
one file that differs from `../agent-router/tests/`, and the one to edit when you copy the folder.
Each folder's `run_benchmark.py` measures that client per model and writes its `RESULTS.md`.

What is deliberately not covered is in [`tests/README.md`](tests/README.md).

## Troubleshooting

Every request lands in the admin UI's Logs tab at <http://localhost:24000/ui>, prompt and
response included. **Look there before changing configuration.**

| Symptom | Cause | Fix |
|:--|:--|:--|
| `unhealthy` for the first minute after `up -d` | schema migrations against an empty database | expected — wait out the 60 s `start_period` |
| `{"error":"No connected db."}` from `/key/generate` | the proxy booted without `DATABASE_URL` | `curl /health/readiness` — it reports `db` |
| **Every virtual key stopped working after an edit to `compose.yml`** | the `name:` line changed, so compose attached a new empty volume | put `name: ai-gateway` back and `up -d`; the old volume is untouched |
| A local alias fails instantly with a context error | LMStudio JIT-loaded it at 8192 | hand-load it — [`../README.md`](../README.md) § Load a model first |
| Empty content, `finish_reason: "length"` | a thinking model spent the whole `max_tokens` on reasoning | raise `max_tokens` on the call, or on the route in `config/` |
| `400 No model loaded` from `unsloth-*` | the model is not loaded and auto-switch is off | turn on `Settings → API → Model auto-switch` |
| `unsloth-*` 401s | `UNSLOTH_API_KEY` was blank when `up -d` ran | export it, run `up -d` again |
| An `ollama-*` call that was fast a few minutes ago is slow again | Ollama evicted the idle model | expected — `ollama ps`, or raise `OLLAMA_KEEP_ALIVE` |
| `ollama-*` says `model not found` | the tag is not pulled | `ollama pull <tag>` — the ids are in [`config/ollama.yaml`](config/ollama.yaml) |
| An alias answers here and 404s on 26000 | `openrouter-gemma4-26b-free` does this **by design**. Otherwise you added it to `config/` only | add the `AIGatewayRoute` rule to `../agent-router/config/<engine>.yaml` and `up -d` there |
| An alias 404s after you changed `GATEWAY_ENGINE` | you named one engine, so every other engine's aliases are absent | `curl /model/info` for the names this config serves, or set `GATEWAY_ENGINE=all` |
| `litellm` restarts in a loop | `GATEWAY_ENGINE` is misspelled | `podman compose logs litellm` — it names the config file it could not open |
| A stale `GATEWAY_DISCOVERY` line in your `.env` | auto-discovery went on 2026-09-06; compose no longer reads it | inert, but delete the line |
| `Engine protocol predict request failed: fetch failed` | a timeout fired mid-prompt and tore down the engine socket; it maps to a 400, and a 400 is never retried | raise **both** the client and the route timeout |
| An agent runs a step or two, executes nothing, exits cleanly | tool calls came back as raw text from the wrong OpenRouter free-tier provider | check the provider pin in [`config/openrouter.yaml`](config/openrouter.yaml) |
| A health probe is green but nothing works | it probed a port another stack answers | this project uses **24000** on purpose, leaving the usual 4000 free |

## Layout

```text
litellm/
├── compose.yml             postgres · litellm · tei. name: ai-gateway — DO NOT RENAME
│                            tei is a provider: it runs ../tei/tei.sh on the host
├── .env.example            tracked; the key lines are blank BY DESIGN
├── config/                 mounted at /app/config, read-only. NO GENERATED FILES
│   ├── settings.yaml           the three settings blocks; NO aliases
│   ├── <engine>.yaml           lms · unsloth · ollama · tei · openrouter · openai · cerebras
│   │                            each includes settings.yaml and declares its aliases
│   └── all.yaml                THE DEFAULT. Eight include lines; copies nothing
└── tests/                  SEVEN folders, one per way of calling this gateway
    ├── run_all.py              runs every folder, one row each
    │                            EVERY FOLDER: settings.py (edit it when you copy the
    │                            folder), run_benchmark.py and RESULTS.md (cache and speed)
    ├── 1_http_client/          urllib, NO dependencies
    ├── 2_openai_client/        openai — chat, tools, vision, thinking, embed, rerank
    │                            + the contract test
    ├── 3_langchain_langgraph/  LangChain's agent, and the same loop by hand
    ├── 4_deepagents/           a deep agent. EIGHT scenarios + its own run_all.py
    ├── 5_claude_agent_sdk/     the ANTHROPIC surface, /v1/messages.
    │                            EIGHT scenarios + its own run_all.py
    ├── 6_codex_sdk/            the RESPONSES surface, /v1/responses
    └── 7_opencode_sdk/         an openai-compatible provider over the HTTP server API
```

`config/<engine>.yaml` is where the numbers live — every one carries a comment saying where it
came from.

**`config/` is a subdirectory and not this folder itself** because the folder also holds
`.env`, and mounting the folder would put your `.env` inside the container. It lands on
`/app/config` and never `/app/litellm`: the image already ships `/app/litellm`, which is the
proxy's own Python package, and mounting over it breaks the container.
