# storyboard-mcp（中文文档）

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-zwintersea-blip-storyboard-mcp-d2685931/badge.svg)](https://www.tensorblock.co/mcp/servers/github-zwintersea-blip-storyboard-mcp-d2685931)

[English](README.md) | [简体中文](README.zh-CN.md)

面向 **OpenAI Codex CLI**、**Claude Code** 与 **Cursor** 的确定性 **JSON 分镜转 MP4 视频渲染引擎** 与标准 **MCP（Model Context Protocol）服务端**。

无需手工剪辑，即可将结构化 JSON 分镜脚本自动渲染为 `H.264 + AAC` 标准成片（支持 `16:9` 横屏、`9:16` 竖屏短视频、`1:1` 方屏），内置 6 种 FFmpeg 镜头运动（`zoom_in`、`zoom_out`、`pan_left`、`pan_right`、`shake`、`static`）、闪白节奏转场、多角色配音时间轴对齐以及精准 `.srt` 外挂字幕生成。

---

## 核心优势

- **零强制第三方 Python 依赖**：核心 Schema 校验、MCP `stdio` JSON-RPC 2.0 协议栈、SRT 字幕时间轴计算、离线合成音频生成与 FFmpeg 滤镜链构建全部基于 **Python 3.11+ 标准库** + 系统 `ffmpeg`。
- **原生接入 Codex CLI / Claude Code / Cursor**：通过 `storyboard-mcp serve-mcp` 完整实现 MCP `tools/*`、`resources/*`（内置 Schema 与横竖屏起始模板）及 `prompts/*`（`draft-storyboard` 分镜起草提示词），暴露 11 个标准化 MCP 工具（`storyboard_doctor`、`storyboard_validate`、`storyboard_list_voices`、`storyboard_export_srt`、`storyboard_export_vtt`、`storyboard_export_ass`、`storyboard_export_fcpxml`、`storyboard_export_chapters`、`storyboard_preview_grid`、`storyboard_export_thumbnail`、`storyboard_render_video`），支持主机 FFmpeg 编解码器与滤镜能力自检、跨镜头 `xfade` + `acrossfade` 平滑转场与时间轴防漂移补偿（`--transition`）、单镜高清封面提取（`export-thumbnail`）、YouTube/B站章节时间轴导出与 MP4 原生 `FFMETADATA1` 章节嵌入（`--embed-chapters`）、多镜九宫格缩略图联系表（Contact Sheet PNG）秒级质检、人声触发的侧链 BGM 自动闪避混音（`--bgm-duck`）、EBU R128 响度标准化（`--loudnorm`）、自适应分辨率 `.ass` 样式字幕与可选硬字幕压制，以及一键导出 Final Cut Pro / DaVinci Resolve `.fcpxml` 时间线工程。
- **离线确定性测试 + 可选神经网络配音**：默认内置离线合成音轨（无需任何外部密钥即可跑通完整成片流水线与 CI 测试），也可通过 `pip install -e ".[tts]"` 开启 `edge-tts` 多角色语音合成。

---

## 快速开始

```bash
git clone https://github.com/zwintersea-blip/storyboard-mcp.git
cd storyboard-mcp
python3 -m pip install -e .

# 环境与 FFmpeg 编解码器自检 + 校验并渲染中文竖屏示例分镜
storyboard-mcp doctor
storyboard-mcp validate examples/oss_weekly_zh.json
storyboard-mcp render -i examples/oss_weekly_zh.json -o output/oss_weekly_zh.mp4 --loudnorm
```

## 运行自动化测试

```bash
python3 -m unittest discover -s tests -v
```

## 开源协议

[MIT License](LICENSE)
