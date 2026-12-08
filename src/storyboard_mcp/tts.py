"""Voice preset catalog and deterministic offline/online speech synthesis."""

from __future__ import annotations

import asyncio
import math
import struct
import wave
from pathlib import Path

VOICE_PRESETS: dict[str, dict[str, str]] = {
    "en_narrator_warm": {"voice": "en-US-GuyNeural", "lang": "en-US", "style": "Documentary narrator"},
    "en_host_bright": {"voice": "en-US-JennyNeural", "lang": "en-US", "style": "Conversational explainer"},
    "en_tech_crisp": {"voice": "en-US-AriaNeural", "lang": "en-US", "style": "Product & engineering walkthrough"},
    "zh_narrator_deep": {"voice": "zh-CN-YunjianNeural", "lang": "zh-CN", "style": "Documentary & tech commentary"},
    "zh_host_energetic": {"voice": "zh-CN-YunxiNeural", "lang": "zh-CN", "style": "Fast-paced short video host"},
    "zh_female_clear": {"voice": "zh-CN-XiaoxiaoNeural", "lang": "zh-CN", "style": "Clear conversational narration"},
}


def resolve_voice_id(speaker: str, voice_map: dict[str, str]) -> str:
    chosen = voice_map.get(speaker, "en-US-GuyNeural")
    if chosen in VOICE_PRESETS:
        return VOICE_PRESETS[chosen]["voice"]
    return chosen


def generate_synthetic_wav(
    output_path: Path,
    *,
    duration_sec: float,
    tone_hz: float = 0.0,
    sample_rate: int = 24000,
) -> Path:
    """Write a deterministic PCM WAV audio track using only Python's standard library."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = max(1, int(round(duration_sec * sample_rate)))
    frames = bytearray()
    for i in range(total_frames):
        if tone_hz <= 0.0:
            sample = 0
        else:
            envelope = min(1.0, i / 400.0, (total_frames - i) / 400.0)
            sample = int(1800 * envelope * math.sin(2.0 * math.pi * tone_hz * (i / sample_rate)))
        frames.extend(struct.pack("<h", sample))

    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return output_path


def synthesize_speech(
    text: str,
    *,
    voice: str,
    output_dir: Path,
    stem: str,
    fallback_duration_sec: float,
    engine: str = "synthetic",  # "synthetic" | "edge-tts"
) -> Path:
    """Synthesize narration audio via edge-tts when requested, or deterministic WAV offline."""
    if engine == "edge-tts" and text.strip():
        try:
            import edge_tts  # type: ignore[import-not-found]

            mp3_out = output_dir / f"{stem}.mp3"
            output_dir.mkdir(parents=True, exist_ok=True)

            async def _run() -> None:
                comm = edge_tts.Communicate(text, voice)
                await comm.save(str(mp3_out))

            asyncio.run(_run())
            if mp3_out.is_file() and mp3_out.stat().st_size > 128:
                return mp3_out
        except Exception:
            pass

    wav_out = output_dir / f"{stem}.wav"
    return generate_synthetic_wav(wav_out, duration_sec=fallback_duration_sec, tone_hz=0.0)
