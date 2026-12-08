# AGENTS.md — Repository Guidelines for AI Coding Agents

- **Core dependencies**: Keep core `storyboard_mcp` dependent only on the Python 3.11+ standard library and external `ffmpeg` / `ffprobe` binaries. Optional neural TTS integrations belong under `[project.optional-dependencies]`.
- **Determinism & Sanitization**:
  1. Even-integer resolution invariant (`width % 2 == 0` and `height % 2 == 0`) must hold before invoking `libx264` with `yuv420p`.
  2. Never commit generated `.mp4` / `.wav` outputs, third-party copyrighted media, or machine-specific paths.
- **Verification**: Always run `python3 -m unittest discover -s tests -v` before finalizing edits.
