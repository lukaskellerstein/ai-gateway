# ai-gateway — the working contract

## Workflow — mandatory for any prompt that changes something

If you will use Edit or Write, or run `podman compose` / `docker compose` here, complete
all five steps before reporting. Applies to every kind of work — compose, aliases, docs,
troubleshooting.

1. **Understand** → [`rules/02-understand.md`](rules/02-understand.md)
2. **Plan** → [`rules/03-plan.md`](rules/03-plan.md) *(skip for trivial changes)*
3. **Implement** → [`rules/05-implement.md`](rules/05-implement.md)
4. **Test** → [`rules/06-testing.md`](rules/06-testing.md)
5. **Report** → [`rules/08-report.md`](rules/08-report.md)

**Never report completion without bringing the gateway up and getting a real answer out of
the alias you touched.** A mistyped `api_base` parses perfectly and fails on the first
call. Verification is your job — the user should never have to ask.

Reference: [`01-project-config.md`](rules/01-project-config.md) (services, ports, engines,
aliases) · [`09-code-quality.md`](rules/09-code-quality.md) ·
[`11-communication.md`](rules/11-communication.md) ·
[`12-security.md`](rules/12-security.md) ·
[`machine-tools.md`](rules/machine-tools.md) (`nvim-tools`, `lukas-ps` — pre-approved,
read-only) · [`lsp.md`](rules/lsp.md) (no `lsp-*` plugin here, so use `grep`) ·
[`worktree.md`](rules/worktree.md) (where you may change files: your worktree under
`.worktrees/<name>`, never the main checkout).

## The repo in a dozen points

- **TWO STANDALONE COMPOSE PROJECTS, AND NOTHING AT THE ROOT.** There is no root
  `compose.yml`, no root `.env` and no root `tests/`. You start a gateway by entering its
  folder. Split 2026-09-03; the second added 2026-09-04 as `envoy/`, renamed 2026-12-06:

  | Folder | Project name | Port | Services |
  |:--|:--|:--|:--|
  | `litellm/` | **`ai-gateway`** | 24000 | `postgres`, `litellm`, and `tei` — a provider, no container |
  | `agent-router/` | `ai-gateway-agent-router` | 26000, 26064, 26070, 26080 | `agent-router` — **one gateway container, no database** — `prometheus` and `grafana`, which only read it, and `tei`, a provider |

  Only `litellm/` runs a postgres, and it does not publish a port. `agent-router/` is `aigw run`,
  Agent Router's standalone mode: a real Envoy data plane from one config file, no
  Kubernetes, no build step.

  **AGENT ROUTER IS THE ENVOY AI GATEWAY, RENAMED UPSTREAM ON 2026-09-10, AND THE FOLDER WAS
  `envoy/` UNTIL 2026-12-06.** Only the GitHub repo moved (`envoyproxy/ai-gateway` →
  `theagentrouter/agent-router`); the image `envoyproxy/ai-gateway-cli`, the `aigw` CLI, the API
  group `aigateway.envoyproxy.io` and the CRDs kept their names, so the rename was a `git mv`
  and no config changed. Same ports, so no caller changed. **The user chose Agent Router over
  agentgateway on 2026-12-06** — battle-tested (an Envoy data plane, v1.0 API stability) over
  features. agentgateway was measured the same day and has more (a UI, caller keys, budgets);
  **do not propose it again.** "Envoy" in this repo now means the proxy itself, or Envoy Gateway.
  **The image is pinned to `v1.3.0`**: `:latest` was a v1.4.0 development build on 2026-12-06.
  **`x-project: <name>` is the usage view**: `OTEL_AIGW_METRICS_REQUEST_HEADER_ATTRIBUTES`
  turns the header into a `project` label on every `gen_ai_*` metric, Prometheus (26070) keeps
  it, Grafana (26080, no login) sums it. A label, not authentication; tokens, not money.

  **A THIRD PROJECT, `mlflow/` ON 25000, WAS DELETED ON 2026-09-04.** It lost on every
  contract row and carried all the Python in the repo; the root `README.md` § What was removed
  has the table. Do not propose bringing it back, and treat any leftover reference to it as a
  doc bug.

  **THE ONE THING AT THE ROOT IS `benchmark/` (added 2026-09-04), and it is not a project.**
  It starts nothing and reads no project's files — only the two documented URLs — so the two
  stay as independent as before. It times ONE HTTP request against both ports with the engine,
  model, body and `max_tokens` held identical, and it is the closest thing here to the
  cross-gateway check that went away at the split. Results live in `COMPARISON.md`.

  **`tei/` (added 2026-10-08) IS NOT A PROJECT EITHER: `tei.sh` and a README.** TEI —
  Hugging Face Text Embeddings Inference, Homebrew 1.9.4 — runs NATIVELY, like the other three
  local engines, because a Podman container on a Mac gets Vulkan and TEI speaks only CUDA and
  Metal. One model per process: the embedder on **27000** (`tei-nomic-embed`), the reranker on
  **27001** (`tei-bge-reranker-m3`). **`podman compose up` STARTS THEM**: each `compose.yml`
  has a service `tei` that is a Compose PROVIDER, not a container — Docker Compose v5.3.1
  behind `podman compose` runs `../tei/tei.sh` ON THE HOST. LiteLLM asks for both models,
  Agent Router for the embedder alone; a config naming no TEI alias (`lms`, …) starts nothing; `down`
  stops a model once no gateway that asked for it is left (state in `/tmp/ai-gateway-tei/`).
  Measured 2026-10-08, and three things in it bite: **`restart`, `start` and a container's
  restart after a reboot do NOT call the provider** — the gateway is back and TEI is not, so
  `up -d` again; **the path resolves from where you STAND**, so `-f litellm/compose.yml` from
  the root fails; and **nothing depends on `tei`**, so a TEI failure makes `up` exit 1 while
  the gateway starts anyway.
