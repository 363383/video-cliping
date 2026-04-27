# Video Clipping

这个仓库现在只保留一条主线，终点到 `VideoRetalk` 为止：

1. 从源视频里转写并切出候选片段
2. 可选：用 RVM 给片段换背景
3. 用阿里云百炼 CosyVoice 合成新音频
4. 可选：先做声音复刻，再用复刻出的 `voice_id` 合成音频
5. 用 `VideoRetalk` 把新音频驱动到视频片段上

已经清掉和这条主线无关的 `avatar` 配置说明，`README` 只覆盖当前保留能力。

## 当前目录

```text
video-clipping/
├── assets/
│   └── backgrounds/
├── models/
│   └── rvm_mobilenetv3.pth
├── outputs/
├── source-videos/
├── third_party/
│   └── RVM/
├── aliyun_tts.py
├── aliyun_videoretalk.py
├── aliyun_voice_clone.py
├── config.example.json
├── config.json
├── cutter.py
├── main.py
├── README.md
├── requirements.txt
├── rvm_background_replace.py
├── segment.py
├── transcribe.py
└── utils.py
```

## 环境要求

- Python 3.10 或 3.11
- `ffmpeg`
- 可用的阿里云百炼 API Key
- 如果要跑背景替换，需要本地 `torch` 可正常推理

安装依赖：

```bash
pip install -r requirements.txt
```

设置 API Key，推荐走环境变量：

```powershell
$env:DASHSCOPE_API_KEY="你的百炼 API Key"
```

## 配置文件

项目默认读取 [config.json](/E:/workspace/video-clipping/config.json)。推荐把长期可复用的参数放这里，命令行只覆盖临时参数。

如果你要新建一份配置，可以直接参考 [config.example.json](/E:/workspace/video-clipping/config.example.json)。

核心字段分三组：

### 1. 切片和换背景

```json
{
  "video_path": "source-videos/1/video-1.mp4",
  "output_dir": "outputs/1",
  "keywords": ["蓝莓汁", "库存", "福利"],
  "clip_window_sec": 8,
  "max_clip_count": 10,
  "enable_background_replace": true,
  "background_image_path": "assets/backgrounds/background_724x1280.png",
  "rvm_model_path": "models/rvm_mobilenetv3.pth",
  "rvm_variant": "mobilenetv3",
  "rvm_downsample_ratio": 0.375
}
```

### 2. TTS 和声音复刻

```json
{
  "aliyun_tts_text": "这里填写要给数字人口播的新文案。",
  "aliyun_tts_model": "cosyvoice-v3-plus",
  "aliyun_tts_voice": "longanyang",
  "aliyun_tts_format": "wav",
  "aliyun_tts_sample_rate": 24000,
  "aliyun_tts_output_path": "outputs/tts/tts_output.wav",
  "aliyun_tts_api_key": "",
  "aliyun_tts_api_key_env": "DASHSCOPE_API_KEY",
  "aliyun_clone_target_model": "cosyvoice-v3-plus",
  "aliyun_clone_prefix": "clipvoice",
  "aliyun_clone_language_hint": "zh",
  "aliyun_clone_enable_preprocess": false,
  "aliyun_clone_max_prompt_audio_length": 20.0,
  "aliyun_clone_output_path": "outputs/tts/voice_clone.json"
}
```

### 3. VideoRetalk

```json
{
  "aliyun_videoretalk_video_path": "outputs/1/clip_000.mp4",
  "aliyun_videoretalk_audio_path": "outputs/tts/tts_output.wav",
  "aliyun_videoretalk_output_video_path": "outputs/1/clip_000_videoretalk.mp4",
  "aliyun_videoretalk_output_json_path": "outputs/1/_artifacts/clip_000_videoretalk.json",
  "aliyun_videoretalk_video_extension": false
}
```

## 运行流程

### 第一步：切片

```bash
python main.py
```

输出：

- `outputs/1/clip_000.mp4`
- `outputs/1/clip_001.mp4`
- `outputs/1/_artifacts/transcript.json`
- `outputs/1/_artifacts/segments.json`

如果你只是要原片切段，这一步就够了。

### 第二步：合成新音频

直接使用系统音色：

```bash
python aliyun_tts.py --text "欢迎来到直播间，今天给大家讲清楚这款产品。"
```

如果文案已经写在 `config.json` 的 `aliyun_tts_text`，也可以直接执行：

```bash
python aliyun_tts.py
```

输出默认写到 `outputs/tts/tts_output.wav`。

### 第三步：可选，先做声音复刻

如果你需要更像原人物的声音，先取一段干净参考音频：

```bash
python aliyun_voice_clone.py --video source-videos/1/video-1.mp4 --start 5 --duration 15
```

或者直接给音频：

```bash
python aliyun_voice_clone.py --audio path/to/reference.wav
```

返回结果会写到 `outputs/tts/voice_clone.json`。拿到 `output.voice_id` 后，把它填回 `config.json` 的 `aliyun_tts_voice`，再重新跑一次 `python aliyun_tts.py`。

### 第四步：跑 VideoRetalk

现在 `aliyun_videoretalk.py` 已经支持直接走配置默认值，所以最简单的用法是：

```bash
python aliyun_videoretalk.py
```

它会读取：

- `aliyun_videoretalk_video_path`
- `aliyun_videoretalk_audio_path`
- `aliyun_videoretalk_output_video_path`
- `aliyun_videoretalk_output_json_path`

你也可以命令行临时覆盖：

```bash
python aliyun_videoretalk.py ^
  --video outputs/1/clip_000.mp4 ^
  --audio outputs/tts/tts_output.wav ^
  --output-video outputs/1/clip_000_videoretalk.mp4 ^
  --output-json outputs/1/_artifacts/clip_000_videoretalk.json
```

如果新音频比原视频长，想让服务端尝试扩展视频时长：

```bash
python aliyun_videoretalk.py --video-extension
```

## 推荐操作顺序

1. 先把 `main.py` 跑通，确认 `keywords`、`clip_window_sec`、`max_clip_count` 合适。
2. 再决定是否开启 `enable_background_replace`。
3. 用系统音色先跑通 `aliyun_tts.py`。
4. 需要拟人感时，再跑 `aliyun_voice_clone.py`。
5. 最后把切好的片段和新音频送进 `aliyun_videoretalk.py`。

## 常见问题

### 切不出片段

- 检查 `keywords` 是否太少
- 检查关键词是否真的出现在转写文本里
- 检查 `max_clip_count` 是否限制得太小

### 背景替换报错

- 检查背景图尺寸是否和视频分辨率完全一致
- 检查 `models/rvm_mobilenetv3.pth` 是否存在
- 检查本地 `torch` 是否可正常加载模型

### TTS 或 Voice Clone 报 API Key 缺失

- 检查 `aliyun_tts_api_key`
- 检查环境变量 `DASHSCOPE_API_KEY`
- 检查 `aliyun_tts_api_key_env` 是否被改过

### VideoRetalk 报找不到输入文件

- 检查 `aliyun_videoretalk_video_path` 指向的片段是否真实存在
- 检查 `aliyun_videoretalk_audio_path` 指向的音频是否真实存在
- 不确定时先显式传 `--video` 和 `--audio`

## 当前边界

这个仓库现在明确只做到 `VideoRetalk` 这一步：

- 保留：切片、RVM 换背景、TTS、声音复刻、VideoRetalk
- 不保留：阿里云图片数字人训练、数字人资产管理、后续播报平台集成
