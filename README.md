# Video Clipping Tool

Windows 单机版视频切片换背景工具。从直播视频中自动切出关键片段，并可替换背景（无需绿幕），生成适合短视频平台投放的素材。

## 管线流程

```
输入视频 → 提取音频 → Whisper 语音转文字
    → 关键词匹配 & 排序打分 → 裁切片段 → (可选) RVM 背景替换 → 输出
```

### 核心功能

- **智能切片**：基于 Whisper 语音转写 + 关键词匹配，自动从长视频中检索目标片段
- **评分排序**：根据关键词命中数、销售话术模式（价格、紧迫感、福利、对比）给片段打分，只保留最高分的 N 个片段
- **背景替换**：用 Robust Video Matting (RVM) 对人物进行抠像，替换为任意背景图（自动缩放匹配视频分辨率）
- **竖屏输出**：目标格式为手机竖屏短视频（1080x1920），背景图自动适配

## 运行方式

### 开发模式

```bash
pip install -r requirements.txt

# 命令行模式
python main.py

# GUI 模式
python app.py
```

### 打包部署

使用 PyInstaller 打包为 Windows 单机安装包：

```bash
pip install pyinstaller
pyinstaller --onedir --windowed --name "VideoClipping" app.py
```

详细打包配置见 `docs/desktop-packaging-plan.md`。

## 环境要求

### 运行时

- **操作系统**：Windows 10/11 64-bit
- **GPU**：NVIDIA GPU，显存 ≥ 4 GB，CUDA 12.x
- **Python**：3.10 或 3.11（仅开发模式需要）

### 内置资源（打包后随安装包内置，无需手动下载）

| 资源 | 用途 |
|------|------|
| ffmpeg | 音视频处理（通过 imageio-ffmpeg） |
| Whisper `medium` 模型 | 语音转文字（~1.4 GB） |
| RVM 模型 | 背景抠像 |
| 默认背景图 | 1080x1920 竖屏背景 |

## 配置文件

项目默认读取 `config.json`。桌面版允许通过 GUI 调整所有参数后会保存到 QSettings。

核心字段：

| 字段 | 说明 |
|------|------|
| `video_path` | 输入视频路径 |
| `keywords` | 关键词列表，命中后将切入片段 |
| `clip_window_sec` | 关键词命中点前后的窗口秒数 |
| `max_clip_count` | 最多输出片段数 |
| `enable_background_replace` | 是否启用 RVM 背景替换 |
| `background_image_path` | 背景图路径 |
| `rvm_downsample_ratio` | RVM 下采样率（0.1-1.0） |
| `keep_artifacts` | 是否保留中间产物（转写结果、临时音频等） |

## 项目结构

```
video-clipping/
├── assets/
│   └── backgrounds/         # 默认背景图
├── models/
│   └── rvm_mobilenetv3.pth  # RVM 模型权重（需手动下载）
├── outputs/                 # 输出目录
├── source-videos/           # 源视频目录
├── third_party/
│   └── RVM/                 # RVM 子模块代码
├── app.py                   # 桌面应用入口（PySide6）
├── pipeline.py              # 任务编排模块
├── main.py                  # 命令行入口
├── cutter.py                # 视频裁切
├── segment.py               # 关键词匹配和排序
├── transcribe.py            # 语音转文字
├── rvm_background_replace.py # RVM 背景替换
├── utils.py                 # 工具函数
├── config.json              # 配置文件
└── requirements.txt         # Python 依赖
```

## 常见问题

### 切不出片段

- 检查 `keywords` 是否太少或不在转写文本中
- 检查 `max_clip_count` 是否太小
- 检查视频是否有清晰的人声

### 背景替换报错

- 检查 `models/rvm_mobilenetv3.pth` 是否存在
- 检查 torch 是否正确识别 GPU
- 背景图现在会自动缩放匹配视频分辨率

### GPU 未被识别

- 确认 NVIDIA 驱动已安装
- 确认 CUDA 版本与 torch wheel 兼容
- 确认显存 ≥ 4 GB
