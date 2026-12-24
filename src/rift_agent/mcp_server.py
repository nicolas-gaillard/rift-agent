"""MCP server exposing the Riftbound agent as one `ask` tool over stdio."""

import os
from functools import lru_cache

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from fastmcp import FastMCP

from .agent import build_agent
from .db import connect

mcp = FastMCP("riftbound")


@lru_cache(maxsize=1)
def _agent():
    return build_agent(connect(read_only=True))


@mcp.tool()
async def ask(question: str) -> str:
    """Ask any Riftbound TCG question about rules, cards or card interactions.

    Answers in the question's language (EN/FR) and cites rule numbers and card codes.
    """
    return (await _agent().run(question)).output


if __name__ == "__main__":
    mcp.run(show_banner=False)
