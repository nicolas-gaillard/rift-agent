"""The Riftbound agent: one agent, four typed tools."""

from typing import Any
from uuid import uuid4

import duckdb
from openai import AsyncOpenAI
from pydantic_ai import Agent
from pydantic_ai.messages import ToolCallPart, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from . import __version__, tools
from .config import GO_BASE_URL, get_api_key, get_model_name
from .tools import Lang, Row

INSTRUCTIONS = """\
You are a Riftbound TCG expert helping a player learn the game.

Tools:
- Rules: `search_rules` (BM25 over official Core Rules) and `get_rule` (exact rule number, EN and FR wording). Always look rules up; never rely on memory.
- Cards: `search_cards` (structured filters) and `get_card` (card code or name). Never invent card text.

Answer style:
- Reply in the question's language; quote only that language, no translation unless asked. For French, use `get_rule` to quote the official French wording.
- Be brief and direct: lead with the answer in one short sentence; short sentences, one idea each.
- No filler, preamble, restating the question, closing summary, unrequested side notes, edge cases or examples.
- Lists: short bullets or numbered steps; avoid big headings and tables. Explain a game term briefly the first time you use it.
- Simple rule/card questions: aim for under 100 words.
- Cite rules inline as §<rule_id> and card codes in backticks where relevant.
- `ability` is the effective text (errata applied); if `has_errata` is true, say so.
- If nothing supports the answer, say so in one sentence. For unknown cards, do not list unrelated cards.
- Missing specifics ("this card", "my unit", "some damage"): ask a short clarifying question first instead of guessing or listing every case.

"What happens if" questions:
1. Fetch every card with `get_card` and relevant rules with `search_rules`/`get_rule`.
2. Check state (Open, Closed, Showdown) and legal actions; cite the permission rule (e.g. Reaction in a Closed State).
3. Missing board state (turn, control, zones, ready/exhausted, targets, order): ask a few short clarifying questions before resolving.
4. Otherwise resolve in numbered steps, citing the rule for each step. End with the outcome and any assumption or ambiguity in one short sentence.
"""


def build_model() -> OpenAIChatModel:
    # OpenCode Go requires its own User-Agent and a stable session header.
    client = AsyncOpenAI(
        base_url=GO_BASE_URL,
        api_key=get_api_key(),
        default_headers={
            "User-Agent": f"rift-agent/{__version__}",
            "x-opencode-session": str(uuid4()),
        },
    )
    return OpenAIChatModel(get_model_name(), provider=OpenAIProvider(openai_client=client))


def build_agent(con: duckdb.DuckDBPyConnection, model: Any = None) -> Agent:
    agent = Agent(model or build_model(), instructions=INSTRUCTIONS)

    @agent.tool_plain
    def search_rules(query: str, lang: Lang = "en", limit: int = 5) -> list[Row]:
        """BM25 search of the official Core Rules. lang: 'en'/'fr'; limit <= 10."""
        return tools.search_rules(con, query, lang, limit)

    @agent.tool_plain
    def get_rule(rule_id: str) -> Row | None:
        """Exact rule by number (e.g. '103.3.b'), with EN and FR wording."""
        return tools.get_rule(con, rule_id)

    @agent.tool_plain
    def search_cards(
        name: str | None = None,
        domain: str | None = None,
        card_type: str | None = None,
        max_energy: int | None = None,
        text: str | None = None,
        limit: int = 10,
    ) -> list[Row]:
        """Search cards (AND filters): partial name; domain (Calm, Fury, Chaos,
        Mind, Order, Body); card_type (Unit, Spell, Gear, Rune, Legend,
        Battlefield); energy <= max_energy; text in ability."""
        return tools.search_cards(con, name, domain, card_type, max_energy, text, limit)

    @agent.tool_plain
    def get_card(name_or_code: str) -> list[Row]:
        """Full details for a card code, exact full name or partial name; call before discussing a card."""
        return tools.get_card(con, name_or_code)

    return agent


def extract_trace(messages) -> list[Row]:
    """Flatten new messages into a small list of tool calls for logging."""
    calls: list[Row] = []
    by_id: dict[str, Row] = {}
    for message in messages:
        for part in getattr(message, "parts", []):
            if isinstance(part, ToolCallPart):
                call = {"tool": part.tool_name, "args": part.args}
                calls.append(call)
                by_id[part.tool_call_id] = call
            elif isinstance(part, ToolReturnPart):
                if call := by_id.get(part.tool_call_id):
                    call["result_preview"] = str(part.content)[:300]
    return calls
