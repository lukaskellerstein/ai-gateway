# Step 3: Implement

- Every edit lands in your own worktree (`.worktrees/<name>`, branch `<name>`), never in
  the main checkout or another worktree — [`worktree.md`](worktree.md).
- Before changing any signature, renaming, or deleting something shared, find
  every caller with `findReferences` where the `LSP` tool is available — grep
  misses the ones spelled differently and finds ones that are not calls.
  [`lsp.md`](lsp.md)
- **Do not commit unless the user explicitly asks.**
- Write clean code from the start; refactor as you go rather than "later".
- Delete dead code. No commented-out blocks kept "just in case", no TODOs.
- Use `mermaid` for diagrams.

This repo is almost all configuration, so what those rules mean here: **a config change is
still a change, and the comments are the reasoning.** Keep them accurate rather than tidy —
every number carries a comment saying where it came from.

## Which file to edit

| Change | Goes in |
|:--|:--|
| an alias | `litellm/config/<engine>.yaml`, `agent-router/config/<engine>.yaml` **and** `agent-router/config/all.yaml` — three files |
| a model the user just downloaded, for their own use | `litellm/config/lukas.yaml` **and** `agent-router/config/lukas.yaml` — two files, both **gitignored**. Never commit them |
| a LiteLLM settings block (`router_settings`, `general_settings`, …) | `litellm/config/settings.yaml` — once; every engine file includes it |
| how an engine is chosen | the `--config` path in `litellm/compose.yml`, and `AIGW_CONFIG` in `agent-router/compose.yml` |
| an MCP server behind the gateway | `litellm/config/settings.yaml` § `mcp_servers`, **and** the `MCPRoute` + `Backend` that close EVERY `agent-router/config/*.yaml` — nine files, `lukas.yaml` included, all identical |
| the usage view — Prometheus' scrape config, Grafana's data source or dashboard | `agent-router/monitoring/`. The dashboard is upstream's JSON plus two panels; after an edit, `podman compose restart grafana` |
| an Agent Router route, backend, timeout or buffer limit | `agent-router/config/<engine>.yaml` **and** `agent-router/config/all.yaml` — Kubernetes custom resources, self-contained per engine |
| services, ports, healthchecks, env | that project's `compose.yml` — never several in one edit unless the change is genuinely several |
| anything a caller reads | the README of the gateway it concerns, or `README.md` if it is shared |

**An alias is never one edit.** Each project owns its own list and neither reads the other's.
Add it on one side only and the name answers on that port and 404s on the other, with nothing
in any log to say why — and **no test catches it**, because the shared suite that used to went
with the split. Call it on **both** ports afterwards — [`06-testing.md`](06-testing.md).

**Adding an alias is a SIX-part edit**, and skipping any part is a bug that hides:

1. the `model_list` entry in `litellm/config/<engine>.yaml`
2. its price — an unpriced route logs `$0`, which makes a budget ceiling a no-op
3. its `max_input_tokens` — what `enable_pre_call_checks` uses to catch an over-long prompt
4. the matching `AIGatewayRoute` rule in `agent-router/config/<engine>.yaml` — an exact
   `x-ai-eg-model` match, a `modelNameOverride`, and a `request` timeout
5. **the SAME rule copied into `agent-router/config/all.yaml`**, under that engine's banner. This is
   the part that is easy to miss and impossible to see: `aigw run` reads one file and Agent Router has
   no `include:`, so `all.yaml` carries its own copy of every rule. `litellm/config/all.yaml`
   needs NO edit — it includes the engine files rather than copying them
6. the alias table in `README.md` — a route nobody documents is a route nobody calls

**The alias name must carry its engine and its model** — `<engine>-<model>-<size>`, such as
`lms-qwen38-27b`. Engines: `lms`, `unsloth`, `ollama`, `tei`, `openrouter`, `openai`, `cerebras`. No
engine-neutral name, no capability name, no size-only name. Reuse the suffix the same model
already has on another engine, so the row stays one suffix.

## The two projects must stay independent

They were split on 2026-09-03 at the user's explicit request, and 2026-09-04 tested the design
both ways: `envoy/` (now `agent-router/`) was **added** without touching either existing folder, and `mlflow/` was
**deleted** without breaking anything left. **Do not re-couple them.** No shared module, no
shared `.env`, no root `compose.yml`, and nothing in one folder that reads a file in another.

