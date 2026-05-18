# Windows 单机版视频切片换背景工具

## Summary

把现有项目收敛成一个 `Windows 桌面 GUI 安装包`，只保留这条本地处理链路：

`上传视频 -> 输入关键词 -> 调整少量参数 -> 上传背景图 -> 自动转写 -> 关键词命中 -> 切片 -> 换背景 -> 输出结果`

要做的不只是"界面不展示"，而是直接从代码层移除以下能力及其配置、入口、依赖关系：

- 阿里云 TTS
- 声音复刻
- VideoRetalk
- 所有文字改写、语音替换、数字人口播相关逻辑

交付目标是内部测试安装包，内置 `ffmpeg`、RVM 模型、Whisper `medium` 模型，安装即可使用。输出按单次任务目录组织。界面采用"极简表单 + 高级设置"。

## 关键决策（已确认）

| 决策项 | 结论 | 理由 |
|--------|------|------|
| CPU vs GPU | **仅 GPU（CUDA）** | 不做 CPU 兼容，简化打包 |
| ffmpeg 方案 | **优先 imageio-ffmpeg，性能不够再切 ffmpeg** | imageio-ffmpeg 已有依赖，避免额外分发 |
| Whisper 模型 | **内置到安装包** | 用户无需联网下载 |
| 目标分辨率 | **1080x1920（手机竖屏）** | 最终产出为短视频格式 |
| 代码签名 | **不需要** | 内部测试包 |
| 授权合规 | **不处理** | 内部使用 |

## 安装包体积预估

| 组件 | 体积 |
|------|------|
| PySide6 DLLs | ~250 MB |
| torch CUDA + torchvision | ~3.0 GB |
| openai-whisper + 依赖 | ~30 MB |
| numpy + pillow | ~50 MB |
| ffmpeg 二进制（如需要） | ~100 MB |
| RVM 模型 (mobilenetv3) | ~14 MB |
| Whisper medium 模型 | ~1.4 GB |
| PyInstaller bootloader | ~20 MB |
| **总计（one-folder 构建）** | **~4.8 GB** |

> 注意：最终交付物约 5 GB，PyInstaller 使用 one-folder 模式（非 one-file），避免 one-file 解压开销。使用 NSIS 或 Inno Setup 打包为安装包。

## 目标环境

- **操作系统**：Windows 10/11 64-bit
- **GPU**：NVIDIA GPU，显存 ≥ 4 GB，CUDA 12.x
- **Python**：3.10/3.11（打包后用户无需安装）

---

## Implementation Changes

### 1. 代码能力收缩

#### 删除的文件

- `aliyun_tts.py`
- `aliyun_voice_clone.py`
- `aliyun_videoretalk.py`

#### 从 `utils.py` 中删除的函数和逻辑

- `get_aliyun_api_key()` — 仅阿里云模块使用
- `get_secret_from_env()` — 仅 `get_aliyun_api_key` 调用，且引用了 `winreg`（Windows 注册表读取）
- `DEFAULT_CONFIG` 中所有 `aliyun_*` 字段
- `validate_config()` 中所有 `aliyun_*` 校验逻辑
- `print_config()` 中所有 `aliyun_*` 打印逻辑

#### 精简后的 `config.json` 字段

```json
{
  "video_path": "source-videos/input.mp4",
  "output_dir": "outputs/run",
  "keywords": ["限时", "优惠", "秒杀"],
  "clip_window_sec": 8,
  "max_clip_count": 10,
  "enable_background_replace": true,
  "background_image_path": "assets/backgrounds/background_1080x1920.png",
  "rvm_model_path": "models/rvm_mobilenetv3.pth",
  "rvm_variant": "mobilenetv3",
  "rvm_downsample_ratio": 0.375,
  "keep_artifacts": true
}
```

#### 保留的核心模块

- `transcribe.py`：抽音频 + Whisper 转写（统一 `ffmpeg_bin` 解析入口）
- `segment.py`：关键词匹配和排序（不做修改）
- `cutter.py`：原视频裁切 + 可选的 RVM 背景替换
- `rvm_background_replace.py`：RVM 抠像 + 背景合成
- `utils.py`：精简后的配置加载、校验、路径工具

### 2. 产品形态与架构

#### 技术栈

