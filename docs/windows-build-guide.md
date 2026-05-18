# Windows 构建指南

克隆本项目并在 Windows 机器上构建安装包的全流程说明。

---

## 已完成的工作（不需要再处理）

以下内容在 dev 分支上已经完成，`git clone` + `git checkout dev` 后直接可用：

### 代码清理
- [x] 删除 `aliyun_tts.py`、`aliyun_voice_clone.py`、`aliyun_videoretalk.py`
- [x] `utils.py` 精简：移除所有 `aliyun_*` 字段、`get_aliyun_api_key()`、`get_secret_from_env()`
- [x] `config.json` / `config.example.json` 缩减为 11 个本地字段
- [x] `README.md` 更新为桌面版说明

### 基础设施
- [x] `get_resource_path()` — 兼容 dev/打包态的资源路径解析
- [x] `get_ffmpeg_bin()` / `get_ffprobe_bin()` — 统一 ffmpeg 路径
- [x] `probe_video()` — ffprobe 封装（不在 RVM 官方仓库，已本地实现）
- [x] RVM 背景图自动缩放匹配视频分辨率
- [x] Python 3.9 兼容（`from __future__ import annotations`）
- [x] `third_party/RVM` git submodule 已初始化

### GUI 应用
- [x] `app.py` — PySide6 主窗口：表单 + 高级设置（折叠面板） + 实时日志 + 片段预览列表 + 输出入口
- [x] `pipeline.py` — QThread Worker：提取音频 → Whisper 转写 → 关键词匹配 → 切片 + RVM
- [x] 进度/日志/错误通过 Signal 回传 GUI
- [x] 取消功能（`threading.Event`）
- [x] GPU 检测：启动时检查 `torch.cuda.is_available()`，无 GPU 则弹错退出
- [x] QSettings 持久化上次使用的参数

### 模型文件
- [x] `models/rvm_mobilenetv3.pth`（15 MB，从 GitHub Releases 下载）
- [x] `.cache/whisper/medium.pt`（1.4 GB，通过 whisper.load_model 下载）

### 打包配置
- [x] `video-clipping.spec` — PyInstaller 配置文件（hiddenimports + datas + COLLECT）

---

## 在 Windows 上的构建步骤

### 环境要求

| 项目 | 要求 |
|------|------|
| 操作系统 | Windows 10/11 64-bit |
| GPU | NVIDIA GPU，显存 ≥ 4 GB |
| CUDA | CUDA 12.x（与 torch CUDA wheel 版本匹配） |
| Python | 3.10 或 3.11（**不要用 3.9**，Whisper 的 typing 语法在新版要求 3.10+） |

### 第一步：克隆代码

```powershell
git clone <仓库地址> video-cliping
cd video-cliping
git checkout dev
git submodule update --init third_party/RVM
```

### 第二步：安装依赖

```powershell
pip install -r requirements.txt
```

`requirements.txt` 内容：
```
openai-whisper
imageio-ffmpeg
pillow
numpy
torch
torchvision
PySide6
```

> CUDA 版本：安装完 torch 后运行 `python -c "import torch; print(torch.cuda.is_available())"`，确认返回 `True`。如果是用 `pip install torch` 安装的 CPU 版，需要替换为 CUDA 版：
> ```powershell
> pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
> ```

### 第三步：验证 GUI 能正常启动

```powershell
python app.py
```

- 预期：窗口弹出，标题栏显示 GPU 型号
- 如果报 `ModuleNotFoundError: No module named 'model'`：检查 `third_party/RVM/model/` 目录是否存在（submodule 未正确初始化）
- 如果报错与 GPU 相关：确认 NVIDIA 驱动已安装、CUDA 版本匹配

### 第四步：下载模型（如果文件缺失）

两个模型默认已经在仓库 `.cache/whisper/` 和 `models/` 目录下（已 gitignore），如果 clone 后不存在：

```powershell
# Whisper medium 模型 (~1.4 GB)
python -c "import whisper; whisper.load_model('medium', download_root='.cache/whisper')"

# RVM 模型 (~15 MB)
curl -L -o models/rvm_mobilenetv3.pth `
  https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3.pth
