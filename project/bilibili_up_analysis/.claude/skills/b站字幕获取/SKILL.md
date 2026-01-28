---
name: "b站字幕获取"
description: "获取 Bilibili 视频的字幕文件 (Subtitles)。当需要获取视频文本内容、字幕列表或进行基于文本的内容分析时调用。"
---

# B站字幕获取 (Bilibili Subtitle Fetcher)

本技能负责从 Bilibili 获取指定视频的字幕数据。

## 功能
- 使用 Bilibili V2 Player API 获取字幕列表。
- 自动优选 AI 生成的中文字幕 (ai-zh) 或人工中文字幕。
- 下载并解析 JSON 格式字幕，转换为纯文本。

## 使用方法
运行脚本 `scripts/fetch_subtitles.py`，输入包含视频信息的 JSON 文件路径。

```bash
python .claude/skills/b站字幕获取/scripts/fetch_subtitles.py --input <video_data.json>
```

## 输入数据格式
JSON 文件，包含视频列表，每个视频对象需包含 `bvid`。

## 输出数据
在 `resources` 目录下生成 `subtitle_data.json`，包含每个视频的完整字幕文本和原始字幕列表。
