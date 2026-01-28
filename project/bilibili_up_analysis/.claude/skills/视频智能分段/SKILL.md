---
name: "视频智能分段"
description: "基于字幕内容，利用 LLM 将视频划分为逻辑段落，并获取每个段落的关键帧截图（封面或缩略图）。"
---

# 视频智能分段 (Video Smart Segmentation)

本技能利用 LLM (如 OpenAI/Claude/Gemini) 对视频字幕进行深度语义分析，将视频划分为具有明确主题的逻辑段落 (Chapters)，并为每个段落匹配时间戳和截图。

## 功能
- **智能分段**: 根据对话内容、主题转换自动划分视频章节。
- **关键信息提取**: 为每个章节生成标题、摘要和金句。
- **截图获取**: 获取视频封面及缩略图信息 (Videoshot)，辅助定位视频内容。

## 依赖
- 需要配置 `.env` 文件中的 LLM API Key (如 `OPENAI_API_KEY`)。
- 依赖 `b站字幕获取` 技能生成的 `subtitle_data.json`。

## 使用方法
运行脚本 `scripts/segment_video.py`，输入字幕数据文件路径。

```bash
python .claude/skills/视频智能分段/scripts/segment_video.py --input .claude/skills/b站字幕获取/resources/subtitle_data.json
```

## 输出数据
在 `resources` 目录下生成 `segmented_video_data.json`，包含分段信息和截图元数据。