**One exception, agreed on 2026-10-08: `tei/tei.sh`.** Both `compose.yml` run it as a Compose
provider, so TEI's start flags live in one place. What each gateway asks for is data in its
own `compose.yml` (`models: embed,rerank` or `embed`), never a branch in the script. It does
not license a second shared file.
The costs are known and written down; they are not a defect to fix.

Duplication between the folders is the price of that, and it is the right price. When
`mlflow/` existed, `discover/gateway_discovery.py` sat in two copies for exactly this reason —
and when the folder went, its copy went with it and nothing had to be untangled. The same logic
now applies to `agent-router/config/all.yaml`: it duplicates the seven engine files, and that
duplication is the price of `aigw run` taking one path. **Do not "fix" it with a generator** —
that was considered on 2026-09-06 and rejected, because it needs a second image in a project
whose whole point is one stock service.

## The `compose.yml` files

- **`name:` IS THE MOST DANGEROUS LINE IN THIS REPO.** `litellm/compose.yml` carries
  `name: ai-gateway`, and the volume resolves to `<project>_postgres_data`. Change that word
  and compose attaches a NEW EMPTY volume: LiteLLM migrates a fresh schema and every virtual
  key, spend log and budget ceiling is gone, with no error anywhere. `agent-router/compose.yml`
  uses `ai-gateway-agent-router`, which is what lets both run at once.
- **`./config` mounts at `/app/config`, not `/app/litellm`.** The image already ships
  `/app/litellm` — the proxy's own Python package — and mounting over it breaks the
  container. The whole directory is mounted because each engine config includes
  `settings.yaml` by relative path.
- **`config/` is a subdirectory, not the folder itself.** The folder holds `.env` now, and
  mounting it would put a secrets file inside the container.
- **There are no `profiles:` any more.** The directory is the gateway switch. Do not
  reintroduce them.
- **`agent-router/compose.yml` mounts at `/etc/aigw`, never `/app`.** `/app` IS the binary in that
  image. And `AIGW_DEBUG` must default to `false`, never to empty: aigw parses it as a bool
  and crash-loops on an empty string before reading any config.
- **`DATABASE_URL` is required, not optional.** Without it the proxy boots in no-DB mode:
  completions keep working while `/key/generate` fails with `{"error":"No connected db."}`.
  That is the worst failure for a budget guardrail — callers proceed uncapped and nothing
  looks broken.
- **`start_period: 60s`** covers first-boot schema migrations. Shorten it and a cold
  `up -d` reports unhealthy while working correctly.
- **No credential values.** `LITELLM_MASTER_KEY` is `${LITELLM_MASTER_KEY:-sk-litellm-master}`
  and the provider keys are `${..:-}`; the real values arrive from the shell.

## `litellm/` — gateway 1

`config/settings.yaml` holds the three settings blocks and the facts true of every alias
(timeouts, shadow pricing, reasoning). `config/<engine>.yaml` holds `model_list` and nothing
else. **Agent Router has no place for prices, `max_tokens` or context windows, so those live here
and only here.**

- **Do not remove the provider pin** on `openrouter-gemma4-26b-free`. `order: ["google-ai-studio"]`
  plus `allow_fallbacks: false` exists because OpenRouter load-balances its free tier and
  one provider returns tool calls as raw text with `tool_calls` absent. Nothing errors: the
  agent sees a message with no tool calls, executes nothing, and stops.
- **`success_callback` is empty on purpose.** A trace store is a *project's* system of
  record; two projects sharing one experiment namespace makes "did this get better"
  ambiguous.

**A LiteLLM feature the other gateway has no equivalent for is documented, not faked.** A
shim that half-implements one is worse than the gap, because it reads as working. That rule
outlived the gateway it was written for.

## Settings that exist for one client

Most of what breaks here breaks for **one combination**, not for the gateway: a provider, a
route, and a client. `use_chat_completions_url_for_anthropic_messages` exists for exactly
`openai/` + `/v1/messages` + the Claude Agent SDK, and is invisible to the other six test
folders. The danger is not the setting. It is that the next person makes a **different**
client pass, removes it, and nothing goes red — so the same investigation happens twice.

Three rules, and the third is the one that costs money to learn.

**1. Every non-obvious setting carries this four-field header, above the line it explains.**

```yaml
# WHY:            what breaks without it, with the measurement
# SCOPE:          provider=<prefix>  route=<endpoint>  client=<test folder>
# GLOBAL BECAUSE: the file:line proving no per-alias override exists — or delete this
#                 field, because a setting that CAN be scoped must be
# PROVEN:         date, version, alias, the numbers
# GUARDED BY:     the test that goes red if this line is deleted
```

