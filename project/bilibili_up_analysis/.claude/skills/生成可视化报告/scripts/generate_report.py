import json
import argparse
import os
import time
from datetime import datetime
from urllib.parse import quote
from jinja2 import Environment, FileSystemLoader

# Find project root (bilibili_up_analysis)
current_dir = os.path.dirname(os.path.abspath(__file__))
# script -> 生成可视化报告 -> skills -> .claude -> bilibili_up_analysis
project_root = current_dir
for _ in range(4):
    project_root = os.path.dirname(project_root)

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

def generate_report(input_file, template_dir, output_dir):
    print(f"正在生成报告: {input_file}")
    
    if not os.path.exists(input_file):
        print(f"错误: 文件 {input_file} 不存在")
        return

    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
        
    env = Environment(loader=FileSystemLoader(template_dir))
    
    def url_path(value):
        if not isinstance(value, str):
            return value
        if value.startswith(("http://", "https://", "data:")):
            return value
        return quote(value, safe="/-._~")
    
    env.filters["url_path"] = url_path
    
    # 检测数据格式
    if isinstance(data, list):
        # 智能分段格式 (List of videos)
        print("检测到分段数据，使用 Deep Template")
        template = env.get_template('report_template_deep.html')
        
        videos = data
        # 数据适配：为了兼容模板，做一些字段映射
        for video_data in videos:
            # 构造 basic_info
            if 'basic_info' not in video_data:
                video_data['basic_info'] = {
                    'title': video_data.get('title', ''),
                    'bvid': video_data.get('bvid', ''),
                    'pic': video_data.get('cover', ''),
                    'owner_name': video_data.get('owner_name', 'UP主'),
                    'created': video_data.get('created', 0),
                    'length': video_data.get('length', 0)
                }
            
            # 适配 segments 字段
            if 'segments' in video_data:
                for seg in video_data['segments']:
                    # 模板期望 timestamp, content, key_point
                    if 'timestamp' not in seg:
                        seg['timestamp'] = seg.get('start_time', '')
                    if 'content' not in seg:
                        seg['content'] = seg.get('summary', '')
                    if 'key_point' not in seg:
                        seg['key_point'] = seg.get('key_quote', '')
                    if 'key_quote_time' not in seg:
                        seg['key_quote_time'] = seg.get('key_time', '')
                    # screenshot 已经是相对路径了，但在 html 中需要正确引用
                    # 假设 html 和 screenshots 文件夹的关系
                    # report.html 在 resources/
                    # screenshots 在 resources/screenshots/
                    # 所以 relative path "screenshots/xxx.jpg" 是可以直接用的
            
            # 补充缺失字段以防报错
            if 'core_keywords' not in video_data: video_data['core_keywords'] = []
            
            # 核心摘要逻辑: 优先使用 segment_video 中 AI 生成的 core_summary
            # 如果没有，再回退到 desc (简介)
            if 'core_summary' not in video_data or not video_data['core_summary']: 
                # 从第一个 segment 的 summary 或者简介获取
                video_data['core_summary'] = video_data.get('desc', '暂无摘要')
            
            if 'danmaku_count' not in video_data: video_data['danmaku_count'] = 0

        # 3. 渲染模板
        html_content = template.render(
            up_name=videos[0]['basic_info']['owner_name'] if videos else "未知UP主",
            generate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            videos=videos,
            datetime=datetime # 将 datetime 类传递给模板
        )
        output_filename = 'deep_report.html'
        
    else:
        # 原始统计分析格式 (Dict)
        print("检测到统计分析数据，使用 Standard Template")
        template = env.get_template('report_template.html')
        
        # 准备 ECharts 数据
        monthly_activity = data.get('monthly_activity', {})
        sorted_months = sorted(monthly_activity.keys())
        counts = [monthly_activity[m] for m in sorted_months]
        
        word_freq = data.get('word_frequency', [])
        words = [item[0] for item in word_freq]
        word_values = [item[1] for item in word_freq]
        
        html_content = template.render(
            stats=data.get('basic_stats', {}),
            months=json.dumps(sorted_months),
            counts=json.dumps(counts),
            words=json.dumps(words),
            word_values=json.dumps(word_values),
            top_words=word_freq[:20]
        )
        output_filename = 'report.html'
    
    output_file = os.path.join(output_dir, output_filename)
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
        
    print(f"报告生成成功: {output_file}")

def main():
    parser = argparse.ArgumentParser(description='生成可视化报告')
    parser.add_argument('--input', type=str, required=True, help='输入分析结果文件路径')
    parser.add_argument('--output_dir', type=str, help='输出目录')
    args = parser.parse_args()
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    # 模板在 ../templates
    template_dir = os.path.join(os.path.dirname(script_dir), 'templates')
    
    # 确定输出路径
    if args.output_dir:
        output_dir = args.output_dir
    else:
        output_dir = get_session_dir()
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    generate_report(args.input, template_dir, output_dir)

if __name__ == '__main__':
    main()
