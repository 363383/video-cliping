# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path

block_cipher = None

# --- paths ----------------------------------------------------------------
ROOT = Path(__file__).resolve().parent

# --- collect hidden imports -----------------------------------------------
# RVM submodule code (sys.path.insert at runtime)
hiddenimports = [
    "model",               # RVM MattingNetwork
    "whisper",             # openai-whisper
    "whisper.tokenizer",
    "whisper.audio",
    "whisper.decoding",
    "whisper.model",
    "whisper.transcribe",
]

# --- collect data files ---------------------------------------------------
datas = [
    # RVM submodule code
    (str(ROOT / "third_party" / "RVM" / "model"), str(ROOT / "third_party" / "RVM" / "model")),
    # RVM model weight
    (str(ROOT / "models" / "rvm_mobilenetv3.pth"), "models"),
    # Default background images
    (str(ROOT / "assets" / "backgrounds" / "background_1080x1920.png"), str("assets" / "backgrounds")),
    # Whisper medium model (pre-downloaded to .cache/whisper/)
    (str(ROOT / ".cache" / "whisper" / "medium.pt"), str(".cache" / "whisper")),
]

# --- collect binaries for torch CUDA --------------------------------------
binaries = []

a = Analysis(
    ["app.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VideoClipping",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # no console window for packaged app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

# Create one-folder bundle
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="VideoClipping",
)
