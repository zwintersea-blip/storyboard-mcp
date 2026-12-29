"""FFmpeg filtergraph construction and deterministic storyboard MP4 rendering."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Sequence

from .chapters import build_ffmetadata_chapters, write_chapters
from .schema import ALLOWED_TRANSITIONS, SceneSpec, StoryboardSpec
from .subtitles import write_ass, write_srt, write_vtt
from .timeline import write_fcpxml
from .tts import resolve_voice_id, synthesize_speech


def find_binary(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        candidate = Path(prefix) / name
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError(f"Required binary '{name}' not found on PATH. Install FFmpeg first.")


def ffmpeg_supports_filter(filter_name: str, ffmpeg_bin: str | None = None) -> bool:
    """Return True if the installed FFmpeg binary includes the named filter."""
    binary = ffmpeg_bin or find_binary("ffmpeg")
    try:
        out = subprocess.check_output([binary, "-hide_banner", "-filters"], text=True, stderr=subprocess.STDOUT)
    except Exception:
        return False
    pattern = r"\bass\b\s+V->V" if filter_name == "ass" else rf"\b{re.escape(filter_name)}\b"
    return bool(re.search(pattern, out))


def ffmpeg_supports_ass_filter(ffmpeg_bin: str | None = None) -> bool:
    """Return True if the installed FFmpeg binary includes libass ('ass' video filter)."""
    return ffmpeg_supports_filter("ass", ffmpeg_bin)


def build_bgm_filter_complex(*, bgm_volume: float, duck: bool) -> str:
    """Build deterministic FFmpeg filter_complex graph for narration + background music mixing."""
    clamped = max(0.0, min(1.0, float(bgm_volume)))
    norm_fmt = "aformat=sample_fmts=fltp:sample_rates=24000:channel_layouts=mono"
    if duck:
        return (
            f"[0:a]{norm_fmt},asplit=2[vo][sc];"
            f"[1:a]{norm_fmt},volume={clamped:.3f}[bgm_raw];"
            f"[bgm_raw][sc]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=250[bgm_ducked];"
            f"[vo][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
        )
    return (
        f"[0:a]{norm_fmt}[vo];"
        f"[1:a]{norm_fmt},volume={clamped:.3f}[bgm];"
        f"[vo][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
    )


def build_xfade_filter_complex(
    durations: Sequence[float],
    *,
    transition: str,
    transition_duration_sec: float,
    fps: int,
) -> tuple[str, list[float], float]:
    """Build deterministic xfade + acrossfade filtergraph and overlap-compensated scene durations."""
    if transition not in ALLOWED_TRANSITIONS or transition == "cut":
        raise ValueError(f"Expected non-cut transition from {ALLOWED_TRANSITIONS}, got '{transition}'.")
    count = len(durations)
    if count < 2:
        return "", list(durations), 0.0

    min_seg = min(durations)
    eff_tdur = round(max(0.05, min(float(transition_duration_sec), min_seg * 0.4)), 3)

    parts: list[str] = []
    norm_afmt = "aformat=sample_fmts=fltp:sample_rates=24000:channel_layouts=mono"
    for idx in range(count):
        parts.append(f"[{idx}:v]settb=AVTB,fps={fps}[v{idx}]")
        parts.append(f"[{idx}:a]{norm_afmt}[a{idx}]")

    prev_v = "v0"
    prev_a = "a0"
    offset = 0.0
    for idx in range(1, count):
        offset = round(offset + durations[idx - 1] - eff_tdur, 3)
        next_v = "vout_raw" if idx == count - 1 else f"vx{idx}"
        next_a = "axout" if idx == count - 1 else f"ax{idx}"
        parts.append(
            f"[{prev_v}][v{idx}]xfade=transition={transition}:duration={eff_tdur:.3f}:offset={offset:.3f}[{next_v}]"
        )
        parts.append(f"[{prev_a}][a{idx}]acrossfade=d={eff_tdur:.3f}:c1=tri:c2=tri[{next_a}]")
        prev_v = next_v
        prev_a = next_a

    parts.append("[vout_raw]format=yuv420p[vout]")
    effective_durations = [round(d - eff_tdur, 3) for d in durations[:-1]] + [round(durations[-1], 3)]
    return ";".join(parts), effective_durations, eff_tdur


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape filesystem path characters for FFmpeg filtergraph option strings."""
    raw = path.as_posix()
    for ch in ("\\", ":", "'", ",", "[", "]"):
        raw = raw.replace(ch, f"\\{ch}")
    return raw


def probe_duration_sec(media_path: Path) -> float:
    ffprobe = find_binary("ffprobe")
    out = subprocess.check_output(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(media_path),
        ],
        text=True,
    )
    info = json.loads(out)
    return float(info["format"]["duration"])