- GUI：`PySide6`
- 打包：`PyInstaller`（one-folder 模式）→ NSIS/Inno Setup 生成安装包
- 后台任务：`QThread` + `Signal` 承载所有重操作（Whisper 转写、ffmpeg 切割、RVM 渲染）

#### 新增模块

- `app.py`：桌面应用入口，负责 GUI 生命周期
- `pipeline.py`：任务编排模块，将转写 → 选片 → 裁切 → 换背景流程封装为可被 GUI 调用的服务接口，通过 Signal 回传进度、日志、结果和错误

#### 后台线程架构

```
┌─────────────────────────────────┐
│  Main Thread (GUI)              │
│  ┌───────────────────────────┐  │
│  │  PySide6 Window           │  │
│  │  - 表单参数               │  │
│  │  - 进度条 + 步骤状态      │  │
│  │  - 实时日志 QTextEdit     │  │
│  │  - 结果片段列表           │  │
│  └──────────┬────────────────┘  │
│             │ Signal/slot       │
│  ┌──────────▼────────────────┐  │
│  │  PipelineWorker(QThread)  │  │
│  │  - extract_audio          │  │
│  │  - transcribe (Whisper)   │  │
│  │  - extract_segments       │  │
│  │  - cut_video (ffmpeg)     │  │
│  │  - RVM render (per frame) │  │
│  └───────────────────────────┘  │
└─────────────────────────────────┘
```

- 所有耗时操作（ffmpeg 子进程、Whisper 推理、RVM 帧渲染）在 `PipelineWorker`（`QThread` 子类）中串行执行
- Worker 通过 `pyqtSignal` 向主线程发送三类事件：
  - `step_changed(str)` — 当前步骤名称
  - `log_message(str)` — 实时日志行
  - `progress_updated(int, int)` — 当前进度 / 总进度（尽可能时）
  - `task_finished(dict)` — 任务完成，携带结果列表
  - `task_failed(str)` — 任务失败，携带错误信息
- Whisper 无内部进度回调，步骤期间显示"正在转写语音…"并保持 UI 响应
- RVM 渲染按帧循环，每 N 帧（如 30 帧）通过 Signal 更新一次进度
- 取消功能：Worker 内部持有一个 `threading.Event`，主线程调用 `worker.request_cancel()` 设置该 Event，Worker 在各步骤之间检查并安全退出

#### 打包方案：PyInstaller（仅 GPU/CUDA）

- 冻结环境使用 **CUDA torch wheel**（`torch==2.x.x+cu121`）
- `.spec` 文件关键配置：

```python
# 隐藏导入（PyInstaller 无法自动发现的模块）
hiddenimports=[
    'model',                    # RVM 子模块
    'background_replace',      # RVM 子模块
    'whisper',                 # openai-whisper
    'whisper.tokenizer',
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtWidgets',
]

# 数据文件（非 Python 文件，需随包分发）
datas=[
    ('third_party/RVM/', 'third_party/RVM/'),          # RVM 子模块代码
    ('models/rvm_mobilenetv3.pth', 'models/'),          # RVM 模型权重
    ('assets/backgrounds/', 'assets/backgrounds/'),     # 默认背景图
    ('.cache/whisper/', '.cache/whisper/'),             # Whisper medium 模型
]
```

- 运行时路径解析统一封装为一个函数：

```python
def get_resource_path(relative_path: str) -> str:
    """兼容开发态和 PyInstaller 打包态的资源路径解析。"""
    base = getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)
    return str(Path(base) / relative_path)
```

- 所有文件读取（模型权重、背景图、RVM 子模块 import）都走此函数
- `requirements.txt` 新增 `PySide6` 和 `pyinstaller`

### 3. GUI 范围

#### 主界面（默认可见）

| 控件 | 说明 |
|------|------|
| 输入视频 | 文件选择器，支持 mp4/mov/avi |
| 关键词 | 文本框，逗号或换行分隔 |
| 背景图片 | 文件选择器，默认使用内置 1080x1920 背景图 |
| 输出目录 | 目录选择器，默认 `outputs/<任务时间戳>/` |
| 片段窗口时长 | 数值输入，默认 8 秒 |
| 最大片段数 | 数值输入，默认 10 |
| 开始处理按钮 | 点击后触发后台 Worker |

#### 高级设置（折叠面板）

