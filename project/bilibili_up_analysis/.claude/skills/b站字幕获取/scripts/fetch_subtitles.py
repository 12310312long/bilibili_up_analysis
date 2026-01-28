import argparse
import json
import os
import asyncio
import requests
import time
from datetime import datetime
from bilibili_api import video, sync, Credential
from dotenv import load_dotenv

# 加载 .env
current_dir = os.path.dirname(os.path.abspath(__file__))
# script -> b站字幕获取 -> skills -> .claude -> bilibili_up_analysis
project_root = current_dir
for _ in range(4):
    project_root = os.path.dirname(project_root)

dotenv_path = os.path.join(project_root, '.env')
# Fallback to root_dir if needed
if not os.path.exists(dotenv_path):
    root_dir = os.path.dirname(os.path.dirname(project_root))
    dotenv_path = os.path.join(root_dir, '.env')

if os.path.exists(dotenv_path):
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

def get_credential():
    sessdata = os.getenv("SESSDATA", "")
    if sessdata:
        return Credential(sessdata=sessdata, bili_jct=os.getenv("BILI_JCT"), buvid3=os.getenv("BUVID3"))
    return None

def fetch_subtitle_url_v2(bvid, cid, aid=None):
    """从 V2 API 获取字幕 URL (使用 Wbi 接口)"""
    url = "https://api.bilibili.com/x/player/wbi/v2"
    params = {"bvid": bvid, "cid": cid}
    if aid:
        params['aid'] = aid
        
    sessdata = os.getenv('SESSDATA', '')
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": f"https://www.bilibili.com/video/{bvid}",
        "Origin": "https://www.bilibili.com",
        "Cookie": f"SESSDATA={sessdata}" if sessdata else ""
    }
    
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            if data['code'] == 0:
                subs = data.get('data', {}).get('subtitle', {}).get('subtitles', [])
                
                target_url = ""
                
                # 策略：优先找 ai-zh，其次找中文，最后找任意一个
                for sub in subs:
                    lang = sub.get('lan', '')
                    raw_url = sub.get('subtitle_url', '') or sub.get('url', '')
                    
                    if not target_url and raw_url:
                        target_url = raw_url
                    
                    # 优先匹配 ai-zh
                    if lang == 'ai-zh' and raw_url:
                        target_url = raw_url
                        break
                        
                if target_url:
                    if target_url.startswith('//'): target_url = 'https:' + target_url
                    return target_url
    except Exception as e:
        print(f"  [Warn] Fetch subtitle URL failed: {e}")
    return None

def download_and_parse_subtitle(url):
    """下载并解析字幕"""
    if not url: return []
    
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www.bilibili.com/"
    }
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            return data.get('body', [])
    except Exception as e:
        print(f"  [Warn] Download subtitle failed: {e}")
    return []

async def process_video(video_info):
    bvid = video_info.get('bvid')
    print(f"处理视频: {video_info.get('title', bvid)}")
    
    # 1. 获取 CID (如果 info 中没有，需要重新获取)
    # fetch_videos 应该已经包含了 cid，如果没有，我们再获取一次
    cid = video_info.get('cid')
    aid = video_info.get('aid')
    
    if not cid or not aid:
        try:
            v = video.Video(bvid=bvid, credential=get_credential())
            info = await v.get_info()
            cid = info['pages'][0]['cid']
            aid = info['aid']
        except Exception as e:
            print(f"  [Error] 获取 CID/AID 失败: {e}")
            return video_info
            
    # 2. 获取字幕 URL
    sub_url = fetch_subtitle_url_v2(bvid, cid, aid)
    
    # 3. 下载字幕
    subtitles = []
    if sub_url:
        print("  -> 获取到字幕 URL，正在下载...")
        subtitles = download_and_parse_subtitle(sub_url)
        print(f"  -> 成功解析 {len(subtitles)} 行字幕")
    else:
        print("  -> 未找到有效字幕")
        
    # 4. 更新视频信息
    video_with_subs = video_info.copy()
    video_with_subs['subtitles'] = subtitles # 这里的 subtitles 是 list of dicts {'from', 'to', 'content'}
    
    # 清理掉弹幕数据（如果存在，避免混淆）
    if 'danmaku' in video_with_subs:
        del video_with_subs['danmaku']
        
    return video_with_subs

async def process_all_videos(input_file, output_dir):
    if not os.path.exists(input_file):
        print(f"错误: 输入文件 {input_file} 不存在")
        return

    with open(input_file, 'r', encoding='utf-8') as f:
        videos = json.load(f)
        
    results = []
    for v in videos:
        res = await process_video(v)
        results.append(res)
        
    output_file = os.path.join(output_dir, 'subtitle_data.json')
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    print(f"字幕获取完成，结果已保存至 {output_file}")

def main():
    parser = argparse.ArgumentParser(description='B站视频字幕获取')
    parser.add_argument('--input', type=str, required=True, help='输入视频数据文件路径')
    parser.add_argument('--output_dir', type=str, help='输出目录')
    args = parser.parse_args()
    
    if args.output_dir:
        output_dir = args.output_dir
    else:
        output_dir = get_session_dir()
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    sync(process_all_videos(args.input, output_dir))

if __name__ == '__main__':
    main()
