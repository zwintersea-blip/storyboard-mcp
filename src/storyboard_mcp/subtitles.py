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
