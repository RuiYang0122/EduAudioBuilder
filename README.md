# 🎧 EduAudioBuilder

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![ffmpeg](https://img.shields.io/badge/ffmpeg-required-critical)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey)

把中小学英语听力材料（md/txt/docx）自动整理成“可直接播报”的分段，并用豆包语音合成生成最终 mp3。

## ✨ 功能

- 批量读取 `input/` 下的 `md/txt/docx`
- 用 DeepSeek 做文本清理（失败自动回退本地规则）
- 豆包语音合成（A 女声 / B 男声）
- 播报规则内置：单词与问句两遍、对话 AB 连贯且整段结束后停 5 秒
- ffmpeg 拼接生成最终 mp3

## 🧩 环境依赖

- Python 3.9+（已避免使用 3.10+ 才支持的类型语法）
- 系统已安装 `ffmpeg` 与 `ffprobe`，并可在命令行直接运行

## 📦 安装

```bash
pip install -r requirements.txt
```

## ⚙️ 配置

配置集中在 [config.py](file:///d:/Trae_project/English-Audio/english_audio/config.py) 的 `load_config()`：

- DeepSeek（文本清理）
  - `deepseek_base_url`
  - `deepseek_api_key`
  - `deepseek_model`
- 豆包 TTS 1.0（语音合成）
  - `doubao_tts_appid`
  - `doubao_tts_access_token`
  - `doubao_tts_cluster`
  - `doubao_tts_endpoint`
  - `doubao_voice_female` / `doubao_voice_male`
- 语速
  - `doubao_speed_ratio_zh`（中文）
  - `doubao_speed_ratio_en`（英文）



## ▶️ 运行

默认读取：
- 输入目录：`./input`
- 输出目录：`./output`

```bash
python main.py
```

也可以手动指定目录：

```bash
python main.py --input-dir .\\input --output-dir .\\output
```

## 📁 输出结构

每个输入文件会生成一个子目录，例如：

```text
output/
  五年级英语阶段练习听力材料_可直接朗读版/
    cleaned_preview.txt
    segments/
      001.mp3
      002.mp3
      ...
    segments.json
    五年级英语阶段练习听力材料_可直接朗读版_final.mp3
```

- `cleaned_preview.txt`：最终播报文本预览（已套用播报规则）
- `segments.json`：分段元数据（用于复用缓存与排错）

## 🧾 DeepSeek 输出格式（稳定模式）

程序要求 DeepSeek 输出“每行一个分段”，使用 `|||` 分隔：

```text
kind|||speaker|||pause_seconds|||text
```

- `kind`: heading/word/dialogue/sentence
- `speaker`: A/B 或留空
- `pause_seconds`: 整数秒

如果模型未按该格式输出，会自动尝试 JSON 回退解析；再失败则回退本地规则清理。
