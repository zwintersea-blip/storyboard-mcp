"""SubRip (.srt) subtitle timeline formatting and export."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .schema import SceneSpec


def format_srt_timestamp(seconds: float) -> str:
    """Convert non-negative seconds into SubRip HH:MM:SS,mmm timestamp."""
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def build_srt_content(scenes: Sequence[SceneSpec], actual_durations: Sequence[float] | None = None) -> str:
    """Build complete .srt subtitle file text aligned to scene durations."""
    blocks: list[str] = []
    cursor = 0.0
    cue_index = 1
    for i, scene in enumerate(scenes):
        seg_dur = actual_durations[i] if actual_durations is not None else (scene.duration_sec + scene.pause_after_sec)
        caption = scene.resolved_caption()
        if caption:
            start_ts = format_srt_timestamp(cursor)
            speak_end = max(cursor + 0.2, cursor + seg_dur - min(scene.pause_after_sec, seg_dur * 0.3))
            end_ts = format_srt_timestamp(speak_end)
            blocks.append(f"{cue_index}\n{start_ts} --> {end_ts}\n{caption}\n")
            cue_index += 1
        cursor += seg_dur
    return "\n".join(blocks)


def write_srt(path: Path, scenes: Sequence[SceneSpec], actual_durations: Sequence[float] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_srt_content(scenes, actual_durations), encoding="utf-8")
    return path


def format_vtt_timestamp(seconds: float) -> str:
    """Convert non-negative seconds into WebVTT HH:MM:SS.mmm timestamp."""
    return format_srt_timestamp(seconds).replace(",", ".")


def build_vtt_content(scenes: Sequence[SceneSpec], actual_durations: Sequence[float] | None = None) -> str:
    """Build complete WebVTT (.vtt) caption file text for HTML5 video players."""
    blocks: list[str] = ["WEBVTT", ""]
    cursor = 0.0
    cue_index = 1
    for i, scene in enumerate(scenes):
        seg_dur = actual_durations[i] if actual_durations is not None else (scene.duration_sec + scene.pause_after_sec)
        caption = scene.resolved_caption()
        if caption:
            start_ts = format_vtt_timestamp(cursor)
            speak_end = max(cursor + 0.2, cursor + seg_dur - min(scene.pause_after_sec, seg_dur * 0.3))
            end_ts = format_vtt_timestamp(speak_end)
            blocks.append(f"{cue_index}\n{start_ts} --> {end_ts}\n<v {scene.speaker}>{caption}\n")
            cue_index += 1
        cursor += seg_dur
    return "\n".join(blocks)


def write_vtt(path: Path, scenes: Sequence[SceneSpec], actual_durations: Sequence[float] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_vtt_content(scenes, actual_durations), encoding="utf-8")
    return path


def format_ass_timestamp(seconds: float) -> str:
    """Convert non-negative seconds into ASS v4+ H:MM:SS.cc (centiseconds) timestamp."""
    total_cs = max(0, int(round(seconds * 100)))
    hours, rem = divmod(total_cs, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, centis = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def _escape_ass_dialogue(text: str) -> str:
    """Escape ASS override braces and convert newlines to \\N."""
    cleaned = text.replace("{", "(").replace("}", ")")
    return "\\N".join(part.strip() for part in cleaned.splitlines() if part.strip())


def build_ass_content(
    scenes: Sequence[SceneSpec],
    *,
    width: int = 1080,
    height: int = 1920,
    title: str = "Storyboard Subtitles",
    actual_durations: Sequence[float] | None = None,
) -> str:
    """Build an Advanced SubStation Alpha (.ass) styled subtitle track tuned for vertical or landscape video."""
    font_size = max(24, int(round(min(width, height) * 0.046)))
    margin_v = max(32, int(round(height * 0.085)))
    margin_lr = max(24, int(round(width * 0.06)))

    header = [
        "[Script Info]",
        f"Title: {title}",
        "ScriptType: v4.00+",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,Arial,{font_size},&H00FFFFFF,&H0000FFFF,&H0014100E,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,3,1,2,{margin_lr},{margin_lr},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    cursor = 0.0
    for i, scene in enumerate(scenes):
        seg_dur = actual_durations[i] if actual_durations is not None else (scene.duration_sec + scene.pause_after_sec)
        caption = scene.resolved_caption()
        if caption:
            start_ts = format_ass_timestamp(cursor)
            speak_end = max(cursor + 0.2, cursor + seg_dur - min(scene.pause_after_sec, seg_dur * 0.3))
            end_ts = format_ass_timestamp(speak_end)
            safe_speaker = scene.speaker.replace(",", " ")
            safe_text = _escape_ass_dialogue(caption)
            header.append(f"Dialogue: 0,{start_ts},{end_ts},Default,{safe_speaker},0,0,0,,{safe_text}")
        cursor += seg_dur

    return "\n".join(header) + "\n"


def write_ass(
    path: Path,
    scenes: Sequence[SceneSpec],
    *,
    width: int = 1080,
    height: int = 1920,
    title: str = "Storyboard Subtitles",
    actual_durations: Sequence[float] | None = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        build_ass_content(scenes, width=width, height=height, title=title, actual_durations=actual_durations),
        encoding="utf-8",
    )
    return path
