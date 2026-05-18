import json
import os
import sys
from pathlib import Path


DEFAULT_CONFIG = {
    "video_path": "source-videos/input.mp4",
    "output_dir": "outputs/run",
    "keywords": ["限时", "优惠", "秒杀"],
    "clip_window_sec": 8,
    "max_clip_count": 10,
    "enable_background_replace": False,
    "background_image_path": "assets/backgrounds/background_1080x1920.png",
    "rvm_model_path": "models/rvm_mobilenetv3.pth",
    "rvm_variant": "mobilenetv3",
    "rvm_downsample_ratio": 0.375,
    "keep_artifacts": True,
}


def load_config(config_path: str = "config.json") -> dict:
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("r", encoding="utf-8") as file:
        raw_config = json.load(file)

    config = {**DEFAULT_CONFIG, **raw_config}
    validate_config(config)
    return config


def validate_config(config: dict) -> None:
    video_path = str(config["video_path"]).strip()
    output_dir = str(config["output_dir"]).strip()
    keywords = config["keywords"]
    clip_window_sec = config["clip_window_sec"]
    max_clip_count = config["max_clip_count"]
    enable_background_replace = config["enable_background_replace"]
    background_image_path = str(config["background_image_path"]).strip()
    rvm_model_path = str(config["rvm_model_path"]).strip()
    rvm_variant = str(config["rvm_variant"]).strip()
    rvm_downsample_ratio = config["rvm_downsample_ratio"]
    keep_artifacts = config["keep_artifacts"]

    if not video_path:
        raise ValueError("`video_path` cannot be empty.")
    if not output_dir:
        raise ValueError("`output_dir` cannot be empty.")
    if not isinstance(keywords, list) or not keywords:
        raise ValueError("`keywords` must be a non-empty list.")
    if not all(isinstance(item, str) and item.strip() for item in keywords):
        raise ValueError("`keywords` must contain non-empty strings only.")
    if not isinstance(clip_window_sec, (int, float)) or clip_window_sec < 0:
        raise ValueError("`clip_window_sec` must be a number >= 0.")
    if not isinstance(max_clip_count, int) or max_clip_count <= 0:
        raise ValueError("`max_clip_count` must be an integer > 0.")
    if not isinstance(enable_background_replace, bool):
        raise ValueError("`enable_background_replace` must be a boolean.")
    if not background_image_path:
        raise ValueError("`background_image_path` cannot be empty.")
    if not rvm_model_path:
        raise ValueError("`rvm_model_path` cannot be empty.")
    if rvm_variant not in {"mobilenetv3", "resnet50"}:
        raise ValueError("`rvm_variant` must be `mobilenetv3` or `resnet50`.")
    if not isinstance(rvm_downsample_ratio, (int, float)) or not (0 < rvm_downsample_ratio <= 1):
        raise ValueError("`rvm_downsample_ratio` must be a number in (0, 1].")
    if not isinstance(keep_artifacts, bool):
        raise ValueError("`keep_artifacts` must be a boolean.")


def ensure_parent_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def write_json(path: str, data: object) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def read_json(path: str) -> object:
    with Path(path).open("r", encoding="utf-8") as file:
        return json.load(file)


def print_config(config: dict) -> None:
    print("Current config:")
    print(f"  video_path: {config['video_path']}")
    print(f"  output_dir: {config['output_dir']}")
    print(f"  keywords: {', '.join(config['keywords'])}")
    print(f"  clip_window_sec: {config['clip_window_sec']}")
    print(f"  max_clip_count: {config['max_clip_count']}")
    print(f"  enable_background_replace: {config['enable_background_replace']}")
    print(f"  background_image_path: {config['background_image_path']}")
    print(f"  rvm_model_path: {config['rvm_model_path']}")
    print(f"  rvm_variant: {config['rvm_variant']}")
    print(f"  rvm_downsample_ratio: {config['rvm_downsample_ratio']}")
    print(f"  keep_artifacts: {config['keep_artifacts']}")


def get_run_artifact_paths(config: dict) -> dict:
    output_dir = Path(config["output_dir"])
    artifact_dir = output_dir / "_artifacts"
    paths = {
        "artifact_dir": str(artifact_dir),
        "temp_audio_path": str(artifact_dir / "_temp_audio.wav"),
        "transcript_path": str(artifact_dir / "transcript.json"),
        "segments_path": str(artifact_dir / "segments.json"),
        "temp_clips_dir": str(artifact_dir / "temp_clips"),
    }
    if config.get("keep_artifacts", True):
        return paths
    return paths


def get_resource_path(relative_path: str) -> str:
    """Return absolute path for a resource, compatible with dev and PyInstaller frozen builds."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent
    return str(base / relative_path)


def get_ffmpeg_bin() -> str:
    """Return ffmpeg executable path, compatible with dev and PyInstaller frozen builds."""
    env_bin = os.environ.get("FFMPEG_BIN", "").strip()
    if env_bin:
        return env_bin

    bundled = Path(get_resource_path("ffmpeg.exe"))
    if bundled.exists():
        return str(bundled)

    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass

    return "ffmpeg"


def get_ffprobe_bin() -> str:
    """Return ffprobe executable path, compatible with dev and frozen builds."""
    env_bin = os.environ.get("FFPROBE_BIN", "").strip()
    if env_bin:
        return env_bin

    bundled = Path(get_resource_path("ffprobe.exe"))
    if bundled.exists():
        return str(bundled)

    ffmpeg = get_ffmpeg_bin()
    ffprobe_candidate = ffmpeg.replace("ffmpeg", "ffprobe")
    if Path(ffprobe_candidate).exists():
        return ffprobe_candidate

    # Try from imageio-ffmpeg sibling directory
    ffmpeg_path = Path(ffmpeg)
    sibling = ffmpeg_path.parent / "ffprobe.exe"
    if sibling.exists():
        return str(sibling)

    return "ffprobe"