- **`name: ai-gateway` IN `litellm/compose.yml` IS LOAD-BEARING.** The volume resolves to
  `<project>_postgres_data`, so that word is what keeps it attached to
  `ai-gateway_postgres_data` — every virtual key, spend log and budget ceiling ever issued.
  Rename the project and compose creates a NEW EMPTY volume, LiteLLM migrates a fresh
  schema, and every key other projects hold stops working. **Nothing errors.**
- **THERE IS NO `COMPOSE_PROFILES` ANY MORE.** It was the gateway switch until the split;
  the directory is now that switch. **ONE WORD** decides what a project serves, in that
  project's own `.env`:

  | Variable | Values | Default | Picks | In |
  |:--|:--|:--|:--|:--|
  | `GATEWAY_ENGINE` | `all`, `lms`, `unsloth`, `ollama`, `tei`, `openrouter`, `openai`, `cerebras` | **`all`** | which engines | both |
  | `AIGW_DEBUG` | `false`, `true` — **never empty** | `false` | per-request logging | `agent-router/` |

- **THE TWO PROJECTS CAN SERVE DIFFERENT ENGINES, and nothing notices.** Each has its own
  `.env` and its own `GATEWAY_ENGINE`. Before the split one word drove both and they could
  not diverge. If a comparison is the point, check both `.env` files first.
- **THERE IS NO AUTO-DISCOVERY ANY MORE, AND NO GENERATED CONFIG ANYWHERE.** Until 2026-09-06
  `litellm/` ran a `discover` one-shot that asked a local engine what it held on disk and wrote
  `config/discovered-<engine>.yaml`. The service, `discover/gateway_discovery.py` (561 lines,
  the LAST PYTHON IN THE REPO), the `GATEWAY_DISCOVERY` variable and the generated files are all
  gone. **Do not propose bringing it back**, and treat a leftover reference as a doc bug. The
  trap it carried is worth remembering for any future generated config: compose built the
  filename from `${GATEWAY_DISCOVERY:+discovered-}`, so **`GATEWAY_DISCOVERY=off` switched it
  ON**, and a paid engine refused to write the file compose had already named. Root `README.md`
  § What was removed has the reasoning. **`agent-router/` never had it** — its config would need
  another renderer and the aigw image is distroless with no Python to run one in.
