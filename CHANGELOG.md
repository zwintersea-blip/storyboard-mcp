# Changelog

## [0.6.0] - 2026-12-18

### Added
- Environment & FFmpeg capability diagnostics (`storyboard-mcp doctor [--strict]` CLI & `storyboard_doctor` MCP tool) verifying Python 3.11+, `ffmpeg`/`ffprobe` binaries, required `libx264`/`aac` encoders, filter availability (`ass`, `loudnorm`, `sidechaincompress`), and optional `edge-tts` support with home-directory path redaction.
- Sidechain voice-triggered background music auto-ducking (`bgm_duck` JSON field, `--bgm` / `--bgm-volume` / `--bgm-duck` CLI flags, and matching `storyboard_render_video` MCP parameters) using FFmpeg `sidechaincompress` and unity-gain `amix` (`normalize=0`).

## [0.5.0] - 2026-12-16

### Added
- Optional EBU R128 (`-16 LUFS` / `-1.5 dBTP`) broadcast loudness normalization (`--loudnorm` CLI flag & `loudnorm` option on `storyboard_render_video` MCP tool) using stream-copied video (`-c:v copy`) for zero visual re-encoding loss.

## [0.4.0] - 2026-12-14

### Added
- Contact-sheet thumbnail preview generator (`preview-grid` CLI & `storyboard_preview_grid` MCP tool) using FFmpeg `tile` compositing to sample either pre-render storyboard assets or midpoint frames of a rendered `.mp4` video.

## [0.3.0] - 2026-12-10

### Added
- Resolution-aware Advanced SubStation Alpha (`.ass`) styled subtitle exporter (`export-ass` CLI & `storyboard_export_ass` MCP tool).
- Optional `--burn-subtitles` / `burn_subtitles` rendering flag with automatic FFmpeg `libass` filter detection and graceful sidecar `.ass` fallback.
- Bundled `--export-vtt`, `--export-ass`, and `--export-fcpxml` support directly inside `render` CLI and `storyboard_render_video`.

## [0.2.0] - 2026-12-09

### Added
- WebVTT (`.vtt`) caption track exporter (`export-vtt` CLI & `storyboard_export_vtt` MCP tool) with `<v Speaker>` voice span tags for HTML5 players.
- FCPXML 1.10 non-linear editor timeline exporter (`export-fcpxml` CLI & `storyboard_export_fcpxml` MCP tool) compatible with Final Cut Pro and DaVinci Resolve.

## [0.1.0] - 2026-12-08

### Added
- Storyboard JSON validator (`16:9`, `9:16`, `1:1`, even-dimension enforcement, 6 camera motion modes).
- Deterministic FFmpeg H.264/AAC renderer with procedural `lavfi` slate fallback and BGM ducking/mixing.
- Frame-aligned SubRip (`.srt`) subtitle generator.
- Zero-dependency Model Context Protocol (MCP) JSON-RPC 2.0 `stdio` server (`storyboard-mcp serve-mcp`).
