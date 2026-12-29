"""Command-line entrypoint for storyboard-mcp."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .chapters import write_chapters
from .doctor import run_doctor
from .mcp_server import serve_stdio
from .preview import export_thumbnail, generate_contact_sheet
from .renderer import render_storyboard
from .schema import ALLOWED_TRANSITIONS, load_storyboard
from .subtitles import write_ass, write_vtt
from .timeline import write_fcpxml
from .tts import VOICE_PRESETS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="storyboard-mcp",
        description="Deterministic JSON-storyboard-to-MP4 renderer and MCP server for AI coding agents.",
    )
    parser.add_argument("--version", action="version", version=f"storyboard-mcp {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a storyboard JSON file and print summary")
    p_val.add_argument("storyboard", type=Path, help="Path to storyboard .json file")

    p_ren = sub.add_parser("render", help="Render a storyboard JSON file into an MP4 video")
    p_ren.add_argument("-i", "--input", type=Path, required=True, help="Input storyboard .json file")
    p_ren.add_argument("-o", "--output", type=Path, required=True, help="Output .mp4 path")
    p_ren.add_argument(
        "--voice-engine",
        choices=("synthetic", "edge-tts"),
        default="synthetic",
        help="Speech synthesis backend (default: synthetic offline WAV)",
    )
    p_ren.add_argument("--no-srt", action="store_true", help="Skip companion .srt subtitle generation")
    p_ren.add_argument("--export-vtt", action="store_true", help="Also export companion .vtt HTML5 caption track")
    p_ren.add_argument("--export-ass", action="store_true", help="Also export companion .ass styled subtitle file")
    p_ren.add_argument("--export-fcpxml", action="store_true", help="Also export companion .fcpxml NLE timeline")
    p_ren.add_argument(
        "--export-chapters",
        action="store_true",
        help="Also export YouTube/Bilibili timestamp chapters (.chapters.txt)",
    )
    p_ren.add_argument(
        "--embed-chapters",
        action="store_true",
        help="Embed native FFMETADATA1 scene chapters into the rendered MP4 container",
    )
    p_ren.add_argument(
        "--burn-subtitles",
        action="store_true",
        help="Burn styled ASS captions into video when FFmpeg includes libass (gracefully falls back to sidecar .ass)",
    )
    p_ren.add_argument(
        "--loudnorm",
        action="store_true",
        help="Normalize output audio loudness to EBU R128 (-16 LUFS / -1.5 dBTP) without re-encoding video",
    )
    p_ren.add_argument(
        "--bgm",
        type=Path,
        default=None,
        help="Optional background music audio file (overrides storyboard bgm_path)",
    )
    p_ren.add_argument(
        "--bgm-volume",
        type=float,
        default=None,
        help="Background music gain in [0.0, 1.0] (overrides storyboard bgm_volume)",
    )
    p_ren.add_argument(
        "--bgm-duck",
        action="store_true",
        help="Enable sidechain voice-triggered BGM auto-ducking during active narration",
    )
    p_ren.add_argument(
        "--transition",
        choices=ALLOWED_TRANSITIONS,
        default=None,
        help="Cross-scene transition style (cut, fade, dissolve, wipeleft, wiperight, slideup, slidedown)",
    )
    p_ren.add_argument(
        "--transition-duration",
        type=float,
        default=None,
        help="Cross-scene transition overlap duration in seconds (default: 0.35)",
    )

    p_ass = sub.add_parser("export-ass", help="Export resolution-aware ASS (.ass) styled subtitles")
    p_ass.add_argument("-i", "--input", type=Path, required=True, help="Input storyboard .json file")
    p_ass.add_argument("-o", "--output", type=Path, required=True, help="Output .ass file")

    p_vtt = sub.add_parser("export-vtt", help="Export WebVTT (.vtt) captions for HTML5 players")
    p_vtt.add_argument("-i", "--input", type=Path, required=True, help="Input storyboard .json file")
    p_vtt.add_argument("-o", "--output", type=Path, required=True, help="Output .vtt file")

    p_fcp = sub.add_parser("export-fcpxml", help="Export editable FCPXML 1.10 timeline for Final Cut Pro / DaVinci Resolve")
    p_fcp.add_argument("-i", "--input", type=Path, required=True, help="Input storyboard .json file")
    p_fcp.add_argument("-o", "--output", type=Path, required=True, help="Output .fcpxml file")

    p_chp = sub.add_parser("export-chapters", help="Export YouTube/Bilibili timestamp chapter markers (.chapters.txt)")
    p_chp.add_argument("-i", "--input", type=Path, required=True, help="Input storyboard .json file")
    p_chp.add_argument("-o", "--output", type=Path, required=True, help="Output chapters text file")

    p_grd = sub.add_parser("preview-grid", help="Generate a contact-sheet PNG grid with one frame per scene")
    p_grd.add_argument("-i", "--input", type=Path, required=True, help="Input storyboard .json file")
    p_grd.add_argument("-o", "--output", type=Path, required=True, help="Output contact-sheet .png path")
    p_grd.add_argument("--columns", type=int, default=3, help="Grid columns (default: 3)")
    p_grd.add_argument("--tile-width", type=int, default=320, help="Per-scene tile width in pixels (default: 320)")
    p_grd.add_argument("--video", type=Path, default=None, help="Optional rendered .mp4 to sample midpoint frames from")

    p_thm = sub.add_parser("export-thumbnail", help="Export a cover thumbnail (.png/.jpg/.webp) from a chosen scene or timestamp")
    p_thm.add_argument("-i", "--input", type=Path, required=True, help="Input storyboard .json file")
    p_thm.add_argument("-o", "--output", type=Path, required=True, help="Output thumbnail path (.png, .jpg, or .webp)")
    p_thm.add_argument("--scene", type=int, default=1, help="1-based scene index to sample (default: 1)")
    p_thm.add_argument("--at-sec", type=float, default=None, help="Optional exact timestamp in seconds when sampling --video")
    p_thm.add_argument("--video", type=Path, default=None, help="Optional rendered .mp4 to extract frame from")

    p_doc = sub.add_parser("doctor", help="Inspect Python, FFmpeg/FFprobe encoders, filters, and optional TTS capabilities")
    p_doc.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any optional filters or neural TTS packages are missing",
    )

    sub.add_parser("voices", help="List built-in neural TTS voice presets")
    sub.add_parser("serve-mcp", help="Start the Model Context Protocol (MCP) JSON-RPC stdio server")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "doctor":
        report = run_doctor()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not report["healthy"]:
            return 1
        if args.strict and report["warnings"]:
            return 1
        return 0

    if args.command == "voices":
        print(json.dumps(VOICE_PRESETS, ensure_ascii=False, indent=2))
        return 0

    if args.command == "validate":
        spec = load_storyboard(args.storyboard)
        print(json.dumps({"valid": True, "summary": spec.to_summary()}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "render":
        spec = load_storyboard(args.input)
        res = render_storyboard(
            spec,
            args.output,
            voice_engine=args.voice_engine,
            export_srt=not args.no_srt,
            export_vtt=args.export_vtt,
            export_ass=args.export_ass,
            export_fcpxml=args.export_fcpxml,
            export_chapters=args.export_chapters,
            embed_chapters=args.embed_chapters,
            burn_subtitles=args.burn_subtitles,
            loudnorm=args.loudnorm,
            bgm_path=args.bgm,
            bgm_volume=args.bgm_volume,
            bgm_duck=True if args.bgm_duck else None,
            transition=args.transition,
            transition_duration_sec=args.transition_duration,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "export-ass":
        spec = load_storyboard(args.input)
        out = write_ass(args.output.resolve(), spec.scenes, width=spec.width, height=spec.height, title=spec.title)
        print(json.dumps({"ok": True, "output_ass": str(out), "scene_count": len(spec.scenes)}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "export-vtt":
        spec = load_storyboard(args.input)
        out = write_vtt(args.output.resolve(), spec.scenes)
        print(json.dumps({"ok": True, "output_vtt": str(out), "scene_count": len(spec.scenes)}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "export-fcpxml":
        spec = load_storyboard(args.input)
        out = write_fcpxml(args.output.resolve(), spec)
        print(json.dumps({"ok": True, "output_fcpxml": str(out), "scene_count": len(spec.scenes)}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "export-chapters":
        spec = load_storyboard(args.input)
        out = write_chapters(args.output.resolve(), spec.scenes)
        print(json.dumps({"ok": True, "output_chapters": str(out), "scene_count": len(spec.scenes)}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "preview-grid":
        spec = load_storyboard(args.input)
        res = generate_contact_sheet(
            spec,
            args.output,
            columns=args.columns,
            tile_width=args.tile_width,
            video_path=args.video.resolve() if args.video else None,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "export-thumbnail":
        spec = load_storyboard(args.input)
        res = export_thumbnail(
            spec,
            args.output,
            scene_index=args.scene,
            at_sec=args.at_sec,
            video_path=args.video.resolve() if args.video else None,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "serve-mcp":
        return serve_stdio()

    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
