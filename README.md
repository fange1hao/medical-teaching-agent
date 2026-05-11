# 《实用药物学》课程模拟用药咨询智能体平台

基于 Python 与 Gradio 搭建的医药教学智能体平台，用于模拟患者用药咨询场景，支持学生语音作答、语音转文字、知识参考增强、智能评分、可视化反馈和成绩后台管理。

## 主要功能

- 学生身份登记：输入姓名、学号后进入案例大厅
- 病例训练：支持高血压、冠心病等用药咨询案例
- 数字患者交互：患者视频提问，学生语音作答
- 语音识别：接入 SiliconFlow 语音转写接口
- 智能评分：接入 DeepSeek 模型进行多维度分析与反馈
- 知识库增强：可参考课程标准、教材、课件等教学资料
- 结果可视化：展示总分、分项得分、优势与改进建议
- 后台管理：保存成绩记录，支持查看、编辑、删除与导出

## 技术栈

- Python
- Gradio
- Plotly
- SQLite
- SiliconFlow API
- DeepSeek-V3.2

## 运行方式

1. 安装依赖：

```bash
pip install -r requirements.txt
```

2. 复制配置模板并填写你自己的接口密钥与本地资源路径：

```bash
copy local_settings.example.json local_settings.json
```

3. 启动项目：

```bash
python app.py
```

## 配置说明

- `local_settings.json`：本地配置文件，填写 API Key、视频路径、知识库路径
- `data/teaching_agent.db`：本地成绩数据库
- `data/audio_archive/`：录音归档目录
- `data/exports/`：成绩导出目录

## 开源说明

本仓库默认只提交代码与基础说明文件，不包含以下本地资源：

- 患者视频素材
- 本地知识库原文件
- 本地数据库记录
- 录音文件
- 导出的成绩表
- 真实 API Key

如需完整运行，请自行准备视频素材、知识库文件，并在 `local_settings.json` 中配置对应路径与密钥。

## License

MIT
