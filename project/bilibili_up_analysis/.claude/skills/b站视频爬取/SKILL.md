name: b站视频爬取
description: 根据UP主ID爬取其视频列表、基本信息
author: Trae
version: 1.0
dependencies: [bilibili-api-python, pandas]

# 指令

## 输入
- UP主ID (uid)
- 获取视频数量限制 (limit, 可选, 默认30)

## 输出
- 结构化数据 (JSON)，包含视频标题、BV号、发布时间、播放量、简介等。
- 存储路径: `resources/video_data.json`

## 步骤
1. 解析命令行参数获取 UID 和 limit。
2. 调用 bilibili-api 获取该 UP 主的视频列表。
3. 提取关键信息 (标题, bvid, 播放量, 发布时间, 描述)。
4. 将数据保存为 JSON 文件。

## 资源
- scripts/fetch_videos.py: 执行爬取的代码
- resources/video_data.json: 存放爬取的数据 (输出)
