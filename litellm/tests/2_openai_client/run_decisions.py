"""The Decisions API — one question about one input, answered with a probability. BILLS.

`POST /v1/decisions` sends an input and a list of questions, and gets one answer per
question back: for a `predicate` question, the probability that it is true. It is a
classifier call, not a chat — no reply text, no output tokens worth counting.

IT COSTS MONEY, SO run_all.py NEVER RUNS IT. No local engine serves the route, so
the alias is a hosted one: settings.DECISIONS_MODEL, `openai-gpt6-luna` by default,
AI_GATEWAY_DECISIONS_MODEL to change it. One short call — 169 input tokens and 0
output on 2026-12-06. `--model` is ignored, because run_all.py's chat alias could
not answer.

THE OPENAI SDK HAS NO decisions RESOURCE (openai 3.8.0), so the call goes through the
client's own `post`, which keeps the base URL, the key and the retries of every other
script here.

WHAT EACH GATEWAY CAN SEND IT TO is the real difference, and it is not checked here:
Agent Router v1.3.0 passes the route to OpenAI and Azure OpenAI only, and rejects the
body of TypeSafe's Jev through OpenRouter (`Mismatch type []openai.DecisionQuestion`);
LiteLLM lists OpenRouter and TypeSafe among its providers. Each project's README has
the measurement.

    uv run run_decisions.py
"""

import sys

from common import Gateway, check, client_for, run
from settings import DECISIONS_MODEL

INPUT = "Ticket: The export job hangs at 99% and never finishes."
QUESTION = {"type": "predicate", "name": "defect", "instructions": "Does this ticket report a defect?"}


def scenario(gateway: Gateway, model: str) -> str:
    reply = client_for(gateway).post(
        "/decisions",
        body={"model": model, "input": INPUT, "questions": [QUESTION]},
        cast_to=object,
    )
    print(f"--- reply: ---\n{reply}")

    answers = reply.get("answers") or []
    check(len(answers) == 1, f"one question was asked and {len(answers)} answers came back: {reply}")
    answer = answers[0]
    probability = answer.get("probability")
    check(
        answer.get("name") == QUESTION["name"] and isinstance(probability, (int, float)),
        f"the answer should name {QUESTION['name']!r} and carry a probability: {answer}",
    )
    # The ticket IS a defect. Below one half means the question or the input did not
    # reach the model intact, which is a gateway fault rather than a judgement.
    check(0.5 < probability <= 1.0, f"an obvious defect was judged {probability}")
    usage = reply.get("usage") or {}
    return f"{QUESTION['name']}={probability}  input_tokens={usage.get('input_tokens')}  model={reply.get('model')}"


if __name__ == "__main__":
    sys.exit(run(scenario, "Decisions — one predicate, one probability (BILLS)", alias=DECISIONS_MODEL))