- **`all` IS THE DEFAULT AND SERVES EVERY ENGINE AT ONCE** (since 2026-09-06). `GATEWAY_ENGINE`
  names ONE FILE — `<project>/config/<word>.yaml` — and `all.yaml` is a real file, not a list
  you write. LiteLLM's is **eight `include:` lines that copy nothing**; Agent Router's **COPIES the seven
  engine files**, because `aigw run` takes one path and Agent Router has no `include:` mechanism
  (checked against `aigw run --help`, 2026-09-06). LiteLLM serves 24 aliases on `all`, Agent Router 37
  route rules (Cerebras added 2026-09-28, Qwen 3.8 on three more engines 2026-09-29, Gemma 4
  12B on `lms` and `unsloth` 2026-10-03, `unsloth-gemma4-26b-fast` 2026-10-04, TEI 2026-10-08,
  GPT 6 in place of `openai-gpt54-mini` 2026-11-04 — **OpenAI aliases are GPT 6 or newer
  only**, by the user's choice; never add an older one back; `unsloth-qwen4-35b`, the
  user's PRIMARY chat model, 2026-12-06, LiteLLM only so far).
- **`GATEWAY_ENGINE` NAMES ANY FILE IN `config/`, AND TWO OF THEM ARE GITIGNORED.**
  `<project>/config/lukas.yaml` is the user's PERSONAL config — every chat and embedding model
  downloaded in LMStudio and Unsloth Studio on this laptop, built 2026-09-08. **52 aliases on
  LiteLLM, 65 route rules on Agent Router** (seven `AIGatewayRoute`s, 15-alias cap; `lms-1`,
  `unsloth-1` and `unsloth-2` are full; TEI's own since 2026-10-08, OpenAI's since
  2026-11-04). No Ollama, no OpenRouter, and none of Unsloth's four image models. **SINCE 2026-11-04 IT CAN SPEND MONEY** —
  it carries the three `openai-*` aliases, asked for — and a chat route that could not work was
  never written. **YOU WILL BE ASKED TO ADD MODELS TO IT**
  ("I downloaded a new model in unsloth"): that is TWO edits, `litellm/config/lukas.yaml` and
  `agent-router/config/lukas.yaml`, and on Agent Router the new rule must go in a route with room. Both files
  are in `.gitignore` and **must never be committed** — they describe one disk. LiteLLM's
  includes `settings.yaml`, `lms.yaml`, `unsloth.yaml`, `tei.yaml` and `openai.yaml`, so the
  short names keep answering;
  Agent Router's copies those rules, as `all.yaml` does. **A SECOND QUANT OF A REPO UNSLOTH ALREADY
  SERVES CHANGES WHAT A BARE NAME LOADS** (2026-10-02): Unsloth picks the first quant on disk in
  its `GGUF_QUANT_PREFERENCE`, which starts at `UD-Q4_K_XL`, so downloading that file moved
  `unsloth-qwen38-27b` from Q8 to Q4 for every caller. Pin a quant with `repo:QUANT` in the
  alias — `unsloth-qwen38-27b` carries `:UD-Q8_K_XL` since, the Q8 being the faster of the two.
- **NAMING ONE ENGINE IS STILL SUPPORTED AND IS THE MONEY GUARD.** Set `GATEWAY_ENGINE=lms` and
  every other alias is ABSENT from the running config — not disabled, absent — and a 404 on one
  is correct. That is the only way to get a gateway that cannot reach a paid provider. On `all`
  the two paid engines are REGISTERED, which costs nothing: registering is free, only a
  completion bills, and no alias falls back to another.
- **NOTHING IS SHARED BETWEEN THE FOLDERS — EXCEPT `tei/tei.sh`.** Each carries everything it
  needs, so either can be deleted whole — which is exactly what happened to `mlflow/` on
  2026-09-04, and nothing else stopped working. `discover/gateway_discovery.py` existed twice
  for that reason, and both copies are gone now. **`tei/tei.sh` is the one exception, by the
  user's choice (2026-10-08)**: both `compose.yml` run it, so TEI's start flags live once.
  Either gateway folder can still be deleted whole; deleting `tei/` makes `up` exit 1 in both
  while each gateway still serves everything but its `tei-*` aliases. Do not take the
  exception as licence for a second shared file.
- **AGENT ROUTER'S OWN TRAPS, all measured 2026-09-04 unless dated otherwise:**
  - **AN `AIGatewayRoute` HOLDS AT MOST 15 ALIASES** (measured 2026-09-06). It becomes a Gateway
    API `HTTPRoute`, whose `spec.rules` the CRD caps at **16 items**, and aigw adds one of its
    own. `agent-router/config/all.yaml` therefore carries SEVEN routes — `aigw-run-<engine>` — all
    attached to the same `Gateway`, not one merged route. A single route with all 20 rules
    crash-looped aigw before it served anything: `HTTPRoute "aigw-run" is invalid: spec.rules:
    Too many: 21: must have at most 16 items`. **The ceiling is per route, not per file.**
  - `AIGW_DEBUG` must never be EMPTY. aigw parses it as a bool and crash-loops on `""`
    before reading any config. `${AIGW_DEBUG:-false}`, not `${AIGW_DEBUG:-}`.
  - **`/health` on 26064 goes green BEFORE 26000 accepts a connection.** Probe
    `26000/v1/models` instead, which needs no key.
  - **With `AIGW_DEBUG=false` there is NO per-request logging at all.** Envoy's stdout goes
    to a file inside a distroless container. `true` gives the JSON access line AND a full
    prompt/response dump.
  - **`compose exec` cannot work** — distroless, no shell. Use `compose logs`.
  - The config mounts at `/etc/aigw`, never `/app`: `/app` IS the binary.
  - **NO CALLER KEYS, NO BUDGETS, IN STANDALONE MODE — BOTH TRIED ON v1.3.0 (2026-12-06).** A
    `SecurityPolicy` with `apiKeyAuth` turns EVERY route into a 500, keys or not: `aigw run`
    keeps user `Secret`s from Envoy Gateway (theagentrouter/agent-router#3016, open). A
    `BackendTrafficPolicy` with a global rate limit makes Envoy NEVER START, silently — 26064
    still says `OK`. `QuotaPolicy` is not translated at all. A `jwt` `SecurityPolicy` with an
    inline JWKS DOES work, and is not wired in.
  - **`increase()` DROPS A NEW SERIES' FIRST REQUEST** (2026-12-06). aigw creates a series on
    its first request, so Prometheus first sees it already counted; every new project read 0.
    The two panels by project add `max_over_time()` for a series born in the range. Created
    timestamps would be the cure and aigw sends none.
  - **Grafana does not see a dashboard JSON edited on the Mac until `podman compose restart
    grafana`** — the Podman mount does not pass the change (2026-12-06).
  - **`/v1/decisions` reaches OpenAI and Azure OpenAI only** (v1.3.0). TypeSafe's Jev through
    OpenRouter cannot work: OpenRouter wants Jev's own body and the parser rejects it.
    `run_decisions.py` in `2_openai_client` makes one paid call; `run_all.py` never runs it.
  - **The native `aigw` v1.3.0 binary binds 26000 AND the admin port on EVERY interface**
    (fixed on main 2026-12-01, unreleased). The container is safe — compose publishes on
    `127.0.0.1`. Do not document a native run before v1.4.0.
- **AN ALIAS IS THREE EDITS SINCE 2026-09-06, AND NOTHING CHECKS THAT YOU DID ALL THREE.**
  `litellm/config/<engine>.yaml`, `agent-router/config/<engine>.yaml`, **and
  `agent-router/config/all.yaml`** — which copies the engine files because `aigw run` reads one path
  and Agent Router has no `include:`. LiteLLM's `all.yaml` needs no edit: it includes the engine files,
  so an alias added there appears in `all` by itself. Miss the Agent Router copy and the name answers
  when `.env` names its engine and 404s on the default config, with nothing in any log to say
  why. The shared test suite that used to catch cross-gateway drift went with the split. Do not
  "fix" this by making one project read another's files, or by generating one of them.
- **Every alias names its engine AND its model** — `<engine>-<model>-<size>`:
  `lms-gemma4-26b`, `unsloth-qwen38-27b`, `openai-gpt6-luna`, `ollama-nomic-embed`. The
  engine is one of `lms`, `unsloth`, `ollama`, `tei`, `openrouter`, `openai`, `cerebras`. There is no
  engine-neutral name (`local` was removed), no capability name (`cheap`, `standard`,
  `frontier` were removed) and, **since 2026-09-29, no size-only name** (`lms-26b` and the
  rest, renamed with NO fallback — old names 404): the first hid which engine answered, the
  second who was billed, the third which model family. The suffix is the SAME across engines
  for the same model, so a switch of engine is a change of prefix. The old → new table is in
  root `README.md` § The aliases. **The prefix is the money warning** — the four local engines
  are free; `openrouter`, `openai` and `cerebras` bill a real account. **No alias falls back to
  another**, so a request costs money only when a caller names a route that costs money.
- **Local routes are shadow-priced** — free, but carrying a cloud twin's rate so budget
  ceilings still trip. Anything summing `/spend/logs` must say whether it reports money
  billed or the cost of the same workload in the cloud.
- **NO CODE AT ALL OUTSIDE `tests/`, `benchmark/` AND `tei/tei.sh`, since 2026-09-06.** Two `compose.yml`,
  nine YAML in `litellm/config/`, eight YAML in `agent-router/config/`, four files in
  `agent-router/monitoring/` (Prometheus' scrape config, Grafana's data source and dashboard
  provider, and upstream's dashboard JSON with two panels added), one shell script in `tei/`,
  five `README.md`. Every image is
  stock and there is no build step. Deleting `mlflow/` removed about 1200 lines of Python on
  2026-09-04 and removing `discover/` took the last 561 on 2026-09-06.
- **EACH `tests/` IS SEVEN FOLDERS, ONE PER WAY OF CALLING THE GATEWAY** (added 2026-09-04):
  `1_http_client` (urllib, **no dependencies**), `2_openai_client` (the four scripts that used
  to be `tests/` itself), `3_langchain_langgraph`, `4_deepagents`, `5_claude_agent_sdk`,
  `6_codex_sdk`, `7_opencode_sdk`. **Each folder is its own uv project** with its own
  `pyproject.toml` and `.venv`; `uv run --directory` builds whichever is missing, so there is
  no `uv sync` step. `tests/run_all.py` runs all seven. **EACH FOLDER IS A COPY-THIS EXAMPLE
  SINCE 2026-09-30**: its own `settings.py` holds the URL, the key, the default alias, the
  thinking level and every client setting that matters for cache and speed, and it is the ONE
  file that differs between `litellm/` and `agent-router/`. Nothing is shared between folders —
  `tests/gateway.py` went because a folder importing `../gateway.py` cannot be copied alone.
  **Each folder also has a `run_benchmark.py`**: the same three-turn task in all fourteen
  (its shared part, below a banner, is byte-identical everywhere), one session per model,
  first token, decode speed and cached tokens per request, written to that folder's
  `RESULTS.md`. Its setup list is what another project copies. **Every script you run starts
  with `run`** — `run.py` in folders 1 and 3, `run_all.py` in the rest. `run_cache.py`,
  `gateway_records.py` and `benchmark/cache_report.py` were replaced by it the same day.
- **ALL SEVEN FOLDERS RUN ON BOTH GATEWAYS.** That was not true of `mlflow/`, which had
  neither an Anthropic route nor `/v1/responses` (both 404, measured 2026-09-04) and carried
  two probe-only folders to prove it. Those went with the folder. **A gateway that cannot do
  something gets a script that proves it, never a shim that fakes it** — the rule stands even
  though nothing here needs it now.
- **AGENT ROUTER'S ANTHROPIC ROUTE NEEDS A PASS-THROUGH ALIAS, AND THE REASON IS THE ENGINE**
  (measured 2026-09-04). `/anthropic/v1/messages` on a plain alias TRANSLATES Anthropic →
  OpenAI, and passes the reply's own `thinking` blocks — which Agent Router builds out of the
  engine's `reasoning_content` — straight into the OpenAI body. An OpenAI `content` part may
  only be `text` or `image_url`, so the ENGINE answers `400 messages.N.content.str`. The
  identical error comes back from Unsloth on 8888 with NO GATEWAY in the path, and from
  LMStudio and Ollama too. It was intermittent, about 1 run in 5, because the engine emits
  `reasoning_content` on some replies and not others. **The cure is `<alias>-anthropic` on an
  `Anthropic`-schema `AIServiceBackend`**, present for all three local engines AND for
  `openrouter`: every one serves `POST /v1/messages` natively, so nothing is translated and
  nothing is mangled. The `openai-*-anthropic` and `cerebras-qwen38-27b-anthropic` rules EXIST
  BUT ARE NOT THIS — neither vendor serves `/v1/messages`, so those rules point at the plain
  `OpenAI`-schema backend and still translate. **Sixteen `-anthropic` rules in all, one per chat
  alias**, which is why `agent-router/config/all.yaml` has 37 and not 21. `tests/5_claude_agent_sdk`
  RESOLVES THAT ALIAS AND REFUSES TO RUN WITHOUT IT.
  **`MAX_THINKING_TOKENS=0` IS NO LONGER NEEDED** — it existed for `400 thinking.type` from
  the same translator, and the pass-through path accepts the field as sent.
- **LITELLM CARRIES REASONING ON ITS OPENAI ROUTES AND DROPS IT ON `/v1/messages`; AGENT ROUTER
  CARRIES IT ON BOTH** (measured 2026-09-04, same engine, same prompt). LiteLLM's
  `/v1/chat/completions` returned 1606 characters of `reasoning_content`; the same request
  through its Anthropic adapter came back as a text block and nothing else, 8 runs in 8.
  **It is a known upstream bug** — BerriAI/litellm#29518 and #27946, both open — where the
  adapter checks only `thinking_blocks` and never falls back to `reasoning_content`.
  `supports_reasoning: true`, `merge_reasoning_content_in_choices: true` and a generous
  `max_tokens`/`budget_tokens` were all tried and none fixes it. **It only bites the Claude
  Agent SDK**, which speaks no other route. Agent Router's `-anthropic` alias does not translate, so
  the engine's own thinking block arrives whole on all three local engines. Both folders'
  `07_thinking.py` DECLARE this as `THINKING_REACHES_CLIENT` and assert it.
- **LITELLM DROPS `reasoning_effort` ON QWEN 3.8 UNLESS THE ALIAS ALLOWS IT, AND THE
  DEFAULT IS `xhigh`** (measured 2026-09-30). `drop_params` removes the field on the
  `lm_studio/` AND the `openai/` (Unsloth) route, so every caller's level is ignored and
  Qwen thinks at `xhigh` — one agent step took 693 s and answered nothing. The cure is
  `allowed_openai_params: ["reasoning_effort"]` on `lms-qwen38-27b` and
  `unsloth-qwen38-27b`, **and on the same entries in the personal `lukas.yaml`**. The
  proof is the prompt size, because Qwen's template writes the level into the system
  prompt: 62 tokens at `xhigh`, 24 at `medium`. `2_openai_client/05_reasoning_effort.py`
  goes red without it. Agent Router passes the field untouched. **AND THE LINE BREAKS CODEX ON
  `lm_studio/`**: LiteLLM makes `/v1/responses` a chat call and passes Codex's
  `{effort, summary}` as a whole object, which LMStudio answers with a 400. So
  `lms-qwen38-27b` is the ONE `lms-*` alias on `openai/` — native `/v1/responses` — and must
  stay there while it carries the line. **Both routes also store `reasoning_effort: medium`**
  (2026-09-30): the level for a caller who sends none or whose level LiteLLM drops, which is
  what stopped Claude Code's main turns running at `xhigh`. A caller's own level still wins.
  Agent Router's Qwen routes store none — `bodyMutation` could since the fast route proved it
  (2026-10-04), but the level was never moved there — so a Qwen caller there who sends no
  level gets `xhigh` —
  `default_effort` in `2_openai_client/settings.py` declares it per project and
  `05_reasoning_effort.py` checks it.
  The full route table is in `litellm/README.md` § Provider × route.
- **THE FAST ROUTE IS `unsloth-gemma4-26b-fast`, AND EACH UNSLOTH ROUTE OBEYS A DIFFERENT
  THINKING FIELD** (measured 2026-10-04). The same file as `unsloth-gemma4-26b` with thinking
  stored OFF: a session of `run_benchmark.py` in 1.6–1.7 s against 4.8–9.7 s. Chat and
  `/v1/messages` obey `enable_thinking: false`; `/v1/responses` obeys only
  `chat_template_kwargs`, and that one loses to a caller's `reasoning_effort` on chat. So the
  route stores BOTH — `extra_body` on LiteLLM, `bodyMutation.set` on Agent Router, which overwrites
  even a caller's `enable_thinking: true` where LiteLLM lets it win.
  `2_openai_client/06_thinking_off.py` goes red without either field. No `lms-` twin:
  LMStudio never turns Gemma's thinking on.
- **A LOCAL ENGINE'S CACHE IS A PREFIX CACHE, SO NEVER REWRITE AN EARLIER PART OF A PROMPT**
  (measured 2026-09-30, both gateways). The engine reuses only what the
  new prompt shares with the last one FROM THE FIRST TOKEN; one changed character before the
  end recomputes everything after it. **The gateway does not change the reuse** — same agent,
  same model, same share through either port. **Claude Code is the client that breaks it**: a
  new `<total_tokens>` line in its system prompt after every tool result held the last turn to
  22% (Gemma) and 0% (Qwen) on LMStudio. `CLAUDE_CODE_TOTAL_TOKENS_REMINDER=off` plus
  `CLAUDE_CODE_ATTRIBUTION_HEADER=0` gave 76–93%. So: **no hook, callback or setting that
  inserts, moves or rewrites earlier messages on a local route.** `lms log stream` shows the
  engine's own prompt text — diff two consecutive prompts before guessing.
  **LiteLLM reports 0 cached tokens on every LMStudio route but native `/v1/responses`, even on
  a 98% hit**; Agent Router reports them on `/v1/messages` and `/v1/responses`.
- **UNSLOTH SOMETIMES 500s ON A VISION CALL, AND IT IS THE ENGINE** (seen 2026-09-04):
  `500 The model produced output that does not match the expected peg-gemma4 format`, from a
  request that succeeded three times out of three on retry. It surfaced through Agent Router on
  `2_openai_client/03_multimodal.py` while LiteLLM passed the same scenario in the same run.
  **Do not chase it in the gateway** — re-run first, and only investigate if it repeats.
- **PODMAN IS THE RUNTIME HERE, NOT DOCKER** (decided 2026-09-04). Both compose files work
  under either, and every instruction in the repo now says `podman compose`. The reason it
  matters is not preference but STORAGE: **each runtime keeps its own volumes**, so
  `ai-gateway_postgres_data` exists TWICE — once under Podman, once under Docker — and each
  holds a different key and spend history. Starting LiteLLM under the other runtime does not
  destroy anything, but it serves a different database, and every virtual key issued from the
  other one stops working until you switch back. Podman's copy is the one in use: 4 virtual
  keys and 2294 spend rows, checked 2026-09-04. **`podman ps` and `docker ps` each show only
  their own containers** — a gateway that looks "not running" is often running under the
  other one.
- **EVERY TEST FOLDER IS ON THE NEWEST PUBLISHED RELEASE, AND SAYS SO IN ITS MANIFEST**
  (checked against PyPI 2026-09-04; folder 6 again on 2026-09-21): deepagents 0.7.13,
  langchain 1.4.0, langgraph 1.2.11, openai 3.8.0, claude-agent-sdk 0.2.152, openai-codex
  0.155.1, langchain-mcp-adapters 0.3.2, mcp 2.1.1 (2.2.0 in `6_codex_sdk`; 1.29.1 in
  `4_deepagents` — see below). **The declared floor in each
  `pyproject.toml` IS the version that was proven**, not a historical minimum: `>=0.7.13`,
  never `>=0.6.12`. That is deliberate — a floor two years old says a test passed on
  something nobody has run. Upgrading is `uv lock --upgrade` in the folder, then raise the
  floors to whatever it resolved, then run the suite.
- **`write_todos` IS NOT IN DEEPAGENTS' DEFAULT HARNESS, AND THAT IS A PROFILE DECISION**
  (0.7.13, measured 2026-09-04). The default suite is `ls`, `read_file`, `write_file`,
  `edit_file`, `glob`, `grep`, `delete`, `execute`, `task`. Two shipped harness profiles —
  `_openai_codex` and `_nvidia_nemotron_3_ultra` — add `TodoListMiddleware`; the three
  Anthropic ones and the default do not, and a local gemma matches no profile. So
  `tests/4_deepagents/02_todos.py` adds the middleware itself. Without it the model writes
  its plan to a FILE: request satisfied, planner never touched, green row proving nothing.
- **`mcp` IS 1.x IN `4_deepagents` BECAUSE THE ADAPTER CAPS IT.** `langchain-mcp-adapters`
  0.3.2, the newest, declares `mcp>=1.24.0,<2.0.0` — upstream has not adopted mcp 2 yet.
  **The wire itself is version-agnostic**: an mcp 1.29.1 client discovered and called an mcp
  2.1.1 server across two venvs (measured 2026-09-04). `mcp_server.py` exists in two
  dialects only so each folder stays copyable on its own.
- **CODEX CANNOT CALL MCP TOOLS ON A LOCAL ENGINE, ON EITHER GATEWAY, AND IT IS AN OPEN
  UPSTREAM BUG** (re-measured 2026-09-21, codex 0.155.1). openai/codex#19871 — from 0.117.0
  Codex sends a whole MCP server as ONE tool of type `namespace`, and no local engine
  understands that shape. **THE CAUSE IS MEASURED, NOT INFERRED**: one `/v1/responses` call
  per shape, no Codex in the path, `unsloth-gemma4-26b`, the same on both ports — `namespace` gets a
  plain message, the same tool as a flat `function` gets a `function_call`. So neither gateway
  is at fault. **UNSLOTH STUDIO 2026.11.13 UNDERSTANDS THE SHAPE** (2026-12-07): one `/v1/responses` call
  per shape, `Qwen4-35B-A3B` on 8888 with no gateway, got a `function_call` for BOTH — the
  `namespace` one carrying `"namespace":"mcp__hardware"` — and Codex then RAN the tool in
  `04_mcp.py` and `05_gateway_mcp.py` on both gateways. LMStudio and Ollama were not installed
  that day, so they are unmeasured. No local alias is in `CALLS_THE_TOOL` yet: the model
  measured had no tracked alias.
  **THE ONE EXCEPTION IS LITELLM ON AN `lm_studio/` ALIAS** (2026-09-30,
  `lms-gemma4-26b`, 5 runs of 5, Agent Router 0 of 2): LiteLLM rebuilds `/v1/responses` as a chat call
  there and flattens the tools itself — at the price of no streamed tokens, ~2 300 extra prompt
  tokens and no cache count. `TESTING.md` §5.1. Nothing in Codex turns the shape off (no provider capability in 0.155.1 or
  0.156.0-alpha.16; `features.non_prefixed_mcp_tool_names` only renames it), and the real fix,
  openai/codex#26234, has had both its PRs closed unmerged. **THE FIXES THAT "WORK" ARE
  PROXIES THAT FLATTEN THE TOOLS — shims. Do not build one.** `tests/6_codex_sdk/04_mcp.py`
  therefore asserts the WIRING and PRINTS `tool really called:` every run. **THE SECOND BUG,
  openai/codex#24135, IS WORKED AROUND**: `default_tools_approval_mode = "approve"` on the MCP
  server, set in `04_mcp.py`. With it `openrouter-gemma4-26b` RAN the tool on BOTH gateways under
  approval policy `never` and a read-only sandbox (2026-09-23) — the OpenRouter route
  understands `namespace`, and `04_mcp.py` ASSERTS the call on that alias (`CALLS_THE_TOOL`).
  That is a paid run, so a free `run_all.py` does not prove the key is still there.
  **Re-check #19871 and #26234 when folder 6 comes up.** Pinning
  0.116.0, the last runtime with flat tools, is not an option: PyPI has no `openai-codex`
  0.116.x. Full record: `TESTING.md` §5.1 and §6.11.
- **OPENCODE CAN DO WHAT CODEX CANNOT: `tools={"bash": false, …}` PER PROMPT.** Switching the
  built-in tools off for one prompt leaves an MCP tool as the only way to answer, and a 4B
  model then calls it every time (measured 2026-09-04, `tests/7_opencode_sdk/04_mcp.py`
  green on both gateways). Codex has no equivalent lever, which is the practical difference
  between the two folders' MCP scenarios. **OpenCode's structured output is in
  `info.structured`, NOT in the text parts** — reading the text and calling `json.loads`
  fails even when everything worked.
- **`~/.codex/config.toml` LEAKS INTO EVERY CODEX RUN, AND AN EMPTY `CODEX_HOME` IS THE
  GUARD** (since 2026-09-23). With this machine's plugins the model was handed **~108 tools**
  — two plugin MCP servers, a Node REPL, seven Codex Apps namespaces — and the file's hooks
  ran inside every test. `mcp_servers={}` plus `plugins={}` in `config_overrides` was the
  guard until then and HAD STOPPED WORKING. `tests/6_codex_sdk/common.py` now hands the
  runtime a fresh temporary directory through `CodexConfig(env=…)`, which cuts the request to
  the **13** tools the harness needs, plus `features.plugins=false` because an empty home
  otherwise clones the plugin marketplace in the background and that clone outlives the
  runtime. It is the Codex equivalent of `setting_sources=[]`; without it a run depends on
  who is at the keyboard. Codex must WRITE there, so these tests do not run inside a
  read-only sandbox.
  **OpenCode leaks the same way, and folder 7 guards it twice** (2026-09-30): its provider id
  is `ai-gateway-<NAME>-tests`, because OpenCode MERGES `~/.config/opencode` model by model
  and that file declares `ai-gateway-litellm`/`ai-gateway-envoy` (requests inherited its
  `max_tokens: 8192`), and `OPENCODE_DISABLE_CLAUDE_CODE=1` keeps `~/.claude/CLAUDE.md` and
  every skill out of the system prompt (19048 characters with them, 9628 without).
  **And `external_directory: deny`** (2026-10-02): its default is `ask`, so a model that reads
  `/order.json` instead of `order.json` hangs a headless run on an approval nobody gives —
  `TESTING.md` §6.13.
- **BOTH GATEWAYS PUT MCP SERVERS BEHIND `/mcp`, AND THE TWO DIFFER** (since 2026-10-07).
  A caller gets one URL; the gateway renames each tool by server and forwards the call. LiteLLM:
  `litellm/config/settings.yaml` § `mcp_servers`, tools `<server>-<tool>`, the caller's key
  checked in `x-litellm-api-key`. Agent Router: an `MCPRoute` + `Backend` closing EVERY
  `agent-router/config/*.yaml` — **nine identical copies**, `lukas.yaml` included — tools
  `<backend>__<tool>`, no caller check. **`--mcp-config` is IGNORED** when `aigw run` gets a
  config path. **AGENT ROUTER SENDS `Host` WITH NO PORT**, so an MCP SDK server answers `421` unless
  it allows the bare container name. The one server is the test `bench_hardware` /
  `bench-hardware` on **24090 / 26090**, up only while a test runs — so between runs LiteLLM
  lists `tools: []` and Agent Router answers `500 failed to create MCP session to any backend`, both
  correct. Each agent folder has ONE scenario that starts it and calls through `/mcp`; Codex
  calls the tool only where the engine reads its `namespace` shape (openai/codex#19871) —
  Unsloth since 2026.11.13, gateway or not. **CODEX DROPPED AGENT ROUTER'S WHOLE TOOL LIST
  UNTIL v1.3.0**: the `tools/list` result carried `"cacheScope":""` (2026-10-07). v1.3.0 sends
  `"public"`, and Codex 0.155.1 lists and calls the tool through it (2026-12-07). `TESTING.md` §5.7.
- **BOTH GATEWAYS STREAM CORRECTLY** with the byte-identical `1_http_client` script.
  `run.py` still guards against an SSE frame carrying an `error` instead of a `delta` and
  reports SKIPPED — the deleted MLflow gateway failed exactly that way
  (`KeyError: 'finish_reason'`). Keep the guard; it costs two lines.
- **THE GATEWAY ITSELF COSTS 10-20 ms, MEASURED, AND THE TWO ARE WITHIN 10 ms OF EACH
  OTHER** (`benchmark/`, 10 rounds, 2026-09-04). The overhead is FLAT — the same on a 2-token
  reply as on a 264-token one, and the same on a 4 KB prompt as on a tiny one. **Never quote a
  test folder's wall clock as a gateway speed**: it is dominated by venv builds, imports, CLI
  spawns and the engine's warm/cold state, and the SAME script on the SAME gateway measured
  5.8 s to 46.7 s over eight runs. Choose a gateway on features; the proxy is not what you
  wait for.
- **`max_tokens` MUST BE SENT EXPLICITLY IN ANY COMPARISON.** LiteLLM stores a route default
  and Agent Router stores none, so a body without a ceiling asks LiteLLM to do LESS WORK. That one
  control is the difference between a benchmark and a number.
- **TEI RERANKS ON LITELLM ONLY, AND AGENT ROUTER'S GAP IS MEASURED, NOT ASSUMED** (2026-10-08).
  LiteLLM's `huggingface/` provider takes Cohere's `documents` on `/rerank`, `/v1/rerank` and
  `/v2/rerank`, sends TEI's `texts`, and maps the bare `[{index, score}]` back — but **drops
  `top_n`**, so every document comes back. Agent Router's only rerank route, `/cohere/v2/rerank`,
  reaches TEI and then cannot decode its array (`500 Mismatch type cohere.RerankV2Response`);
  a plain `HTTPRoute` beside it gets `404 unsupported path`, because the AI filter covers every
  listener. `agent-router/config/tei.yaml` keeps all three attempts, and `08_rerank.py` checks the
  ABSENCE there (`reranks: False` in `CONTRACT`). **A Lua or ExtProc rewrite would be a shim —
  do not build one.** TEI #683 (a Cohere-shaped route, milestone v1.10.0) is what would close
  it; re-check when TEI upgrades. **TEI caps a request at 32 inputs** and answers `422` above
  it, so `tei.sh` raises it — 128 documents per rerank, 2048 inputs per embed. **Its first
  start downloads the model**: 651 s for the reranker's 2.3 GB here. **Rerank time is linear in
  the documents**, about 40 ms per 179-token one: 20 in 0.76 s on an idle GPU, ~1.0 s while
  Unsloth held it 84% busy — it shares the GPU with the chat engines.
- **Ports 24000 / 26000 are deliberate.** The failure avoided is not a bind error but the
  silent one: a health probe against `localhost:4000` that another stack answers, going
  green. 25000 is now free — it was the deleted MLflow gateway's. 27000 / 27001 are TEI's,
  bound to `127.0.0.1` by its own `--hostname`. 26070 / 26080 are Agent Router's Prometheus and
  Grafana (approved 2026-12-06). **EVERY PORT IS PUBLISHED ON
  `127.0.0.1` ONLY** (since 2026-10-07): a bare `"24000:4000"` answered on the Mac's network
  address, and Agent Router checks no caller. Containers still reach both as
  `host.containers.internal`. `2_openai_client/04_gateway_contract.py` goes red if any port in
  that folder's `PUBLISHED_PORTS` opens — add a new port there in the same edit.
- **Health**: `curl -fsS http://localhost:24000/health/readiness` →
  `{"status":"healthy","db":"connected"}`. Use readiness, not liveliness — only readiness
  reports the database, and a proxy that booted without one still serves completions. First
  boot takes ~60 s for schema migrations. **Agent Router: probe `26000/v1/models`, NOT
  `26064/health`** — the admin port answers before the data plane does.

Full facts → [`rules/01-project-config.md`](rules/01-project-config.md).

## Standing authorizations — do NOT ask before doing these

**Read-only, always safe:** `podman compose ps | config | logs` **from inside a gateway
folder**; `curl` against 24000 (`/health/readiness`, `/health`, `/model/info`, `/key/info`,
`/spend/logs`, completions) and 26000 (`/v1/models`, completions) / 26064 (`/health`,
`/metrics`) / 26070 (Prometheus' query API) / 26080 (Grafana's API, as the anonymous viewer);
`cd litellm/tests && uv run run_all.py`, and the same in `agent-router/tests`
(no `uv sync` — each of the seven folders builds its own venv on first `uv run`);
`lms ps --json`; `ollama ps | list`; `podman compose exec postgres psql -U postgres -c
"SELECT ..."` — **`SELECT` only**; `git status | diff | log`; reading any file here.
**`litellm/.env` and `agent-router/.env` are denied to you — ask the user what is in them.**

> **`compose config` PRINTS SECRETS.** Compose reads the shell first, and `~/Projects/.envrc`
> exports the real provider keys — so a bare `compose config` dumps `UNSLOTH_API_KEY` and the
> rest in plaintext into the transcript. Filter it (`| grep -v API_KEY`) or use
> `compose config --services`. This happened on 2026-09-03 and cost a key rotation.

Calling a **free** alias to check something is always fine. A **paid** one
(`openrouter-*`, `openai-*`) costs money, so keep it to one short call.

**Pre-approved mutations:** editing `litellm/`, `agent-router/`, `benchmark/`, `README.md`,
`LICENSE`, `.claude/`; `up -d`, `restart`, and `down` **without `-v`** in either project;
bringing a gateway up on another engine for a test — **then putting it
back the way you found it**; minting a virtual key that carries **both** `max_budget` ≤ 2.00
and `duration` ≤ `7d`.

## Requires confirmation — always ask first

- **Changing `name:` in `litellm/compose.yml`.** It silently detaches the postgres volume
  holding every virtual key, spend log and budget ceiling. See point 2 above.
- **`down -v`**, or anything else removing a `postgres_data` volume. On the LiteLLM project
  it destroys every virtual key, all spend history and every budget ceiling, unrecoverably —
  the keys other projects hold stop working at that moment.
- **Removing or weakening the provider pin** (`order: ["google-ai-studio"]`,
  `allow_fallbacks: false`) in `litellm/config/openrouter.yaml`. It looks like dead
  configuration and is the only thing preventing raw-text tool calls that make agents
  silently do nothing.
- **Selecting a paid engine** — `GATEWAY_ENGINE=openrouter` or `openai` — in a project the
  user did not ask to make billable. Bringing one UP without calling it spends nothing and is
  how `agent-router/config/openrouter.yaml` and `openai.yaml` were checked; a COMPLETION through one
  is what costs money.
- **Changing `LITELLM_MASTER_KEY`**, or minting a key with no `max_budget` or no
  `duration`. Both hand out spend against real provider accounts.
- **`lms load` / `lms unload`** on the host. It can evict a model another session is
  mid-request against, and several sessions run here at once.
- **Changing the published ports**, or publishing a `postgres`. Both re-enter the collision
  the 2xxxx band exists to avoid.
- **Removing the `ai-gateway-mlflow_postgres_data` and `ai-gateway-mlflow_mlflow_artifacts`
  volumes.** The `mlflow/` folder went on 2026-09-04 and these two outlived it, holding that
  gateway's endpoints and traces. Nothing reads them, and nothing will — but deleting a volume
  is unrecoverable, so ask.
- Setting `lms-gemma4-26b`'s `*_cost_per_token` to `0`. It silently disables every budget ceiling
  for local traffic.
- **Re-coupling the projects** — a shared module, a shared `.env`, a root `compose.yml`, or
  anything in one folder that reads a file in another. `tei/tei.sh` is the one agreed exception. The separation was asked for
  explicitly; its costs are known and documented.
- `git push`, force-push, branch deletes. **Never commit unless the user explicitly asks.**
- Anything touching secrets, TLS material or credential files →
  [`12-security.md`](rules/12-security.md).

When in doubt, ask. **Every project on this laptop calls this gateway** — a bad edit here
does not break one repo, it takes LLM access away from all of them at once.
