import asyncio

from fastmcp import Client

from rift_agent.mcp_server import mcp


def test_mcp_exposes_ask_tool():
    async def list_tools():
        async with Client(mcp) as client:
            return [tool.name for tool in await client.list_tools()]

    assert asyncio.run(list_tools()) == ["ask"]
