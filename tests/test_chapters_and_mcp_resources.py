"""Tests for chapter marker export, MP4 FFMETADATA1 muxing, and MCP resources/prompts."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from storyboard_mcp.chapters import (
    build_chapters_text,
    build_ffmetadata_chapters,
    escape_ffmetadata_value,
    format_chapter_timestamp,
)
from storyboard_mcp.cli import main as cli_main
from storyboard_mcp.mcp_server import handle_rpc_message
from storyboard_mcp.renderer import find_binary, render_storyboard
from storyboard_mcp.schema import parse_storyboard_dict


class TestChaptersAndMcpResources(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_chapter_timestamp_and_ffmetadata_escaping(self) -> None:
        self.assertEqual(format_chapter_timestamp(0.0), "00:00")
        self.assertEqual(format_chapter_timestamp(75.9), "01:15")
        self.assertEqual(format_chapter_timestamp(3661.2), "01:01:01")
        self.assertEqual(escape_ffmetadata_value("Part 1=Intro; #tag\\ok"), r"Part 1\=Intro\; \#tag\\ok")

    def test_build_chapters_uses_explicit_title_or_caption_fallback(self) -> None:
        spec = parse_storyboard_dict(
            {
                "title": "Chapter Demo",
                "aspect_ratio": "16:9",
                "resolution": [640, 360],
                "scenes": [
                    {"scene_id": 1, "title": "Opening Hook", "narration": "First narration line.", "duration_sec": 2.0},
                    {"scene_id": 2, "narration": "Second scene without explicit title.", "duration_sec": 3.0},
                ],
            }
        )
        text = build_chapters_text(spec.scenes, actual_durations=[35.0, 40.0])
        lines = text.strip().splitlines()
        self.assertEqual(lines[0], "00:00 Opening Hook")
        self.assertEqual(lines[1], "00:35 Second scene without explicit title.")

        ffmeta = build_ffmetadata_chapters(spec.title, spec.scenes, actual_durations=[1.5, 2.0])
        self.assertIn(";FFMETADATA1", ffmeta)
        self.assertIn("START=0\nEND=1500\ntitle=Opening Hook", ffmeta)
        self.assertIn("START=1500\nEND=3500\ntitle=Second scene without explicit title.", ffmeta)

    def test_render_with_embedded_mp4_chapters_and_cli_export(self) -> None:
        sb_file = self.tmp_dir / "chapters_sb.json"
        sb_data = {
            "title": "Embedded Chapters Test",
            "aspect_ratio": "16:9",
            "resolution": [640, 360],
            "fps": 24,
            "scenes": [
                {"scene_id": 1, "title": "Intro", "narration": "Welcome to part one.", "duration_sec": 1.0},
                {"scene_id": 2, "title": "Deep Dive", "narration": "Inspecting container chapters.", "duration_sec": 1.2},
            ],
        }
        sb_file.write_text(json.dumps(sb_data), encoding="utf-8")
        spec = parse_storyboard_dict(sb_data)

        out_mp4 = self.tmp_dir / "rendered_chapters.mp4"
        res = render_storyboard(
            spec,
            out_mp4,
            voice_engine="synthetic",
            export_chapters=True,
            embed_chapters=True,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["chapters_embedded"])
        self.assertIsNotNone(res["output_chapters"])
        chapters_txt = Path(res["output_chapters"])
        self.assertTrue(chapters_txt.is_file())
        self.assertIn("00:00 Intro", chapters_txt.read_text(encoding="utf-8"))

        ffprobe = find_binary("ffprobe")
        probe_out = subprocess.check_output(
            [ffprobe, "-v", "error", "-show_chapters", "-of", "json", str(out_mp4)],
            text=True,
        )
        chapters = json.loads(probe_out).get("chapters", [])
        self.assertEqual(len(chapters), 2)
        self.assertEqual(chapters[0].get("tags", {}).get("title"), "Intro")
        self.assertEqual(chapters[1].get("tags", {}).get("title"), "Deep Dive")

        cli_out = self.tmp_dir / "cli_chapters.txt"
        rc = cli_main(["export-chapters", "-i", str(sb_file), "-o", str(cli_out)])
        self.assertEqual(rc, 0)
        self.assertTrue(cli_out.is_file())

    def test_mcp_resources_and_prompts_protocol(self) -> None:
        init_res = handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert init_res is not None
        caps = init_res["result"]["capabilities"]
        self.assertIn("tools", caps)
        self.assertIn("resources", caps)
        self.assertIn("prompts", caps)

        res_list = handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "resources/list"})
        assert res_list is not None
        uris = [r["uri"] for r in res_list["result"]["resources"]]
        self.assertIn("storyboard://schema/v1", uris)
        self.assertIn("storyboard://templates/vertical-short", uris)

        for tpl_uri in ("storyboard://templates/vertical-short", "storyboard://templates/landscape-explainer"):
            read_res = handle_rpc_message(
                {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": tpl_uri}}
            )
            assert read_res is not None
            parsed_tpl = json.loads(read_res["result"]["contents"][0]["text"])
            validated = parse_storyboard_dict(parsed_tpl)
            self.assertGreaterEqual(len(validated.scenes), 2)

        missing_res = handle_rpc_message(
            {"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": "storyboard://unknown"}}
        )
        assert missing_res is not None
        self.assertEqual(missing_res["error"]["code"], -32602)

        pr_list = handle_rpc_message({"jsonrpc": "2.0", "id": 5, "method": "prompts/list"})
        assert pr_list is not None
        self.assertEqual(pr_list["result"]["prompts"][0]["name"], "draft-storyboard")

        pr_get = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "prompts/get",
                "params": {
                    "name": "draft-storyboard",
                    "arguments": {"topic": "Zero-dependency MCP servers", "aspect_ratio": "9:16", "scene_count": 3},
                },
            }
        )
        assert pr_get is not None
        msg_text = pr_get["result"]["messages"][0]["content"]["text"]
        self.assertIn("Zero-dependency MCP servers", msg_text)
        self.assertIn("[1080, 1920]", msg_text)

        repo_root = Path(__file__).resolve().parents[1]
        mcp_ch_out = self.tmp_dir / "mcp_chapters.txt"
        tool_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_export_chapters",
                    "arguments": {
                        "storyboard_path": str(repo_root / "examples" / "voyager_brief.json"),
                        "output_chapters": str(mcp_ch_out),
                    },
                },
            }
        )
        assert tool_res is not None
        self.assertFalse(tool_res["result"]["isError"])
        self.assertTrue(mcp_ch_out.is_file())
        self.assertTrue(mcp_ch_out.read_text(encoding="utf-8").startswith("00:00 "))


if __name__ == "__main__":
    unittest.main()
