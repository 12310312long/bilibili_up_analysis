import json
import argparse
import os
import requests
import asyncio
import subprocess
import re
import time
from datetime import datetime
from bilibili_api import video, sync, Credential
from dotenv import load_dotenv
from openai import OpenAI

# 加载 .env
current_dir = os.path.dirname(os.path.abspath(__file__))
# script -> 视频智能分段 -> skills -> .claude -> bilibili_up_analysis
project_root = current_dir
for _ in range(4):
    project_root = os.path.dirname(project_root)

dotenv_path = os.path.join(project_root, '.env')
# Fallback to root_dir if needed
if not os.path.exists(dotenv_path):
    root_dir = os.path.dirname(os.path.dirname(project_root))
    dotenv_path = os.path.join(root_dir, '.env')

print(f"Loading .env from: {dotenv_path}")
load_dotenv(dotenv_path)

def get_session_dir():
    """获取或创建当前的会话输出目录"""
    outputs_root = os.path.join(project_root, 'outputs')
    session_file = os.path.join(project_root, '.current_session')

    # 创建新的会话目录
    while True:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        session_dir = os.path.join(outputs_root, f"run_{timestamp}")
        if not os.path.exists(session_dir):
            os.makedirs(session_dir)
            break
    
    # 更新会话文件
    with open(session_file, 'w', encoding='utf-8') as f:
        f.write(session_dir)
        
    return session_dir

def sanitize_filename(filename):
    """清理文件名中的非法字符"""
    return re.sub(r'[\\/*?:"<>|]', '_', filename)

def get_credential():
    sessdata = os.getenv("SESSDATA", "")
    if sessdata:
        return Credential(sessdata=sessdata, bili_jct=os.getenv("BILI_JCT"), buvid3=os.getenv("BUVID3"))
    return None

def get_ai_client():
    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_BASE_URL")
    
    if not api_key:
        print("Error: OPENAI_API_KEY not found in .env")
        return None
        
    return OpenAI(api_key=api_key, base_url=base_url)

