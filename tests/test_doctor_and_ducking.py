"""Tests for environment diagnostics ('doctor') and sidechain BGM auto-ducking."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from storyboard_mcp.cli import main as cli_main
from storyboard_mcp.doctor import _redact_home, run_doctor
from storyboard_mcp.mcp_server import handle_rpc_message
from storyboard_mcp.renderer import build_bgm_filter_complex
from storyboard_mcp.tts import generate_synthetic_wav


class TestDoctorAndDucking(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()
        self.repo_root = Path(__file__).resolve().parents[1]
        self.sample_json = self.repo_root / "examples" / "oss_weekly_zh.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_doctor_cli_and_mcp_and_home_redaction(self) -> None:
        home_str = str(Path.home())
        self.assertEqual(_redact_home(f"{home_str}/bin/ffmpeg"), "~/bin/ffmpeg")
        self.assertEqual(_redact_home("/usr/bin/ffmpeg"), "/usr/bin/ffmpeg")

        report = run_doctor()
        self.assertTrue(report["healthy"])
        self.assertTrue(report["python"]["supported"])
        self.assertTrue(report["binaries"]["ffmpeg"]["available"])
        self.assertTrue(report["binaries"]["ffprobe"]["available"])
        self.assertTrue(report["encoders"]["libx264"])
        self.assertTrue(report["encoders"]["aac"])

        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli_main(["doctor"])
        self.assertEqual(code, 0)
        parsed = json.loads(buf.getvalue())
        self.assertTrue(parsed["healthy"])

        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 601,
                "method": "tools/call",
                "params": {"name": "storyboard_doctor", "arguments": {}},
            }
        )
        self.assertIsNotNone(rpc_res)
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        mcp_payload = json.loads(rpc_res["result"]["content"][0]["text"])
        self.assertTrue(mcp_payload["healthy"])

    def test_bgm_filter_complex_and_sidechain_ducking_render(self) -> None:
        fc_std = build_bgm_filter_complex(bgm_volume=0.2, duck=False)
        self.assertIn("normalize=0", fc_std)
        self.assertNotIn("sidechaincompress", fc_std)

        fc_duck = build_bgm_filter_complex(bgm_volume=0.3, duck=True)
        self.assertIn("sidechaincompress", fc_duck)
        self.assertIn("normalize=0", fc_duck)

        bgm_wav = self.tmp_dir / "bed_music.wav"
        generate_synthetic_wav(bgm_wav, duration_sec=4.0, tone_hz=196.0)

        out_cli = self.tmp_dir / "cli_ducked.mp4"
        buf = io.StringIO()
        with redirect_stdout(buf):
            exit_code = cli_main(
                [
                    "render",
                    "-i",
                    str(self.sample_json),
                    "-o",
                    str(out_cli),
                    "--bgm",
                    str(bgm_wav),
                    "--bgm-volume",
                    "0.25",
                    "--bgm-duck",
                ]
            )
        self.assertEqual(exit_code, 0)
        self.assertTrue(out_cli.is_file())
        cli_payload = json.loads(buf.getvalue())
        self.assertTrue(cli_payload["bgm_mixed"])
        self.assertTrue(cli_payload["bgm_duck_applied"])

        out_mcp = self.tmp_dir / "mcp_ducked.mp4"
        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 602,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_render_video",
                    "arguments": {
                        "storyboard_path": str(self.sample_json),
                        "output_mp4": str(out_mcp),
                        "bgm_path": str(bgm_wav),
                        "bgm_volume": 0.2,
                        "bgm_duck": True,
                        "loudnorm": True,
                    },
                },
            }
        )
        self.assertIsNotNone(rpc_res)
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        mcp_payload = json.loads(rpc_res["result"]["content"][0]["text"])
        self.assertTrue(mcp_payload["bgm_mixed"])
        self.assertTrue(mcp_payload["bgm_duck_applied"])
        self.assertTrue(mcp_payload["loudnorm_applied"])
        self.assertTrue(out_mcp.is_file())


if __name__ == "__main__":
    unittest.main()
