# ai-gateway

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Gateways](https://img.shields.io/badge/gateways-2-informational)
![Engines](https://img.shields.io/badge/engines-5-informational)
![Runtime](https://img.shields.io/badge/runtime-podman%20%7C%20docker-informational)
![Tests](https://img.shields.io/badge/tests-29%20scenarios%20per%20gateway-brightgreen)
![CI](https://img.shields.io/badge/CI-none%20by%20design-lightgrey)

**One OpenAI-compatible endpoint in front of every model on your machine.**

Your projects call `http://localhost:24000` and ask for a name like `lms-gemma4-e4b` or `ollama-gemma4-e4b`.
Which model that name points at is decided **here**, in this repo's config — so swapping a
model is one edit here, not an edit in every project that calls it.

```bash
curl http://localhost:24000/v1/chat/completions \
  -H "Authorization: Bearer sk-litellm-master" \
  -H 'Content-Type: application/json' \
  -d '{"model":"lms-gemma4-e4b","messages":[{"role":"user","content":"hi"}]}'
```

It supports seven engines: **LMStudio, Unsloth Studio, Ollama and TEI** on your own machine, and
**OpenRouter, OpenAI and Cerebras** in the cloud. TEI is the one that embeds and reranks, and it
does no chat. An engine is an engine — the alias prefix says
which is which, and the rest names the model: `openrouter-gemma4-26b` is the same weights as
`lms-gemma4-26b` on hardware you do not own.

**One engine runs at a time**, and one word in a `.env` picks it. That engine serves one to
seven aliases — Gemma 4 at up to three sizes, Qwen 3.8 27B, Qwen 4 35B, an embedder. To compare two engines, change
the word and `up -d` again: the names differ only in the prefix.

## What you get

- **Two gateways that share one vocabulary** — LiteLLM on 24000, Agent Router on 26000.
  Both answer the same alias names, so a caller moves between them unchanged.
- **Virtual keys, spend logs and budget ceilings** — on LiteLLM, backed by its own postgres.
  Local routes are shadow-priced, so a ceiling still trips on free traffic.
- **Every calling style is a worked example** — 37 test scenarios per gateway, from raw
  `urllib` to the Claude Agent SDK, Codex, OpenCode, LangGraph and DeepAgents.
- **Every engine at once, or exactly one** — the default config on both gateways serves all
  seven engines. Name a single engine instead and every other alias is absent, which is how you
  get a gateway that cannot reach a paid provider.
- **A local reranker** — `tei-bge-reranker-m3`, Cohere-shaped on LiteLLM's `/rerank`. Agent Router
  cannot route one, and its tests prove that rather than fake it.
- **A measured overhead of 10–20 ms**, flat, on both gateways —
  [`benchmark/`](benchmark/README.md) is the proof.
- **No build step and almost no code** — stock images, two `compose.yml`, seventeen config files
  and one shell script that starts TEI.
  There is no Dockerfile in this repo.

## One repo, separate projects

**Each gateway is its own compose project.** It has its own `compose.yml`, its own `.env`, its
own config, its own tests and its own README. You start one by entering its folder. You remove
one by deleting its folder. Nothing at the repo root starts anything.

| Folder | Port | What it is | Start it with |
|:--|:--|:--|:--|
| [`litellm/`](litellm/) | **24000** | the primary endpoint: virtual keys, spend logs, budget ceilings, `/v1/messages`, an admin UI | `cd litellm && podman compose up -d` |
| [`agent-router/`](agent-router/) | **26000** | the same alias names through [Agent Router](https://theagentrouter.ai/docs) v1.3.0 (formerly Envoy AI Gateway) in standalone mode — a real Envoy data plane, no Kubernetes. Adds Prometheus, a usage view per project on 26080, and OpenTelemetry; has no spend controls | `cd agent-router && podman compose up -d` |

**Start with `litellm/`.** It is the one every project should call, and the only one with
spend controls — `agent-router/` cannot cap a caller at all. `agent-router/` is a second implementation of
the same vocabulary, useful for comparing gateways rather than for running work through.
**[`COMPARISON.md`](COMPARISON.md) is the long answer** to which one and when.

A third gateway, the MLflow AI Gateway on port 25000, was here until 2026-09-04 and was
removed. [The bottom of this file](#what-was-removed) says why.

**`agent-router/` is the one you could actually deploy.** Its config is the same Kubernetes
custom-resource API the Agent Router controller reads in a cluster, so what is proven on
this laptop is what would ship. It is also the only one here with Prometheus metrics,
OpenTelemetry tracing and a **token count per project** — send `x-project: <name>` and
Grafana on 26080 sums it. **Agent Router is the Envoy AI Gateway, renamed upstream on
2026-09-10**; the image, the CLI and the API kept their names, and this folder was `envoy/`
until 2026-12-06. Same ports, so no caller changed.

**Both can run at the same time**, on different ports and different engines, and neither
reads a file belonging to the other. That independence has a price, and it is the one thing
to know before you add an alias:

> **An alias is one edit per gateway, and nothing checks that you did them both.** Add
> `my-alias` to `litellm/config/<engine>.yaml` only, and it answers on 24000 and 404s on
> 26000, with nothing in any log to say why. There used to be a shared test suite that
> caught this. There is not one now.

```mermaid
flowchart LR
    callers["your projects<br/>SDKs · scripts · Claude Code"]

    subgraph p1["compose project: ai-gateway"]
        direction TB
        litellm["<b>litellm</b><br/>24000 → 4000"]
        pg1[("<b>postgres</b><br/>keys · spend · ceilings")]
        litellm <--> pg1
    end

    subgraph p2["compose project: ai-gateway-agent-router"]
        direction TB
        env["<b>aigw</b><br/>a real Envoy data plane<br/>26000 → 1975 · admin 26064"]
        prom[("<b>prometheus</b> · 26070<br/>tokens per project")]
        graf["<b>grafana</b> · 26080"]
        env --> prom --> graf
    end

    engine{{"GATEWAY_ENGINE<br/>one per project"}}

    lms["<b>LMStudio</b> · :1234<br/>lms-gemma4-e4b · lms-gemma4-12b · lms-gemma4-26b · lms-nomic-embed"]
    uns["<b>Unsloth</b> · :8888<br/>unsloth-gemma4-e4b · unsloth-gemma4-12b · unsloth-gemma4-26b · unsloth-nomic-embed"]
    oll["<b>Ollama</b> · :11434<br/>ollama-gemma4-e4b · ollama-gemma4-26b · ollama-nomic-embed"]
    tei["<b>TEI</b> · :27000 · :27001<br/>tei-nomic-embed · tei-bge-reranker-m3 (24000 only)"]
    orr["<b>OpenRouter</b> · cloud<br/>openrouter-gemma4-26b · openrouter-gemma4-26b-free"]
    oai["<b>OpenAI</b> · cloud<br/>openai-gpt6-luna · openai-gpt61-terra · openai-embed3-small"]
    cer["<b>Cerebras</b> · cloud<br/>cerebras-qwen38-27b"]

    callers -->|"/v1/chat/completions<br/>/v1/messages"| litellm
    callers -.->|"/v1/chat/completions<br/>/anthropic/v1/messages · /mcp"| env
    litellm --> engine
    env --> engine
    engine -.-> lms & uns & oll & tei
    engine -.-> orr & oai & cer

    classDef onhost stroke-width:3px
    classDef paid stroke-width:3px,stroke-dasharray: 5 3
    class lms,uns,oll onhost
    class orr,oai,cer paid
```

**Exactly one engine is live per project** — the dashed edges are the ones that are not. Solid
borders are on this machine and free; dashed borders are hosted and **billed**. With a local
engine selected, that gateway has no hosted route at all: not a disabled one, an absent one.
There are no fallback chains either, so picking the engine is the only decision that can cost
money.

**Only LiteLLM runs a postgres**, and it does not publish a port. It holds the virtual keys,
the spend logs and the budget ceilings. **`agent-router/` has no database at all** — its whole
configuration is one file.

The three local engines run **natively on the host**: they need the GPU. The containers reach
them at `host.containers.internal` / `host.docker.internal`, and every `compose.yml` declares
both names so Docker and Podman behave the same. The two hosted engines need only a
key in your shell.

## Quick start

**Podman is what this repo is run with**, and `docker compose` works too — the two are drop-in
replacements here, so
swap the word and nothing else changes — and at least one local engine on the host:
[LMStudio](https://lmstudio.ai), [Ollama](https://ollama.com) or
[Unsloth Studio](https://unsloth.ai). With no local engine at all, use an OpenRouter or OpenAI
key and `GATEWAY_ENGINE=openrouter`.

```bash
cd litellm
cp .env.example .env            # the default serves EVERY engine at once
podman compose up -d            # first boot takes ~60 s: LiteLLM runs schema migrations

curl -fsS http://localhost:24000/health/readiness   # -> {"status":"healthy","db":"connected"}
```

Then get the models for **whichever engines you actually run** — three each. The default config
registers all seven engines, and an alias whose engine is not running simply fails when called;
nothing else breaks. To serve one engine only, set `GATEWAY_ENGINE` to its name.
The commands are in that engine's config file, which also carries every trap it has:
[`litellm/config/lms.yaml`](litellm/config/lms.yaml),
[`litellm/config/unsloth.yaml`](litellm/config/unsloth.yaml),
[`litellm/config/ollama.yaml`](litellm/config/ollama.yaml). The hosted engines download
nothing.

For the other gateway, do the same in `agent-router/`. It is independent: its own `.env`, its own
engine if you want a different one, and its own `up -d`.

Everything here is measured on an Apple-Silicon MacBook with 128 GB of RAM.

### Call it from code

Any OpenAI-compatible client works. Point the base URL at the gateway and ask for an **alias**.

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:24000/v1", api_key="sk-litellm-master")

reply = client.chat.completions.create(
    model="unsloth-gemma4-e4b",                 # the alias, never the model name
    messages=[{"role": "user", "content": "say hi"}],
    max_tokens=512,                     # required on 26000, optional on 24000
)
print(reply.choices[0].message.content)
```

On port 26000 the key is ignored — **Agent Router authenticates no caller at all** — and `max_tokens`
stops being optional, because Agent Router stores no route default. Each `tests/` directory is 29 more
worked examples, one per way of calling the gateway.

## Configuration

**Each project reads its own `.env`, and nothing checks that the two agree.** Copy
`.env.example` to `.env` in the folder you are starting; both example files are heavily
commented, and this table is the short version.

| Variable | Values | Default | In | Decides |
|:--|:--|:--|:--|:--|
| `GATEWAY_ENGINE` | `all` · `lms` · `unsloth` · `ollama` · `tei` · `openrouter` · `openai` · `cerebras` | `all` | both | which engines run, and so which aliases exist. `all` is a real file, `config/all.yaml`, not a list you write |
| `AIGW_DEBUG` | `false` · `true` — **never empty** | `false` | `agent-router/` | per-request logging. An empty value crash-loops the container: aigw parses it as a bool |
| `LITELLM_MASTER_KEY` | any string | `sk-litellm-master` | `litellm/` | the admin credential that mints virtual keys |
| `UNSLOTH_API_KEY` | a key | *empty* | both | Unsloth answers `401` on every route without it |
| `OPENROUTER_API_KEY` `OPENAI_API_KEY` | a key | *empty* | both | needed only when `GATEWAY_ENGINE` names that engine |

**Leave the three key lines blank.** Compose reads your shell environment first and the file
second, so an exported key reaches the container without a second plaintext copy that a
rotation will never reach. A missing key does not stop a gateway booting: the alias stays
registered and answers `401` when something calls it.

> **`all` is the default, and it registers the two paid engines.** That costs nothing —
> registering an alias is free, only a completion bills, and no alias falls back to another. For
> a gateway that cannot spend at all, name one free engine: `GATEWAY_ENGINE=lms`.

**`GATEWAY_ENGINE` names any file in `config/`, including one you never commit.** That is how
you serve *your* machine's models without putting a model list in the repo: write
`config/<yourname>.yaml`, add it to `.gitignore`, and set the word. This laptop has
`lukas.yaml` in both projects — every model downloaded in LMStudio and Unsloth Studio plus TEI's,
52 aliases on 24000 and 65 route rules on 26000. It has no OpenRouter route, but since 2026-11-04
it carries the OpenAI aliases, so it can spend.
Each gateway needs its own copy; neither reads the other's.

## Endpoints

Both gateways answer these. The full per-gateway tables — with what each route needs and what
it returns — are in [`litellm/README.md`](litellm/README.md#call-it) and
[`agent-router/README.md`](agent-router/README.md#call-it).

| What you want | LiteLLM 24000 | Agent Router 26000 |
|:--|:--|:--|
| the OpenAI route | `POST /v1/chat/completions` | same |
| embeddings, on the engine's `*-embed` alias | `POST /v1/embeddings` | same |
| rerank, Cohere-shaped, on `tei-bge-reranker-m3` | `POST /rerank` · `/v1/rerank` · `/v2/rerank` | **none** — [`agent-router/config/tei.yaml`](agent-router/config/tei.yaml) has the three attempts |
| the Responses API — the Codex SDK needs it | `POST /v1/responses` | same |
| which aliases are being served right now | `GET /v1/models` | same |
| the Anthropic route — Claude Code drives it | `POST /v1/messages`, on the plain alias | `POST /anthropic/v1/messages`, on `<alias>-anthropic` |
| the health probe | `GET /health/readiness` | `GET /v1/models` |

All six verified on both ports on 2026-09-05, engine `unsloth`; rerank on 2026-10-08, engine `tei`. **On 26000 the Anthropic route
needs the `-anthropic` name** — `unsloth-gemma4-e4b-anthropic`, not `unsloth-gemma4-e4b`. That
alias is the same model on the same engine, reached through a backend that speaks Anthropic
natively so nothing is translated; [the tests section](#what-has-actually-been-run) says what happens when
something is.

**Never probe `26064/health`.** The admin port answers `OK` several seconds before the data
plane on 26000 accepts a connection, so it goes green while the next call gets a connection
reset.

**LiteLLM alone has a control plane** — `/key/generate`, `/key/info`, `/spend/logs`,
`/model/info`, and an admin UI at `/ui` whose Logs tab carries the prompt and the response.
**Agent Router alone has Prometheus metrics** on 26064, kept by Prometheus on 26070 and drawn by
Grafana on 26080 — tokens per alias and per `x-project` header, not money.

**Both serve `/v1/decisions`** — one probability per question about one input — and only on a
hosted alias, so it bills: `openai-gpt6-luna` answered on both ports (2026-12-06).
`tests/2_openai_client/run_decisions.py` makes that one call.

**Both put MCP servers behind one endpoint, `/mcp`** (since 2026-10-07). A caller is given
one URL. The gateway lists every server's tools, renames them by server, and forwards each
call: `bench_hardware-bench_serial` on LiteLLM, which checks the caller's key there, and
`bench-hardware__bench_serial` on Agent Router, which does not. Each agent folder in `tests/`
proves it on both ports. Codex calls an MCP tool only where the engine reads its `namespace`
shape (openai/codex#19871) — Unsloth since 2026.11.13 — and the assertion is still
on a paid alias only (`TESTING.md` §5.1). `litellm/README.md` and
`agent-router/README.md` § MCP servers behind the gateway have the config.

## The aliases

Call these names, never a model name. **Both gateways use the same names**, which is the
whole reason more than one of them exists.

**Every alias names its engine** — `lms-*` is LMStudio, `unsloth-*` is Unsloth, `ollama-*` is
Ollama, `tei-*` is TEI, `openrouter-*` is OpenRouter, `openai-*` is OpenAI, `cerebras-*` is Cerebras. There is deliberately no
engine-neutral name and no capability name, so a caller always knows which engine answered
and, just as importantly, **who is being billed**. The first three are this machine and free;
the last three are the cloud and cost money.

|  | LMStudio (`:1234`) | Unsloth (`:8888`) | Ollama (`:11434`) | TEI (`:27000` `:27001`) | OpenRouter | OpenAI | Cerebras |
|:--|:--|:--|:--|:--|:--|:--|:--|
| **Gemma 4 E4B** — chat, small | `lms-gemma4-e4b` | `unsloth-gemma4-e4b` | `ollama-gemma4-e4b` | — | — | — | — |
| **Gemma 4 12B** — chat, dense | `lms-gemma4-12b` | `unsloth-gemma4-12b` | — | — | — | — | — |
| **Gemma 4 26B** — chat, large | `lms-gemma4-26b` | `unsloth-gemma4-26b` · `unsloth-gemma4-26b-fast` | `ollama-gemma4-26b` | — | `openrouter-gemma4-26b` · `openrouter-gemma4-26b-free` | — | — |
| **Qwen 3.8 27B** — chat, large | `lms-qwen38-27b` | `unsloth-qwen38-27b` | — | — | `openrouter-qwen38-27b` | — | `cerebras-qwen38-27b` |
| **Qwen 4 35B** — chat, **primary** | — | `unsloth-qwen4-35b` (24000 only) | — | — | — | — | — |
| **GPT 6** — chat, hosted | — | — | — | — | — | `openai-gpt6-luna` · `openai-gpt61-terra` | — |
| **Embed** | `lms-nomic-embed` | `unsloth-nomic-embed` | `ollama-nomic-embed` | `tei-nomic-embed` | — | `openai-embed3-small` | — |
| **Rerank** | — | — | — | `tei-bge-reranker-m3` (24000 only) | — | — | — |
| **Costs** | free | free | free | free | **paid** | **paid** | **paid** |

That is every alias this repo defines **by hand**. `GATEWAY_ENGINE` selects **one column**, so
a gateway serves one to six names at a time — never the whole table. The rows are the point:
the same model sits across a row, so changing the engine word and re-running the tests
measures the engine and nothing else. You do not need every engine — name the one you have,
and the rest are not in the config at all.

**Provider** is the prefix LiteLLM routes on — the `model:` value in
`litellm/config/<engine>.yaml`. It is in this table because it is not cosmetic: LiteLLM
picks a different upstream path per provider, so two aliases that look alike can behave
differently on `/v1/messages`. `litellm/README.md` § Provider × route has the details.

| Alias | Model | Provider | Gateways | Input | Build | Notes |
|:--|:--|:--|:--|--:|:--|:--|
| `lms-gemma4-e4b` | `google/gemma-4-e4b` | `lm_studio/` | both | 122880 | QAT | tools and vision both work |
| `lms-gemma4-12b` | `google/gemma-4-12b-qat` | `lm_studio/` | both | 253952 | QAT, Q4_0 | 12B **dense**, 7.0 GB: half the 26B's memory, but **half its decode speed** — 58–59 against 113–114 tok/s, 2026-10-03. **It reasons** here, where `lms-gemma4-26b` does not |
| `lms-gemma4-26b` | `google/gemma-4-26b-a4b-qat` | `lm_studio/` | both | 253952 | QAT | 26B MoE, ~4B active |
| `lms-qwen38-27b` | `qwen/qwen3.8-27b` | `openai/` | both | 253952 | MLX 4-bit | 27B dense, tools and vision; **it reasons** — never give it a small `max_tokens` |
| `lms-nomic-embed` | `text-embedding-nomic-embed-text-v1.5` | `lm_studio/` | both | 2048 | Q4_K_M | 768 dims, 84 MB |
| `unsloth-gemma4-e4b` | `unsloth/gemma-4-E4B-it-qat-GGUF` | `openai/` | both | 122880 | QAT | same weights as `lms-gemma4-e4b` |
| `unsloth-gemma4-12b` | `lmstudio-community/gemma-4-12B-it-QAT-GGUF` | `openai/` | both | 253952 | QAT, Q4_0 | **the same file** as `lms-gemma4-12b`: Studio lists LMStudio's folder. 58–60 against 137–198 tok/s for `unsloth-gemma4-26b`, 2026-10-03 |
| `unsloth-gemma4-26b` | `unsloth/gemma-4-26B-A4B-it-qat-GGUF` | `openai/` | both | 253952 | QAT | same weights as `lms-gemma4-26b`; **it reasons and `lms-gemma4-26b` does not** |
| `unsloth-gemma4-26b-fast` | `unsloth/gemma-4-26B-A4B-it-qat-GGUF` | `openai/` | both | 253952 | QAT | **the fast route**: the same file with thinking **off**, stored on the route — see below |
| `unsloth-qwen38-27b` | `unsloth/Qwen3.8-27B-GGUF:UD-Q8_K_XL` | `openai/` | both | 253952 | **UD-Q8_K_XL** | same model as `lms-qwen38-27b`, **not the same build**: Unsloth serves its Anthropic route for GGUF only, and the MLX build answered 503 there |
| `unsloth-qwen4-35b` | `unsloth/Qwen4-35B-A3B-GGUF` | `openai/` | **24000 only** | 1013504 | UD-Q4_K_XL | **the primary chat model since 2026-12-06.** 35B MoE, 3B active, tools and vision; **it reasons**, at `low`, `high` or `xhigh`, and at `high` when a body names no level — there is no `medium`, and Unsloth runs a caller's `medium` as `low`. See `litellm/config/unsloth.yaml` |
| `unsloth-nomic-embed` | `second-state/Nomic-embed-text-v1.5-Embedding-GGUF` | `openai/` | both | 2048 | Q8_0 | 768 dims |
| `ollama-gemma4-e4b` | `gemma4:e4b` | `openai/` | both | 122880 | **Q4_K_M** | not QAT — see below |
| `ollama-gemma4-26b` | `gemma4:26b` | `openai/` | both | 253952 | **Q4_K_M** | not QAT |
| `ollama-nomic-embed` | `nomic-embed-text` | `openai/` | both | 2048 | **F16** | 768 dims, the heaviest of the three |
| `tei-nomic-embed` | `nomic-ai/nomic-embed-text-v1.5` | `openai/` | both | 8192 | safetensors | 768 dims, on Metal; the one nomic alias with an 8192 window |
| `tei-bge-reranker-m3` | `BAAI/bge-reranker-v2-m3` | `huggingface/` | **24000 only** | 8192 | safetensors | **rerank**, not chat: a 568M multilingual cross-encoder. Cohere-shaped on `/rerank`; ignores `top_n` |
| `openrouter-gemma4-26b` | `google/gemma-4-26b-a4b-it` | `openrouter/` | both | 245760 | not stated | **$0.07 · $0.34** per 1M in·out |
| `openrouter-gemma4-26b-free` | `google/gemma-4-26b-a4b-it:free` | `openrouter/` | **24000 only** | 229376 | not stated | free, rate-limited — see below |
| `openrouter-qwen38-27b` | `qwen/qwen3.8-27b` | `openrouter/` | both | 245760 | not stated | **$0.025–$0.45 · $1.875–$4.40** per 1M in·out, by provider. LiteLLM logs OpenRouter's own `usage.cost`; the configured $0.45 · $4.40 is only the fallback. **It reasons** |
| `openai-gpt6-luna` | `gpt-6-luna` | `openai/` | both | 922000 | — | **$0.10 · $0.50** per 1M in·out, the cheapest tier; **it reasons**; **on 26000 send `max_completion_tokens`** — Agent Router forwards `max_tokens` and GPT 6 rejects it; LiteLLM rewrites it from v1.102.0 |
| `openai-gpt61-terra` | `gpt-6.1-terra` | `openai/` | both | 922000 | — | **$1.00 · $5.00** per 1M in·out, the cheapest GPT 6.1 — there is no 6.1 Luna; **it reasons**; the same `max_completion_tokens` rule on 26000 |
| `openai-embed3-small` | `text-embedding-3-small` | `openai/` | both | 8191 | — | **paid**, 1536 dims |
| `cerebras-qwen38-27b` | `qwen-3.8-27b` | `cerebras/` | both | 49152 | FP16/FP8 | **$0.99 · $1.49** per 1M in·out; ~1000 tok/s; vision (base64 only), tools; **it reasons** — send `reasoning_effort` on long-output prompts or the thinking can eat all of `max_tokens` |
| `<alias>-anthropic` | the same model as `<alias>` | — | **26000 only** | — | — | the Anthropic route for the Claude Agent SDK. Chat aliases only. **Pass-through** for `lms-*`, `unsloth-*`, `ollama-*` and `openrouter-*`, whose backends speak Anthropic natively; **translated** for `openai-*` and `cerebras-qwen38-27b`, because api.openai.com and api.cerebras.ai do not — and the `openai-*` routes then hit an upstream `thinking` bug: `400 Unknown parameter: 'thinking'`, re-measured on `openai-gpt6-luna-anthropic` 2026-11-04, see `TESTING.md` §5.2 |

Builds measured 2026-08-31 with `lms ls --json` and `ollama show`; the Unsloth figure is the
one its model card states.

`Input` is the usable prompt window: the model's context minus an output reserve — 8192 tokens
on the local routes, larger on the hosted ones. E4B caps at 131072, hence 122880.
`openai-embed3-small`'s 8191 is the model's own limit, not a subtraction.

**Every alias in the table is hand-written**, in `litellm/config/<engine>.yaml` and
`agent-router/config/<engine>.yaml`. There is no generated configuration anywhere in this repo: an
auto-discovery service in `litellm/` used to add every model an engine held on disk, and it was
removed on 2026-09-06 — see [What was removed](#what-was-removed).

**The default config serves all of them at once.** `GATEWAY_ENGINE=all` reads `config/all.yaml`
in either project. On LiteLLM that file is eight `include:` lines and copies nothing; on Agent Router
it copies the seven engine files, because `aigw run` takes one file path and Agent Router's config has
no include mechanism. **So adding an alias to Agent Router is two edits there, not one.**

**The names changed on 2026-09-29, and the old ones now 404.** Until then an alias carried only
its engine and a size, so `lms-26b` (Gemma) and `lms-27b` (Qwen) would have been one digit
apart. There is no fallback from an old name to a new one — change the caller:

| Old | New | | Old | New |
|:--|:--|:--|:--|:--|
| `lms-4b` | `lms-gemma4-e4b` | | `ollama-embed` | `ollama-nomic-embed` |
| `lms-26b` | `lms-gemma4-26b` | | `openrouter-26b` | `openrouter-gemma4-26b` |
| `lms-embed` | `lms-nomic-embed` | | `openrouter-free` | `openrouter-gemma4-26b-free` |
| `unsloth-4b` | `unsloth-gemma4-e4b` | | `openai-mini` | `openai-gpt54-mini` — **removed 2026-11-04**, use `openai-gpt6-luna` |
| `unsloth-26b` | `unsloth-gemma4-26b` | | `openai-embed` | `openai-embed3-small` |
| `unsloth-embed` | `unsloth-nomic-embed` | | `cerebras-27b` | `cerebras-qwen38-27b` |
| `ollama-4b` | `ollama-gemma4-e4b` | | `<old>-anthropic` | `<new>-anthropic` |
| `ollama-26b` | `ollama-gemma4-26b` | | | |

### The fast route

**For speed, call `unsloth-gemma4-26b-fast`** — the same model and the same loaded file as
`unsloth-gemma4-26b`, so a caller changes the name and nothing else, and switching between the
two swaps nothing. The gateway stores thinking OFF on the route, on chat, `/v1/responses` and the
Anthropic route alike. The three-turn task of `run_benchmark.py`, two runs per gateway,
2026-10-04: **1.6–1.7 s** a session against 4.8–9.7 s, 249–260 against 167–203 tok/s, 0 thinking
tokens against 556–573, every run correct. To think, call the name without `-fast`.
`tests/2_openai_client/06_thinking_off.py` is the example and the guard.

There is no `lms-` twin because none is needed: LMStudio never turns Gemma's thinking on, so
`lms-gemma4-26b` already answers this way.

### Two traps when you pick an alias

- **Thinking models spend the reply's budget on thinking, and you cannot guess which ones
  do.** Reasoning tokens come out of the same `max_tokens` allowance as the answer, so a
  ceiling set too low returns **empty content**, `finish_reason: "length"`, and no error at
  all. It is decided **per model and engine**: `unsloth-gemma4-26b` emits a reasoning block while
  `lms-gemma4-26b` on identical weights does not (2026-08-27), and `lms-gemma4-e4b` spent 65 of 70 completion
  tokens reasoning (2026-08-28). Treat every chat alias as capable of it. **On port 26000 this
  is your job** — Agent Router cannot store a per-route `max_tokens`, so the caller must send one.
- **Embedding vectors do not mix across models — or across *builds* of one model.** All three
  local embedders are nomic v1.5 at 768 dims in a **different build**: Q4_K_M on LMStudio,
  Q8_0 on Unsloth, F16 on Ollama. `openai-embed3-small` is a different model at 1536 dims. A query
  embedded with one, matched against an index built with another, returns quietly worse
  neighbours and never errors. Use one alias per index and record which.

### The two hosted engines

`openrouter` and `openai` are engines like the three local ones — one file per gateway, named
by `GATEWAY_ENGINE` — and differ in one way that is not architectural: **they bill a real
account**. Turn one on with `GATEWAY_ENGINE=openrouter` and the matching key exported. Three
things to know:

- **Do not remove the provider pin on `openrouter-gemma4-26b-free`.** It carries
  `order: ["google-ai-studio"]` and `allow_fallbacks: false`
  ([`litellm/config/openrouter.yaml`](litellm/config/openrouter.yaml)), because OpenRouter
  load-balances its free tier and one provider returns tool calls as **raw text** with
  `tool_calls` absent. Nothing errors: your agent sees a message with no tool calls, executes
  nothing, and stops. `allow_fallbacks: false` is half the pin — without it OpenRouter
  reroutes exactly when the pinned provider is busy. The price is a 429 when Google AI Studio
  is at its limit: a visible failure over an invisible one.
- **`openrouter-gemma4-26b-free` is therefore absent from `agent-router/`.** Agent Router has no `extra_body`
  equivalent, so it cannot carry the pin, and an unpinned copy would look like LiteLLM's route
  while carrying the failure the pin exists to stop. It is the one alias that 404s on 26000 by
  design.
- **On the OpenAI routes, send `max_completion_tokens`, not `max_tokens`.** The gpt-5 family
  rejects `max_tokens` outright. LiteLLM translates it, so 24000 accepts either. A gateway
  that forwards the body as sent does not, so send `max_completion_tokens` and the question
  never arises. **A client you do not control cannot be told this**: OpenCode sends the old
  name and fails on 26000 for exactly this reason, which is one of the two red cells in the
  matrix below ([`TESTING.md`](TESTING.md) § 5.3).

## Load a model first

The context limits above are only true for a model loaded with matching flags. Each engine
fails differently when the model is not there, and **only Ollama fails loudly**:

| | LMStudio (1234) | Unsloth (8888) | Ollama (11434) |
|:--|:--|:--|:--|
| Key | any string | **required** — every route 401s | ignored entirely |
| Model not loaded | JIT-loads it, quietly at 8192 context | `400 No model loaded`, unless auto-switch is on | loads it, at the model's own context |
| Models held at once | several | **one active**, chat and embedder alike — a request for another replaces it; models pre-loaded with `Keep other models loaded` stay beside it | several |
| Idle eviction | 1 h TTL on a JIT load | none — it holds until the next swap | **5 minutes**, by default |
| Reasoning on Gemma 4 | **depends on the model** — off on the 26B, on for E4B | **on** | **on** |
| Build pulled here | QAT | QAT | **Q4_K_M** |
| Source of truth | `lms ps --json` | `GET /v1/status`, with the key | `ollama ps` |

**LMStudio is the dangerous one.** It JIT-loads a model that is not resident, and a JIT load
does **not** inherit hand-load flags: a model you loaded at 262144 comes back at **8192**,
with a 1 h TTL. So a session that worked this morning fails this afternoon with nothing
changed, and the error looks like a gateway bug.

**Unsloth is the one that thrashes when more than one gateway runs.** A gateway call for a model
that is not loaded replaces its one active model, across chat and embeddings, so a second
gateway asking for a different alias swaps the model back and forth — 13-17 s a swap. The cure,
since Studio v0.1.903-beta, is to turn on `Settings → Resources → Keep multiple models loaded`
and load the models you want in Studio with **Keep other models loaded**: those stay, and a
gateway call to any of them answers with no reload (verified 2026-10-07, on 8888 and through
24000). A gateway cannot load a model that way itself. LMStudio and Ollama do not have this
problem.

Each engine's config file carries its own load commands and every trap it has, next to the
aliases they apply to — [`litellm/config/lms.yaml`](litellm/config/lms.yaml),
[`litellm/config/unsloth.yaml`](litellm/config/unsloth.yaml),
[`litellm/config/ollama.yaml`](litellm/config/ollama.yaml). Read the one you are running.

**TEI loads nothing on a call, and `up` starts it for you.** It runs one fixed model per process —
the embedder on 27000, the reranker on 27001 — and each gateway's `compose.yml` has a `tei`
service that starts the ones it needs on `podman compose up` and stops them on `down` once no
gateway uses them. **`compose restart` does not**: after a restart or a reboot, run `up -d`
again. [`tei/README.md`](tei/README.md) has the install and the checks.

## Tests

**Each project has its own suite**, and it drives its own gateway only.

```bash
cd litellm/tests && uv run run_all.py    # 7 rows against 24000
cd agent-router/tests && uv run run_all.py    # 7 rows against 26000
```

**A suite is seven folders, one per way of calling the gateway**, ordered by distance from the
wire. Each is its own uv project with its own dependencies, so a folder can be read and copied
on its own; `uv run --directory` builds whichever venv is missing, so there is no `uv sync`
step. **Each folder is an example to copy**: its own `settings.py` holds the URL, the key, the
default alias, the thinking level and every client setting that matters for the prompt cache,
and it is the one file that differs between the two projects. Copy a folder, edit that file.

| Folder | Calls the gateway with | LiteLLM | Agent Router |
|:--|:--|:--|:--|
| `1_http_client` | `urllib`, no dependencies at all | yes | yes |
| `2_openai_client` | `openai` — 4 call kinds + the contract test | yes | yes |
| `3_langchain_langgraph` | `ChatOpenAI(base_url=…)`, then the same loop by hand, then a tool from the gateway's `/mcp` | yes | yes |
| `4_deepagents` | a deep agent. **Eight scenarios: query, todos, filesystem, tools, MCP, subagent, skill, gateway MCP** | yes | yes |
| `5_claude_agent_sdk` | `ANTHROPIC_BASE_URL` → the Anthropic Messages API. **Eight scenarios**: query, session, in-process MCP, stdio MCP, subagent, skill, thinking, gateway MCP | yes | yes¹ |
| `6_codex_sdk` | a `model_providers` override → the Responses API. **Five scenarios: query, session, structured output, MCP wiring, gateway MCP wiring** | yes | yes |
| `7_opencode_sdk` | an `@ai-sdk/openai-compatible` provider. **Six scenarios: query, session, agent, MCP, structured output, gateway MCP** | yes | yes |

¹ every scenario runs on an `<alias>-anthropic` alias, because Agent Router's Anthropic→OpenAI
translation puts a `thinking` block into the OpenAI body and the **engine** rejects it — the
same 400 comes back with no gateway in the path. **All five engine configs carry those
aliases now**, and four of the five are true pass-throughs: the three local engines and
OpenRouter all serve the Anthropic Messages API natively, so nothing is translated.
The `openai-*-anthropic` aliases are the exception and must be translated, which is where the folder
fails on that one engine. The folder resolves the alias and refuses to run without it. See
`agent-router/tests/5_claude_agent_sdk/README.md`.

Every script prints the full response, so each doubles as a sample to copy from; the exit code
is `1` on any failure. **The default alias is `lms-gemma4-e4b`**, set in each folder's
`settings.py`. Override it with `--model <alias>` on `run_all.py`, or `AI_GATEWAY_MODEL=<alias>`
when you run one scenario directly.

**Each folder also has a `run_benchmark.py`** — the same three-turn task with that folder's
client, one session per model, and the first token, decode speed and cached tokens of every
request in its `RESULTS.md`. That is where to look before choosing a client and a model for a
project: the numbers, and the setup that produced them.

**This is how you compare engines.** Run a suite, change `GATEWAY_ENGINE`, `up -d`, run it
again: the `-26b` aliases are the same weights on four engines, so the difference is the
engine.

Each suite also **declares its own gateway's calling contract** and checks it, and the two are
genuinely different — Agent Router lists its models like LiteLLM and checks no key at all:

| | LiteLLM 24000 | Agent Router 26000 |
|:--|:--|:--|
| checks the caller's API key | **yes** | no |
| `GET /models` lists the aliases | **yes** | **yes** |
| `response.model` echoes the alias | **yes** | no |
| stores a per-route `max_tokens` | **yes** | no |
| you must send `max_tokens` yourself | no | **yes** |

**What no suite checks any more is that the gateways agree with each other.** Before the split
one suite ran every script against both ports and caught the alias lists drifting apart. Each
project now tests itself, and cross-gateway drift is found by calling the ports by hand.

### What has actually been run

**Every engine, on both gateways, measured 2026-09-05.** A cell is the seven folders — 29
scenarios — against that engine on that port.

| Engine | Alias driven | LiteLLM 24000 | Agent Router 26000 |
|:--|:--|:--|:--|
| `lms` | `lms-gemma4-e4b` | **7/7** | **7/7** |
| `ollama` | `ollama-gemma4-e4b` | **7/7** | **7/7** |
| `unsloth` | `unsloth-gemma4-e4b` | **7/7** | **7/7** |
| `openrouter` | `openrouter-gemma4-26b` | **7/7** | **7/7** |
| `openai` | `openai-gpt54-mini` | **7/7** | **5/7** — two upstream bugs, below |

`openai-gpt54-mini` was removed on 2026-11-04, so the `openai` row is history. The GPT 6 aliases
that replaced it have not been through the seven folders — `litellm/config/openai.yaml` has what
was measured.

The whole local matrix — six cells, 42 folder runs — went green in one uninterrupted pass.
**Proving the two paid engines cost a few cents**: OpenRouter billed **$0.0516** for the entire
session, agent loops included. That is worth knowing before anyone skips them again.

**The two red cells are both Agent Router plus hosted OpenAI, and neither is fixable in this repo:**

- **Folder 5 — `400 Unknown parameter: 'thinking'`.** Agent Router's Anthropic→OpenAI translator
  passes Anthropic's `thinking` field through verbatim. That is right for a vLLM-style backend
  and wrong for api.openai.com, which has no such parameter. `MAX_THINKING_TOKENS=0` takes it
  to 6/7 and is deliberately **not** wired in, so the gap stays visible.
- **Folder 7 — `400 Unsupported parameter: 'max_tokens'`.** OpenCode sends `max_tokens`, the
  GPT-5 family rejects it, and Agent Router is a pass-through that does not rewrite it — LiteLLM does,
  which is why the same folder is green there. It is an open OpenCode bug with nothing on this
  side to change.

The first is the reason the alias table marks the `openai-*-anthropic` aliases **translated** rather than
pass-through: api.openai.com serves no Anthropic route, so translation is the only option there.
Neither bug touches the three local engines or OpenRouter, whose backends speak Anthropic
natively.

**[`TESTING.md`](TESTING.md) is the handover document.** It carries the exact versions every
result above was measured on, every open bug with its upstream issue and a one-command
reproduction, and every fixed bug with the dead ends that did **not** work. Read it before
investigating anything that looks like a gateway fault — several things that looked like one
turned out to be the engine, the client, or a container that had never restarted. What each
suite deliberately does not cover is in each folder's own `tests/README.md`.

> **A suite's wall clock is not a gateway benchmark**, and reading it as one is a trap this
> repo fell into. A folder's seconds are dominated by building a venv, importing LangChain,
> spawning a CLI, and whether the engine had the model warm — the **same script on the same
> gateway** ranged from 5.8 s to 46.7 s over eight runs. For the gateway's own cost, see the
> next section, which measures one request and holds everything else still.

## Which gateway should you use?

**Run `litellm/`.** It is the only one with virtual keys, budget ceilings, per-request cost and
a web UI that shows you the prompt and the reply with nothing to install. Reach for `agent-router/`
when you need what LiteLLM has no answer for: a config that deploys to Kubernetes unchanged, an
MCP gateway, Prometheus metrics, or a proxy small enough that its footprint does not matter.

| | LiteLLM 24000 | Agent Router 26000 |
|:--|:--|:--|
| what it is | a **control plane** — it knows things about traffic | a **data plane** that would run in production |
| weight, measured | 2 services, a database, **~1.0 GB** RAM, 9.4 s restart | **1 service, no database, ~130 MB**, 1.3 s restart |
| shows you the traffic | **a web UI at `/ui`, out of the box** | no UI — bring Arize Phoenix, Langfuse or any OTLP collector |
| caps what a caller spends | **yes** | no, and it cannot in this mode |
| deploys to a cluster | no | **yes** |
| cost per request | 10–20 ms | 10–20 ms — **the same** |

**Never choose on speed.** Both are within 20 ms of calling the engine with no gateway at all,
and the overhead is flat — the same on a 2-token reply as on a 264-token one. The model is what
you wait for. Run the numbers yourself with [`benchmark/`](benchmark/README.md):

```bash
cd benchmark && uv run main.py --rounds 10
```

**The gateway does not change what an engine reuses from its prompt cache either — the client
does.** Every agent was run on both gateways on 2026-09-30, and the one that defeats the cache
is Claude Code as shipped: set `CLAUDE_CODE_TOTAL_TOKENS_REMINDER=off` and
`CLAUDE_CODE_ATTRIBUTION_HEADER=0` against a local engine. Each test folder's `run_benchmark.py`
measures its own client.

> **[`COMPARISON.md`](COMPARISON.md) is the full comparison** — every feature side by side, the
> observability difference in detail, the measured resource table, the benchmark, the prompt
> cache per agent, and a pick-by-situation table. Read it before committing a project to one
> of them.

## Repository layout

```text
ai-gateway/
├── README.md                   this file — the front door and the shared vocabulary
├── COMPARISON.md               LiteLLM or Agent Router: features, resources, speed, and when
│                               to choose which. The benchmark results live here
├── TESTING.md                  the handover: versions, the coverage matrix, every OPEN
│                               bug with a reproduction, every FIXED one with the dead ends
├── litellm/                    compose project `ai-gateway`            PORT 24000
│   ├── compose.yml                 postgres · litellm · tei (runs ../tei/tei.sh)
│   ├── .env.example                tracked; the key lines are blank BY DESIGN
│   ├── config/                     the alias list — YAML, one file per engine,
│   │                               plus all.yaml which INCLUDES all seven
│   ├── tests/                      SEVEN folders: raw HTTP, the OpenAI client, 5 agent SDKs.
│   │                               Each: settings.py (edit it when you copy the folder),
│   │                               run_benchmark.py and RESULTS.md (cache and speed, per model)
│   └── README.md
├── benchmark/                  what the GATEWAY itself costs — the only thing here
│                               that calls both ports. No dependencies
├── agent-router/               compose project `ai-gateway-agent-router` PORT 26000
│   ├── compose.yml                 aigw. No database · prometheus 26070 · grafana 26080
│   │                               · tei (../tei/tei.sh)
│   ├── .env.example
│   ├── config/                     the alias list — Kubernetes custom resources,
│   │                               plus all.yaml which COPIES all seven
│   ├── monitoring/                 Prometheus' scrape config, Grafana's data source and
│   │                               dashboard — the usage view per project
│   ├── tests/                      the same SEVEN, all of them working
│   └── README.md
├── tei/                        NOT a compose project: TEI runs natively, for the Metal GPU
│   ├── tei.sh                      THE ONE FILE BOTH GATEWAYS SHARE: their `tei` service
│   │                               runs it on `up` and `down` — embedder 27000, reranker 27001
│   └── README.md
└── .claude/                    the working contract for AI agents in this repo
```

**Nothing is shared between the gateway folders but `tei/tei.sh`.** Each carries everything it
needs, including its own copy of anything a sibling also uses, so either can be deleted whole.
That is not a theory: `mlflow/` was deleted on 2026-09-04 and nothing else stopped working.
`tei/tei.sh` is the one file both `compose.yml` run, so TEI's start flags live once; without
`tei/`, `up` exits 1 and each gateway still serves everything but its `tei-*` aliases.

## Design decisions

- **Each gateway is a standalone compose project.** They were one project with compose
  profiles until 2026-09-03. The profile switch was replaced by the directory you stand in:
  removing a gateway is now `rm -rf` plus a doc edit, and no project can break another by a
  bad edit. The costs are real and listed above — a `.env` each, an alias that has to be added
  twice, and no suite that checks the two agree. Adding `envoy/` (now `agent-router/`) on 2026-09-04 tested the
  design one way and **removing `mlflow/` the same day tested it the other**: both were a
  folder and a doc edit, and neither touched the other projects.
- **Agent Router runs in standalone mode, not Kubernetes.** `aigw run` reads the same
  custom resources a cluster would and starts a real Envoy from them, so the config is
  portable without the repo carrying a cluster. What it costs is spend control: `QuotaPolicy`
  and token rate limiting need Redis and an Envoy Gateway install, so budgets stay LiteLLM's
  job alone.
- **One engine at a time, and no mechanism to select more.** The alternative was a list, which
  needs something to turn that list into LiteLLM's single `--config` file — eight composed
  files, then a generator script, both of which existed and both of which are gone. One word
  in a filename needs neither. The cost is that comparing two engines is a restart rather than
  a second alias; the gain is that the whole selection mechanism is a filename.
- **A few aliases per engine, one per row of the table.** Gemma 4 at two sizes, Qwen 3.8 27B,
  an embedder — at most four. There was a twenty-alias list with a size ladder and role names;
  it was deleted on 2026-08-31, because a gateway is useless until the models are on disk, and
  the ladder was documentation of one laptop rather than a thing anyone else could run.
- **Every alias names its engine and its model.** `local` existed and hid which engine
  answered; `cheap`, `standard` and `frontier` existed and hid who was **billed**; `lms-26b`
  existed until 2026-09-29 and hid which model family answered. All three were removed for the
  same reason — a name should answer the question you would otherwise have to go and look up.
- **No alias falls back to another.** A chain would be more resilient and would break the two
  things this repo is for: a comparison stops being a comparison the moment a request can
  silently run somewhere else, and a free session can silently become a paid one.
- **No trace store for other projects.** `success_callback` in `litellm/config/settings.yaml`
  is empty on purpose, because two projects sharing one experiment namespace makes "did this
  get better" ambiguous. A trace store is a project's own system of record. Trace client-side
  instead — LiteLLM's Logs tab at `/ui` already carries the prompt and the response.
- **Ports 24000 / 26000.** The failure worth avoiding is not a loud bind error but the silent
  one — a health probe against `localhost:4000` that a *different* stack answers, going
  green. Container-internal ports are unchanged.

## Contributing

Issues and pull requests are welcome. Most changes here are an alias — a model you run that
this repo does not name yet — and there is one rule that catches everyone:

> **An alias is one edit per gateway you run — two, if you run both.** Add it to
> `litellm/config/<engine>.yaml` **and** `agent-router/config/<engine>.yaml`. Do one and the name
> answers on that port and 404s on the other, with nothing in any log to say why, and no test
> that catches it.

1. Fork, then branch — `git checkout -b feature/my-alias`.
2. Edit that engine's file — `litellm/config/<engine>.yaml`. Name it `<engine>-<model>-<size>`,
   and put it in a row the other engines share — that shape is the point. On the LiteLLM side
   an alias needs four things: the `model_list` entry, its shadow price, its
   `max_input_tokens`, and a row in the table above. Miss the price and a budget ceiling
   becomes a no-op.
3. Do the same in `agent-router/config/<engine>.yaml`. On the Agent Router side an alias is one
   `AIGatewayRoute` rule: an exact `x-ai-eg-model` match, a `modelNameOverride`, and a
   `request` timeout.
4. Prove it on **every** port you added it to — `up -d` in each folder, then
   `uv run run_all.py --model <your-alias>` in each `tests/`.
5. Open a pull request saying which engines, models and machine you ran it against.

**There is no CI.** The two suites are the whole check, and they only run against models on
your own disk — so the pull request has to carry that evidence itself. Numbers in the config
get a comment saying where they came from; a claim in this file gets the date it was verified.

The working contract for AI coding agents in this repo is [`.claude/`](.claude/), and it is
worth a read before a larger change.

## What was removed

**The MLflow AI Gateway was the third gateway here, on port 25000, until 2026-09-04.** It
served the same alias names through `mlflow/`, and the folder is gone.

It was removed because it was the weakest of the three on every measure that mattered, and it
carried the most machinery. Measured while all three ran side by side:

| | LiteLLM 24000 | MLflow 25000 | Agent Router 26000 |
|:--|:--|:--|:--|
| checks the caller's API key | yes | **no** | no |
| virtual keys, spend logs, budget ceilings | yes | **no** | no |
| stores a per-route `max_tokens`, price, timeout | yes | **no** | yes |
| `GET /models` lists the aliases | yes | **no** | yes |
| `/v1/responses` — the Codex SDK needs it | yes | **no** | yes |
| an Anthropic route — the Claude SDK needs it | yes | **no** | yes |
| SSE streaming | yes | **fails mid-stream** | yes |
| the config would run in a Kubernetes cluster | no | **no** | yes |
| test folders that ran | 7/7 | **5/7** | 7/7 |

There was no row it won. It also cost the most to keep: its own postgres, a seeding one-shot,
a second copy of the discovery prober, and about 1200 lines of Python — because the MLflow
gateway has no config file, so its alias list had to *be* code. LiteLLM and Agent Router are stock
images and config files with no code at all.

**What the two survivors are for is clearer without it.** LiteLLM is the one to run work
through: keys, ceilings, spend, an admin UI. Agent Router is the one that would actually deploy — its
config is the same Kubernetes custom-resource API a cluster reads. MLflow sat between them and
was worse at both jobs.

**What was lost with it**: the MLflow trace UI, and a third data point in the benchmark above.
Neither cost much. LiteLLM's Logs tab shows the same prompts and responses, and the benchmark's
conclusion — every gateway costs 10–20 ms, flat — did not depend on the third column.

**Auto-discovery went on 2026-09-06.** A `discover` one-shot in `litellm/` asked a local engine
over its own HTTP API what it held on disk and generated `config/discovered-<engine>.yaml`,
adding one alias per model beside the hand-written ones. Removed: the service, the module, the
`GATEWAY_DISCOVERY` variable and the generated files.

It was the last code in the repo — 561 lines of Python — and it bought a longer model
list at the cost of a second, generated vocabulary that only existed on the machine that ran
it. It also carried a trap that could not be fixed without removing the feature: compose built
the config filename from `${GATEWAY_DISCOVERY:+discovered-}`, which reacts to the word being
non-empty rather than to its meaning, so **`GATEWAY_DISCOVERY=off` switched discovery on**.

**What replaced it is `all`.** The reason to want discovery was mostly "serve everything at
once", and `GATEWAY_ENGINE=all` does that from files you can read without running anything.
What is genuinely lost is the models on your disk that no alias names — those now need a
hand-written entry, which is the point.

**`unsloth-nomic-embed-sidecar` went on 2026-10-08, with no fallback.** It was Unsloth
Studio's own embedder (`Settings -> embedding model`), which runs beside the chat model and so
evicts nothing — the reason it existed. `tei-nomic-embed` does the same job better: the same
nomic-ai weights and the same vectors (cosine 0.999998), an 8192-token window against Studio's
512, and no Studio setting that silently turns it back into a model swap. Its two callers,
`ai-agent-rag` and `ai-agent-memory`, had already moved to `tei-nomic-embed`.

## License

[MIT](LICENSE).
