"""Run the golden question set against the agent: `rift eval`."""

import json
import re

from pydantic import BaseModel
from pydantic_ai import Agent

from .agent import build_agent, build_model, extract_trace
from .config import GOLDEN_PATH
from .db import connect

_CITATION = re.compile(r"§\s*(\d{3}(?:\.(?:\d+|[a-z]))*)")
_CARD_CODE = re.compile(r"\b[a-z]{3}-[a-z0-9]{2,4}-\d{3}\b")
_FRENCH_WORDS = set(
    "le la les des de du une un est et pour que qui dans vous pas sur avec au ce "
    "cette sont peut cartes carte règle règles".split()
)
_CLARIFY_HINTS = (
    "?",
    "tell me",
    "tell you",
    "i need",
    "let me know",
    "could you",
    "can you tell",
    "need more",
    "need to know",
    "dis-moi",
    "précise",
    "indique-moi",
)


class Verdict(BaseModel):
    faithful: bool
    concise: bool
    reason: str


JUDGE_INSTRUCTIONS = """\
You grade answers from a Riftbound TCG assistant.
Use the expected facts as ground truth.
- faithful: every claim in the answer is consistent with the expected facts and
  the answer addresses the question. Extra correct detail or omitted nuance is fine.
- concise: brief, direct, short sentences, no filler or lists of side notes.
Keep `reason` to one short sentence."""


def load_cases(path=GOLDEN_PATH) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def check(case: dict, answer: str, trace: list[dict]) -> list[str]:
    failures: list[str] = []
    cited = set(_CITATION.findall(answer))
    codes = set(_CARD_CODE.findall(answer.lower()))
    tools = {call["tool"] for call in trace}
    lower = answer.lower()

    if "cites_any" in case and not any(
        cited_rule == expected or cited_rule.startswith(expected + ".")
        for cited_rule in cited
        for expected in case["cites_any"]
    ):
        failures.append(
            f"cites {sorted(cited) or 'none'}, expected one of {case['cites_any']}"
        )
    if "cards_any" in case and not codes & set(case["cards_any"]):
        failures.append(
            f"cards {sorted(codes) or 'none'}, expected one of {case['cards_any'][:3]}"
        )
    if "contains_any" in case and not any(
        s.lower() in lower for s in case["contains_any"]
    ):
        failures.append(f"missing any of {case['contains_any']}")
    if "must_contain" in case:
        missing = [s for s in case["must_contain"] if s.lower() not in lower]
        if missing:
            failures.append(f"missing {missing}")
    if "tools_any" in case and not tools & set(case["tools_any"]):
        failures.append(
            f"used {sorted(tools) or 'none'}, expected one of {case['tools_any']}"
        )
    if case.get("clarify") and not any(hint in lower for hint in _CLARIFY_HINTS):
        failures.append("expected a clarifying question")
    if case.get("lang") == "fr":
        words = set(re.findall(r"[a-zàâçéèêëîïôûùüÿœ]+", lower))
        if len(words & _FRENCH_WORDS) < 3:
            failures.append("answer does not look French")
    if "max_words" in case and len(answer.split()) > case["max_words"]:
        failures.append(f"{len(answer.split())} words > {case['max_words']}")
    return failures


def judge(case: dict, answer: str, judge_agent: Agent) -> Verdict:
    prompt = (
        f"Question: {case['question']}\nExpected: {case['expect']}\nAnswer:\n{answer}"
    )
    return judge_agent.run_sync(prompt).output


def run_evals(judge_answers: bool = False, pattern: str | None = None) -> int:
    cases = load_cases()
    if pattern:
        cases = [case for case in cases if pattern in case["id"]]
    if not cases:
        print("No matching cases.")
        return 1

    agent = build_agent(connect(read_only=True))
    judge_agent = (
        Agent(build_model(), output_type=Verdict, instructions=JUDGE_INSTRUCTIONS)
        if judge_answers
        else None
    )
    failed = 0
    for case in cases:
        result = agent.run_sync(case["question"])
        answer = result.output
        failures = check(case, answer, extract_trace(result.new_messages()))
        if judge_agent:
            verdict = judge(case, answer, judge_agent)
            if not (verdict.faithful and verdict.concise):
                failures.append(
                    f"judge faithful={verdict.faithful} concise={verdict.concise}: {verdict.reason}"
                )
        print(
            f"{'FAIL' if failures else 'PASS'} {case['id']} ({len(answer.split())} words)"
        )
        if failures:
            failed += 1
            for failure in failures:
                print(f"     - {failure}")
            print(f"     Q: {case['question']}")
            print("     A: " + answer.replace("\n", "\n        ")[:600])

    print(f"\n{len(cases) - failed}/{len(cases)} passed")
    return 1 if failed else 0