**`GUARDED BY` is not optional, and it is the point of the whole convention.** If no test
fails when the setting is removed, the setting is already lost — write the test first. Add
a `TRIED AND REJECTED` line too, naming the dead ends and their numbers: those are what get
re-tried at midnight.

**2. Prefer a per-alias route over a global flag, always.** LiteLLM's global knobs live in
`litellm_settings` and apply to every alias at once. Where a client needs different
treatment, the honest shape is a second alias — `model_info.supported_endpoints:
["/v1/messages"]` is per-deployment and does exactly this. **That is the same shape Agent Router
already uses** with its `<alias>-anthropic` pass-through aliases, which is a good sign it
is the right one. A global flag has to justify itself in `GLOBAL BECAUSE` or it does not
belong.

**3. NEVER REVERT A FIX TO MAKE ANOTHER CLIENT PASS.** If a second client needs the
opposite of the first, that is a genuine contradiction in a global setting and flipping the
line back and forth is how the knowledge gets destroyed. Measure both directions, write
both into `litellm/README.md` § Provider × route, and keep **both** assertions in the
suite — so the conflict shows up as a red row that names itself, not as a silent
preference for whoever tested last. It is the repo's existing rule, *prove a gap, never
shim it*, applied to configuration.

**The matrix in `litellm/README.md` § Provider × route is the memory.** It records what was
tried and FAILED as well as what worked, per provider and route. Read it before
investigating anything that smells like a routing or reasoning bug, and add a row the day
you measure one — including the negative result.

## `agent-router/` — gateway 2, and the only one you could deploy

`config/<engine>.yaml` is the same Kubernetes custom-resource API a cluster would read, so
what is proven here is what would ship. Eight files: one per engine, each self-contained, plus
`all.yaml` which merges them and is the default.

- **The alias mechanism is an `AIGatewayRoute` rule**: an exact `x-ai-eg-model` header match
  plus `modelNameOverride`. An alias with no rule gets 404.
- **Three numbers differ from upstream's example and must not be lowered.** `request: 60m`
  on BOTH the route and the backend (the smaller wins, and upstream's default is 3m);
  `bufferLimit: 50Mi` on the `ClientTrafficPolicy` (Envoy's 32 KiB default fails on a base64
  image); `logging.level: error` (at `debug` Envoy dumps request headers).
- **It has no database, and no project here generates config.** Agent Router never could — another
  renderer, and the aigw image is distroless — and `litellm/` stopped on 2026-09-06.
- **`config/all.yaml` is the default and is a MERGE of the other seven.** Four resources are
  identical everywhere (`GatewayClass`, `Gateway`, `EnvoyProxy`, `ClientTrafficPolicy`) and
  appear once, taken from `lms.yaml` because it has the fullest comments; every other resource
  is already named per engine. Keep the per-engine grouping when you edit it — it is what makes
  the file diffable against the six it came from.
- **EACH ENGINE KEEPS ITS OWN `AIGatewayRoute` IN `all.yaml`, AND THAT IS FORCED.**
  `aigw-run-lms`, `aigw-run-unsloth` and so on, all attached to the same `Gateway`. An
  `AIGatewayRoute` becomes a Gateway API `HTTPRoute`, whose `spec.rules` the CRD caps at **16
  items**, and aigw adds one of its own — so **one route holds at most 15 aliases**. A single
  merged route produced 21 rules and aigw crash-looped before serving anything, measured
  2026-09-06: `HTTPRoute "aigw-run" is invalid: spec.rules: Too many: 21`. **The ceiling is per
  route, not per file.**
- **It cannot do budgets.** `QuotaPolicy` and token rate limiting need Redis plus an Envoy
  Gateway install — the Kubernetes path. Do not add a shim that pretends otherwise.

## The two `tests/`

**One folder per WAY OF CALLING the gateway, one script per KIND of call** — never per alias;
`--model` already covers "the same test on a different alias". **Each suite drives its own
gateway only**; there is no `--gateway` flag, because the folder is the answer.

```text
tests/
├── pyproject.toml          empty deps; exists so `uv run run_all.py` works here
├── run_all.py              runs every folder listed in FOLDERS
│                        EVERY FOLDER: settings.py (the ONE file that differs
│                        between the projects), run_benchmark.py, RESULTS.md
├── 1_http_client/          urllib. pyproject lists NO dependencies, deliberately
├── 2_openai_client/        openai — 01..04 plus its own run_all.py
├── 3_langchain_langgraph/  langchain + langgraph. Three demos in run.py, the
│                        third a tool behind the gateway's /mcp
├── 4_deepagents/           deepagents. EIGHT scenarios + its own run_all.py.
│                        query, todos, filesystem, tools, MCP, subagent, skill,
│                        gateway MCP
├── 5_claude_agent_sdk/     claude-agent-sdk. EIGHT scenarios + its own run_all.py.
│                        query, session, in-process MCP, stdio MCP, subagent,
│                        skill, thinking, gateway MCP. Needs the `claude` CLI
├── 6_codex_sdk/            openai-codex. FIVE scenarios + its own run_all.py.
│                        query, session, structured output, MCP wiring,
│                        gateway MCP wiring. Ships its own runtime; no npm
└── 7_opencode_sdk/         httpx. SIX scenarios + its own run_all.py.
                         query, session, agent, MCP, structured output,
                         gateway MCP. Needs the `opencode` binary
```

- **EACH FOLDER'S `settings.py` IS THE ONLY PLACE ITS GATEWAY IS NAMED** (since
  2026-09-30). URL, key, default alias, thinking level, the body every request must carry,
  and every client setting that matters for cache and speed. It is the one file that differs
  between `litellm/` and `agent-router/`, and the one a project edits after copying the folder.
  Standard library only, and it reads no `.env`. **Never bring back a shared
  `tests/gateway.py`**: a folder that imports `../gateway.py` cannot be copied alone, which
  is why it went.
