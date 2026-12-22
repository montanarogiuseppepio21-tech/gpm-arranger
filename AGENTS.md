# Notes for coding agents

- Check changes with `ruff check .` and `pytest`.
- `analyze.py` turns audio into a dict, `plan.py` turns that dict into clip positions (no audio), `mixcheck.py`
  is independent of both. `server.py` (MCP) and `__main__.py` (CLI) are thin wrappers: keep logic out of them.
- Bars are 0-based in the analysis and 1-based in everything shown to users. Positions in plans are in beats.
- In MCP mode stdout carries the protocol: never print to it.
- Never add audio files to the repository.