| 控件 | 说明 |
|------|------|
| 启用背景替换 | Checkbox，默认开启 |
| rvm_downsample_ratio | 滑块 0.1-1.0，默认 0.375 |
| 保留中间产物 | Checkbox，默认开启 |

#### 结果区

| 区域 | 说明 |
|------|------|
| 当前步骤 | 显示"正在提取音频…"/"正在转写语音…"/"正在切片…"等 |
| 进度条 | indeterminate（Whisper 阶段）/ determinate（RVM 阶段） |
| 实时日志 | 只读文本框，自动滚动到底部 |
| 片段预览列表 | **在转写和关键词匹配完成后显示**：序号、命中关键词、得分、时间段。用户确认后进入切片阶段；或者自动跳过直接进入切片 |
| 输出入口 | "打开输出目录"按钮 |
| 最终结果列表 | 切片完成后展示：clip_000.mp4、clip_001.mp4 等 |

#### v1 不做

- 多视频批处理
- 时间轴编辑、手工裁点
- 音视频预览器、内置播放器
- 云端能力入口
- 模型/性能档位切换
- 自动更新检测

### 4. 配置、资源与运行时

#### 用户配置持久化

- 使用 `QSettings` 存储上次使用的参数值（`video_path`、`output_dir`、`keywords` 等），下次启动时自动填充
- 存储位置：Windows 注册表或 `%APPDATA%/VideoClipping/VideoClipping.ini`（QSettings 默认行为）

#### 任务输出目录结构

```
outputs/20260518_143052/
├── clip_000.mp4              # 最终切片（带背景替换）
├── clip_001.mp4
├── _artifacts/
│   ├── transcript.json       # 转写结果
│   ├── segments.json         # 关键词匹配和排序结果
│   ├── temp_clips/           # 原始裁切片段（未换背景）
│   │   ├── clip_000_raw.mp4
│   │   └── clip_001_raw.mp4
│   └── task.log              # 任务日志
```

#### 内置资源清单

| 资源 | 路径（打包后） | 来源 |
|------|---------------|------|
| ffmpeg | `sys._MEIPASS/ffmpeg.exe` 或通过 `imageio-ffmpeg` 调用 | imageio-ffmpeg 自带或手动内置 |
| RVM 代码 | `sys._MEIPASS/third_party/RVM/` | git submodule |
| RVM 模型 | `sys._MEIPASS/models/rvm_mobilenetv3.pth` | 手动下载（RVM 官方 release） |
| 默认背景图 | `sys._MEIPASS/assets/backgrounds/background_1080x1920.png` | 内置 1080x1920 竖屏默认图 |
| Whisper medium | `sys._MEIPASS/.cache/whisper/` | 手动下载后置入源码树 |

#### 背景图处理

- 输出目标为手机竖屏短视频（1080x1920）
- 默认背景图为 1080x1920 PNG
- RVM 背景替换要求背景图与视频分辨率完全一致，因此在 `RVMBackgroundReplacer` 初始化时自动检测：如果背景图尺寸与视频分辨率不匹配，**自动缩放/居中裁剪背景图到目标分辨率**（Pillow 已有依赖，无需额外引入）
- 用户上传背景图的维度不做强制限制，内部自动处理

### 5. Whisper 的保留方式

- 使用 `medium` 模型，模型文件内置到安装包（`sys._MEIPASS/.cache/whisper/`）
- `transcribe.py` 中 `load_model` 的 `download_root` 参数指向 `get_resource_path('.cache/whisper/')`，首次运行时 Whisper 检查本地缓存目录中已有模型文件，不再触发下载
- 如果因文件缺失触发下载，Worker 捕获网络错误并通过 Signal 报告给 GUI，在日志中提示缺失的模型文件路径
- 仅 GPU模式（`device="cuda"`），`fp16=True`

### 6. ffmpeg 路径统一

当前代码有三处独立的 `resolve_ffmpeg_bin()`：`transcribe.py`、`cutter.py`，以及 RVM 子模块 `background_replace.py`。

**方案**：在 `utils.py` 中新增统一的 `get_ffmpeg_bin()` 函数，三个模块统一调用此函数。

