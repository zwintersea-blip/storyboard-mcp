"""Timestamp chapter export (YouTube/Bilibili) and FFmpeg FFMETADATA1 chapter generation."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .schema import SceneSpec


def resolve_chapter_title(scene: SceneSpec, *, max_len: int = 48) -> str:
    """Return an explicit scene title or derive a concise single-line chapter label."""
    if scene.title and scene.title.strip():
        raw = " ".join(scene.title.strip().split())
    else:
        caption = scene.resolved_caption()
        first_line = caption.splitlines()[0].strip() if caption else ""
        raw = " ".join(first_line.split())

    if not raw:
        return f"Scene {scene.scene_id}"
    if len(raw) <= max_len:
        return raw
    return raw[: max_len - 1].rstrip() + "…"


def format_chapter_timestamp(seconds: float) -> str:
    """Format non-negative seconds as MM:SS (under 1 hour) or HH:MM:SS (1 hour+)."""
    total_sec = max(0, int(seconds))
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def build_chapters_text(
    scenes: Sequence[SceneSpec],
    actual_durations: Sequence[float] | None = None,
) -> str:
    """Build YouTube/Bilibili-compatible chapter description lines starting at 00:00."""
    lines: list[str] = []
    cursor = 0.0
    for i, scene in enumerate(scenes):
        seg_dur = (
            actual_durations[i]
            if actual_durations is not None
            else (scene.duration_sec + scene.pause_after_sec)
        )
        ts = "00:00" if i == 0 else format_chapter_timestamp(cursor)
        label = resolve_chapter_title(scene)
        lines.append(f"{ts} {label}")
        cursor += seg_dur
    return "\n".join(lines) + ("\n" if lines else "")


def write_chapters(
    path: Path,
    scenes: Sequence[SceneSpec],
    actual_durations: Sequence[float] | None = None,
) -> Path:
    """Write timestamp chapter list to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_chapters_text(scenes, actual_durations), encoding="utf-8")
    return path


def escape_ffmetadata_value(value: str) -> str:
    """Escape special characters (=, ;, #, \\, newline) per FFmpeg ffmetadata1 rules."""
    out: list[str] = []
    for ch in value:
        if ch in ("\\", "=", ";", "#"):
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\\n")
        elif ch == "\r":
            continue
        else:
            out.append(ch)
    return "".join(out)


def build_ffmetadata_chapters(
    spec_title: str,
    scenes: Sequence[SceneSpec],
    actual_durations: Sequence[float] | None = None,
) -> str:
    """Build an FFMETADATA1 document containing millisecond-accurate [CHAPTER] blocks."""
    lines = [
        ";FFMETADATA1",
        f"title={escape_ffmetadata_value(spec_title)}",
        "",
    ]
    cursor_ms = 0
    for i, scene in enumerate(scenes):
        seg_dur = (
            actual_durations[i]
            if actual_durations is not None
            else (scene.duration_sec + scene.pause_after_sec)
        )
        dur_ms = max(1, int(round(seg_dur * 1000)))
        end_ms = cursor_ms + dur_ms
        label = escape_ffmetadata_value(resolve_chapter_title(scene))
        lines.extend(
            [
                "[CHAPTER]",
                "TIMEBASE=1/1000",
                f"START={cursor_ms}",
                f"END={end_ms}",
                f"title={label}",
                "",
            ]
        )
        cursor_ms = end_ms
    return "\n".join(lines)
