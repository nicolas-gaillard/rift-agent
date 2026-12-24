# rift-agent

A minimal Riftbound TCG assistant: rules Q&A, card lookup and interaction
questions, grounded in the official Core Rules and the card database.

Built with [uv](https://docs.astral.sh/uv/), [Pydantic AI](https://ai.pydantic.dev/),
[DuckDB](https://duckdb.org/) and Streamlit: one agent, four typed tools, no vector DB.

## Quickstart

```bash
uv sync
cp .env.example .env          # then set OPENCODE_GO_API_KEY in .env
uv run rift setup             # download cards + parse rules PDFs
uv run rift ask "How many copies of the same named card can I put in my Main Deck?" -v
uv run rift chat              # interactive, keeps history
uv run rift eval              # run the 34-question golden set
uv run streamlit run src/rift_agent/ui.py   # web UI
```

`setup` can be re-run any time; `sync-cards` refreshes only the card database.
The key can also be exported as `OPENCODE_GO_API_KEY` instead of using `.env`;
`RIFT_MODEL` overrides the model (default `deepseek-v4.1-flash`, any OpenCode Go id).

## Try these checks

| What to test | Command | What to look for |
|---|---|---|
| Rules + citations (EN) | `uv run rift ask "How many copies of the same named card can I put in my Main Deck?" -v` | Cites §103.3.b, adds the Unique exception §825.3.a; `-v` shows `search_rules` / `get_rule` |
| French answer + FR wording | `uv run rift ask "Que fait Sona, Harmonious et combien coûte-t-elle ?"` | Answers in French, quotes the official FR text, flags the Origins errata (`ogn-073-298`) |
| Errata handling | `uv run rift ask "What does Resonating Strike do?" -v` | `ven-034-166`, ability says *"Play any time"* (corrected), not the original *"on your turn or in showdowns"* |
| SQL filters | `uv run rift ask "List Calm units costing 2 or less energy" -v` | `search_cards` with domain/card_type/max_energy, no hallucinated cards |
| Interaction + assumptions | `uv run rift ask "Mon adversaire lance un sort alors que mon unité attaque un champ de bataille. Puis-je répondre, et qu'est-ce qui se résout en premier ?"` | Step-by-step with § cites for the Chain/priority/Reaction, states assumptions |
| Asks for missing state | `uv run rift ask "My unit fights another unit - who wins?"` | Should ask clarifying questions instead of inventing board state |
| Web UI | `uv run streamlit run src/rift_agent/ui.py` | Chat at localhost:8501, expandable "Tool calls", "New chat" resets history |
| Trace + logs | `tail -n 1 logs/runs.jsonl` | One JSON line per run with `question`, `tool_calls`, `answer` |
| Tests | `uv run pytest -q` | 12 offline tests (parsing, tools, agent wiring, MCP listing, eval checks) |
| Evals | `uv run rift eval` | 34 golden cases (EN/FR rules, cards, interactions, clarifications); currently 34/34 pass |
| MCP server | `uv run rift mcp` | Starts a stdio MCP server exposing one `ask` tool (see below) |

## How it works

```
data/rules/*.pdf ──parse by rule number──▶ rules table (EN + FR, 2,494 rule IDs) ─▶ BM25 FTS index
riftbound-cards releases (cards.json) ───▶ cards table (1,400+ cards, errata applied)
                                                    │
                                      DuckDB: data/riftbound.duckdb
                                                    │
                         Pydantic AI agent ── 4 tools
                         ├── search_rules(query, lang, limit)     BM25 over the official rules
                         ├── get_rule(rule_id)                     exact rule, EN + FR wording
                         ├── search_cards(name, domain, ...)       SQL filters on cards
                         └── get_card(name_or_code)                full card details + errata
```

- **No embeddings, no vector DB.** Rules use DuckDB full-text search (BM25); cards are SQL rows.
- **Bilingual by rule number.** The EN and FR PDFs must yield the same rule IDs; rule lookups return both wordings. The agent answers in the question's language.
- **Errata.** Card text uses `abilityEffective`; original/corrected text is returned only when `hasErrata` is true.
- **Interaction questions.** Instructions require looking up cards and rules first, asking clarifying questions when board state is missing, then resolving step by step with a citation per step.
- **Model client.** OpenCode Go's OpenAI-compatible endpoint with its required `User-Agent` and `x-opencode-session` headers.
- **Trace.** Runs are appended to `logs/runs.jsonl`; `-v` prints tool calls.

## MCP server

`uv run rift mcp` runs a stdio MCP server whose single tool is `ask(question)`. The
tool runs the same agent (same instructions, rules/cards tools, citations), so any
MCP client gets the full assistant.

OpenCode (`opencode.jsonc`):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "riftbound": {
      "type": "local",
      "command": ["uv", "run", "--directory", "/absolute/path/to/rift-agent", "rift", "mcp"]
    }
  }
}
```

Claude Desktop:

```json
{
  "mcpServers": {
    "riftbound": {
      "command": "uv",
      "args": ["run", "--directory", "/absolute/path/to/rift-agent", "rift", "mcp"]
    }
  }
}
```

## Evals

`evals/golden.jsonl` holds 34 cases across four categories: `rules` (12 EN + 5
FR), `cards` (9, incl. errata, filters, unknown card), `interactions` (5) and
`clarify` (3). Each case has a `question`, an `expect` reference, and checks:

- `cites_any`: answer cites at least one expected rule (`§103.3.b`; a sub-rule
  counts as a match)
- `cards_any`: answer mentions one of the expected card codes
- `contains_any` / `must_contain`: required keywords or exact phrases
- `tools_any`: the agent actually called one of the expected tools
- `clarify`: answer must ask for missing information (not resolve blindly)
- `lang: fr`: answer must be in French
- `max_words`: concision budget

```bash
uv run rift eval                 # deterministic checks, exits 1 on any failure
uv run rift eval -k card-        # only case ids containing "card-"
uv run rift eval --judge         # adds LLM-as-judge (faithful + concise) per answer
```

Re-run after changing prompts, model, rules PDFs or card snapshots. The golden
set is pinned to the card snapshot and RUP5 rule IDs; update expected IDs if a
new rules version renumbers them.

## Project layout

```
src/rift_agent/
  config.py           paths, .env/env key, model name
  db.py               DuckDB connection + meta table
  ingest/rules.py     PDF → rule rows + FTS index
  ingest/cards.py     download latest cards.json → cards table
  tools.py            query functions for rules and cards
  agent.py            agent, instructions, model client, trace extraction
  cli.py              setup / sync-cards / ask / chat / mcp
  ui.py               Streamlit chat UI
  mcp_server.py       MCP stdio server exposing the agent as `ask`
  evals.py            golden-set runner (`rift eval`)
evals/golden.jsonl    34 golden questions with expectations
tests/                offline tests (parsing, tools, agent/MCP wiring, eval logic)
```

## Data & disclaimer

- Rules: Riftbound Core Rules RUP5, English and French PDFs in `data/rules/` (© Riot Games).
- Cards: [LouisCourrian/riftbound-cards](https://github.com/LouisCourrian/riftbound-cards) daily snapshots, pinned by release tag in the `meta` table.
- Not affiliated with Riot Games. Non-commercial fan project; no metagame data.
- If no rule or card supports an answer, the agent is instructed to say so.
