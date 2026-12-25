# rift-agent

Minimal Riftbound TCG assistant: rules Q&A, card lookup and interaction
resolution, grounded in the official Core Rules and card database.

Stack: uv, Pydantic AI, DuckDB, Streamlit, FastMCP. One agent, four typed tools,
no vector DB.

## Quickstart

```bash
uv sync
cp .env.example .env        # set OPENCODE_GO_API_KEY
uv run rift setup           # download cards + parse both rules PDFs
uv run rift ask "How many copies of the same named card can I put in my Main Deck?" -v
uv run rift chat            # chat with history
uv run rift eval            # run the 34-case golden set
uv run streamlit run src/rift_agent/ui.py
```

- `setup` can be re-run any time; `rift sync-cards` refreshes cards only.
- Key: `OPENCODE_GO_API_KEY` env var overrides `.env`.
- Model: `RIFT_MODEL` (default `deepseek-v4.1-flash`, any OpenCode Go model id).
- `-v` prints tool calls. Runs are logged to `logs/runs.jsonl` (CLI only).

## Try it

- **Rules + citations:** `uv run rift ask "How many copies of the same named card can I put in my Main Deck?" -v` → cites §103.3.b, adds §825.3.a for Unique.
- **Errata:** `uv run rift ask "What does Resonating Strike do?"` → `ven-034-166`, corrected wording “Play any time…”.
- **French:** `uv run rift ask "Que fait Sona, Harmonious et combien coûte-t-elle ?"` → French answer, official FR wording, errata on `ogn-073-298`.
- **Interaction:** `uv run rift ask "Mon adversaire lance un sort alors que mon unité attaque un champ de bataille. Puis-je répondre, et qu'est-ce qui se résout en premier ?"` → Chain/Reaction rules cited step by step.
- **Clarification:** `uv run rift ask "My unit fights another unit - who wins?"` → asks for missing Might/damage/state.
- **UI:** `uv run streamlit run src/rift_agent/ui.py` → localhost:8501, expandable tool calls, New chat.
- **Tests:** `uv run pytest -q` (12 offline tests).

## How it works

```
data/rules/*.pdf ──▶ rules table (EN+FR, 2,494 IDs/lang) ──▶ BM25 FTS
cards.json (latest release) ──▶ cards table (1,407 cards, errata applied)
                                  │
                            data/riftbound.duckdb
                                  │
                 Pydantic AI agent ── 4 tools ──▶ DuckDB
                   search_rules, get_rule, search_cards, get_card
```

- **No embeddings.** Rules use DuckDB full-text search (BM25); cards use SQL.
- **Bilingual by rule number.** EN/FR PDFs must yield the same rule IDs; lookups return both wordings. Agent answers in the question's language.
- **Errata.** Uses `abilityEffective`; original/corrected text appears only when `hasErrata` is true.
- **Interactions.** Looks up cards/rules, checks Open/Closed/Showdown state permissions, asks clarifying questions when board state is missing, then resolves with a citation per step.
- **Model client.** OpenCode Go OpenAI-compatible endpoint with required `User-Agent` and `x-opencode-session` headers.

## Evals

`evals/golden.jsonl`: 34 single-turn cases — rules (12 EN + 5 FR), cards (9, incl.
errata/filter/unknown), interactions (5), clarifications (3).

Checks: rule citations (`cites_any`, sub-rules count), card codes, keywords/phrases,
tool usage, asks for clarification, French answer, word budget. Optional LLM judge
adds faithful/concise verdicts.

```bash
uv run rift eval               # exits 1 on failure
uv run rift eval -k card-      # filter ids
uv run rift eval --judge       # add LLM judge
```

Pinned to card snapshot `v2026-12-21` and RUP5 rule IDs; update expectations when
data changes. Multi-turn clarification cases are planned (not yet in the runner).

## MCP server

`uv run rift mcp` runs a stdio MCP server with one tool: `ask(question)` (same agent).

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

## Layout

```
src/rift_agent/
  config.py      paths, env key, model name
  db.py          DuckDB connection + meta table
  ingest.py      rules PDFs → FTS index; cards.json → cards table
  tools.py       rule and card query functions
  agent.py       instructions, model client, agent tools, trace extraction
  cli.py         setup / sync-cards / ask / chat / mcp / eval
  ui.py          Streamlit chat UI
  mcp_server.py  MCP stdio server
  evals.py       golden-set runner
evals/golden.jsonl   34 golden cases
tests/               12 offline tests
```

## Data & disclaimer

- Rules: Riftbound Core Rules RUP5 EN/FR PDFs in `data/rules/` (© Riot Games).
- Cards: [LouisCourrian/riftbound-cards](https://github.com/LouisCourrian/riftbound-cards) daily release snapshots (MIT code; card data © Riot Games).
- Not affiliated with Riot Games. Non-commercial fan project; no metagame data.
- If no rule/card supports an answer, the agent says so; verify against the cited rules.
