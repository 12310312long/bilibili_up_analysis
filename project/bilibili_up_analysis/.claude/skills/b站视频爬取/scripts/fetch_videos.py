import asyncio
import json
import argparse
import os
import requests
import time
from datetime import datetime
from bilibili_api import user, video, sync, Credential
from dotenv import load_dotenv

# 加载 .env
current_dir = os.path.dirname(os.path.abspath(__file__))
# script -> b站视频爬取 -> skills -> .claude -> bilibili_up_analysis
# 我们将 project_root 定义在 bilibili_up_analysis 这一层
project_root = current_dir
for _ in range(4):
    project_root = os.path.dirname(project_root)

dotenv_path = os.path.join(project_root, '.env')
# Fallback to root_dir if needed
if not os.path.exists(dotenv_path):
    root_dir = os.path.dirname(os.path.dirname(project_root))
    dotenv_path = os.path.join(root_dir, '.env')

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
    """从环境变量获取凭证"""
    sessdata = os.getenv("SESSDATA", "")
    bili_jct = os.getenv("BILI_JCT", "")
    buvid3 = os.getenv("BUVID3", "")
    
    if sessdata and bili_jct:
        print("DEBUG: Using Bilibili Credential from .env")
        return Credential(sessdata=sessdata, bili_jct=bili_jct, buvid3=buvid3)
    return None

def fetch_subtitle_url_from_player(bvid, cid):
    # 此函数已废弃，移除
    pass

async def get_video_details(bvid, credential=None):
    """获取单个视频的详细信息（仅基础信息，移除字幕获取）"""
    try:
        v = video.Video(bvid=bvid, credential=credential)
        info = await v.get_info()
        
        # 1. 字幕逻辑已移除，由专门的技能负责
        
        # 2. Videoshot 暂时保留或移除，这里仅返回基础信息
        # 如果后续分析需要 videoshot，可以在这里保留，或者也移到专门技能
        # 暂时保留 videoshot url 获取，但不做复杂处理
        videoshots = []
        if 'videoshot' in info:
             # 简单处理
             pass

        video_info = {
            'bvid': bvid,
            'title': info['title'],
            'desc': info['desc'],
            'pic': info['pic'],
            'length': info['duration'],
            'created': info['ctime'],
            'owner_name': info['owner']['name'],
            'owner_mid': info['owner']['mid'],
            'subtitles': [], # 留空，保持结构兼容但无数据
            'videoshots': [] # 暂留空
        }
        return video_info
            
    except Exception as e:
        print(f"  [Error] 获取详情失败 {bvid}: {e}")
        return None

async def fetch_videos(uid, limit=30):
    print(f"正在获取 UP主 {uid} 的视频列表...")
    
    credential = get_credential()
    u = user.User(uid, credential=credential)
    
    videos = []
    page = 1
    page_size = 30 # 每次获取一页，然后过滤
    
    while len(videos) < limit:
        try:
            # 获取视频列表
            res = await u.get_videos(pn=page, ps=page_size)
            
            if not res or 'list' not in res or 'vlist' not in res['list']:
                print("未找到视频或格式错误")
                break
            
            vlist = res['list']['vlist']
            if not vlist:
                print("本页无视频")
                break
                
            for v_summary in vlist:
                if len(videos) >= limit:
                    break
                
                bvid = v_summary['bvid']
                print(f"  正在处理: {v_summary['title']} ({bvid})")
                
                # 获取详细信息
                details = await get_video_details(bvid, credential=credential)
                
                # 合并信息，优先使用 details 中的准确信息
                video_info = {
                    'bvid': bvid,
                    'title': details.get('title', v_summary['title']),
                    'created': details.get('created', v_summary['created']), # 优先用时间戳
                    'length': details.get('length', 0), # 优先用秒数
                    'pic': details.get('pic', v_summary['pic']),
                    'description': details.get('desc', v_summary['description']),
                    'owner_name': details.get('owner_name', ''),
                    
                    # 详细信息
                    'subtitles': details.get('subtitles', []),
                    'videoshots': details.get('videoshots', []),
                    'stat': details.get('stat', {})
                }
                videos.append(video_info)
            
            print(f"已获取第 {page} 页，当前累积 {len(videos)} 个视频")
            page += 1
            await asyncio.sleep(1) # 增加延时避免风控
            
        except Exception as e:
            print(f"获取视频列表失败: {e}")
            break
            
    return videos[:limit]

def main():
    parser = argparse.ArgumentParser(description='B站UP主视频爬取')
    parser.add_argument('--uid', type=int, required=True, help='UP主 UID')
    parser.add_argument('--limit', type=int, default=30, help='获取视频数量限制')
    parser.add_argument('--output_dir', type=str, help='输出目录')
    args = parser.parse_args()
    
    # 运行异步任务
    try:
        videos = sync(fetch_videos(args.uid, args.limit))
    except Exception as e:
        print(f"执行出错: {e}")
        return

    # 确定输出路径
    if args.output_dir:
        output_dir = args.output_dir
    else:
        output_dir = get_session_dir()
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    output_file = os.path.join(output_dir, 'video_data.json')
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(videos, f, ensure_ascii=False, indent=2)
        
    print(f"成功获取 {len(videos)} 个视频，数据已保存至 {output_file}")

if __name__ == '__main__':
    main()
