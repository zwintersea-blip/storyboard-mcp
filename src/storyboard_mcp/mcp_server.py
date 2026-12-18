"""Zero-dependency Model Context Protocol (MCP) JSON-RPC 2.0 stdio server."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from . import __version__
from .doctor import run_doctor
from .preview import generate_contact_sheet
from .renderer import render_storyboard
from .schema import load_storyboard, parse_storyboard_dict
from .subtitles import write_ass, write_srt, write_vtt
from .timeline import write_fcpxml
from .tts import VOICE_PRESETS

PROTOCOL_VERSION = "2024-11-05"

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "storyboard_doctor",
        "description": "Inspect host Python, FFmpeg/FFprobe binaries, required H.264/AAC encoders, subtitle/audio filters (libass, loudnorm, sidechaincompress), and optional neural TTS availability.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "storyboard_validate",
        "description": "Validate a storyboard JSON file or inline object and return resolution, scene count, and estimated duration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string", "description": "Path to a storyboard .json file"},
                "storyboard": {"type": "object", "description": "Inline storyboard JSON object"},
            },
        },
    },
    {
        "name": "storyboard_list_voices",
        "description": "List built-in neural TTS voice presets available for multi-speaker narration.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "storyboard_export_srt",
        "description": "Generate an aligned SubRip (.srt) subtitle file from a storyboard specification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string"},
                "output_srt": {"type": "string"},
            },
            "required": ["storyboard_path", "output_srt"],
        },
    },
    {
        "name": "storyboard_export_vtt",
        "description": "Generate a WebVTT (.vtt) HTML5 video caption track with speaker voice tags from a storyboard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string"},
                "output_vtt": {"type": "string"},
            },
            "required": ["storyboard_path", "output_vtt"],
        },
    },
    {
        "name": "storyboard_export_ass",
        "description": "Generate a resolution-aware Advanced SubStation Alpha (.ass) styled subtitle file for vertical or landscape video.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string"},
                "output_ass": {"type": "string"},
            },
            "required": ["storyboard_path", "output_ass"],
        },
    },
    {
        "name": "storyboard_export_fcpxml",
        "description": "Export an editable FCPXML 1.10 timeline project for Final Cut Pro or DaVinci Resolve.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string"},
                "output_fcpxml": {"type": "string"},
            },
            "required": ["storyboard_path", "output_fcpxml"],
        },
    },
    {
        "name": "storyboard_preview_grid",
        "description": "Composite one representative frame per scene into a contact-sheet PNG grid for rapid visual QA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string", "description": "Path to input storyboard .json"},
                "output_png": {"type": "string", "description": "Target output contact-sheet .png path"},
                "columns": {"type": "integer", "default": 3},
                "tile_width": {"type": "integer", "default": 320},
                "video_path": {"type": "string", "description": "Optional rendered .mp4 to sample midpoint frames from"},
            },
            "required": ["storyboard_path", "output_png"],
        },
    },
    {
        "name": "storyboard_render_video",
        "description": "Render a storyboard JSON into an H.264/AAC MP4 video with FFmpeg camera motion and optional .srt subtitles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string", "description": "Path to input storyboard .json"},
                "output_mp4": {"type": "string", "description": "Target output .mp4 path"},
                "voice_engine": {
                    "type": "string",
                    "enum": ["synthetic", "edge-tts"],
                    "default": "synthetic",
                },
                "export_srt": {"type": "boolean", "default": True},
                "export_vtt": {"type": "boolean", "default": False},
                "export_ass": {"type": "boolean", "default": False},
                "export_fcpxml": {"type": "boolean", "default": False},
                "burn_subtitles": {"type": "boolean", "default": False},
                "loudnorm": {
                    "type": "boolean",
                    "default": False,
                    "description": "Apply EBU R128 (-16 LUFS / -1.5 dBTP) loudness normalization",
                },
                "bgm_path": {
                    "type": "string",
                    "description": "Optional background music file path overriding storyboard bgm_path",
                },
                "bgm_volume": {
                    "type": "number",
                    "description": "Optional background music gain in [0.0, 1.0] overriding storyboard bgm_volume",
                },
                "bgm_duck": {
                    "type": "boolean",
                    "description": "Enable sidechain voice-triggered BGM auto-ducking during active narration",
                },
            },
            "required": ["storyboard_path", "output_mp4"],
        },
    },
]


def _dispatch_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "storyboard_doctor":
        return run_doctor()

    if name == "storyboard_list_voices":
        return {"voices": VOICE_PRESETS}

    if name == "storyboard_validate":
        if arguments.get("storyboard_path"):
            spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        elif isinstance(arguments.get("storyboard"), dict):
            spec = parse_storyboard_dict(arguments["storyboard"])
        else:
            raise ValueError("Provide either 'storyboard_path' or inline 'storyboard' object.")
        return {"valid": True, "summary": spec.to_summary()}

    if name == "storyboard_export_srt":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        out = write_srt(Path(str(arguments["output_srt"])).resolve(), spec.scenes)
        return {"ok": True, "output_srt": str(out), "scene_count": len(spec.scenes)}

    if name == "storyboard_export_vtt":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        out = write_vtt(Path(str(arguments["output_vtt"])).resolve(), spec.scenes)
        return {"ok": True, "output_vtt": str(out), "scene_count": len(spec.scenes)}

    if name == "storyboard_export_ass":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        out = write_ass(
            Path(str(arguments["output_ass"])).resolve(),
            spec.scenes,
            width=spec.width,
            height=spec.height,
            title=spec.title,
        )
        return {"ok": True, "output_ass": str(out), "scene_count": len(spec.scenes)}

    if name == "storyboard_export_fcpxml":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        out = write_fcpxml(Path(str(arguments["output_fcpxml"])).resolve(), spec)
        return {"ok": True, "output_fcpxml": str(out), "scene_count": len(spec.scenes)}

    if name == "storyboard_preview_grid":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        vpath = Path(str(arguments["video_path"])).resolve() if arguments.get("video_path") else None
        return generate_contact_sheet(
            spec,
            Path(str(arguments["output_png"])),
            columns=int(arguments.get("columns", 3)),
            tile_width=int(arguments.get("tile_width", 320)),
            video_path=vpath,
        )

    if name == "storyboard_render_video":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        bgm_vol_arg = float(arguments["bgm_volume"]) if arguments.get("bgm_volume") is not None else None
        bgm_duck_arg = bool(arguments["bgm_duck"]) if arguments.get("bgm_duck") is not None else None
        return render_storyboard(
            spec,
            Path(str(arguments["output_mp4"])),
            voice_engine=str(arguments.get("voice_engine", "synthetic")),
            export_srt=bool(arguments.get("export_srt", True)),
            export_vtt=bool(arguments.get("export_vtt", False)),
            export_ass=bool(arguments.get("export_ass", False)),
            export_fcpxml=bool(arguments.get("export_fcpxml", False)),
            burn_subtitles=bool(arguments.get("burn_subtitles", False)),
            loudnorm=bool(arguments.get("loudnorm", False)),
            bgm_path=str(arguments["bgm_path"]) if arguments.get("bgm_path") else None,
            bgm_volume=bgm_vol_arg,
            bgm_duck=bgm_duck_arg,
        )

    raise ValueError(f"Unknown MCP tool: {name}")


def handle_rpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 request or notification."""
    method = msg.get("method")
    req_id = msg.get("id")

    # Notifications carry no id and expect no response
    if req_id is None:
        return None

    try:
        if method == "initialize":
            client_proto = (msg.get("params") or {}).get("protocolVersion") or PROTOCOL_VERSION
            result: dict[str, Any] = {
                "protocolVersion": client_proto,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "storyboard-mcp", "version": __version__},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": MCP_TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            tool_name = str(params.get("name") or "")
            tool_args = params.get("arguments") or {}
            try:
                payload = _dispatch_tool_call(tool_name, tool_args)
                result = {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                }
            except Exception as tool_exc:
                result = {
                    "content": [{"type": "text", "text": json.dumps({"error": str(tool_exc)}, ensure_ascii=False)}],
                    "isError": True,
                }
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32603, "message": str(exc)},
        }


def serve_stdio(stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> int:
    """Run line-delimited JSON-RPC 2.0 MCP loop over stdio."""
    for raw_line in stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_rpc_message(msg)
        if resp is not None:
            stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0
