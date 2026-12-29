"""Tests for xfade + acrossfade transitions, overlap-compensated timelines, and cover thumbnails."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from storyboard_mcp.cli import main as cli_main
from storyboard_mcp.mcp_server import handle_rpc_message
from storyboard_mcp.preview import read_png_dimensions
from storyboard_mcp.renderer import build_xfade_filter_complex, render_storyboard
from storyboard_mcp.schema import parse_storyboard_dict


class TestTransitionsAndThumbnails(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_xfade_filter_complex_and_overlap_compensation(self) -> None:
        graph, eff_durs, applied = build_xfade_filter_complex(
            [2.0, 2.5, 3.0],
            transition="fade",
            transition_duration_sec=0.4,
            fps=24,
        )
        self.assertEqual(applied, 0.4)
        self.assertEqual(eff_durs, [1.6, 2.1, 3.0])
        self.assertAlmostEqual(sum(eff_durs), 7.5 - 0.8, places=3)
        self.assertIn("xfade=transition=fade:duration=0.400:offset=1.600", graph)
        self.assertIn("xfade=transition=fade:duration=0.400:offset=3.700", graph)
        self.assertIn("acrossfade=d=0.400", graph)

    def test_end_to_end_xfade_render_aligns_duration_subtitles_and_thumbnail(self) -> None:
        sb_data = {
            "title": "Smooth Transition Render",
            "aspect_ratio": "16:9",
            "resolution": [640, 360],
            "fps": 24,
            "transition": "dissolve",
            "transition_duration_sec": 0.3,
            "scenes": [
                {"scene_id": 1, "title": "Part A", "narration": "First segment before dissolve.", "duration_sec": 1.2},
                {"scene_id": 2, "title": "Part B", "narration": "Second segment after dissolve.", "duration_sec": 1.2},
                {"scene_id": 3, "title": "Part C", "narration": "Third closing segment.", "duration_sec": 1.2},
            ],
        }
        sb_path = self.tmp_dir / "xfade_sb.json"
        sb_path.write_text(json.dumps(sb_data), encoding="utf-8")
        spec = parse_storyboard_dict(sb_data)

        cut_mp4 = self.tmp_dir / "cut.mp4"
        cut_res = render_storyboard(spec, cut_mp4, voice_engine="synthetic", transition="cut")

        xfade_mp4 = self.tmp_dir / "xfade.mp4"
        xfade_res = render_storyboard(
            spec,
            xfade_mp4,
            voice_engine="synthetic",
            export_srt=True,
            export_chapters=True,
            embed_chapters=True,
        )
        self.assertTrue(xfade_res["ok"])
        self.assertEqual(xfade_res["transition_applied"], "dissolve")
        self.assertAlmostEqual(xfade_res["transition_duration_sec"], 0.3, places=2)
        # 2 transitions * 0.3s = 0.6s shorter than hard-cut concat
        self.assertAlmostEqual(cut_res["duration_sec"] - xfade_res["duration_sec"], 0.6, delta=0.15)

        # CLI thumbnail extraction from storyboard assets (.png)
        thumb_png = self.tmp_dir / "cover.png"
        rc = cli_main(["export-thumbnail", "-i", str(sb_path), "-o", str(thumb_png), "--scene", "2"])
        self.assertEqual(rc, 0)
        self.assertTrue(thumb_png.is_file())
        self.assertEqual(read_png_dimensions(thumb_png), (640, 360))

        # MCP thumbnail extraction from rendered MP4 (.jpg)
        thumb_jpg = self.tmp_dir / "cover_from_video.jpg"
        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 42,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_export_thumbnail",
                    "arguments": {
                        "storyboard_path": str(sb_path),
                        "output_image": str(thumb_jpg),
                        "scene_index": 2,
                        "video_path": str(xfade_mp4),
                    },
                },
            }
        )
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        payload = json.loads(rpc_res["result"]["content"][0]["text"])
        self.assertEqual(payload["source_mode"], "rendered_video")
        self.assertTrue(thumb_jpg.is_file())
        self.assertGreater(thumb_jpg.stat().st_size, 500)


if __name__ == "__main__":
    unittest.main()