- **`run_benchmark.py` IS ONE FILE WITH TWO PARTS.** The top is this client's own code; the
  bottom, between two banners, is the task, the record and the table, BYTE-IDENTICAL in all
  fourteen copies. Change the shared part in one folder and copy it to the other thirteen, or
  the `RESULTS.md` files stop being comparable. It is one file and not two by the user's
  choice (2026-09-30): a folder should hold the scripts you run, and little else.
- **EVERY SCRIPT YOU RUN STARTS WITH `run`** (2026-09-30): `run.py` in the one-script folders
  (1 and 3), `run_all.py` in the rest, and `run_benchmark.py` in all seven. A file without
  the prefix is imported, never run.
- **A new folder is two edits**: write it, and add its name to `FOLDERS` in `run_all.py`. Give
  it a `run.py` or a `run_all.py`; the runner picks whichever exists.
- **EACH FOLDER IS ITS OWN uv PROJECT.** The dependency sets have nothing in common, and a
  folder has to be readable and copyable on its own. Never merge them into one manifest.
- **EVERY FILE BUT `settings.py` IS BYTE-IDENTICAL ACROSS BOTH PROJECTS** (and `README.md`
  where the gateways genuinely differ). They name no port and no gateway. Keep it that way; a
  demo that branches on `NAME` has stopped being portable. Folder 5's one real difference —
  Agent Router resolves an `<alias>-anthropic` pass-through alias, LiteLLM calls the alias as given
  — lives in its `settings.py`. `diff -r litellm/tests/<f> agent-router/tests/<f>` is the check.
- **A folder that CANNOT work gets a script that proves it, not an empty folder.** Nothing
  needs one today — all seven run on both gateways. The rule was written for `mlflow/`, whose
  folders 5 and 6 probed for a missing route and PASSED while it was still missing, and it
  stands if the case comes up again. **Do not shim a route.**
- **A gateway that fails HALFWAY gets a SKIP, not a FAIL** — and NOTHING SKIPS ANYTHING NOW.
  `1_http_client` still guards an SSE frame carrying an `error` instead of a `delta` and would
  report SKIPPED; that guard was earned by MLflow's stream and costs two lines, so keep it.
  `5_claude_agent_sdk` used to skip two things and no longer skips either: a missing
  `<alias>-anthropic` route is a hard exit naming the file to edit, because every local engine
  can serve one, and the intermittent `400 messages.N.content.str` went away with the
  pass-through alias. **A skip is for what the gateway cannot do, never for what is merely
  flaky** — fix the flake instead.
- **The differences go in `settings.py`, as data — never in a scenario.** The vocabulary is
  shared between the projects; the calling contract is not. Six things differ (the API key,
  the model listing, what `response.model` echoes, whether a route stores a `max_tokens`,
  whether a Qwen route stores a thinking level, and whether it can rerank), and all six are declared once in that
  project's `2_openai_client/settings.py` § `CONTRACT`. A scenario applies the contract by
  spreading `**gateway.body_extras` into its request and reads nothing else.