def format_subtitles_for_ai(subtitles):
    """将字幕格式化为 AI 可读的文本"""
    if not subtitles:
        return ""
    
    formatted_text = ""
    last_time = -30
    
    for sub in subtitles:
        start_time = sub.get('from', 0)
        content = sub.get('content', '')
        
        if start_time - last_time >= 30:
            minutes = int(start_time // 60)
            seconds = int(start_time % 60)
            formatted_text += f"\n[{minutes:02d}:{seconds:02d}] "
            last_time = start_time
            
        formatted_text += content + " "
        
    return formatted_text

def parse_timestamp(timestamp_str):
    """MM:SS -> seconds"""
    try:
        parts = timestamp_str.split(':')
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        elif len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    except:
        pass
    return 0

def format_timestamp(total_seconds):
    try:
        total_seconds = int(total_seconds)
    except Exception:
        total_seconds = 0
    if total_seconds < 0:
        total_seconds = 0
    minutes = total_seconds // 60
    seconds = total_seconds % 60
    return f"{minutes:02d}:{seconds:02d}"

async def get_video_play_url(bvid):
    """获取视频播放 URL"""
    try:
        v = video.Video(bvid=bvid, credential=get_credential())
        # 获取第 1 P 的 URL
        url_info = await v.get_download_url(0)
        
        if 'dash' in url_info:
            # DASH 格式，通常取 video 中 bandwidth 最高的或者第一个
            # url_info['dash']['video'] 是一个列表
            videos = url_info['dash'].get('video', [])
            if videos:
                return videos[0]['baseUrl']
        elif 'durl' in url_info:
            # FLV/MP4 格式
            durls = url_info.get('durl', [])
            if durls:
                return durls[0]['url']
                
    except Exception as e:
        print(f"Error getting video URL for {bvid}: {e}")
    return None

def capture_screenshot(video_url, timestamp, output_path):
    """使用 ffmpeg 截图"""
    if not video_url: return False
    
    # 构建命令
    # -ss: 时间戳
    # -i: 输入 URL
    # -headers: 请求头 (必须放在 -i 之前)
    # -vframes 1: 只截取一帧
    # -q:v 2: 图片质量
    
    headers = "Referer: https://www.bilibili.com/\r\nUser-Agent: Mozilla/5.0"
    
    cmd = [
        "ffmpeg",
        "-y", # 覆盖输出
        "-headers", headers,
        "-ss", str(timestamp),
        "-i", video_url,
        "-vframes", "1",
        "-q:v", "2",
        output_path
    ]
    
    try:
        # 运行命令，捕获输出以便调试
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return True
    except subprocess.CalledProcessError as e:
        print(f"FFmpeg failed: {e.stderr.decode('utf-8', errors='ignore')}")
    except Exception as e:
        print(f"Screenshot failed: {e}")
    return False

async def get_cid(bvid):
    """获取视频 CID"""
    try:
        v = video.Video(bvid=bvid, credential=get_credential())
        info = await v.get_info()
        return info['pages'][0]['cid']
    except Exception as e:
        print(f"Error getting CID for {bvid}: {e}")
        return None

def fetch_videoshot_info(bvid, cid):
    """获取视频缩略图信息"""
    if not cid: return None
    
    url = "https://api.bilibili.com/x/player/videoshot"
    params = {"bvid": bvid, "cid": cid, "index": 1}
    
    try:
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Referer": f"https://www.bilibili.com/video/{bvid}"
        }
        resp = requests.get(url, params=params, headers=headers, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            if data['code'] == 0:
                # 返回缩略图数据
                # data['data']['image'] 是一个列表，包含拼合图 URL
                return data['data']
    except Exception as e:
        print(f"Fetch videoshot failed: {e}")
    return None

def segment_video_with_ai(client, video_data, context_text):
    """调用 AI 进行分段"""
    model = os.getenv("OPENAI_MODEL", "gpt-4o") # Default to gpt-4o or compatible
    
    system_prompt = """
你是一个专业的视频内容编辑。请根据提供的视频字幕内容，完成以下两个任务：
1. 生成一段精炼的核心内容摘要（Core Summary），概括全视频的主旨（200字到500字）。
2. 将视频划分为逻辑清晰的章节（Segments）。

请严格按照以下 JSON 格式返回结果（不要包含 Markdown 代码块标记，直接返回 JSON）：

{
  "core_summary": "视频核心内容摘要...",
  "segments": [
    {
      "title": "章节标题（简练概括）",
      "start_time": "MM:SS",
      "end_time": "MM:SS",
      "summary": "本章节的详细内容摘要（100字左右）",
      "key_quote": "本章节最精彩的一句原话（金句）",
      "key_quote_time": "MM:SS"
    }
  ]
}

要求：
1. **核心摘要**：基于字幕内容生成，不要照抄简介。
2. **分段依据**：根据话题转换、逻辑递进进行分段。
3. **时间戳**：根据字幕中的时间信息推断准确的开始和结束时间。
4. **覆盖全片**：分段应覆盖视频的主要内容。
5. **金句时间**：key_quote_time 为 key_quote 对应的时间点，必须落在 start_time~end_time 范围内；优先使用字幕中最接近该句子的时间标记。
"""

    user_prompt = f"""
视频标题: {video_data.get('title', '')}
简介: {video_data.get('desc', '')}

字幕内容:
{context_text[:25000]}
"""

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.5,
            response_format={"type": "json_object"}
        )
        
        content = response.choices[0].message.content
        # Cleanup
        if content.startswith("```json"):
            content = content[7:]
        if content.endswith("```"):
            content = content[:-3]
        content = content.strip()
            
        return json.loads(content)
        
    except Exception as e:
        print(f"AI Segmentation failed: {e}")
        return {"segments": []}

