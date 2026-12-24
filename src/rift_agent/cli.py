"""Command line entry point: `rift setup`, `rift ask`, `rift chat`."""

import argparse
import json
import sys
from datetime import UTC, datetime

from .agent import build_agent, extract_trace
from .config import DB_PATH, LOG_PATH
from .db import connect
from .ingest import ingest_rules, sync_cards


def _ask(agent, question: str, verbose: bool, history=None):
    result = agent.run_sync(question, message_history=history)
    print(result.output)
    trace = extract_trace(result.new_messages())
    if verbose:
        print(json.dumps(trace, indent=2, ensure_ascii=False))
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "ts": datetime.now(UTC).isoformat(),
        "question": question,
        "tool_calls": trace,
        "answer": result.output,
    }
    with LOG_PATH.open("a") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="rift", description="Riftbound rules & cards assistant"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup", help="Download cards and ingest both rules PDFs")
    sub.add_parser(
        "sync-cards", help="Refresh the card database from the latest release"
    )
    ask = sub.add_parser("ask", help="Ask one question")
    ask.add_argument("question", nargs="+")
    ask.add_argument("-v", "--verbose", action="store_true", help="Print tool calls")
    chat = sub.add_parser("chat", help="Interactive chat (keeps conversation history)")
    chat.add_argument("-v", "--verbose", action="store_true")
    sub.add_parser("mcp", help="Run the MCP server over stdio")
    ev = sub.add_parser("eval", help="Run the golden evaluation set")
    ev.add_argument("-k", dest="pattern", help="Only run cases whose id contains this")
    ev.add_argument(
        "--judge", action="store_true", help="Also grade answers with LLM-as-judge"
    )
    args = parser.parse_args(argv)

    if args.cmd in ("setup", "sync-cards"):
        con = connect()
        if args.cmd == "setup":
            print("Rules:", ingest_rules(con))
        print("Cards:", sync_cards(con))
        return

    if not DB_PATH.exists():
        sys.exit("No database yet. Run `uv run rift setup` first.")
    if args.cmd == "mcp":
        from .mcp_server import mcp

        mcp.run(show_banner=False)
        return
    if args.cmd == "eval":
        from .evals import run_evals

        sys.exit(run_evals(judge_answers=args.judge, pattern=args.pattern))
    agent = build_agent(connect(read_only=True))
    if args.cmd == "ask":
        _ask(agent, " ".join(args.question), args.verbose)
        return

    history = None
    print("Riftbound assistant. Ctrl-C or 'exit' to quit.")
    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question in {"exit", "quit", "/exit", "/quit"}:
            break
        history = _ask(agent, question, args.verbose, history).all_messages()