```

### 第五步：PyInstaller 打包

```powershell
pip install pyinstaller
pyinstaller video-clipping.spec
```

构建产物在 `dist/VideoClipping/` 目录（one-folder 模式，约 4.8 GB）。

> **注意**：首次打包时 PyInstaller 可能需要下载 UPX（用于压缩），建议提前装好或接受自动下载。
>
> 打包常见问题：
> - 如果启动报 DLL 找不到（如 `cudart64_*.dll`）：将 CUDA 的 `bin` 目录加到 `PATH` 环境变量后重新打包
> - 如果运行时提示缺少某个 `.pyd`：检查 `.spec` 文件的 `hiddenimports` 列表中是否缺少该模块
> - 如果 RVM 报 `ModuleNotFoundError: No module named 'model'`：确认 `.spec` 的 `datas` 中正确包含了 `third_party/RVM/model` 目录

### 第六步：生成安装包（二选一）

#### 选项 A：NSIS（推荐，轻量）

1. 安装 [NSIS](https://nsis.sourceforge.io/Download)
2. 创建 `installer.nsi` 脚本，指向 `dist/VideoClipping/` 目录
3. 编译生成安装包 `.exe`

#### 选项 B：Inno Setup

1. 安装 [Inno Setup](https://jrsoftware.org/isinfo.php)
2. 新建脚本，选择 `dist/VideoClipping/` 作为源目录
3. 编译生成安装包 `.exe`

### 第七步：在干净的 Windows 机器上测试安装

- 找一台**没有安装 Python 和 ffmpeg** 的 Windows 机器
- 运行安装包，确认安装成功
- 运行程序，确认：
  - GPU 被正确识别
  - 上传一个视频 + 关键词后，能正常完成转写 → 切片 → 换背景全流程
  - 关闭背景替换后，能输出原始切片
  - 关键词为空时，开始按钮不可点击
  - 取消按钮能正常中断处理

---

## 项目文件结构

```
video-cliping/
├── app.py                        # 桌面应用入口
├── pipeline.py                   # QThread Worker 任务编排
├── main.py                       # CLI 命令行入口
├── utils.py                      # 工具函数（路径解析、配置加载）
├── cutter.py                     # 视频裁切
├── segment.py                    # 关键词匹配和排序
├── transcribe.py                 # 语音转文字（Whisper）
├── rvm_background_replace.py     # RVM 背景替换
├── video-clipping.spec           # PyInstaller 打包配置
├── config.json                   # 配置文件
├── config.example.json           # 配置模板
├── requirements.txt              # Python 依赖
├── README.md                     # 使用文档
├── models/
│   └── rvm_mobilenetv3.pth       # RVM 模型权重（gitignored，需手动下载）
├── .cache/whisper/
│   └── medium.pt                 # Whisper 模型（gitignored，需手动下载）
├── assets/backgrounds/
│   ├── background.png
│   ├── background_1080x1920.png  # 默认竖屏背景图
│   └── background_724x1280.png
├── third_party/RVM/              # git submodule
└── docs/
    └── windows-build-guide.md    # 本文件
```

---

## 常见问题

### PyInstaller 打包后启动报 `DLL load failed`

**原因**：CUDA 的 `cudart64_*.dll` 不在搜索路径中。

**解决**：将 `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.x\bin` 添加到系统 PATH 环境变量，然后重新执行 `pyinstaller video-clipping.spec`。

### 打包后 RVM 报 `ModuleNotFoundError: No module named 'model'`

**原因**：RVM 的 `third_party/RVM/model/` 目录通过 `sys.path.insert()` 动态导入，PyInstaller 静态分析无法发现。

**解决**：在 `.spec` 文件已配置了 `datas` 中的 RVM model 目录，并已添加 `hiddenimports=['model']`。如果仍然报错，检查打包后的 `dist/VideoClipping/_internal/third_party/RVM/model/` 目录是否存在。

### Whisper 转写极慢

**原因**：`get_whisper_device()` 返回了 `"cpu"` 而非 `"cuda"`。

**解决**：运行 `python -c "import torch; print(torch.cuda.is_available())"`，如果返回 `False`，说明 torch 安装的是 CPU 版或 CUDA 版本不匹配。参考第三步重新安装 CUDA 版 torch。

### 视频处理后没有背景替换

- 确认 GUI 中"Enable Background Replacement"已勾选
- 确认 `rvm_model_path` 指向存在的文件
- 确认 GPU 显存 ≥ 4 GB
