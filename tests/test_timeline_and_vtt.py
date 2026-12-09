"""Unit tests for WebVTT caption export and FCPXML 1.10 NLE timeline export."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from storyboard_mcp.cli import main as cli_main
from storyboard_mcp.mcp_server import handle_rpc_message
from storyboard_mcp.schema import load_storyboard
from storyboard_mcp.subtitles import build_vtt_content, format_vtt_timestamp
from storyboard_mcp.timeline import build_fcpxml_content, format_rational_frames


class TestTimelineAndVtt(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()
        self.repo_root = Path(__file__).resolve().parents[1]
        self.sample_json = self.repo_root / "examples" / "voyager_brief.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_vtt_timestamp_and_voice_tags(self) -> None:
        self.assertEqual(format_vtt_timestamp(62.345), "00:01:02.345")
        spec = load_storyboard(self.sample_json)
        vtt = build_vtt_content(spec.scenes)
        self.assertTrue(vtt.startswith("WEBVTT\n"))
        self.assertIn("00:00:00.000 -->", vtt)
        self.assertIn("<v Narrator>", vtt)

    def test_fcpxml_structure_is_well_formed_xml(self) -> None:
        self.assertEqual(format_rational_frames(2.5, 24), "60/24s")
        spec = load_storyboard(self.sample_json)
        xml_str = build_fcpxml_content(spec)
        # Strip DOCTYPE line for ElementTree validation
        clean_lines = [ln for ln in xml_str.splitlines() if not ln.startswith("<!DOCTYPE")]
        root = ET.fromstring("\n".join(clean_lines))
        self.assertEqual(root.tag, "fcpxml")
        self.assertEqual(root.attrib["version"], "1.10")
        fmt = root.find("./resources/format")
        self.assertIsNotNone(fmt)
        assert fmt is not None
        self.assertEqual(fmt.attrib["frameDuration"], "1/24s")
        gaps = root.findall("./library/event/project/sequence/spine/gap")
        self.assertEqual(len(gaps), 3)

    def test_mcp_and_cli_export_tools(self) -> None:
        vtt_out = self.tmp_dir / "voyager.vtt"
        fcp_out = self.tmp_dir / "voyager.fcpxml"

        self.assertEqual(
            cli_main(["export-vtt", "-i", str(self.sample_json), "-o", str(vtt_out)]),
            0,
        )
        self.assertTrue(vtt_out.is_file())

        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 42,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_export_fcpxml",
                    "arguments": {
                        "storyboard_path": str(self.sample_json),
                        "output_fcpxml": str(fcp_out),
                    },
                },
            }
        )
        self.assertIsNotNone(rpc_res)
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        payload = json.loads(rpc_res["result"]["content"][0]["text"])
        self.assertTrue(payload["ok"])
        self.assertTrue(fcp_out.is_file())

    def test_render_bundled_vtt_and_fcpxml(self) -> None:
        out_mp4 = self.tmp_dir / "bundled.mp4"
        self.assertEqual(
            cli_main([
                "render",
                "-i",
                str(self.sample_json),
                "-o",
                str(out_mp4),
                "--export-vtt",
                "--export-fcpxml",
            ]),
            0,
        )
        self.assertTrue(out_mp4.is_file())
        self.assertTrue(out_mp4.with_suffix(".srt").is_file())
        self.assertTrue(out_mp4.with_suffix(".vtt").is_file())
        self.assertTrue(out_mp4.with_suffix(".fcpxml").is_file())


if __name__ == "__main__":
    unittest.main()
