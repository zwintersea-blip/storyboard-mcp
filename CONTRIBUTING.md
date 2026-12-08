# Contributing to `storyboard-mcp`

1. Fork the repository and create a topic branch (`feat/<name>` or `fix/<name>`).
2. Ensure `ffmpeg` and `ffprobe` are installed locally.
3. Keep core runtime dependencies restricted to Python 3.11+ stdlib so the MCP stdio server starts cleanly in any environment.
4. Add unit or integration tests in `tests/` and verify `python3 -m unittest discover -s tests -v` passes.