```python
def get_ffmpeg_bin() -> str:
    """返回 ffmpeg 可执行文件路径，兼容开发态和 PyInstaller 打包态。"""
    # 1. 环境变量覆盖
    env_bin = os.environ.get('FFMPEG_BIN', '').strip()
    if env_bin:
        return env_bin
    # 2. 打包态：sys._MEIPASS 中内置的 ffmpeg
    bundled = Path(get_resource_path('ffmpeg.exe'))
    if bundled.exists():
        return str(bundled)
    # 3. 开发态：imageio-ffmpeg 自带
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass
    # 4. 系统 PATH
    return 'ffmpeg'
```

同理提供 `get_ffprobe_bin()`。

---

## Public Interfaces / User-Facing Changes

- 不再保留任何阿里云相关用户接口、配置项、输出文件和文档。
- 新增桌面应用启动入口 `app.py`，用户双击启动后使用 GUI 完成全流程。
- 对最终用户暴露的配置固定为 9 个本地处理项，不提供云端扩展项。
- 最终交付物为一个 Windows 安装包（.exe），用户安装后即可使用，无需安装 Python、ffmpeg 或手动下载模型。

---

## Test Plan

### 功能流程

- [ ] 上传视频、输入关键词、上传背景图后可完整生成换背景切片
- [ ] 关闭背景替换时，可正常输出原视频切片
- [ ] 命中多个关键词时，按排序逻辑输出最多 `max_clip_count` 个片段
- [ ] 片段预览列表在开始处理前展示命中结果（关键词、得分、时间段）
- [ ] 不同分辨率源视频（横屏 1920x1080、竖屏 1080x1920、4K）均可正确处理
- [ ] 不同编码格式（H.264 MP4、H.265 MP4、MOV）均可正常读取

### 参数与错误

- [ ] 视频不存在时，界面报错明确
- [ ] 背景图不存在时，界面报错明确
- [ ] 输出目录不可写时，界面报错明确
- [ ] 关键词为空时，开始按钮不可点击
- [ ] 背景图尺寸不匹配时，自动缩放而非报错

### 代码清理回归

- [ ] 仓库内不存在 `aliyun_tts.py`、`aliyun_voice_clone.py`、`aliyun_videoretalk.py`
- [ ] `utils.py` 中不存在 `get_aliyun_api_key`、`get_secret_from_env`
- [ ] `utils.py` 的 `DEFAULT_CONFIG`、`validate_config`、`print_config` 不含 `aliyun_*` 字段
- [ ] `config.example.json` 不含 `aliyun_*` 字段
- [ ] `README.md` 不包含阿里云相关说明
- [ ] 删除云端能力后，本地切片换背景链路独立可运行

### 打包验证

- [ ] 在未安装 Python 和 ffmpeg 的 Windows 10/11 环境中可安装并启动
- [ ] 安装后 `torch.cuda.is_available()` 返回 `True`（前提：目标机器有 NVIDIA GPU 和 CUDA 12.x）
- [ ] 安装后可完成一次完整的短视频处理任务（上传视频 → 切片 → 换背景）
- [ ] 打包后的 `.exe` 不依赖源码目录中的任何文件

### 性能与稳定性

- [ ] 后台线程执行时，GUI 保持响应（不冻结）
- [ ] 日志和步骤状态持续刷新
- [ ] 任务可被取消（点击取消按钮后 Worker 安全退出）
- [ ] 任务失败时，已产生的中间文件和日志保留
- [ ] 连续处理 2 个任务不出现内存泄漏（torch CUDA 显存正确释放）

---

## Assumptions

- 首发平台仅 `Windows 10/11 64-bit`。
- 交付物是 `安装包`（NSIS 或 Inno Setup）。
- 一次只处理 `单视频单任务`。
- GUI 采用 `PySide6`。
- Whisper 在 v1 保留，原因是关键词自动切片依赖语音转文字。
- Whisper 模型固定 `medium`，不在 v1 做模型切换和性能档位选择。
- **仅 GPU（CUDA）模式**，不做 CPU 推理支持。
- 目标输出为 1080x1920 手机竖屏短视频，背景图自动缩放匹配视频分辨率。
- ffmpeg 优先通过 `imageio-ffmpeg` 调用，打包时再根据性能测试决定是否内置独立 ffmpeg 二进制。
- 资源随安装包内置，不要求用户安装 Python、CUDA toolkit、ffmpeg 或手动下载模型。
- 内部测试包，不考虑代码签名和授权合规。
