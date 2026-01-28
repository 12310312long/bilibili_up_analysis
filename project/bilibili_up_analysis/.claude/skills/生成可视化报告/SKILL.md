name: 生成可视化报告
description: 根据分析结果生成 HTML 报告
author: Trae
version: 1.0
dependencies: [jinja2]

# 指令

## 输入
- 分析结果文件路径 (input, JSON格式)

## 输出
- HTML 可视化报告
- 存储路径: `resources/report.html`

## 步骤
1. 读取分析结果 JSON 数据。
2. 加载 HTML 模板 (Jinja2)。
3. 将数据注入模板，生成包含 ECharts 图表的 HTML。
4. 保存生成的 HTML 文件。

## 资源
- scripts/generate_report.py: 生成报告的脚本
- templates/report_template.html: 报告模板
- resources/report.html: 生成的报告 (输出)
