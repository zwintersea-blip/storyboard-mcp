"""Storyboard JSON schema models and strict validation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ALLOWED_ASPECTS = ("9:16", "16:9", "1:1")
ALLOWED_MOTIONS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "shake", "static")
ALLOWED_TRANSITIONS = ("cut", "fade", "dissolve", "wipeleft", "wiperight", "slideup", "slidedown")
_HEX_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")


@dataclass(frozen=True)
class SceneSpec:
    scene_id: int
    speaker: str
    narration: str
    duration_sec: float = 3.0
    title: str | None = None
    image_path: str | None = None
    clip_path: str | None = None
    camera_motion: str = "zoom_in"
    motion_intensity: float = 1.0
    transition_flash: bool = False
    accent_hex: str = "38BDF8"
    caption: str | None = None
    pause_after_sec: float = 0.25

    def resolved_caption(self) -> str:
        return (self.caption if self.caption is not None else self.narration).strip()


@dataclass(frozen=True)
class StoryboardSpec:
    title: str
    aspect_ratio: str = "16:9"
    width: int = 1280
    height: int = 720
    fps: int = 24
    voice_map: dict[str, str] = field(default_factory=dict)
    bgm_path: str | None = None
    bgm_volume: float = 0.15
    bgm_duck: bool = False
    transition: str = "cut"
    transition_duration_sec: float = 0.35
    scenes: tuple[SceneSpec, ...] = ()

    def estimated_duration_sec(self) -> float:
        raw_total = sum(s.duration_sec + s.pause_after_sec for s in self.scenes)
        if self.transition != "cut" and len(self.scenes) >= 2:
            min_seg = min(s.duration_sec + s.pause_after_sec for s in self.scenes)
            eff_tdur = min(self.transition_duration_sec, round(min_seg * 0.4, 3))
            raw_total -= (len(self.scenes) - 1) * eff_tdur
        return round(max(0.2, raw_total), 3)

    def to_summary(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "aspect_ratio": self.aspect_ratio,
            "resolution": [self.width, self.height],
            "fps": self.fps,
            "transition": self.transition,
            "scene_count": len(self.scenes),
            "estimated_duration_sec": self.estimated_duration_sec(),
            "speakers": sorted({s.speaker for s in self.scenes}),
        }


def _default_dimensions(aspect_ratio: str) -> tuple[int, int]:
    if aspect_ratio == "9:16":
        return (1080, 1920)
    if aspect_ratio == "1:1":
        return (1080, 1080)
    return (1920, 1080)


def parse_storyboard_dict(data: dict[str, Any], *, base_dir: Path | None = None) -> StoryboardSpec:
    if not isinstance(data, dict):
        raise ValueError("Storyboard root must be a JSON object.")

    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("Storyboard 'title' must be a non-empty string.")

    aspect = str(data.get("aspect_ratio") or "16:9")
    if aspect not in ALLOWED_ASPECTS:
        raise ValueError(f"Unsupported aspect_ratio '{aspect}'. Allowed: {ALLOWED_ASPECTS}")

    res = data.get("resolution")
    if res is not None:
        if not isinstance(res, list) or len(res) != 2:
            raise ValueError("'resolution' must be a two-element [width, height] list.")
        width, height = int(res[0]), int(res[1])
    else:
        width, height = _default_dimensions(aspect)

    if width < 160 or height < 160 or width % 2 != 0 or height % 2 != 0:
        raise ValueError(f"Resolution [{width}, {height}] must be even integers >= 160.")

    fps = int(data.get("fps", 24))
    if not (12 <= fps <= 60):
        raise ValueError(f"FPS {fps} out of supported range [12, 60].")

    raw_scenes = data.get("scenes")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise ValueError("Storyboard must include a non-empty 'scenes' array.")

    def _resolve_media(raw_p: str | None) -> str | None:
        if not raw_p:
            return None
        p = Path(raw_p)
        if not p.is_absolute() and base_dir is not None:
            p = (base_dir / p).resolve()
        return str(p)

    scenes: list[SceneSpec] = []
    for idx, item in enumerate(raw_scenes, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Scene #{idx} must be a JSON object.")
        motion = str(item.get("camera_motion", "zoom_in"))
        if motion not in ALLOWED_MOTIONS:
            raise ValueError(f"Scene #{idx} invalid camera_motion '{motion}'. Allowed: {ALLOWED_MOTIONS}")

        dur = float(item.get("duration_sec", 3.0))
        if dur <= 0.2 or dur > 120.0:
            raise ValueError(f"Scene #{idx} duration_sec ({dur}) must be in (0.2, 120.0].")

        pause = float(item.get("pause_after_sec", 0.25))
        if pause < 0.0 or pause > 10.0:
            raise ValueError(f"Scene #{idx} pause_after_sec ({pause}) must be in [0.0, 10.0].")

        accent = str(item.get("accent_hex", "38BDF8")).lstrip("#")
        if not _HEX_RE.match(accent):
            raise ValueError(f"Scene #{idx} accent_hex '{accent}' must be a 6-digit hex color.")

        raw_scene_title = item.get("title")
        scene_title = str(raw_scene_title).strip() if raw_scene_title is not None and str(raw_scene_title).strip() else None

        scenes.append(
            SceneSpec(
                scene_id=int(item.get("scene_id", idx)),
                speaker=str(item.get("speaker") or "Narrator").strip(),
                narration=str(item.get("narration") or "").strip(),
                duration_sec=dur,
                title=scene_title,
                image_path=_resolve_media(item.get("image_path")),
                clip_path=_resolve_media(item.get("clip_path")),
                camera_motion=motion,
                motion_intensity=float(item.get("motion_intensity", 1.0)),
                transition_flash=bool(item.get("transition_flash", False)),
                accent_hex=accent.upper(),
                caption=item.get("caption"),
                pause_after_sec=pause,
            )
        )

    voice_map = {str(k): str(v) for k, v in (data.get("voice_map") or {}).items()}
    bgm_path = _resolve_media(data.get("bgm_path"))
    bgm_vol = float(data.get("bgm_volume", 0.15))
    bgm_duck = bool(data.get("bgm_duck", False))
    transition = str(data.get("transition") or "cut").strip().lower()
    if transition not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unsupported transition '{transition}'. Allowed: {ALLOWED_TRANSITIONS}")
    tdur = float(data.get("transition_duration_sec", 0.35))
    if tdur <= 0.05 or tdur > 3.0:
        raise ValueError(f"transition_duration_sec ({tdur}) must be in (0.05, 3.0].")

    return StoryboardSpec(
        title=title,
        aspect_ratio=aspect,
        width=width,
        height=height,
        fps=fps,
        voice_map=voice_map,
        bgm_path=bgm_path,
        bgm_volume=max(0.0, min(1.0, bgm_vol)),
        bgm_duck=bgm_duck,
        transition=transition,
        transition_duration_sec=tdur,
        scenes=tuple(scenes),
    )


def load_storyboard(path: Path) -> StoryboardSpec:
    resolved = path.resolve()
    data = json.loads(resolved.read_text(encoding="utf-8"))
    return parse_storyboard_dict(data, base_dir=resolved.parent)
