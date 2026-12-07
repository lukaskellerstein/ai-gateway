# agent-router — the second gateway, on port 26000

A standalone compose project. Run it from **this** directory; nothing above it is read, and
nothing here reads `../litellm`.

```bash
cp .env.example .env      # the default serves EVERY engine at once
podman compose up -d

curl -fsS http://localhost:26000/v1/models        # the alias list
open http://localhost:26080                        # tokens per project, in Grafana
```

`podman compose` works identically — the two are drop-in replacements here.

This is [Agent Router](https://theagentrouter.ai/docs) **v1.3.0** in **standalone mode**
(`aigw run`): a real Envoy data plane driven by a config file, with **no Kubernetes and no
Envoy Gateway install**. One stock image for the gateway, no database, no build step — the image
ships the Envoy binary already downloaded. Two more stock images only read it: Prometheus and
Grafana, the [usage view](#usage-per-project).

**Agent Router is the Envoy AI Gateway, renamed** (upstream, 2026-09-10). Only the GitHub repo
moved, `envoyproxy/ai-gateway` → [`theagentrouter/agent-router`](https://github.com/theagentrouter/agent-router).
The image `envoyproxy/ai-gateway-cli`, the `aigw` CLI, the API group `aigateway.envoyproxy.io`
and the CRDs keep their names, so `config/` did not change. This folder was `envoy/` until
2026-12-06; the ports did not move, so no caller changes anything.

**The image is pinned to `v1.3.0`, not `:latest`.** On 2026-12-06 `:latest` was a v1.4.0
development build from 2026-12-03. Every breaking change in v1.1.0 → v1.3.0 was checked against
`config/` and `tests/`, and none applies: they hit Helm installs, MCP OAuth, cross-namespace
references, `QuotaPolicy`, Vertex Gemini and the `gen_ai_backend` label.

**The same alias names as `../litellm`.** The table of what they point at is
in [`../README.md`](../README.md).

## Why this one is here

It is the only gateway here that is a **production proxy you could actually deploy**. The
config below is the same Kubernetes custom-resource API the Agent Router controller reads
in a cluster — what is proven on this laptop is what would ship.

| It has | `../litellm` does not |
|:--|:--|
| **`/mcp`** — an MCP gateway that aggregates several MCP servers behind one endpoint, prefixes tool names by server, and can filter which tools are exposed | it has `/mcp` too, and checks the caller's key there |
| **`/anthropic/v1/messages`** translated onto *any* OpenAI-compatible backend | it has `/v1/messages`, which is the same job done natively |
| **`:26064/metrics`** — Prometheus, and a [usage view per project](#usage-per-project) on 26080 | a Logs tab per request, but no metrics endpoint here |
| **OpenTelemetry tracing** with OpenInference spans, into Arize Phoenix with one variable | no |

**What it does not have, and cannot in standalone mode: a rerank route to TEI.** Its one rerank
route, `/cohere/v2/rerank`, reaches TEI but cannot read TEI's reply, and a plain `HTTPRoute`
beside it is caught by the AI filter — [`config/tei.yaml`](config/tei.yaml) has the three
attempts (2026-10-08). `tei-bge-reranker-m3` answers on `../litellm` only.

**Nor budgets and spend logs.** `QuotaPolicy` and token rate limiting need Redis plus an
Envoy Gateway install configured for it — the Kubernetes path. `aigw run` writes an Envoy
Gateway config with no rate-limit block at all, and both were tried on v1.3.0 (2026-12-06): a
`BackendTrafficPolicy` with a global rate limit makes Envoy **never start, silently** — 26064
still answers `OK` — and `QuotaPolicy` is not translated by `aigw run` at all. The usage view
counts tokens, not money: nothing here carries a price. `../litellm` remains the only gateway
here with spend controls.

**And it authenticates no caller.** Anything that can reach 26000 can call it, which is why
`compose.yml` publishes every port on `127.0.0.1` only. Until 2026-10-07 it published on every
interface, and the Mac's network address answered too. The keys in `config/` are what the
gateway sends *upstream*. Caller keys were tried on v1.3.0 (2026-12-06), and they **cannot work
in standalone mode**: an Envoy Gateway `SecurityPolicy` with `apiKeyAuth` turns **every** route
into a 500, keys or not, because `aigw run` keeps user-defined `Secret`s out of what Envoy
Gateway reads (its log: `unable to find the Secret default/client-keys`;
[theagentrouter/agent-router#3016](https://github.com/theagentrouter/agent-router/issues/3016),
open). A `jwt` `SecurityPolicy` with an inline JWKS **does** work standalone — missing token 401,
forged token 401, valid 200 — but it is not wired in here: it needs a key pair and a token per
caller, and it would change every caller on the machine.

## Call it

Any OpenAI-compatible client works. Point `base_url` at `http://localhost:26000/v1`, and
**always send `max_tokens`** — see below.

```bash
curl -sX POST http://localhost:26000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"lms-gemma4-e4b","messages":[{"role":"user","content":"hi"}],"max_tokens":2048}'
```

The OpenAI client needs *some* `api_key` string, and this gateway never reads it.

| Port | Path | What |
|:--|:--|:--|
| 26000 | `/v1/chat/completions` | the OpenAI route |
| 26000 | `/v1/embeddings` | the running engine's `*-embed` alias, `tei-nomic-embed` included |
| 26000 | `/cohere/v2/rerank` | the Cohere rerank route — **but no rule here uses it**: TEI's reply does not fit it ([`config/tei.yaml`](config/tei.yaml)) |
| 26000 | `/v1/models` | the alias list, built from the AIGatewayRoute rules |
| 26000 | `/v1/completions` | the legacy completions route |
| 26000 | `/v1/decisions` | the [Decisions API](#the-decisions-api), on an `openai-*` alias only. **Paid** |
| 26000 | `/anthropic/v1/messages` | the Anthropic API, translated onto the same backend |
| 26000 | `/mcp` | the MCP servers behind the gateway ([below](#mcp-servers-behind-the-gateway)). No key |
| 26064 | `/health` | `OK`. **See the race below** |
| 26064 | `/metrics` | the gateway's own metrics, `gen_ai_*` |
| 26070 | `/` | Prometheus — it keeps what 26064 reports |
| 26080 | `/` | Grafana — the [usage view](#usage-per-project). No login |

> **`/health` on 26064 goes green BEFORE 26000 accepts a connection.** The admin server starts
> with aigw; the Envoy listener takes a few more seconds. Measured 2026-09-04: probing 26064
> and then calling immediately gets a connection reset. **Probe `26000/v1/models` instead** —
> it needs no key and only answers once the data plane is really up. `tests/run_all.py` does
> exactly that.

### Always send `max_tokens`

An `AIGatewayRoute` rule carries a request **timeout** but no token ceiling, so a request that
sends none is unbounded. Measured 2026-09-04 with `lms-gemma4-e4b` and one "count to 3000" prompt
carrying no `max_tokens`:

| Gateway | finish_reason | completion tokens |
|:--|:--|--:|
| LiteLLM 24000 | `length` | 4095 — the route's stored `max_tokens: 4096` |
| **Agent Router 26000** | `stop` | **13946** — nothing bounded it |

Get it wrong downwards and it is worse than slow: a reasoning model spends the whole allowance
thinking and returns **empty content** with `finish_reason: "length"` and no error at all.
Keep the ceiling generous.

### Send `reasoning_effort` to a Qwen alias

The same gap, for the thinking level. Qwen 3.8's template defaults to `xhigh`, where one agent
step took 693 s and answered nothing, and Agent Router cannot add a field to a request body
(theagentrouter/agent-router#1985). So a caller who sends no level gets `xhigh` here. Measured
2026-09-30, prompt tokens with no level, one system + user message:

| Gateway | `lms-qwen38-27b` and `unsloth-qwen38-27b` |
|:--|:--|
| LiteLLM 24000 | 24 — `medium`, which the route stores |
| **Agent Router 26000** | **62 — `xhigh`** |

A level the caller sends arrives untouched, on every route. `tests/2_openai_client/05_reasoning_effort.py`
checks the difference against `default_effort` in that folder's `settings.py`.

### Usage per project

**Send `x-project: <name>` and your tokens are counted under that name.** It is the usage
view this gateway has instead of LiteLLM's spend logs: tokens, not money, per project and
alias, on <http://localhost:26080> with no login.

```bash
curl -sX POST http://localhost:26000/v1/chat/completions \
  -H 'Content-Type: application/json' -H 'x-project: rex' \
  -d '{"model":"lms-gemma4-e4b","messages":[{"role":"user","content":"hi"}],"max_tokens":2048}'
```

| Piece | Where | Does |
|:--|:--|:--|
| the label | `OTEL_AIGW_METRICS_REQUEST_HEADER_ATTRIBUTES: x-project:project` in `compose.yml` | puts the header on every `gen_ai_*` metric at `26064/metrics` as `project="rex"` |
| Prometheus | 26070, `monitoring/prometheus.yml` | scrapes the admin port every 15 s and keeps 400 days in the volume `prometheus_data` |
| Grafana | 26080, `monitoring/grafana/` | one dashboard: two panels by project on top, upstream's GenAI overview below |

Measured 2026-12-06: three requests with `x-project: alpha`, one with `beta` and one with none
gave `project="alpha"`, `project="beta"` and an unlabelled series; the dashboard showed the
same totals as the raw counters (27, 3 and 6 tokens).

- **It is a label, not authentication.** Any caller can send any name, and nothing checks it. A
  request without the header still counts, as `(no x-project)`.
- **Tokens only.** Agent Router prices nothing, so there is no USD here — that is `../litellm`'s
  `/spend/logs`.
- **The dashboard is upstream's**, `examples/monitoring/grafana-dashboard.json` at
  [v1.3.0](https://github.com/theagentrouter/agent-router/tree/v1.3.0/examples/monitoring)
  (Apache-2.0), with the data source fixed to the one Grafana is given and the two panels by
  project added on top.
- **A new project's first request is not lost.** aigw creates a series on its first request, so
  Prometheus first sees it already holding those tokens, and `increase()` alone read every new
  project as 0. The two panels add `max_over_time()` for a series born inside the range.
  Upstream's own "Total" stats read the raw counter and start from zero after the gateway
  restarts.
- **After editing the dashboard JSON, `podman compose restart grafana`.** A change made on the
  Mac did not reach Grafana through the Podman mount until it restarted.
- **`podman compose down -v` deletes the usage history**, and nothing else — this project has
  no other volume.

### The Decisions API

`POST /v1/decisions` asks one or more questions about one input and returns a probability
per question — a classifier call, not a chat. New in v1.3.0, and it reaches **OpenAI and Azure
OpenAI only**, so every call bills:

```bash
curl -sX POST http://localhost:26000/v1/decisions -H 'Content-Type: application/json' \
  -d '{"model":"openai-gpt6-luna","input":"Ticket: The export job hangs at 99% and never finishes.",
       "questions":[{"type":"predicate","name":"defect","instructions":"Does this ticket report a defect?"}]}'
# -> {"model":"gpt-6-luna","answers":[{"type":"predicate","name":"defect","probability":1.0}],"usage":{"input_tokens":169,…}}
```

No new rule was needed: the route matches on the same `x-ai-eg-model` header as chat, so
`openai-gpt6-luna`'s existing rule carries it. `tests/2_openai_client/run_decisions.py` makes
that one call, and is kept out of `run_all.py` because it bills.

**TypeSafe's Jev through OpenRouter cannot work here** (measured 2026-12-06). OpenRouter's
`/api/alpha/decisions` wants Jev's own body and answers the OpenAI one with `400
invalid_union`, and Agent Router's parser rejects Jev's body before it leaves
(`Mismatch type []openai.DecisionQuestion`). `../litellm` lists OpenRouter and TypeSafe among
its decisions providers.

## Its config is Kubernetes custom resources

`config/<engine>.yaml` is one self-contained document per engine, and it is the same API a
cluster would read. `config/all.yaml` is those seven merged into one — see
[One file per engine, and one that holds them all](#one-file-per-engine-and-one-that-holds-them-all)
below. Seven resource kinds, every one load-bearing:

| Resource | Does |
|:--|:--|
| `GatewayClass` + `Gateway` | the listener on 1975 (published as 26000) |
| `EnvoyProxy` | log level, and the JSON access-log format |
| **`AIGatewayRoute`** | **the alias list** — one rule per alias |
| `Backend` | where the engine is: hostname and port |
| `AIServiceBackend` | what protocol it speaks, and the per-backend timeout |
| `ClientTrafficPolicy` | the 50 MiB buffer. **Without it large prompts fail** |
| `Secret` + `BackendSecurityPolicy` | the key sent upstream |

**The alias mechanism is `modelNameOverride`.** Each rule matches the alias exactly on the
`x-ai-eg-model` header — which the gateway fills in from the request body's `model` field —
and rewrites it on the way out:

```yaml
- matches:
    - headers:
        - type: Exact
          name: x-ai-eg-model
          value: lms-gemma4-e4b
  backendRefs:
    - name: lms
      modelNameOverride: google/gemma-4-e4b
  timeouts:
    request: 60m
```

An alias with no rule matches nothing and gets **404** (verified 2026-09-04). Under
`config/all.yaml` that means a genuine typo; under a single engine's file it usually means
another engine's name, which is correct.

Three numbers differ from upstream's own example, and each has a reason in the file:

- **`request: 60m`, not 120s**, on both the route and the backend. Prompt processing measures
  ~100 tok/s here, so an agent-scale prompt needs 5–15 minutes before its first token. Both
  ceilings must be raised — the smaller one wins.
- **`bufferLimit: 50Mi`.** Envoy's default is 32 KiB, and a base64 image or a long transcript
  exceeds it before the request reaches the model.
- **`logging.level: error`.** At `debug` Envoy dumps request headers.

## MCP servers behind the gateway

`/mcp` is ONE MCP endpoint for every backend of the `MCPRoute` named `aigw-run-mcp`. A caller
is given one URL. The gateway lists each backend's tools, renames them `<backend>__<tool>`,
and forwards every call, so a server can move without a caller noticing.

| Fact | Here |
|:--|:--|
| where it is declared | the last two resources of **every** `config/*.yaml`: an `MCPRoute` and a `Backend` |
| the one backend today | `bench-hardware` on `host.docker.internal:26090` — the test server, up only while a test runs |
| `--mcp-config` | **ignored** when `aigw run` is given a config path, which `compose.yml` always does |
| a backend name | a Kubernetes name, so `-` and never `_` |
| the caller | not checked, as on the LLM routes |
| Codex as the client | lists and calls the tools since v1.3.0, which sends `cacheScope: "public"`. Before it, Codex dropped the list — `../TESTING.md` §5.7 |
| no backend up | `initialize` gets **500** `failed to create MCP session to any backend` — so between test runs, now |
| caching | none — every client listing reaches the server (2026-10-07) |

**THE HOST HEADER HAS NO PORT.** Agent Router sends `Host: host.docker.internal`, and an MCP SDK
server answers `421 Invalid Host header` unless it allows that bare name. The test server
lists each container name with and without `:*` (measured 2026-10-07).

**A SERVER IS EIGHT EDITS**: the same two resources in all seven tracked files and in
`lukas.yaml`. Miss one and that engine word has no `/mcp`, with nothing in a log to say why.

## Configuration

One word in `.env` decides what this gateway serves. Compose interpolates from the **shell
environment first**, then `.env`.

```bash
GATEWAY_ENGINE=all        # the default: every engine at once, 37 route rules
```

| Variable | Default | Used by |
|:--|:--|:--|
| `GATEWAY_ENGINE` | `all` | **which engine this gateway serves** — `all`, or one of `lms`, `unsloth`, `ollama`, `tei`, `openrouter`, `openai`, `cerebras`. Not a list of your own: `all` is a real file, `config/all.yaml`. It is this project's alone — `../litellm` has its own, and nothing checks that they agree |
| `AIGW_DEBUG` | `false` | per-request logging. **Never leave it empty** — aigw parses it as a bool and crash-loops on `""` before reading any config. See below |
| `UNSLOTH_API_KEY` | *(blank)* | **required** by every `unsloth-*` alias. Blank substitutes empty and every call 401s at request time |
| `OPENROUTER_API_KEY` | *(blank)* | every `openrouter-*` alias. **Real spend** |
| `OPENAI_API_KEY` | *(blank)* | every `openai-*` alias. **Real spend** |
| `CEREBRAS_API_KEY` | *(blank)* | every `cerebras-*` alias. **Real spend** |

**There is no `*_API_BASE` variable here**, unlike the other two projects. A `Backend` takes a
hostname and a port as separate fields — there is no URL to put in one variable. Change the
port in `config/<engine>.yaml`.

The provider keys stay blank in `.env` on purpose when your shell already exports them from an
encrypted store. See [`.env.example`](.env.example).

### Seeing what a request did

**With `AIGW_DEBUG=false` you see nothing per-request.** Envoy runs as a child of aigw, and its
stdout — where the JSON access log goes — lands in a file inside the container that no shell
can reach, because the image is distroless. `podman compose logs agent-router` shows only the startup
lines, however much traffic you send. Verified 2026-09-04, both ways round.

Set it to `true` and you get one JSON line per request:

```json
{"gen_ai.request.model":"ollama-gemma4-e4b","gen_ai.response.model":"gemma4:e4b",
 "gen_ai.usage.input_tokens":17,"gen_ai.usage.output_tokens":64,
 "response_code":200,"duration":708,"upstream_host":"192.168.127.254:11434"}
```

…**and** aigw's own debug dump, which carries the **full prompt and response** with only the
Authorization header redacted. That is this gateway's equivalent of LiteLLM's Logs tab, and it
is also the reason not to leave it on.

### The prompt cache

**The access line carries no cached tokens. `26064/metrics` does**, whatever `AIGW_DEBUG` says:
`gen_ai_client_token_usage_sum{gen_ai_token_type="cached_input", gen_ai_original_model="<alias>"}`
is the running total per alias. What reaches it depends on the route, because Agent Router forwards
the Anthropic and Responses routes to LMStudio untranslated (measured 2026-09-30):

| Route, on LMStudio | Cached tokens reported |
|:--|:--|
| `/v1/chat/completions` | **0**, even on a 98% hit — LMStudio reports none on this route |
| `/anthropic/v1/messages` on `<alias>-anthropic` | reported — 24–44% over a Claude session with the two settings, down to 0 without |
| `/v1/responses` | reported — 49–79% over a Codex session |

LiteLLM reports 0 on all three unless the alias is on `openai/`. **What the engine reuses is the
same through either gateway** — that is the engine and the client, not the proxy. Claude Code
is the client that defeats it; the two settings that fix it are in `../litellm/README.md`
§ Use it from Claude Code, trap 4, and apply here unchanged.

## One file per engine, and one that holds them all

`config/` carries eight tracked files. Seven are one engine each; `all.yaml` is the default and
holds every one of them.

| `GATEWAY_ENGINE` | Reads | Serves |
|:--|:--|:--|
| `all` *(default)* | `config/all.yaml` | **37 route rules** — 21 model aliases and 16 `-anthropic` aliases |
| `lms` | that engine's file | 5 aliases plus its 4 `-anthropic` ones |
| `unsloth` | that engine's file | 6 aliases plus its 5 `-anthropic` ones |
| `ollama` | that engine's file | 3 aliases plus its 2 `-anthropic` ones |
| `tei` | that engine's file | 1 alias, the embedder. No `-anthropic`, and no rerank — see above |
| `openrouter` `openai` `cerebras` | that engine's file | 1–3 aliases plus an `-anthropic` for each chat one, **paid** |

**`all.yaml` copies the other seven, and that is the price of this gateway.** `aigw run` takes
**one file path** — not a directory, not a repeated flag; checked against `aigw run --help` on
2026-09-06 — and Agent Router's config has no `include:` mechanism the way LiteLLM's does. So where
`../litellm/config/all.yaml` is eight include lines that copy nothing, this one carries the rules
and the backends themselves.

**So an alias is three edits, not two:**

1. `../litellm/config/<engine>.yaml` — the other gateway's list
2. `config/<engine>.yaml` — this gateway, one engine at a time
3. `config/all.yaml` — this gateway, the default

**Nothing checks that you did all three.** Miss step 3 and the alias answers when `.env` names
its engine and 404s on the default config, with nothing in any log to say why. The seven
per-engine files stay the place the comments and the reasoning live; `all.yaml` is where they
are assembled, so copy a rule across rather than writing a new one there.

What the merge did, for anyone diffing it: four resources are identical in all seven engine
files — `GatewayClass`, `Gateway`, `EnvoyProxy` and `ClientTrafficPolicy` — so they appear once,
taken from `lms.yaml` because it carries the fullest comments. Each engine keeps its **own**
`AIGatewayRoute`, renamed `aigw-run-<engine>`, all seven attached to the same `Gateway`.
Everything else is already named per engine and needed no change.

> **An `AIGatewayRoute` holds at most 15 aliases, and this is a hard upstream limit.** It
> becomes a Gateway API `HTTPRoute`, whose `spec.rules` the CRD caps at **16 items**; aigw adds
> one rule of its own. Merging all five engines into a single route produced 21 and aigw
> **crash-looped before serving anything**, measured 2026-09-06:
>
> ```
> HTTPRoute "aigw-run" is invalid: spec.rules: Too many: 21: must have at most 16 items
> ```
>
> Hence one route per engine. **Watch that ceiling per route, not in total** — seven engines at 15 aliases
> each is fine; one engine at 16 is not.

### A personal config that is not committed

`GATEWAY_ENGINE` names **any** file in `config/`, so a gitignored one is how you serve *your*
machine without committing it:

```bash
GATEWAY_ENGINE=lukas          # reads config/lukas.yaml
```

`config/lukas.yaml` is that file on this laptop, and `.gitignore` carries it: **65 route
rules** over every model downloaded in LMStudio and Unsloth Studio, plus the short names,
the `-anthropic` twins, TEI's embedder and — since 2026-11-04 — the OpenAI route, so **it can
spend money** when a caller names an `openai-*` alias.

**It needs seven `AIGatewayRoute`s**, for the reason above: 15 aliases per route, so the 60
local rules mean at least four, the split by engine makes it five, and TEI and OpenAI keep their own. When you add a model, add it to a route that has room — the ceiling is per route,
not per file, and going over crash-loops aigw before it serves anything.

**`../litellm/config/lukas.yaml` is the same vocabulary for the other gateway**, and neither
file reads the other. Add a model in one and add it in the other.

### There is no auto-discovery, here or in `../litellm`

This project never had it. Adding it needs two things:

1. **A renderer for this shape.** `AIGatewayRoute` rules, not a YAML `model_list`.
2. **Somewhere to run it.** The aigw image is distroless: no shell, no Python. A discovery
   one-shot here means a second image in the stack purely to run a script.

`../litellm` did have it — a `discover` service that asked a local engine what it held on disk
and generated an alias list — and it was **removed on 2026-09-06**, along with the only Python
in the repo. Every alias in both gateways is now hand-written. See
[`../litellm/README.md`](../litellm/README.md) § Every alias is hand-written.

## Tests

```bash
cd tests
uv run run_all.py                       # 7 rows against 26000
uv run run_all.py --only 6_codex_sdk    # one folder
uv run run_all.py --model lms-gemma4-26b       # any alias, everywhere
```

`tests/` is **seven folders, one per way of calling this gateway**, ordered by distance from
the wire. Each is its own uv project; `uv run --directory` builds whichever venv is missing,
so a fresh clone needs no `uv sync`.

| Folder | Reaches this gateway through |
|:--|:--|
| `1_http_client` | `urllib` — no dependencies at all |
| `2_openai_client` | `openai` — chat, tools, vision, thinking, embed, the rerank gap and the contract test. `run_decisions.py` beside them **bills**, and is not in `run_all.py` |
| `3_langchain_langgraph` | `ChatOpenAI(base_url=…)`, then the same loop built by hand |
| `4_deepagents` | a deep agent. Eight scenarios: query, todos, filesystem, tools, MCP, subagent, skill, gateway MCP |
| `5_claude_agent_sdk` | `ANTHROPIC_BASE_URL` → **`/anthropic/v1/messages`**, on `<alias>-anthropic`. Eight scenarios: query, session, in-process MCP, stdio MCP, subagent, skill, thinking, gateway MCP |
| `6_codex_sdk` | a `model_providers` override → **`/v1/responses`** |
| `7_opencode_sdk` | an `@ai-sdk/openai-compatible` provider |

**All seven run here**, and all seven run on `../litellm` too.

**The Claude Agent SDK folder needs the `-anthropic` pass-through alias, and refuses to run
without it.** Measured 2026-09-04, and the reason is the engine rather than this gateway: on a
plain alias `/anthropic/v1/messages` is TRANSLATED Anthropic → OpenAI, and the reply's own
`thinking` blocks — which Agent Router builds out of the engine's `reasoning_content` — go straight
into the OpenAI body on the next turn. An OpenAI `content` part may only be `text` or
`image_url`, so the ENGINE answers `400 messages.N.content.str`. The identical error comes
back from Unsloth on port 8888 with no gateway in the path at all, and from LMStudio and
Ollama too. It was intermittent — about 1 run in 5 — because the engine emits
`reasoning_content` on some replies and not others.

`<alias>-anthropic` reaches an `Anthropic`-schema `AIServiceBackend`, so the body goes
upstream untranslated. **All three local engine configs now carry two of them**, because all
three engines serve `POST /v1/messages` natively (verified 2026-09-04, 200 from each).
`MAX_THINKING_TOKENS=0` used to be required here and no longer is. Full note:
`tests/5_claude_agent_sdk/README.md`.

It drives **this gateway only**. `2_openai_client/04_gateway_contract.py` asserts the five
claims `common.py` makes about how to call it, and **this gateway is not a copy of the other
one**: it lists its models like LiteLLM and checks no caller key at all.

| | LiteLLM | **Agent Router** |
|:--|:--|:--|
| `checks_api_key` | True | **False** |
| `lists_models` | True | **True** |
| `echoes_alias` | True | **False** |
| `exposes_route_limits` | True | **False** |
| `loopback_only` — every port in `PUBLISHED_PORTS` | True, 24000 | **True**, 26000 26064 26070 26080 |

What is deliberately not covered is in [`tests/README.md`](tests/README.md).

## Troubleshooting

| Symptom | Cause | Fix |
|:--|:--|:--|
| The container restarts in a loop, log says `--debug: bool value must be true, 1, yes, false, 0 or no but got ""` | `AIGW_DEBUG` is set to an empty string | set it to `false`, or remove the line |
| `Connection reset by peer` right after `up -d` | the data plane needs a few seconds after the admin port answers | probe `26000/v1/models`, not `26064/health` |
| The container restarts in a loop, log names a config file | `GATEWAY_ENGINE` is misspelled | `podman compose logs agent-router` names the file it could not open |
| An alias 404s | no `AIGatewayRoute` rule matches it — you are calling another engine's name, or it is not in this engine's config | `curl localhost:26000/v1/models` for the names this engine serves |
| `openrouter-gemma4-26b-free` 404s | **by design** — this gateway has no `extra_body`, so it cannot carry the provider pin | use it on 24000 |
| Nothing in `podman compose logs agent-router` after a request | `AIGW_DEBUG` is `false` | set it to `true` and repeat the request |
| Every call 401s on `unsloth-*` | `UNSLOTH_API_KEY` was blank when `up -d` ran, so `${UNSLOTH_API_KEY}` substituted empty | export it, run `up -d` again |
| A large prompt or a base64 image fails before reaching the model | the `ClientTrafficPolicy` buffer limit was removed or lowered | it must stay at `50Mi`; Envoy's default 32 KiB is too small |
| An unbounded reply that runs for minutes | you sent no `max_tokens` | [always send one](#always-send-max_tokens) |
| `compose exec` fails with "no such file" | the image is **distroless** — no shell, no `sh`, nothing to exec into | use `compose logs`; the generated Envoy config is inside the container at `~/.local/state/aigw/runs/0/` |
| A 400 on an `openai-*` route that works on 24000 | the gpt-5 family rejects `max_tokens`, and this gateway forwards parameters as sent | send `max_completion_tokens` |
| Grafana shows no project | no caller sent `x-project`, or the range starts before the gateway's first request | send the header; widen the range |
| Grafana shows the old dashboard after an edit | the change did not reach it through the Podman mount | `podman compose restart grafana` |
| Every route 500s after adding a `SecurityPolicy` with `apiKeyAuth` | `aigw run` hides user `Secret`s from Envoy Gateway (#3016) | remove it; caller keys need Kubernetes |
| 26064 says `OK` and 26000 never answers, after adding a rate limit | a global-rate-limit `BackendTrafficPolicy` stops Envoy starting under `aigw run` | remove it; budgets need Kubernetes |

## Layout

```text
agent-router/
├── compose.yml             agent-router · prometheus · grafana · tei.
│                            name: ai-gateway-agent-router
│                            tei is a provider: it runs ../tei/tei.sh on the host
├── .env.example            tracked; the key lines are blank BY DESIGN
├── config/                 mounted at /etc/aigw, read-only
│   ├── <engine>.yaml           lms · unsloth · ollama · tei · openrouter · openai · cerebras
│   │                            Kubernetes custom resources, ~300 lines each
│   └── all.yaml                THE DEFAULT. All seven merged — it COPIES them
├── monitoring/             the usage view, read-only mounts
│   ├── prometheus.yml          one target: the admin port, inside the compose network
│   └── grafana/                the data source, and the dashboard (upstream's + 2 panels)
└── tests/                  SEVEN folders, one per way of calling this gateway
    ├── run_all.py              runs every folder, one row each
    │                            EVERY FOLDER: settings.py (edit it when you copy the
    │                            folder), run_benchmark.py and RESULTS.md (cache and speed)
    ├── 1_http_client/          urllib, NO dependencies
    ├── 2_openai_client/        openai — chat, tools, vision, thinking, embed, the rerank
    │                            gap + the contract test
    ├── 3_langchain_langgraph/  LangChain's agent, and the same loop by hand
    ├── 4_deepagents/           a deep agent. EIGHT scenarios + its own run_all.py
    ├── 5_claude_agent_sdk/     the ANTHROPIC surface, /anthropic/v1/messages.
    │                            EIGHT scenarios + its own run_all.py
    ├── 6_codex_sdk/            the RESPONSES surface, /v1/responses
    └── 7_opencode_sdk/         an openai-compatible provider over the HTTP server API
```

**The mount is `/etc/aigw` and not `/app`.** `/app` *is* the binary in this image — the
Dockerfile copies the CLI there and sets it as the entrypoint — so mounting a directory over it
replaces the program with a folder.

There is no `discover/` here, and none in `../litellm` either since 2026-09-06.
