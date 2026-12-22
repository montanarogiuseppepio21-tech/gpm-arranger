"""Start the real server as a subprocess and talk to it over stdio, as an MCP client does."""
import asyncio
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from gpm_arranger import server


def test_server_over_stdio(ref_wav, tmp_path):
    params = StdioServerParameters(command=sys.executable, args=["-m", "gpm_arranger"],
                                   env={**os.environ, "GPM_ARRANGER_HOME": str(tmp_path)})

    async def session():
        async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
            await s.initialize()
            names = {t.name for t in (await s.list_tools()).tools}
            result = await s.call_tool("analyze_reference", {"audio_path": ref_wav})
            plan = await s.call_tool("plan_arrangement", {
                "reference": "synthetic", "tracks": [{"index": 0, "name": "Kick", "loop_bars": 4}]})
            return names, result.content[0].text, plan.content[0].text

    names, analysis, plan = asyncio.run(session())
    assert names == {"analyze_reference", "list_references", "reference_bars", "plan_arrangement", "compare_mix"}
    assert "125.0 BPM" in analysis
    assert "Drop 2" in plan
    assert (tmp_path / "analyses" / "synthetic.json").is_file()


def test_resolve_audio(tmp_path):
    for name in ("Deep One.wav", "Deep Two.wav"):
        (tmp_path / name).touch()
    assert server._resolve_audio("Deep One", str(tmp_path)).endswith("Deep One.wav")
    assert server._resolve_audio("two", str(tmp_path)).endswith("Deep Two.wav")
    with pytest.raises(FileNotFoundError, match="Several files"):
        server._resolve_audio("deep", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="not found"):
        server._resolve_audio("other", str(tmp_path))
