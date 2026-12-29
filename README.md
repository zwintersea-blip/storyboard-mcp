# storyboard-mcp

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-zwintersea-blip-storyboard-mcp-d2685931/badge.svg)](https://www.tensorblock.co/mcp/servers/github-zwintersea-blip-storyboard-mcp-d2685931)

[![CI](https://github.com/zwintersea-blip/storyboard-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zwintersea-blip/storyboard-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![MCP Compatible](https://img.shields.io/badge/MCP-stdio%20JSON--RPC-green.svg)](src/storyboard_mcp/mcp_server.py)

[English](README.md) | [简体中文](README.zh-CN.md)

Deterministic **JSON-Storyboard-to-MP4 Video Rendering Engine** and **Model Context Protocol (MCP) Server** built for AI coding agents (**OpenAI Codex CLI**, **Claude Code**, **Cursor**).

Turn structured scene specifications into ready-to-publish H.264 + AAC `.mp4` videos (`16:9`, `9:16`, or `1:1`) with programmatic FFmpeg camera motion (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `shake`, `static`), beat-flash transitions, multi-speaker neural TTS alignment, and frame-accurate `.srt` subtitle tracks.

---

## Key Capabilities

- **Zero Mandatory Python Dependencies**: Core schema, MCP `stdio` JSON-RPC 2.0 server, SubRip `.srt` timeline generator, synthetic PCM WAV offline audio generator, and FFmpeg filtergraph builder use only the **Python 3.11+ standard library** + system `ffmpeg`.
- **First-Class MCP Stdio Server (`storyboard-mcp serve-mcp`)**: Implements MCP `tools/*`, `resources/*` (`storyboard://schema/v1`, starter `9:16` & `16:9` templates), and `prompts/*` (`draft-storyboard`), exposing eleven structured tools directly to **OpenAI Codex CLI**, **Claude Code**, and **Cursor**:
  - `storyboard_doctor` — inspect host FFmpeg/FFprobe encoders (`libx264`, `aac`), filters (`libass`, `loudnorm`, `sidechaincompress`), and optional neural TTS readiness
  - `storyboard_validate` — validate storyboard JSON & calculate resolution and duration
  - `storyboard_list_voices` — list built-in English & Chinese neural voice presets
  - `storyboard_export_srt` — export frame-aligned SubRip (`.srt`) captions
  - `storyboard_export_vtt` — export WebVTT (`.vtt`) HTML5 captions with speaker tags
  - `storyboard_export_ass` — export resolution-aware Advanced SubStation Alpha (`.ass`) styled captions
  - `storyboard_export_fcpxml` — export editable FCPXML 1.10 timelines for Final Cut Pro & DaVinci Resolve
  - `storyboard_export_chapters` — export YouTube/Bilibili timestamp chapters (`00:00 ...`) from scene titles
  - `storyboard_preview_grid` — composite a single contact-sheet PNG grid (one frame per scene) for instant visual QA
  - `storyboard_export_thumbnail` — extract a high-resolution cover thumbnail (`.png`, `.jpg`, or `.webp`) from a chosen scene or timestamp
  - `storyboard_render_video` — render complete H.264/AAC `.mp4` with smooth `xfade` + `acrossfade` scene transitions (`--transition fade|dissolve|wipeleft|slideup`) and automatic overlap-compensated subtitle/chapter sync, optional `--burn-subtitles`, native `FFMETADATA1` MP4 chapter markers (`--embed-chapters`), sidechain voice-triggered `--bgm-duck` auto-ducking, and EBU R128 `--loudnorm` (`-16 LUFS`) audio normalization
- **Offline-First & Neural TTS Ready**: Ships with a deterministic standard-library WAV generator (`--voice-engine synthetic`) so CI pipelines and offline previews work out of the box without API keys, plus optional `edge-tts` integration (`pip install -e ".[tts]"`).

---

## Quick Start

### Prerequisites
- Python `3.11+`
- `ffmpeg` and `ffprobe` on `PATH` (`brew install ffmpeg` on macOS, `apt install ffmpeg` on Ubuntu)

### Installation

```bash
git clone https://github.com/zwintersea-blip/storyboard-mcp.git
cd storyboard-mcp
python3 -m pip install -e .
# Optional neural speech synthesis support:
# python3 -m pip install -e ".[tts]"
```

### Render a Video from the CLI

```bash
storyboard-mcp doctor
storyboard-mcp validate examples/voyager_brief.json
storyboard-mcp render -i examples/voyager_brief.json -o output/voyager_brief.mp4 --loudnorm --embed-chapters --export-chapters
```

This produces `output/voyager_brief.mp4` (`H.264 yuv420p` + `AAC`) and `output/voyager_brief.srt`.

---

## Connect to OpenAI Codex CLI (`~/.codex/config.toml`)

```toml
[mcp_servers.storyboard]
command = "storyboard-mcp"
args = ["serve-mcp"]
enabled = true
startup_timeout_sec = 30
tool_timeout_sec = 600
```

## Connect to Claude Code / Cursor (`mcp.json`)

```json
{
  "mcpServers": {
    "storyboard": {
      "command": "storyboard-mcp",
      "args": ["serve-mcp"]
    }
  }
}
```

## Docker & Online MCP Inspector

Run as a containerized MCP `stdio` server (includes `ffmpeg`):

```bash
docker build -t storyboard-mcp .
docker run --rm -i storyboard-mcp
```

You can also browse tool schemas, inspect quality checks, or test the server online via [Glama MCP Directory](https://glama.ai/mcp/servers/zwintersea-blip/storyboard-mcp) and [MCP Inspector](https://glama.ai/mcp/inspector).

---

## Storyboard JSON Schema Example

```json
{
  "title": "Deep Space Telemetry Brief",
  "aspect_ratio": "16:9",
  "resolution": [1280, 720],
  "fps": 24,
  "voice_map": {
    "Narrator": "en_narrator_warm"
  },
  "scenes": [
    {
      "scene_id": 1,
      "speaker": "Narrator",
      "narration": "Twenty-four billion kilometers from Earth, a two-watt transmitter still locks onto the Deep Space Network.",
      "duration_sec": 3.5,
      "camera_motion": "zoom_in",
      "transition_flash": false,
      "accent_hex": "38BDF8",
      "pause_after_sec": 0.25
    }
  ]
}
```

Each scene optionally accepts `"image_path"` (PNG/JPG keyframe) or `"clip_path"` (MP4 B-roll clip). When omitted, `storyboard-mcp` automatically renders a clean dark-slate procedural keyframe via FFmpeg `lavfi`.

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

Released under the [MIT License](LICENSE).
