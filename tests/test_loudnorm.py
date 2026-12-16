"""Tests for EBU R128 broadcast loudness normalization ('--loudnorm')."""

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
from storyboard_mcp.schema import parse_storyboard_dict
from storyboard_mcp.tts import generate_synthetic_wav


class TestLoudnorm(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()
        self.repo_root = Path(__file__).resolve().parents[1]
        self.sample_json = self.repo_root / "examples" / "oss_weekly_zh.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cli_and_mcp_loudnorm_with_bgm_mix(self) -> None:
        bgm_wav = self.tmp_dir / "tone_bgm.wav"
        generate_synthetic_wav(bgm_wav, duration_sec=3.0, tone_hz=220.0)

        sb_file = self.tmp_dir / "loudnorm_sb.json"
        sb_data = {
            "title": "Loudnorm Integration Test",
            "aspect_ratio": "16:9",
            "resolution": [320, 180],
            "fps": 24,
            "bgm_path": str(bgm_wav),
            "bgm_volume": 0.25,
            "scenes": [
                {
                    "scene_id": 1,
                    "speaker": "Host",
                    "narration": "Testing EBU R128 loudness normalization pass.",
                    "duration_sec": 1.2,
                    "camera_motion": "static",
                }
            ],
        }
        parse_storyboard_dict(sb_data)
        sb_file.write_text(json.dumps(sb_data), encoding="utf-8")

        out_cli = self.tmp_dir / "cli_norm.mp4"
        self.assertEqual(
            cli_main(["render", "-i", str(sb_file), "-o", str(out_cli), "--loudnorm"]),
            0,
        )
        self.assertTrue(out_cli.is_file())

        out_mcp = self.tmp_dir / "mcp_norm.mp4"
        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 505,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_render_video",
                    "arguments": {
                        "storyboard_path": str(self.sample_json),
                        "output_mp4": str(out_mcp),
                        "loudnorm": True,
                    },
                },
            }
        )
        self.assertIsNotNone(rpc_res)
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        payload = json.loads(rpc_res["result"]["content"][0]["text"])
        self.assertTrue(payload["loudnorm_applied"])
        self.assertTrue(out_mcp.is_file())


if __name__ == "__main__":
    unittest.main()