async def process_video(client, video_item, output_dir=None):
    print(f"正在处理: {video_item.get('title')}")
    bvid = video_item.get('bvid')
    title = video_item.get('title', 'Unknown')
    
    # 1. 获取 CID (如果需要截图)
    cid = await get_cid(bvid)
    
    # 2. 获取缩略图信息
    videoshot_data = None
    if cid:
        videoshot_data = fetch_videoshot_info(bvid, cid)
        if videoshot_data:
            print("  -> 获取到缩略图信息")
            
    # 获取视频播放地址 (用于 ffmpeg 截图)
    video_url = await get_video_play_url(bvid)
    if video_url:
        print("  -> 获取到视频流地址")
    
    # 3. 准备 AI 上下文
    subtitles = video_item.get('subtitles', [])
    segments = []
    ai_core_summary = ""
    
    if subtitles:
        subtitle_text = format_subtitles_for_ai(subtitles)
        
        # 4. AI 分段
        print("  -> 正在进行 AI 智能分段...")
        ai_result = segment_video_with_ai(client, video_item, subtitle_text)
        segments = ai_result.get('segments', [])
        ai_core_summary = ai_result.get('core_summary', '')
        print(f"  -> 生成了 {len(segments)} 个分段")
        if ai_core_summary:
            print("  -> 生成了核心摘要")
        else:
            print("  -> 未生成核心摘要")
    else:
        print("  -> 无字幕，跳过 AI 分段")
    
    # 5. 整合结果
    cover = video_item.get('pic', '')
    
    # 准备截图目录
    if output_dir:
        screenshots_dir = os.path.join(output_dir, 'screenshots')
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        screenshots_dir = os.path.join(os.path.dirname(script_dir), 'resources', 'screenshots')
        
    if not os.path.exists(screenshots_dir):
        os.makedirs(screenshots_dir)
    
    processed_segments = []
    for idx, seg in enumerate(segments):
        seg_data = seg.copy()
        seg_data['screenshot'] = cover # 默认封面
        
        # 尝试使用 ffmpeg 截图
        if video_url:
            start_time_str = seg.get('start_time', '00:00')
            key_quote_time_str = seg.get('key_quote_time') or seg.get('key_time') or ''
            if isinstance(key_quote_time_str, str):
                key_quote_time_str = key_quote_time_str.strip().strip('[]()')
            if key_quote_time_str:
                screenshot_seconds = parse_timestamp(key_quote_time_str)
                segment_start_seconds = parse_timestamp(start_time_str)
                end_time_str = seg.get('end_time', '')
                segment_end_seconds = parse_timestamp(end_time_str) if end_time_str else 0
                if segment_end_seconds > 0:
                    lo = segment_start_seconds
                    hi = max(segment_start_seconds, segment_end_seconds - 1)
                    if screenshot_seconds < lo:
                        screenshot_seconds = lo
                    elif screenshot_seconds > hi:
                        screenshot_seconds = hi
                key_quote_time_str = format_timestamp(screenshot_seconds)
                seg_data['key_quote_time'] = key_quote_time_str
                screenshot_time_str = key_quote_time_str
            else:
                screenshot_time_str = start_time_str

            seconds = parse_timestamp(screenshot_time_str)
            # 加上一点偏移量，避免正好卡在转场黑屏，比如 +2秒
            capture_time = seconds + 2
            
            # 文件名: [视频标题][时间点].jpg
            time_slug = re.sub(r'[^0-9A-Za-z_-]', '_', screenshot_time_str.replace(':', '-'))
            filename = f"{bvid}_{idx:03d}_{time_slug}.jpg"
            output_path = os.path.join(screenshots_dir, filename)
            
            # 相对路径 (用于 JSON) - 相对于输出目录
            rel_path = f"screenshots/{filename}"
            
            print(f"    正在截图: {screenshot_time_str} -> {output_path} ...")
            if capture_screenshot(video_url, capture_time, output_path):
                seg_data['screenshot'] = rel_path
                print("      [√] 截图成功")
            else:
                print("      [x] 截图失败")

        # 如果有 videoshot，可以在这里添加逻辑选择对应的拼图
        if videoshot_data and videoshot_data.get('image'):
             seg_data['videoshot_url'] = videoshot_data['image'][0]
             
        processed_segments.append(seg_data)
    
    # 构造返回值
    # 确保包含 description 以便生成摘要
    result = {
        "bvid": bvid,
        "title": title,
        "cover": cover,
        "desc": video_item.get('description', ''), # fetch_videos 改用了 description
        "created": video_item.get('created', 0),   # 透传 created
        "length": video_item.get('length', 0),     # 透传 length
        "owner_name": video_item.get('owner_name', ''), # 透传 owner_name
        "segments": processed_segments,
        "core_summary": ai_core_summary, # 新增 AI 生成的核心摘要
        "videoshot_data": videoshot_data
    }
    
    return result

async def main_async():
    parser = argparse.ArgumentParser(description='视频智能分段')
    parser.add_argument('--input', type=str, required=True, help='字幕数据文件路径')
    parser.add_argument('--output_dir', type=str, help='输出目录')
    args = parser.parse_args()
    
    if args.output_dir:
        output_dir = args.output_dir
    else:
        output_dir = get_session_dir()
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    client = get_ai_client()
    if not client:
        return

    if not os.path.exists(args.input):
        print(f"文件不存在: {args.input}")
        return

    with open(args.input, 'r', encoding='utf-8') as f:
        videos = json.load(f)
        
    results = []
    for v in videos:
        res = await process_video(client, v, output_dir)
        if res:
            results.append(res)
            
    output_file = os.path.join(output_dir, 'segmented_video_data.json')
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    print(f"处理完成，结果已保存至 {output_file}")

def main():
    sync(main_async())

if __name__ == '__main__':
    main()
