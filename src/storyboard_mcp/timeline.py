"""FCPXML 1.10 editable timeline export for Final Cut Pro, DaVinci Resolve, and NLEs."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Sequence

from .schema import StoryboardSpec


def format_rational_frames(seconds: float, fps: int) -> str:
    """Convert seconds into exact frame-quantized FCPXML rational time (e.g. '120/24s')."""
    frames = max(0, int(round(seconds * fps)))
    return f"{frames}/{fps}s"


def build_fcpxml_content(spec: StoryboardSpec, actual_durations: Sequence[float] | None = None) -> str:
    """Generate an FCPXML 1.10 project document representing the storyboard timeline."""
    fps = spec.fps
    scene_durs = [
        (actual_durations[i] if actual_durations is not None else (s.duration_sec + s.pause_after_sec))
        for i, s in enumerate(spec.scenes)
    ]
    total_dur = sum(scene_durs)

    root = ET.Element("fcpxml", {"version": "1.10"})
    resources = ET.SubElement(root, "resources")
    ET.SubElement(
        resources,
        "format",
        {
            "id": "r1",
            "name": f"FFVideoFormat{spec.height}p{fps}",
            "frameDuration": f"1/{fps}s",
            "width": str(spec.width),
            "height": str(spec.height),
        },
    )

    # Register referenced media assets if present on scenes
    asset_ids: dict[int, str] = {}
    for idx, scene in enumerate(spec.scenes, start=1):
        media_src = scene.clip_path or scene.image_path
        if media_src:
            aid = f"r_scene_{idx}"
            asset_ids[idx] = aid
            asset_el = ET.SubElement(
                resources,
                "asset",
                {
                    "id": aid,
                    "name": f"Scene_{scene.scene_id:02d}",
                    "start": "0s",
                    "duration": format_rational_frames(scene_durs[idx - 1], fps),
                    "hasVideo": "1",
                    "format": "r1",
                },
            )
            ET.SubElement(
                asset_el,
                "media-rep",
                {
                    "kind": "original-media",
                    "src": Path(media_src).as_uri() if Path(media_src).is_absolute() else media_src,
                },
            )

    library = ET.SubElement(root, "library")
    event = ET.SubElement(library, "event", {"name": spec.title})
    project = ET.SubElement(event, "project", {"name": spec.title})
    sequence = ET.SubElement(
        project,
        "sequence",
        {
            "format": "r1",
            "duration": format_rational_frames(total_dur, fps),
            "tcStart": "0s",
            "tcFormat": "NDF",
        },
    )
    spine = ET.SubElement(sequence, "spine")

    offset_sec = 0.0
    for idx, scene in enumerate(spec.scenes, start=1):
        seg_dur = scene_durs[idx - 1]
        clip_attrs = {
            "name": f"Scene {scene.scene_id:02d} ({scene.speaker})",
            "offset": format_rational_frames(offset_sec, fps),
            "start": "0s",
            "duration": format_rational_frames(seg_dur, fps),
        }
        if idx in asset_ids:
            clip_el = ET.SubElement(spine, "asset-clip", {**clip_attrs, "ref": asset_ids[idx], "format": "r1"})
        else:
            clip_el = ET.SubElement(spine, "gap", clip_attrs)

        caption = scene.resolved_caption()
        if caption:
            ET.SubElement(
                clip_el,
                "marker",
                {
                    "start": "0s",
                    "duration": f"1/{fps}s",
                    "value": f"[{scene.speaker}] {caption}",
                },
            )
        offset_sec += seg_dur

    ET.indent(root, space="  ")
    xml_body = ET.tostring(root, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + xml_body + "\n"


def write_fcpxml(path: Path, spec: StoryboardSpec, actual_durations: Sequence[float] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_fcpxml_content(spec, actual_durations), encoding="utf-8")
    return path
