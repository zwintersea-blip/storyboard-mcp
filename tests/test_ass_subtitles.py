"""Tests for Advanced SubStation Alpha (.ass) subtitle styling and optional FFmpeg burn-in."""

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
from storyboard_mcp.renderer import render_storyboard
from storyboard_mcp.schema import load_storyboard
from storyboard_mcp.subtitles import build_ass_content, format_ass_timestamp


class TestAssSubtitles(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()
        self.repo_root = Path(__file__).resolve().parents[1]
        self.vertical_sample = self.repo_root / "examples" / "oss_weekly_zh.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_ass_timestamp_centisecond_precision(self) -> None:
        self.assertEqual(format_ass_timestamp(0.0), "0:00:00.00")
        self.assertEqual(format_ass_timestamp(65.789), "0:01:05.79")
        self.assertEqual(format_ass_timestamp(3723.04), "1:02:03.04")

    def test_ass_content_scales_to_vertical_resolution_and_escapes_braces(self) -> None:
        spec = load_storyboard(self.vertical_sample)
        ass_text = build_ass_content(spec.scenes, width=spec.width, height=spec.height, title=spec.title)
        self.assertIn("ScriptType: v4.00+", ass_text)
        self.assertIn("PlayResX: 360", ass_text)
        self.assertIn("PlayResY: 640", ass_text)
        self.assertIn("Dialogue: 0,0:00:00.00,", ass_text)

    def test_cli_and_mcp_ass_export_and_graceful_burn_in(self) -> None:
        ass_out = self.tmp_dir / "vertical.ass"
        self.assertEqual(
            cli_main(["export-ass", "-i", str(self.vertical_sample), "-o", str(ass_out)]),
            0,
        )
        self.assertTrue(ass_out.is_file())

        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 77,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_export_ass",
                    "arguments": {
                        "storyboard_path": str(self.vertical_sample),
                        "output_ass": str(self.tmp_dir / "rpc.ass"),
                    },
                },
            }
        )
        self.assertIsNotNone(rpc_res)
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        payload = json.loads(rpc_res["result"]["content"][0]["text"])
        self.assertTrue(payload["ok"])

        # End-to-end render with burn_subtitles=True succeeds whether or not libass is compiled in
        spec = load_storyboard(self.vertical_sample)
        mp4_out = self.tmp_dir / "burned_or_fallback.mp4"
        res = render_storyboard(spec, mp4_out, burn_subtitles=True)
        self.assertTrue(res["ok"])
        self.assertTrue(mp4_out.is_file())
        self.assertIsNotNone(res["output_ass"])
        self.assertTrue(Path(str(res["output_ass"])).is_file())


if __name__ == "__main__":
    unittest.main()
