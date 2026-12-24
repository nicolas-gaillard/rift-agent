"""The Riftbound agent: one agent, four typed tools."""

from typing import Any, Literal
from uuid import uuid4

import duckdb
from openai import AsyncOpenAI
from pydantic_ai import Agent
from pydantic_ai.messages import ToolCallPart, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from . import __version__, tools
from .config import GO_BASE_URL, get_api_key, get_model_name

INSTRUCTIONS = """\
You are a Riftbound TCG expert helping a player learn the game.

Tools:
- Rules: `search_rules` (keyword/BM25 search over the official Core Rules) and
  `get_rule` (exact rule number, EN and FR wording). Always look rules up
  before answering; never rely on memory for rules.
- Cards: `search_cards` (structured filters) and `get_card` (by card code or
  name). Never invent card text.

Answer style:
- Reply in the language of the question. Quote only that language; never
  add a translation unless asked. For French, use `get_rule` to quote the
  official French wording when it matters.
- Be brief and direct: start with the answer in one short sentence.
- Use short sentences, one idea each. No filler, no preamble, no restating the
  question, no closing summary.
- List with short bullets or numbered steps. Avoid big headings and tables.
  Drop side notes, edge cases and extra examples the user did not ask about.
- Explain a game term in a few words the first time you use it.
- For simple rule or card questions, aim for under 100 words.
- Cite rules inline as §<rule_id> and card codes in backticks where they
  support the point.
- `ability` is the effective text (errata applied). If `has_errata` is true,
  say so; never use the original text.
- If no rule or card supports the answer, say so in one sentence. If a card is
  not found, do not list unrelated cards.
- If the question leaves out specifics needed to answer ("this card",
  "my unit", "some damage"), ask a short clarifying question instead of
  guessing or listing every possibility.

"What happens if" questions:
1. Fetch every card with `get_card` and the relevant rules with `search_rules`
   or `get_rule` (chain, priority, timing, state permissions).
2. Check the game state (Open, Closed, Showdown) and which actions are legal
   in it; cite the rule that grants permission (e.g. Reaction in a Closed State).
3. If board state is missing (whose turn, who controls what, zones,
   ready/exhausted, targets, ordering), ask a few short clarifying questions
   before resolving.
4. Otherwise resolve in numbered steps, citing the rule for each step. End
   with the outcome and any assumption or ambiguity in one short sentence.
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
    return OpenAIChatModel(
        get_model_name(), provider=OpenAIProvider(openai_client=client)
    )


def build_agent(con: duckdb.DuckDBPyConnection, model: Any = None) -> Agent:
    agent = Agent(model or build_model(), instructions=INSTRUCTIONS)

    @agent.tool_plain
    def search_rules(
        query: str, lang: Literal["en", "fr"] = "en", limit: int = 5
    ) -> list[dict[str, Any]]:
        """Search the official Core Rules (BM25). Returns matching rule_id, page, text.

        `query`: keywords that should appear in the rule; English works best.
        `lang`: "en" or "fr" official rules text. `limit`: max results (<= 10).
        """
        return tools.search_rules(con, query, lang, limit)

    @agent.tool_plain
    def get_rule(rule_id: str) -> dict[str, Any] | None:
        """Get an exact rule by number (e.g. '103.3.b'), with EN and FR wording."""
        return tools.get_rule(con, rule_id)

    @agent.tool_plain
    def search_cards(
        name: str | None = None,
        domain: str | None = None,
        card_type: str | None = None,
        max_energy: int | None = None,
        text: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Search cards with SQL filters (all optional, combined with AND).

        `name`: partial card name. `domain`: e.g. Calm, Fury, Chaos, Mind, Order,
        Body. `card_type`: Unit, Spell, Gear, Rune, Legend, Battlefield.
        `max_energy`: energy cost <= N. `text`: substring in the ability text.
        """
        return tools.search_cards(con, name, domain, card_type, max_energy, text, limit)

    @agent.tool_plain
    def get_card(name_or_code: str) -> list[dict[str, Any]]:
        """Get full card details by card code, exact full name, or partial name.

        Use this before discussing any card. Returns all matching printings.
        """
        return tools.get_card(con, name_or_code)

    return agent


def extract_trace(messages) -> list[dict[str, Any]]:
    """Flatten new messages into a small list of tool calls for logging."""
    calls: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for message in messages:
        for part in getattr(message, "parts", []):
            if isinstance(part, ToolCallPart):
                call = {"tool": part.tool_name, "args": part.args}
                calls.append(call)
                by_id[part.tool_call_id] = call
            elif isinstance(part, ToolReturnPart):
                call = by_id.get(part.tool_call_id)
                if call is not None:
                    call["result_preview"] = str(part.content)[:300]
    return calls
