"""Tests for contact-sheet thumbnail preview generator ('preview-grid' & 'storyboard_preview_grid')."""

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
from storyboard_mcp.renderer import render_storyboard
from storyboard_mcp.schema import load_storyboard


class TestPreviewGrid(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name).resolve()
        self.repo_root = Path(__file__).resolve().parents[1]
        self.sample_json = self.repo_root / "examples" / "voyager_brief.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_preview_grid_from_storyboard_assets_via_cli(self) -> None:
        grid_png = self.tmp_dir / "contact_sheet.png"
        rc = cli_main([
            "preview-grid",
            "-i",
            str(self.sample_json),
            "-o",
            str(grid_png),
            "--columns",
            "2",
            "--tile-width",
            "240",
        ])
        self.assertEqual(rc, 0)
        self.assertTrue(grid_png.is_file())
        # 3 scenes in 2 columns -> 2x2 grid; tile 240x136, padding=8, margin=12 -> w = 2*240 + 8 + 24 = 512
        w, h = read_png_dimensions(grid_png)
        self.assertEqual(w, 512)
        self.assertEqual(h, 2 * 136 + 8 + 24)

    def test_preview_grid_from_rendered_video_via_mcp(self) -> None:
        spec = load_storyboard(self.sample_json)
        mp4_path = self.tmp_dir / "rendered.mp4"
        render_storyboard(spec, mp4_path)

        grid_png = self.tmp_dir / "video_grid.png"
        rpc_res = handle_rpc_message(
            {
                "jsonrpc": "2.0",
                "id": 108,
                "method": "tools/call",
                "params": {
                    "name": "storyboard_preview_grid",
                    "arguments": {
                        "storyboard_path": str(self.sample_json),
                        "video_path": str(mp4_path),
                        "output_png": str(grid_png),
                        "columns": 3,
                        "tile_width": 200,
                    },
                },
            }
        )
        self.assertIsNotNone(rpc_res)
        assert rpc_res is not None
        self.assertFalse(rpc_res["result"]["isError"])
        payload = json.loads(rpc_res["result"]["content"][0]["text"])
        self.assertEqual(payload["source_mode"], "rendered_video")
        self.assertEqual(payload["grid_layout"], [3, 1])
        self.assertTrue(grid_png.is_file())


if __name__ == "__main__":
    unittest.main()
