# Changelog

## [0.1.0] - 2026-12-08

### Added
- Storyboard JSON validator (`16:9`, `9:16`, `1:1`, even-dimension enforcement, 6 camera motion modes).
- Deterministic FFmpeg H.264/AAC renderer with procedural `lavfi` slate fallback and BGM ducking/mixing.
- Frame-aligned SubRip (`.srt`) subtitle generator.
- Zero-dependency Model Context Protocol (MCP) JSON-RPC 2.0 `stdio` server (`storyboard-mcp serve-mcp`).
