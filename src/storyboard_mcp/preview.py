"""Contact-sheet PNG grid preview generator for rapid visual storyboard auditing."""

from __future__ import annotations

import math
import struct
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .renderer import _generate_procedural_slate, find_binary
from .schema import StoryboardSpec


def read_png_dimensions(png_path: Path) -> tuple[int, int]:
    """Read (width, height) directly from PNG IHDR header using the standard library."""
    raw = png_path.read_bytes()
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a valid PNG file: {png_path}")
    width, height = struct.unpack(">II", raw[16:24])
    return int(width), int(height)


def generate_contact_sheet(
    spec: StoryboardSpec,
    output_png: Path,
    *,
    columns: int = 3,
    tile_width: int = 320,
    video_path: Path | None = None,
) -> dict[str, Any]:
    """Composite one representative frame per scene into a contact-sheet PNG grid."""
    if columns < 1 or columns > 10:
        raise ValueError(f"'columns' ({columns}) must be between 1 and 10.")
    if tile_width < 80 or tile_width > 1920:
        raise ValueError(f"'tile_width' ({tile_width}) must be between 80 and 1920.")

    ffmpeg = find_binary("ffmpeg")
    tw = tile_width + (tile_width % 2)
    raw_th = max(80, int(round(tw * spec.height / spec.width)))
    th = raw_th + (raw_th % 2)

    scene_count = len(spec.scenes)
    cols = min(columns, scene_count) if scene_count > 0 else 1
    rows = max(1, math.ceil(scene_count / cols))
    total_slots = cols * rows

    out_path = output_png.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    use_video = video_path is not None and video_path.is_file()

    scale_pad_vf = (
        f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
        f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=0x111827"
    )

    with tempfile.TemporaryDirectory(prefix="storyboard_grid_") as tmp:
        work_dir = Path(tmp)
        cursor_sec = 0.0

        for idx, scene in enumerate(spec.scenes, start=1):
            seg_dur = scene.duration_sec + scene.pause_after_sec
            midpoint = cursor_sec + (scene.duration_sec * 0.5)
            cursor_sec += seg_dur
            tile_png = work_dir / f"tile_{idx:03d}.png"

            if use_video and video_path is not None:
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-v",
                        "error",
                        "-ss",
                        f"{max(0.0, midpoint):.3f}",
                        "-i",
                        str(video_path),
                        "-vf",
                        scale_pad_vf,
                        "-frames:v",
                        "1",
                        str(tile_png),
                    ],
                    check=True,
                )
            elif scene.clip_path and Path(scene.clip_path).is_file():
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-v",
                        "error",
                        "-i",
                        scene.clip_path,
                        "-vf",
                        scale_pad_vf,
                        "-frames:v",
                        "1",
                        str(tile_png),
                    ],
                    check=True,
                )
            elif scene.image_path and Path(scene.image_path).is_file():
                subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-v",
                        "error",
                        "-i",
                        scene.image_path,
                        "-vf",
                        scale_pad_vf,
                        "-frames:v",
                        "1",
                        str(tile_png),
                    ],
                    check=True,
                )
            else:
                _generate_procedural_slate(
                    ffmpeg,
                    tile_png,
                    width=tw,
                    height=th,
                    accent_hex=scene.accent_hex,
                )

        # Fill trailing grid cells with dark background slates if scene_count % cols != 0
        for pad_idx in range(scene_count + 1, total_slots + 1):
            pad_png = work_dir / f"tile_{pad_idx:03d}.png"
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=0x0B0F19:s={tw}x{th}:d=1",
                    "-frames:v",
                    "1",
                    str(pad_png),
                ],
                check=True,
            )

        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-framerate",
                "1",
                "-i",
                str(work_dir / "tile_%03d.png"),
                "-vf",
                f"tile={cols}x{rows}:padding=8:margin=12:color=0x0B0F19",
                "-frames:v",
                "1",
                str(out_path),
            ],
            check=True,
        )

    grid_w, grid_h = read_png_dimensions(out_path)
    return {
        "ok": True,
        "output_png": str(out_path),
        "grid_layout": [cols, rows],
        "tile_resolution": [tw, th],
        "image_resolution": [grid_w, grid_h],
        "scene_count": scene_count,
        "source_mode": "rendered_video" if use_video else "storyboard_assets",
    }


def export_thumbnail(
    spec: StoryboardSpec,
    output_image: Path,
    *,
    scene_index: int = 1,
    at_sec: float | None = None,
    width: int | None = None,
    height: int | None = None,
    video_path: Path | None = None,
) -> dict[str, Any]:
    """Export a high-resolution cover thumbnail (.png, .jpg, or .webp) from a chosen scene or timestamp."""
    if scene_index < 1 or scene_index > len(spec.scenes):
        raise ValueError(f"'scene_index' ({scene_index}) must be between 1 and {len(spec.scenes)}.")

    raw_w = int(width if width is not None else spec.width)
    raw_h = int(height if height is not None else spec.height)
    if raw_w < 160 or raw_h < 160:
        raise ValueError(f"Thumbnail dimensions [{raw_w}, {raw_h}] must be >= 160.")
    tw = raw_w + (raw_w % 2)
    th = raw_h + (raw_h % 2)

    out_path = output_image.resolve()
    suffix = out_path.suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
        raise ValueError(f"Unsupported thumbnail extension '{suffix}'. Use .png, .jpg, .jpeg, or .webp.")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg = find_binary("ffmpeg")
    scene = spec.scenes[scene_index - 1]
    use_video = video_path is not None and video_path.is_file()

    if at_sec is not None:
        target_sec = max(0.0, float(at_sec))
    else:
        prior = sum(s.duration_sec + s.pause_after_sec for s in spec.scenes[: scene_index - 1])
        target_sec = prior + (scene.duration_sec * 0.5)

    scale_pad_vf = (
        f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
        f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=0x111827"
    )

    if use_video and video_path is not None:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-ss",
                f"{target_sec:.3f}",
                "-i",
                str(video_path),
                "-vf",
                scale_pad_vf,
                "-frames:v",
                "1",
                str(out_path),
            ],
            check=True,
        )
    elif scene.clip_path and Path(scene.clip_path).is_file():
        clip_seek = max(0.0, float(at_sec)) if at_sec is not None else 0.0
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-ss",
                f"{clip_seek:.3f}",
                "-i",
                scene.clip_path,
                "-vf",
                scale_pad_vf,
                "-frames:v",
                "1",
                str(out_path),
            ],
            check=True,
        )
    elif scene.image_path and Path(scene.image_path).is_file():
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                scene.image_path,
                "-vf",
                scale_pad_vf,
                "-frames:v",
                "1",
                str(out_path),
            ],
            check=True,
        )
    else:
        if suffix == ".png":
            _generate_procedural_slate(ffmpeg, out_path, width=tw, height=th, accent_hex=scene.accent_hex)
        else:
            with tempfile.TemporaryDirectory(prefix="storyboard_thumb_") as tmp:
                slate_png = Path(tmp) / "slate.png"
                _generate_procedural_slate(ffmpeg, slate_png, width=tw, height=th, accent_hex=scene.accent_hex)
                subprocess.run(
                    [ffmpeg, "-y", "-v", "error", "-i", str(slate_png), "-frames:v", "1", str(out_path)],
                    check=True,
                )

    return {
        "ok": True,
        "output_image": str(out_path),
        "resolution": [tw, th],
        "scene_index": scene_index,
        "timestamp_sec": round(target_sec, 3),
        "source_mode": "rendered_video" if use_video else "storyboard_assets",
    }
