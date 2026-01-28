import os
import subprocess
import argparse
import sys
import time
from datetime import datetime

# Find project root (bilibili_up_analysis)
project_root = os.path.dirname(os.path.abspath(__file__))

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

def run_skill_script(script_path, args):
    """运行 Skill 脚本"""
    cmd = [sys.executable, script_path] + args
    print(f"\n>>> 执行命令: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=False)
    if result.returncode != 0:
        print(f"执行失败，退出代码: {result.returncode}")
        return False
    return True

def main():
    parser = argparse.ArgumentParser(description='Bilibili AI Video Analyst')
    parser.add_argument('--uid', type=int, required=True, help='UP主 UID')
    parser.add_argument('--limit', type=int, default=30, help='获取视频数量限制')
    parser.add_argument('--keep_intermediate', action='store_true', help='保留中间产物 JSON（video_data/subtitle_data）')
    args = parser.parse_args()
    
    skills_root = os.path.join(project_root, '.claude', 'skills')
    
    # 获取本次会话的输出目录
    output_dir = get_session_dir()
    
    print(f"\n=== Bilibili AI Video Analyst ===")
    print(f"Output Directory: {output_dir}")
    
    # 1. 爬取视频
    print("\n[Phase 1] Fetching Videos...")
    fetch_script = os.path.join(skills_root, 'b站视频爬取', 'scripts', 'fetch_videos.py')
    if not run_skill_script(fetch_script, ['--uid', str(args.uid), '--limit', str(args.limit), '--output_dir', output_dir]):
        return
    
    video_data_path = os.path.join(output_dir, 'video_data.json')
    if not os.path.exists(video_data_path):
        print(f"Error: Data file not found at {video_data_path}")
        return

    # 2. 获取字幕
    print("\n[Phase 2] Fetching Subtitles...")
    fetch_subtitles_script = os.path.join(skills_root, 'b站字幕获取', 'scripts', 'fetch_subtitles.py')
    if not run_skill_script(fetch_subtitles_script, ['--input', video_data_path, '--output_dir', output_dir]):
        return
        
    subtitle_data_path = os.path.join(output_dir, 'subtitle_data.json')
    if not os.path.exists(subtitle_data_path):
        print(f"Error: Subtitle data file not found at {subtitle_data_path}")
        return

    # 3. 智能分段
    print("\n[Phase 3] AI Video Segmentation...")
    segment_script = os.path.join(skills_root, '视频智能分段', 'scripts', 'segment_video.py')
    if not run_skill_script(segment_script, ['--input', subtitle_data_path, '--output_dir', output_dir]):
        return
        
    segment_data_path = os.path.join(output_dir, 'segmented_video_data.json')

    # 4. 生成报告
    print("\n[Phase 4] Generating Report...")
    if not os.path.exists(segment_data_path):
        print(f"Error: Segment data not found at {segment_data_path}")
        return
        
    report_script = os.path.join(skills_root, '生成可视化报告', 'scripts', 'generate_report.py')
    if not run_skill_script(report_script, ['--input', segment_data_path, '--output_dir', output_dir]):
        return
        
    report_path = os.path.join(output_dir, 'deep_report.html')
    
    if os.path.exists(report_path):
        if not args.keep_intermediate:
            for p in [
                os.path.join(output_dir, 'video_data.json'),
                os.path.join(output_dir, 'subtitle_data.json'),
            ]:
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except OSError:
                    pass

        print(f"\n✅ All Done!")
        print(f"📊 Report generated at: {report_path}")
        print(f"📁 Find all results in: {output_dir}")
    else:
        print(f"❌ Report generation failed")

if __name__ == '__main__':
    main()