- **Every script in `2_openai_client` is byte-identical across both projects**, `04`, `05` and
  `08` included. A script that tests an embedder or a reranker takes its alias from
  `settings.py` through `run(..., alias=…)`, because `run_all.py` hands every script a chat alias. They never name a gateway, so a scenario written for one can be copied to the
  other unchanged. Keep it that way — a scenario that reads `gateway.name` has stopped being
  portable.
- **The two contracts are genuinely different, and only TWO of the seven lines match** — the
  listing and the loopback binding. Agent Router lists its models like LiteLLM, and then checks no caller key and echoes the upstream model
  id rather than the alias. Anything written as "LiteLLM or not-LiteLLM" is wrong about it.
- **`04_gateway_contract.py` is the ONE script that is about its gateway**, and even it does
  not branch on the name: it checks the DECLARED table against observed behaviour, so a
  failure reads "the table says X and the gateway did Y". Add a difference to a table and
  add its check there, in the same commit.
- **`02_tools_call.py` checks `finish_reason` and the `tool_calls` structure**, not the
  words in the reply. A model emitting raw-text tool syntax returns a perfectly
  good-looking message — that is the failure the file exists to catch.
- **Its tools return fixed numbers.** A test calling a real API cannot tell "the gateway is
  broken" from "the market is closed".
- `2_openai_client/run_all.py` globs `NN_*.py`, so a new script there needs no edit. The
  suite-level `run_all.py` one level up uses an explicit `FOLDERS` tuple instead, because
  the order is the teaching order and a glob would not preserve it.

## The five `README.md`, and the two root documents beside them

**`README.md` at the root is the front door**, written for a stranger: what the repo is,
which gateway to pick, the shared alias table, the host-engine facts, the design decisions,
and § What was removed. Each gateway's own `README.md` carries everything specific to it — its
endpoints, its configuration table, its troubleshooting, its layout.
`benchmark/README.md` is the fourth and `tei/README.md` the fifth.

**Two root documents are NOT READMEs and must not be folded into one.**
`COMPARISON.md` answers *which gateway and when* — features, observability, measured
resources, the benchmark results, a pick-by-situation table. `TESTING.md` is the testing
handover — versions, the coverage matrix, open and fixed bugs. The front door LINKS to both
and carries only the headline; **the benchmark table lives in `COMPARISON.md` and nowhere
else.**

Keep all four slim: a new fact replaces a vaguer one rather than being appended. Deep
per-alias measurement belongs in the comments of `litellm/config/<engine>.yaml`. No absolute
home paths.

They carry **verified-on dates** against specific claims. Re-verify one and move the date;
change what it describes without re-testing and delete the claim, rather than leaving a
date vouching for something untested.

## Repository structure

```text
ai-gateway/
├── README.md               the front door and the shared vocabulary
├── COMPARISON.md           LiteLLM or Agent Router: features, resources, speed, when to
│                            pick which. THE BENCHMARK RESULTS LIVE HERE
├── TESTING.md              the testing handover: versions, coverage, open bugs
├── benchmark/              what the gateway itself costs. Calls both ports;
│                            reads no project's files. No dependencies
├── tei/                    NOT a project: tei.sh + README. Both gateways' `tei`
│                            service runs tei.sh on `up` — embedder :27000, reranker :27001
├── litellm/                compose project `ai-gateway`         PORT 24000
│   ├── compose.yml             postgres · litellm · tei (a provider). name: DO NOT RENAME
│   ├── .env.example            tracked; the key lines are blank BY DESIGN
│   ├── config/                 settings.yaml + <engine>.yaml + all.yaml, read-only
│   ├── tests/                  SEVEN uv projects, one per way of calling the gateway
│   └── README.md
├── agent-router/           compose project `ai-gateway-agent-router`
│   │                        PORT 26000/26064, Prometheus 26070, Grafana 26080
│   ├── compose.yml             agent-router · prometheus · grafana, no database ·
│   │                            tei (a provider)
│   ├── .env.example
│   ├── config/                 <engine>.yaml — Kubernetes custom resources
│   │                            + all.yaml, THE DEFAULT, which COPIES all seven
│   ├── monitoring/             the usage view: scrape config, data source, dashboard
│   ├── tests/                  the same SEVEN, all working
│   └── README.md
└── .claude/                this contract
```
