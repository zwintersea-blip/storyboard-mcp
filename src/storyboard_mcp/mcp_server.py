"""Zero-dependency Model Context Protocol (MCP) JSON-RPC 2.0 stdio server."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from . import __version__
from .chapters import write_chapters
from .doctor import run_doctor
from .preview import export_thumbnail, generate_contact_sheet
from .renderer import render_storyboard
from .schema import ALLOWED_ASPECTS, ALLOWED_MOTIONS, ALLOWED_TRANSITIONS, load_storyboard, parse_storyboard_dict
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
        "name": "storyboard_export_chapters",
        "description": "Export YouTube/Bilibili timestamp chapter markers (00:00 ...) aligned to scene durations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string"},
                "output_chapters": {"type": "string"},
            },
            "required": ["storyboard_path", "output_chapters"],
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
        "name": "storyboard_export_thumbnail",
        "description": "Export a high-resolution cover thumbnail (.png, .jpg, or .webp) from a chosen scene or timestamp.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "storyboard_path": {"type": "string", "description": "Path to input storyboard .json"},
                "output_image": {"type": "string", "description": "Target output thumbnail path (.png, .jpg, or .webp)"},
                "scene_index": {"type": "integer", "default": 1, "description": "1-based scene index to sample"},
                "at_sec": {"type": "number", "description": "Optional exact timestamp in seconds"},
                "video_path": {"type": "string", "description": "Optional rendered .mp4 to extract frame from"},
            },
            "required": ["storyboard_path", "output_image"],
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
                "export_chapters": {"type": "boolean", "default": False},
                "embed_chapters": {
                    "type": "boolean",
                    "default": False,
                    "description": "Embed native FFMETADATA1 scene chapter markers into the rendered MP4 container",
                },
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
                "transition": {
                    "type": "string",
                    "enum": list(ALLOWED_TRANSITIONS),
                    "description": "Optional cross-scene transition style (cut, fade, dissolve, wipeleft, wiperight, slideup, slidedown)",
                },
                "transition_duration_sec": {
                    "type": "number",
                    "description": "Optional cross-scene transition overlap duration in seconds (0.05 to 3.0)",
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

    if name == "storyboard_export_chapters":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        out = write_chapters(Path(str(arguments["output_chapters"])).resolve(), spec.scenes)
        return {"ok": True, "output_chapters": str(out), "scene_count": len(spec.scenes)}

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

    if name == "storyboard_export_thumbnail":
        spec = load_storyboard(Path(str(arguments["storyboard_path"])))
        vpath = Path(str(arguments["video_path"])).resolve() if arguments.get("video_path") else None
        at_val = float(arguments["at_sec"]) if arguments.get("at_sec") is not None else None
        return export_thumbnail(
            spec,
            Path(str(arguments["output_image"])),
            scene_index=int(arguments.get("scene_index", 1)),
            at_sec=at_val,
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
            export_chapters=bool(arguments.get("export_chapters", False)),
            embed_chapters=bool(arguments.get("embed_chapters", False)),
            burn_subtitles=bool(arguments.get("burn_subtitles", False)),
            loudnorm=bool(arguments.get("loudnorm", False)),
            bgm_path=str(arguments["bgm_path"]) if arguments.get("bgm_path") else None,
            bgm_volume=bgm_vol_arg,
            bgm_duck=bgm_duck_arg,
            transition=str(arguments["transition"]) if arguments.get("transition") else None,
            transition_duration_sec=(
                float(arguments["transition_duration_sec"])
                if arguments.get("transition_duration_sec") is not None
                else None
            ),
        )

    raise ValueError(f"Unknown MCP tool: {name}")


MCP_RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "storyboard://schema/v1",
        "name": "Storyboard JSON Schema Specification",
        "description": "Formal JSON Schema for storyboard-mcp scene timelines, camera motion presets, and audio mixing.",
        "mimeType": "application/json",
    },
    {
        "uri": "storyboard://templates/vertical-short",
        "name": "Vertical 9:16 Short-Form Starter Template",
        "description": "Starter 9:16 (1080x1920) storyboard JSON template for short-form mobile explainers.",
        "mimeType": "application/json",
    },
    {
        "uri": "storyboard://templates/landscape-explainer",
        "name": "Landscape 16:9 Technical Explainer Template",
        "description": "Starter 16:9 (1920x1080) storyboard JSON template with explicit chapter titles and BGM ducking.",
        "mimeType": "application/json",
    },
]

MCP_PROMPTS: list[dict[str, Any]] = [
    {
        "name": "draft-storyboard",
        "description": "Draft a deterministic storyboard JSON specification from a topic brief, aspect ratio, and scene count.",
        "arguments": [
            {"name": "topic", "description": "Core subject, script brief, or release announcement", "required": True},
            {
                "name": "aspect_ratio",
                "description": "Target aspect ratio: 16:9, 9:16, or 1:1 (default: 16:9)",
                "required": False,
            },
            {
                "name": "scene_count",
                "description": "Target number of scenes (default: 4)",
                "required": False,
            },
        ],
    }
]


def _build_resource_payload(uri: str) -> str:
    if uri == "storyboard://schema/v1":
        schema_doc = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "StoryboardSpec",
            "type": "object",
            "required": ["title", "scenes"],
            "properties": {
                "title": {"type": "string", "minLength": 1},
                "aspect_ratio": {"type": "string", "enum": list(ALLOWED_ASPECTS), "default": "16:9"},
                "resolution": {
                    "type": "array",
                    "items": {"type": "integer", "minimum": 160},
                    "minItems": 2,
                    "maxItems": 2,
                    "description": "Even integer [width, height] pair required for H.264 yuv420p.",
                },
                "fps": {"type": "integer", "minimum": 12, "maximum": 60, "default": 24},
                "voice_map": {"type": "object", "additionalProperties": {"type": "string"}},
                "bgm_path": {"type": "string"},
                "bgm_volume": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.15},
                "bgm_duck": {"type": "boolean", "default": False},
                "transition": {"type": "string", "enum": list(ALLOWED_TRANSITIONS), "default": "cut"},
                "transition_duration_sec": {"type": "number", "exclusiveMinimum": 0.05, "maximum": 3.0, "default": 0.35},
                "scenes": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["narration"],
                        "properties": {
                            "scene_id": {"type": "integer", "minimum": 1},
                            "title": {"type": "string", "description": "Optional scene chapter heading"},
                            "speaker": {"type": "string", "default": "Narrator"},
                            "narration": {"type": "string"},
                            "caption": {"type": "string"},
                            "duration_sec": {"type": "number", "exclusiveMinimum": 0.2, "maximum": 120.0},
                            "pause_after_sec": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 0.25},
                            "image_path": {"type": "string"},
                            "clip_path": {"type": "string"},
                            "camera_motion": {"type": "string", "enum": list(ALLOWED_MOTIONS), "default": "zoom_in"},
                            "motion_intensity": {"type": "number", "default": 1.0},
                            "transition_flash": {"type": "boolean", "default": False},
                            "accent_hex": {"type": "string", "pattern": "^#?[0-9A-Fa-f]{6}$"},
                        },
                    },
                },
            },
        }
        return json.dumps(schema_doc, ensure_ascii=False, indent=2)

    if uri == "storyboard://templates/vertical-short":
        tpl = {
            "title": "60-Second Architecture Breakdown",
            "aspect_ratio": "9:16",
            "resolution": [1080, 1920],
            "fps": 30,
            "voice_map": {"Host": "en_host_energetic"},
            "scenes": [
                {
                    "scene_id": 1,
                    "title": "Hook",
                    "speaker": "Host",
                    "narration": "Why do zero-dependency CLI tools cold-start ten times faster in CI pipelines?",
                    "duration_sec": 3.5,
                    "camera_motion": "zoom_in",
                    "accent_hex": "38BDF8",
                },
                {
                    "scene_id": 2,
                    "title": "Core Mechanism",
                    "speaker": "Host",
                    "narration": "Eliminating heavy import graphs keeps startup latency under thirty milliseconds.",
                    "duration_sec": 4.0,
                    "camera_motion": "pan_right",
                    "transition_flash": True,
                    "accent_hex": "22C55E",
                },
                {
                    "scene_id": 3,
                    "title": "Takeaway",
                    "speaker": "Host",
                    "narration": "Validate your storyboard JSON and render deterministic MP4 output in one command.",
                    "duration_sec": 3.5,
                    "camera_motion": "zoom_out",
                    "accent_hex": "F59E0B",
                },
            ],
        }
        return json.dumps(tpl, ensure_ascii=False, indent=2)

    if uri == "storyboard://templates/landscape-explainer":
        tpl = {
            "title": "Release Engineering Walkthrough",
            "aspect_ratio": "16:9",
            "resolution": [1920, 1080],
            "fps": 24,
            "bgm_volume": 0.15,
            "bgm_duck": True,
            "voice_map": {"Narrator": "en_narrator_warm"},
            "scenes": [
                {
                    "scene_id": 1,
                    "title": "Overview",
                    "speaker": "Narrator",
                    "narration": "Welcome to the release walkthrough. Today we inspect deterministic video rendering.",
                    "duration_sec": 4.0,
                    "camera_motion": "zoom_in",
                    "accent_hex": "6366F1",
                },
                {
                    "scene_id": 2,
                    "title": "Audio & Chapters",
                    "speaker": "Narrator",
                    "narration": "Sidechain BGM ducking and embedded MP4 chapter markers keep narration crystal clear.",
                    "duration_sec": 4.5,
                    "camera_motion": "pan_left",
                    "accent_hex": "14B8A6",
                },
            ],
        }
        return json.dumps(tpl, ensure_ascii=False, indent=2)

    raise KeyError(f"Unknown resource URI: {uri}")


def _build_prompt_payload(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name != "draft-storyboard":
        raise KeyError(f"Unknown prompt name: {name}")
    topic = str(arguments.get("topic") or "").strip()
    if not topic:
        raise ValueError("Missing required prompt argument: 'topic'")
    aspect = str(arguments.get("aspect_ratio") or "16:9").strip()
    if aspect not in ALLOWED_ASPECTS:
        aspect = "16:9"
    raw_count = arguments.get("scene_count", 4)
    try:
        scene_count = max(1, min(20, int(raw_count)))
    except (TypeError, ValueError):
        scene_count = 4

    res_pair = "[1080, 1920]" if aspect == "9:16" else ("[1080, 1080]" if aspect == "1:1" else "[1920, 1080]")
    voices = ", ".join(sorted(VOICE_PRESETS.keys()))
    motions = ", ".join(ALLOWED_MOTIONS)
    instruction = (
        f"Draft a valid storyboard-mcp JSON specification about: {topic}\n\n"
        f"Constraints:\n"
        f"- aspect_ratio: \"{aspect}\" with even integer resolution {res_pair}\n"
        f"- target scene count: {scene_count}\n"
        f"- include a concise \"title\" on every scene for chapter marker export\n"
        f"- allowed camera_motion values: {motions}\n"
        f"- available voice_map presets: {voices}\n"
        f"- after drafting, call storyboard_validate with the inline storyboard object to verify schema compliance."
    )
    return {
        "description": f"Draft a {scene_count}-scene {aspect} storyboard JSON for '{topic}'",
        "messages": [
            {
                "role": "user",
                "content": {"type": "text", "text": instruction},
            }
        ],
    }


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
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                "serverInfo": {"name": "storyboard-mcp", "version": __version__},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": MCP_TOOLS}
        elif method == "resources/list":
            result = {"resources": MCP_RESOURCES}
        elif method == "resources/read":
            params = msg.get("params") or {}
            uri = str(params.get("uri") or "")
            try:
                text_body = _build_resource_payload(uri)
            except KeyError as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": str(exc)},
                }
            result = {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": text_body,
                    }
                ]
            }
        elif method == "prompts/list":
            result = {"prompts": MCP_PROMPTS}
        elif method == "prompts/get":
            params = msg.get("params") or {}
            prompt_name = str(params.get("name") or "")
            prompt_args = params.get("arguments") or {}
            try:
                result = _build_prompt_payload(prompt_name, prompt_args)
            except (KeyError, ValueError) as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": str(exc)},
                }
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
