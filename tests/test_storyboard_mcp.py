"""Unit and end-to-end FFmpeg integration tests for storyboard-mcp."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from storyboard_mcp.mcp_server import handle_rpc_message, serve_stdio
from storyboard_mcp.renderer import build_camera_filter, render_storyboard
from storyboard_mcp.schema import ALLOWED_MOTIONS, load_storyboard, parse_storyboard_dict
from storyboard_mcp.subtitles import format_srt_timestamp


class TestStoryboardMcp(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()
        self.repo_root = Path(__file__).resolve().parents[1]

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_srt_timestamp_formatting(self) -> None:
        self.assertEqual(format_srt_timestamp(0.0), "00:00:00,000")
        self.assertEqual(format_srt_timestamp(62.345), "00:01:02,345")
        self.assertEqual(format_srt_timestamp(3661.5), "01:01:01,500")

    def test_camera_filters_cover_all_supported_motions(self) -> None:
        for motion in ALLOWED_MOTIONS:
            vf = build_camera_filter(
                width=640,
                height=360,
                fps=24,
                duration_sec=2.0,
                camera_motion=motion,
                transition_flash=True,
            )
            self.assertIn("format=yuv420p", vf)
            self.assertIn("fade=t=in:st=0:d=0.14:color=white", vf)

    def test_schema_rejects_odd_resolution(self) -> None:
        with self.assertRaises(ValueError):
            parse_storyboard_dict(
                {
                    "title": "Invalid Res",
                    "resolution": [641, 360],
                    "scenes": [{"speaker": "Host", "narration": "Hello"}],
                }
            )

    def test_mcp_stdio_protocol_roundtrip(self) -> None:
        sample_path = str(self.repo_root / "examples" / "voyager_brief.json")
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "storyboard_validate", "arguments": {"storyboard_path": sample_path}},
            },
        ]
        stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
        stdout = io.StringIO()
        serve_stdio(stdin=stdin, stdout=stdout)

        responses = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(responses), 3)
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "storyboard-mcp")
        tool_names = [t["name"] for t in responses[1]["result"]["tools"]]
        self.assertIn("storyboard_render_video", tool_names)
        call_payload = json.loads(responses[2]["result"]["content"][0]["text"])
        self.assertTrue(call_payload["valid"])
        self.assertEqual(call_payload["summary"]["scene_count"], 3)

    def test_end_to_end_mp4_and_srt_render(self) -> None:
        spec = load_storyboard(self.repo_root / "examples" / "voyager_brief.json")
        out_mp4 = self.tmp_dir / "voyager.mp4"
        result = render_storyboard(spec, out_mp4, voice_engine="synthetic", export_srt=True)
        self.assertTrue(result["ok"])
        self.assertTrue(out_mp4.is_file())
        self.assertGreater(out_mp4.stat().st_size, 1024)

        out_srt = out_mp4.with_suffix(".srt")
        self.assertTrue(out_srt.is_file())
        srt_text = out_srt.read_text(encoding="utf-8")
        self.assertIn("00:00:00,000 -->", srt_text)
        self.assertIn("Deep Space Network", srt_text)
        self.assertAlmostEqual(result["duration_sec"], 6.7, delta=0.4)

        # Also test MCP tool render invocation
        mcp_mp4 = self.tmp_dir / "mcp_out.mp4"
        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_render_video",
                    "arguments": {
                        "storyboard_path": str(self.repo_root / "examples" / "oss_weekly_zh.json"),
                        "output_mp4": str(mcp_mp4),
                    },
                },
            }
        )
        self.assertIsNotNone(rpc_res)
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        self.assertTrue(mcp_mp4.is_file())


if __name__ == "__main__":
    unittest.main()
