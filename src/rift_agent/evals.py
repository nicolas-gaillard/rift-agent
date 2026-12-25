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
_WORD = re.compile(r"[a-zàâçéèêëîïôûùüÿœ]+")
_FRENCH = set(
    "le la les des de du une un est et pour que qui dans vous pas sur avec au ce cette sont peut cartes carte règle règles".split()
)
_CLARIFY = (
    "?|tell me|tell you|i need|let me know|could you|can you tell|need more|need to know|"
    "dis-moi|précise|indique-moi"
).split("|")


class Verdict(BaseModel):
    faithful: bool
    concise: bool
    reason: str


JUDGE_INSTRUCTIONS = """Grade an answer from a Riftbound TCG assistant using the expected facts as truth.
faithful: claims are consistent with expected facts and answer the question; extra correct detail or omitted nuance is fine.
concise: brief, direct, short sentences, no filler or side notes. Keep `reason` to one short sentence."""


def load_cases(path=GOLDEN_PATH) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def check(case: dict, answer: str, trace: list[dict]) -> list[str]:
    lower = answer.lower()
    cited = set(_CITATION.findall(answer))
    codes = set(_CARD_CODE.findall(lower))
    tools = {call["tool"] for call in trace}
    ok = {
        "cites_any": any(
            c == e or c.startswith(e + ".") for c in cited for e in case.get("cites_any", ())
        ),
        "cards_any": bool(codes & set(case.get("cards_any", ()))),
        "contains_any": any(s.lower() in lower for s in case.get("contains_any", ())),
        "must_contain": all(s.lower() in lower for s in case.get("must_contain", ())),
        "tools_any": bool(tools & set(case.get("tools_any", ()))),
        "clarify": not case.get("clarify") or any(h in lower for h in _CLARIFY),
        "lang": case.get("lang") != "fr" or sum(w in _FRENCH for w in _WORD.findall(lower)) >= 3,
        "max_words": len(answer.split()) <= case.get("max_words", 10**9),
    }
    return [f"{key} failed (expected {case[key]})" for key in case if key in ok and not ok[key]]


def run_evals(judge_answers: bool = False, pattern: str | None = None) -> int:
    cases = [c for c in load_cases() if not pattern or pattern in c["id"]]
    if not cases:
        print("No matching cases.")
        return 1
    agent = build_agent(connect(read_only=True))
    judge_agent = None
    if judge_answers:
        judge_agent = Agent(build_model(), output_type=Verdict, instructions=JUDGE_INSTRUCTIONS)
    failed = 0
    for case in cases:
        result = agent.run_sync(case["question"])
        answer = result.output
        failures = check(case, answer, extract_trace(result.new_messages()))
        if judge_agent:
            prompt = f"Question: {case['question']}\nExpected: {case['expect']}\nAnswer:\n{answer}"
            verdict = judge_agent.run_sync(prompt).output
            if not (verdict.faithful and verdict.concise):
                failures.append(
                    f"judge faithful={verdict.faithful} concise={verdict.concise}: {verdict.reason}"
                )
        print(f"{'FAIL' if failures else 'PASS'} {case['id']} ({len(answer.split())} words)")
        if failures:
            failed += 1
            print("\n".join(f"     - {f}" for f in failures))
            print(f"     Q: {case['question']}")
            print("     A: " + answer.replace("\n", "\n        ")[:600])
    print(f"\n{len(cases) - failed}/{len(cases)} passed")
    return 1 if failed else 0
