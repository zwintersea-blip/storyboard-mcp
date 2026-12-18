"""Environment and FFmpeg codec/filter capability diagnostics ('storyboard-mcp doctor')."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from .renderer import find_binary

REQUIRED_ENCODERS = ("libx264", "aac")
REQUIRED_FILTERS = ("zoompan", "amix", "drawbox")
OPTIONAL_FILTERS = {
    "ass": "Required only for '--burn-subtitles' hardcode burn-in (falls back to sidecar .ass).",
    "loudnorm": "Required only for '--loudnorm' EBU R128 broadcast loudness normalization.",
    "sidechaincompress": "Required only for '--bgm-duck' voice-triggered BGM auto-ducking (falls back to standard mix).",
}


def _redact_home(raw_path: str | None) -> str | None:
    """Replace user home directory prefix with '~' to avoid exposing machine-specific usernames."""
    if not raw_path:
        return None
    try:
        home = str(Path.home())
    except Exception:
        return raw_path
    if home and raw_path.startswith(home):
        suffix = raw_path[len(home) :]
        if not suffix or suffix.startswith(("/", "\\")):
            return f"~{suffix}"
    return raw_path


def _probe_version_line(binary: str) -> str | None:
    try:
        out = subprocess.check_output(
            [binary, "-version"],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=10,
        )
        first = out.splitlines()[0].strip() if out.strip() else ""
        return first or None
    except Exception:
        return None


def _probe_text(binary: str, flag: str) -> str:
    try:
        return subprocess.check_output(
            [binary, "-hide_banner", flag],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=10,
        )
    except Exception:
        return ""


def run_doctor() -> dict[str, Any]:
    """Inspect Python runtime, FFmpeg/FFprobe binaries, encoders, filters, and optional TTS packages."""
    errors: list[str] = []
    warnings: list[str] = []

    py_ok = sys.version_info >= (3, 11)
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if not py_ok:
        errors.append(f"Python >= 3.11 is required (detected {py_ver}).")

    ffmpeg_bin: str | None = None
    try:
        ffmpeg_bin = find_binary("ffmpeg")
    except RuntimeError as exc:
        errors.append(str(exc))

    ffprobe_bin: str | None = None
    try:
        ffprobe_bin = find_binary("ffprobe")
    except RuntimeError as exc:
        errors.append(str(exc))

    encoders_status: dict[str, bool] = {enc: False for enc in REQUIRED_ENCODERS}
    filters_status: dict[str, bool] = {
        **{flt: False for flt in REQUIRED_FILTERS},
        **{flt: False for flt in OPTIONAL_FILTERS},
    }

    ffmpeg_version = _probe_version_line(ffmpeg_bin) if ffmpeg_bin else None
    ffprobe_version = _probe_version_line(ffprobe_bin) if ffprobe_bin else None

    if ffmpeg_bin:
        enc_out = _probe_text(ffmpeg_bin, "-encoders")
        flt_out = _probe_text(ffmpeg_bin, "-filters")

        for enc in REQUIRED_ENCODERS:
            ok = bool(re.search(rf"\b{re.escape(enc)}\b", enc_out))
            encoders_status[enc] = ok
            if not ok:
                errors.append(f"Required FFmpeg encoder '{enc}' is missing.")

        for flt in REQUIRED_FILTERS:
            ok = bool(re.search(rf"\b{re.escape(flt)}\b", flt_out))
            filters_status[flt] = ok
            if not ok:
                errors.append(f"Required FFmpeg filter '{flt}' is missing.")

        for flt, hint in OPTIONAL_FILTERS.items():
            pattern = r"\bass\b\s+V->V" if flt == "ass" else rf"\b{re.escape(flt)}\b"
            ok = bool(re.search(pattern, flt_out))
            filters_status[flt] = ok
            if not ok:
                warnings.append(f"Optional FFmpeg filter '{flt}' unavailable: {hint}")

    edge_tts_available = importlib.util.find_spec("edge_tts") is not None
    if not edge_tts_available:
        warnings.append(
            "Optional package 'edge-tts' is not installed; neural TTS disabled (offline 'synthetic' engine ready)."
        )

    healthy = len(errors) == 0
    return {
        "healthy": healthy,
        "python": {
            "version": py_ver,
            "supported": py_ok,
        },
        "binaries": {
            "ffmpeg": {
                "available": ffmpeg_bin is not None,
                "path": _redact_home(ffmpeg_bin),
                "version": ffmpeg_version,
            },
            "ffprobe": {
                "available": ffprobe_bin is not None,
                "path": _redact_home(ffprobe_bin),
                "version": ffprobe_version,
            },
        },
        "encoders": encoders_status,
        "filters": filters_status,
        "optional_packages": {
            "edge_tts": edge_tts_available,
        },
        "errors": errors,
        "warnings": warnings,
    }