def build_camera_filter(
    *,
    width: int,
    height: int,
    fps: int,
    duration_sec: float,
    camera_motion: str,
    motion_intensity: float = 1.0,
    transition_flash: bool = False,
) -> str:
    """Build deterministic FFmpeg video filter chain for a single scene."""
    total_frames = max(2, int(round(duration_sec * fps)))
    amp = max(0.2, min(2.5, motion_intensity))
    overscan_w = int(round(width * (1.0 + 0.12 * amp)))
    overscan_h = int(round(height * (1.0 + 0.12 * amp)))
    if overscan_w % 2:
        overscan_w += 1
    if overscan_h % 2:
        overscan_h += 1

    dx = max(2, overscan_w - width)
    dy = max(2, overscan_h - height)

    chain: list[str] = [
        f"scale={overscan_w}:{overscan_h}:force_original_aspect_ratio=increase",
        f"crop={overscan_w}:{overscan_h}",
    ]

    progress = f"min(1\\,n/{total_frames})"
    if camera_motion == "zoom_in":
        z_step = round(0.10 * amp / total_frames, 6)
        chain.append(
            f"zoompan=z='min(zoom+{z_step},1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d=1:s={width}x{height}:fps={fps}"
        )
    elif camera_motion == "zoom_out":
        z_max = round(1.0 + 0.12 * amp, 4)
        z_step = round(0.12 * amp / total_frames, 6)
        chain.append(
            f"zoompan=z='if(eq(on,1),{z_max},max(1.0,zoom-{z_step}))':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps={fps}"
        )
    elif camera_motion == "pan_left":
        chain.append(f"crop={width}:{height}:x='{dx}*(1-{progress})':y='{dy // 2}'")
    elif camera_motion == "pan_right":
        chain.append(f"crop={width}:{height}:x='{dx}*{progress}':y='{dy // 2}'")
    elif camera_motion == "shake":
        sx = min(dx // 2, max(2, int(8 * amp)))
        sy = min(dy // 2, max(2, int(8 * amp)))
        chain.append(
            f"crop={width}:{height}:x='{dx // 2}+{sx}*sin(n*1.7)':y='{dy // 2}+{sy}*cos(n*2.3)'"
        )
    else:  # static
        chain.append(f"crop={width}:{height}:x='{dx // 2}':y='{dy // 2}'")

    if transition_flash:
        chain.append("fade=t=in:st=0:d=0.14:color=white")

    chain.append("format=yuv420p")
    return ",".join(chain)


def _generate_procedural_slate(
    ffmpeg: str,
    out_png: Path,
    *,
    width: int,
    height: int,
    accent_hex: str,
) -> Path:
    """Create a clean dark-slate keyframe card with framed accent borders using FFmpeg lavfi."""
    pad_x = max(16, width // 20)
    pad_y = max(16, height // 20)
    box_w = width - 2 * pad_x
    box_h = height - 2 * pad_y
    lower_y = int(height * 0.74)
    lower_h = int(height * 0.16)
    vf = (
        f"drawbox=x={pad_x}:y={pad_y}:w={box_w}:h={box_h}:color=0x{accent_hex}@0.85:t=4,"
        f"drawbox=x={pad_x + 12}:y={lower_y}:w={box_w - 24}:h={lower_h}:color=0x0F172A@0.88:t=fill,"
        f"drawbox=x={pad_x + 12}:y={lower_y}:w={box_w - 24}:h={lower_h}:color=0x{accent_hex}@0.90:t=2"
    )
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x111827:s={width}x{height}:d=1",
            "-vf",
            vf,
            "-frames:v",
            "1",
            str(out_png),
        ],
        check=True,
    )
    return out_png


def _render_single_scene(
    ffmpeg: str,
    scene: SceneSpec,
    spec: StoryboardSpec,
    *,
    work_dir: Path,
    index: int,
    voice_engine: str,
) -> tuple[Path, float]:
    voice_id = resolve_voice_id(scene.speaker, spec.voice_map)
    audio_file = synthesize_speech(
        scene.narration,
        voice=voice_id,
        output_dir=work_dir,
        stem=f"scene_{index:03d}_vo",
        fallback_duration_sec=scene.duration_sec,
        engine=voice_engine,
    )
    vo_dur = probe_duration_sec(audio_file)
    total_dur = round(max(0.5, vo_dur + scene.pause_after_sec), 3)

    vf = build_camera_filter(
        width=spec.width,
        height=spec.height,
        fps=spec.fps,
        duration_sec=total_dur,
        camera_motion=scene.camera_motion,
        motion_intensity=scene.motion_intensity,
        transition_flash=scene.transition_flash,
    )

    seg_mp4 = work_dir / f"seg_{index:03d}.mp4"

    if scene.clip_path and Path(scene.clip_path).is_file():
        video_inputs = ["-stream_loop", "-1", "-i", scene.clip_path]
    else:
        if scene.image_path and Path(scene.image_path).is_file():
            img_src = Path(scene.image_path)
        else:
            img_src = _generate_procedural_slate(
                ffmpeg,
                work_dir / f"slate_{index:03d}.png",
                width=spec.width,
                height=spec.height,
                accent_hex=scene.accent_hex,
            )
        video_inputs = ["-loop", "1", "-framerate", str(spec.fps), "-i", str(img_src)]

    af = f"apad=whole_dur={total_dur}"
    cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        *video_inputs,
        "-i",
        str(audio_file),
        "-t",
        f"{total_dur:.3f}",
        "-vf",
        vf,
        "-af",
        af,
        "-r",
        str(spec.fps),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ar",
        "24000",
        "-ac",
        "1",
        str(seg_mp4),
    ]
    subprocess.run(cmd, check=True)
    return seg_mp4, total_dur


def render_storyboard(
    spec: StoryboardSpec,
    output_mp4: Path,
    *,
    voice_engine: str = "synthetic",
    export_srt: bool = True,
    export_vtt: bool = False,
    export_ass: bool = False,
    export_fcpxml: bool = False,
    export_chapters: bool = False,
    embed_chapters: bool = False,
    burn_subtitles: bool = False,
    loudnorm: bool = False,
    bgm_path: Path | str | None = None,
    bgm_volume: float | None = None,
    bgm_duck: bool | None = None,
    transition: str | None = None,
    transition_duration_sec: float | None = None,
) -> dict[str, Any]:
    """Render all scenes of a StoryboardSpec into an MP4 file and companion caption/timeline files."""
    ffmpeg = find_binary("ffmpeg")
    out_path = output_mp4.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    resolved_bgm: Path | None = None
    raw_bgm = str(bgm_path) if bgm_path is not None else spec.bgm_path
    if raw_bgm:
        cand = Path(raw_bgm).resolve()
        if not cand.is_file():
            raise FileNotFoundError(f"BGM audio file not found: {cand}")
        resolved_bgm = cand
    eff_bgm_vol = max(0.0, min(1.0, float(bgm_volume if bgm_volume is not None else spec.bgm_volume)))
    req_bgm_duck = bool(bgm_duck if bgm_duck is not None else spec.bgm_duck)
    eff_transition = str(transition if transition is not None else spec.transition).strip().lower()
    if eff_transition not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unsupported transition '{eff_transition}'. Allowed: {ALLOWED_TRANSITIONS}")
    req_tdur = float(
        transition_duration_sec if transition_duration_sec is not None else spec.transition_duration_sec
    )
    if req_tdur <= 0.05 or req_tdur > 3.0:
        raise ValueError(f"transition_duration_sec ({req_tdur}) must be in (0.05, 3.0].")
    bgm_mixed = False
    bgm_duck_applied = False
    transition_applied = "cut"
    applied_tdur = 0.0

    with tempfile.TemporaryDirectory(prefix="storyboard_mcp_") as tmp:
        work_dir = Path(tmp)
        segments: list[Path] = []
        durations: list[float] = []

        for idx, scene in enumerate(spec.scenes, start=1):
            seg_path, seg_dur = _render_single_scene(
                ffmpeg,
                scene,
                spec,
                work_dir=work_dir,
                index=idx,
                voice_engine=voice_engine,
            )
            segments.append(seg_path)
            durations.append(seg_dur)

        merged_mp4 = work_dir / "merged.mp4" if resolved_bgm is not None else out_path
        timeline_durations = list(durations)
        if eff_transition != "cut" and len(segments) >= 2 and ffmpeg_supports_filter("xfade", ffmpeg):
            xf_graph, timeline_durations, applied_tdur = build_xfade_filter_complex(
                durations,
                transition=eff_transition,
                transition_duration_sec=req_tdur,
                fps=spec.fps,
            )
            in_args: list[str] = []
            for seg_file in segments:
                in_args.extend(["-i", str(seg_file)])
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    *in_args,
                    "-filter_complex",
                    xf_graph,
                    "-map",
                    "[vout]",
                    "-map",
                    "[axout]",
                    "-r",
                    str(spec.fps),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    "-movflags",
                    "+faststart",
                    str(merged_mp4),
                ],
                check=True,
            )
            transition_applied = eff_transition
        else:
            concat_txt = work_dir / "concat.txt"
            concat_txt.write_text(
                "".join(f"file '{p.as_posix()}'\n" for p in segments),
                encoding="utf-8",
            )
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_txt),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(merged_mp4),
                ],
                check=True,
            )

        if merged_mp4 != out_path and resolved_bgm is not None:
            total_len = sum(timeline_durations)
            use_duck = req_bgm_duck and ffmpeg_supports_filter("sidechaincompress", ffmpeg)
            fc = build_bgm_filter_complex(bgm_volume=eff_bgm_vol, duck=use_duck)
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(merged_mp4),
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(resolved_bgm),
                    "-filter_complex",
                    fc,
                    "-map",
                    "0:v",
                    "-map",
                    "[aout]",
                    "-t",
                    f"{total_len:.3f}",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-ar",
                    "24000",
                    "-ac",
                    "1",
                    "-movflags",
                    "+faststart",
                    str(out_path),
                ],
                check=True,
            )
            bgm_mixed = True
            bgm_duck_applied = use_duck

    srt_path: Path | None = None
    if export_srt:
        srt_path = write_srt(out_path.with_suffix(".srt"), spec.scenes, timeline_durations)

    vtt_path: Path | None = None
    if export_vtt:
        vtt_path = write_vtt(out_path.with_suffix(".vtt"), spec.scenes, timeline_durations)

    ass_path: Path | None = None
    if export_ass or burn_subtitles:
        ass_path = write_ass(
            out_path.with_suffix(".ass"),
            spec.scenes,
            width=spec.width,
            height=spec.height,
            title=spec.title,
            actual_durations=timeline_durations,
        )

    burned = False
    burn_fallback: str | None = None
    if burn_subtitles and ass_path is not None:
        if ffmpeg_supports_ass_filter(ffmpeg):
            burned_tmp = out_path.with_name(f".{out_path.stem}.burned.mp4")
            escaped_ass = _escape_ffmpeg_filter_path(ass_path)
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(out_path),
                    "-vf",
                    f"ass={escaped_ass}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(burned_tmp),
                ],
                check=True,
            )
            burned_tmp.replace(out_path)
            burned = True
        else:
            burn_fallback = "ffmpeg_missing_libass_sidecar_ass_exported"

    loudnorm_applied = False
    if loudnorm:
        norm_tmp = out_path.with_name(f".{out_path.stem}.loudnorm.mp4")
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-v",
                "error",
                "-i",
                str(out_path),
                "-c:v",
                "copy",
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:a",
                "aac",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-movflags",
                "+faststart",
                str(norm_tmp),
            ],
            check=True,
        )
        norm_tmp.replace(out_path)
        loudnorm_applied = True

    fcpxml_path: Path | None = None
    if export_fcpxml:
        fcpxml_path = write_fcpxml(out_path.with_suffix(".fcpxml"), spec, timeline_durations)

    chapters_path: Path | None = None
    if export_chapters:
        chapters_path = write_chapters(out_path.with_suffix(".chapters.txt"), spec.scenes, timeline_durations)

    chapters_embedded = False
    if embed_chapters:
        meta_tmp = out_path.with_name(f".{out_path.stem}.ffmeta.txt")
        chap_tmp = out_path.with_name(f".{out_path.stem}.chapters.mp4")
        try:
            meta_tmp.write_text(
                build_ffmetadata_chapters(spec.title, spec.scenes, timeline_durations),
                encoding="utf-8",
            )
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(out_path),
                    "-f",
                    "ffmetadata",
                    "-i",
                    str(meta_tmp),
                    "-map",
                    "0",
                    "-map_metadata",
                    "1",
                    "-map_chapters",
                    "1",
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(chap_tmp),
                ],
                check=True,
            )
            chap_tmp.replace(out_path)
            chapters_embedded = True
        finally:
            if meta_tmp.exists():
                meta_tmp.unlink()
            if chap_tmp.exists():
                chap_tmp.unlink()

    actual_total = round(probe_duration_sec(out_path), 3)
    return {
        "ok": True,
        "title": spec.title,
        "output_mp4": str(out_path),
        "output_srt": str(srt_path) if srt_path else None,
        "output_vtt": str(vtt_path) if vtt_path else None,
        "output_ass": str(ass_path) if ass_path else None,
        "output_fcpxml": str(fcpxml_path) if fcpxml_path else None,
        "output_chapters": str(chapters_path) if chapters_path else None,
        "chapters_embedded": chapters_embedded,
        "burn_subtitles_applied": burned,
        "burn_subtitles_note": burn_fallback,
        "bgm_mixed": bgm_mixed,
        "bgm_duck_applied": bgm_duck_applied,
        "loudnorm_applied": loudnorm_applied,
        "transition_applied": transition_applied,
        "transition_duration_sec": applied_tdur,
        "resolution": [spec.width, spec.height],
        "fps": spec.fps,
        "scene_count": len(spec.scenes),
        "duration_sec": actual_total,
    }
