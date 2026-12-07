"""How Codex reaches the gateway, and the machinery every scenario shares.

THIS FILE IS BYTE-IDENTICAL IN BOTH PROJECTS, like every file here but one:
the gateway — its URLs, key, alias, thinking level and timeout — is in
settings.py, the one file to edit when you copy this folder.

CODEX SPEAKS THE RESPONSES API AND NOTHING ELSE. `WireApi` in the Codex source
has exactly one variant, `Responses`; the `chat` variant older guides configure
was removed. So a gateway without `POST /v1/responses` cannot host Codex at all,
however well it serves chat completions. Both gateways here serve it.

HOW THE GATEWAY IS SELECTED: one `--config` line per key, exactly the keys
`~/.codex/config.toml` uses. `CodexConfig.config_overrides` turns each string
into a `--config key=value` argument on the runtime it spawns, so nothing is
written to your `~/.codex` and a run cannot disturb your own Codex setup.

AN EMPTY `CODEX_HOME` IS NOT OPTIONAL, and it is the thing to copy. Codex reads
`$CODEX_HOME/config.toml` — `~/.codex` by default — into every run, so a
developer with plugins installed hands the model their whole toolbox. On this
machine that was **~108 tools** on 2026-09-21: two plugin MCP servers, a Node
REPL, seven Codex Apps namespaces, and a full Playwright API before that. A
small model cannot find one MCP tool in that crowd. The file also carries
hooks, which then RAN inside every test. `mcp_servers={}` plus `plugins={}` in
the overrides used to be the guard and no longer is — that is exactly what
leaked. A fresh temporary directory cuts the request to the 13 tools the
harness itself needs (read from LiteLLM's request log, 2026-09-23 — the body
is Codex's, whichever gateway receives it), and the custom
provider still authenticates because the key arrives by ENVIRONMENT VARIABLE,
not from that file. This is the Codex equivalent of `setting_sources=[]` in
folder 5, and without it the run depends on who is sitting at the keyboard.
"""

from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from openai_codex import (
    ApprovalMode,
    Codex,
    CodexConfig,
    Sandbox,
    TurnResult,
)

from settings import (
    API_KEY,
    CONTEXT_WINDOW,
    MCP_SERVER_PORT,
    MODEL,
    NAME,
    REASONING_EFFORT,
    REQUEST_TIMEOUT_SECONDS,
    RESPONSES_BASE_URL,
)

HERE = Path(__file__).resolve().parent

# Codex reads the key from an ENVIRONMENT VARIABLE THAT IT NAMES, never from the
# config value itself — `experimental_bearer_token` exists but the docs
# discourage it. A dedicated name is used rather than AI_GATEWAY_KEY so that
# nothing here depends on how the surrounding shell happens to be set up.
CODEX_KEY_ENV = "AI_GATEWAY_CODEX_KEY"

# THE ISOLATION — see the note at the top. One fresh directory per test process,
# removed when the interpreter exits, so no run inherits another's remembered
# approvals or session state either. The runtime needs to WRITE here (sqlite
# state, logs), which is why these scripts do not run inside a read-only sandbox.
CODEX_HOME = tempfile.TemporaryDirectory(prefix="ai-gateway-codex-")

# What the spawned runtime sees on top of this process's own environment.
RUNTIME_ENV = {CODEX_KEY_ENV: API_KEY, "CODEX_HOME": CODEX_HOME.name}

PROVIDER = "ai_gateway"

# THE THINKING LEVEL (settings.py), in Codex's own config key. Codex sends it as
# `reasoning: {effort, summary: "auto"}` in every request.
EFFORT_OVERRIDES: tuple[str, ...] = (
    (f'model_reasoning_effort="{REASONING_EFFORT}"',) if REASONING_EFFORT else ()
)

# Scenario 04 spawns this file as a SEPARATE PROCESS and Codex talks to it over
# stdio. It writes a marker when it starts, which is what 04 asserts on. Scenario 05
# runs the SAME file over HTTP, behind the gateway — `gateway_mcp_server`.
STDIO_SERVER = HERE / "mcp_server.py"
START_MARKER = HERE / ".mcp_server_started"


def codex_config(alias: str) -> CodexConfig:
    """Every `--config` line the runtime needs to reach this gateway.

    `model_context_window` is set because Codex uses it to decide when to
    compact a conversation — see CONTEXT_WINDOW in settings.py.

    RETRIES ARE OFF, as everywhere in these tests: a retried request hides the
    failure a test exists to find, and in the benchmark a retry would hide inside
    one request's time. Codex retries a failed request and a dropped stream by
    default.
    """
    return CodexConfig(
        env=RUNTIME_ENV,
        config_overrides=(
            f'model_providers.{PROVIDER}.name="AI Gateway ({NAME})"',
            f'model_providers.{PROVIDER}.base_url="{RESPONSES_BASE_URL}"',
            f'model_providers.{PROVIDER}.wire_api="responses"',
            f'model_providers.{PROVIDER}.env_key="{CODEX_KEY_ENV}"',
            f"model_providers.{PROVIDER}.stream_idle_timeout_ms={int(REQUEST_TIMEOUT_SECONDS * 1000)}",
            f"model_providers.{PROVIDER}.request_max_retries=0",
            f"model_providers.{PROVIDER}.stream_max_retries=0",
            f'model_provider="{PROVIDER}"',
            f'model="{alias}"',
            f"model_context_window={CONTEXT_WINDOW}",
            # An EMPTY home is not a QUIET one: on first start Codex clones the
            # curated plugin marketplace into `$CODEX_HOME/.tmp/plugins-clone-*`
            # in the background, and that clone outlives the runtime — the temp
            # directory's cleanup then raced with it and failed (2026-09-23).
            # The tests want no plugin at all, so the feature is off.
            "features.plugins=false",
        )
        + EFFORT_OVERRIDES,
    )


def start_thread(codex: Codex, alias: str, **overrides: Any) -> Any:
    """A thread with the safe defaults every scenario wants.

    `read_only` because this is a transport test, not a coding session — a 4B
    model let loose on the repo is a second failure mode nobody asked for.
    `deny_all` because a headless run must never block waiting for a keypress.
    """
    settings: dict[str, Any] = {
        "model": alias,
        "sandbox": Sandbox.read_only,
        "approval_mode": ApprovalMode.deny_all,
    }
    settings.update(overrides)
    return codex.thread_start(**settings)


@contextmanager
def gateway_mcp_server() -> Iterator[None]:
    """Run `mcp_server.py` over HTTP, on the port the GATEWAY expects, for one scenario.

    THE AGENT IS NEVER TOLD THIS PORT. The gateway's own config points at it — an
    `mcp_servers` entry on LiteLLM, an `MCPRoute` on Agent Router — and the agent gets only
    `MCP_URL`, so a scenario that passes made its calls THROUGH the gateway.

    A PORT THAT IS ALREADY TAKEN FAILS LOUDLY, rather than testing a server some
    other run left behind.
    """
    if _listening(MCP_SERVER_PORT):
        raise RuntimeError(f"port {MCP_SERVER_PORT} is already in use: another run, or a server left behind")
    with tempfile.TemporaryFile() as log:
        server = subprocess.Popen(
            [sys.executable, str(STDIO_SERVER), "--http", str(MCP_SERVER_PORT)], stdout=log, stderr=log
        )
        try:
            deadline = time.monotonic() + 30
            while not _listening(MCP_SERVER_PORT):
                if server.poll() is not None or time.monotonic() > deadline:
                    log.seek(0)
                    output = log.read().decode(errors="replace")
                    raise RuntimeError(f"mcp_server.py never listened on {MCP_SERVER_PORT}:\n{output}")
                time.sleep(0.2)
            yield
        finally:
            server.terminate()
            server.wait(timeout=10)


def _listening(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def items_of(result: TurnResult) -> list[str]:
    """The kind of every item in a turn — `agentMessage`, `mcpToolCall`, …"""
    return [item.root.type for item in (result.items or [])]


def report(label: str, result: TurnResult) -> None:
    """One line per turn, in the same shape for every scenario."""
    print(f"  {label:12s} items={','.join(items_of(result)) or '-'}")
    print(f"  {'':12s} {str(result.final_response).strip()[:160]!r}")


def says(result: TurnResult, value: str) -> bool:
    """Is `value` in the reply, ignoring case, Markdown bold and digit commas?"""
    text = str(result.final_response or "").lower().replace("*", "").replace(",", "")
    return value.lower() in text


Scenario = Callable[[str], str]


def run(scenario: Scenario, description: str) -> int:
    """Parse `--model`, drive one scenario, print one PASS/FAIL row."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--model", default=MODEL, help=f"alias to call (default: {MODEL})")
    args = parser.parse_args()

    title = description.strip().splitlines()[0]
    print(f"\n{'=' * 70}\n{title}")
    print(f"{NAME} -> {RESPONSES_BASE_URL}/responses  model={args.model}\n{'=' * 70}")

    started = time.perf_counter()
    try:
        summary, passed = scenario(args.model), True
    except Exception as error:  # noqa: BLE001 — a failing scenario reports, it does not crash
        summary, passed = f"{type(error).__name__}: {error}", False
    seconds = time.perf_counter() - started

    print(f"\n{'-' * 70}")
    print(f"{'PASS' if passed else 'FAIL'}  {NAME:8s} {seconds:6.1f}s  {summary}")
    return 0 if passed else 1
