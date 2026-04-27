import json
import os
from pathlib import Path


DEFAULT_CONFIG = {
    "video_path": "source-videos/input.mp4",
    "output_dir": "outputs/run",
    "keywords": ["限时", "优惠", "秒杀", "库存", "赠品"],
    "clip_window_sec": 8,
    "max_clip_count": 10,
    "enable_background_replace": False,
    "background_image_path": "assets/backgrounds/background.png",
    "rvm_model_path": "models/rvm_mobilenetv3.pth",
    "rvm_variant": "mobilenetv3",
    "rvm_downsample_ratio": 0.375,
    "aliyun_tts_text": "",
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
    "aliyun_clone_enable_preprocess": False,
    "aliyun_clone_max_prompt_audio_length": 20.0,
    "aliyun_clone_output_path": "outputs/tts/voice_clone.json",
    "aliyun_videoretalk_video_path": "outputs/run/clip_000.mp4",
    "aliyun_videoretalk_audio_path": "outputs/tts/tts_output.wav",
    "aliyun_videoretalk_output_video_path": "outputs/run/clip_000_videoretalk.mp4",
    "aliyun_videoretalk_output_json_path": "outputs/run/_artifacts/clip_000_videoretalk.json",
    "aliyun_videoretalk_video_extension": False,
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

    aliyun_tts_text = str(config["aliyun_tts_text"]).strip()
    aliyun_tts_model = str(config["aliyun_tts_model"]).strip()
    aliyun_tts_voice = str(config["aliyun_tts_voice"]).strip()
    aliyun_tts_format = str(config["aliyun_tts_format"]).strip()
    aliyun_tts_sample_rate = config["aliyun_tts_sample_rate"]
    aliyun_tts_output_path = str(config["aliyun_tts_output_path"]).strip()
    aliyun_tts_api_key = str(config["aliyun_tts_api_key"]).strip()
    aliyun_tts_api_key_env = str(config["aliyun_tts_api_key_env"]).strip()

    aliyun_clone_target_model = str(config["aliyun_clone_target_model"]).strip()
    aliyun_clone_prefix = str(config["aliyun_clone_prefix"]).strip()
    aliyun_clone_language_hint = str(config["aliyun_clone_language_hint"]).strip()
    aliyun_clone_enable_preprocess = config["aliyun_clone_enable_preprocess"]
    aliyun_clone_max_prompt_audio_length = config["aliyun_clone_max_prompt_audio_length"]
    aliyun_clone_output_path = str(config["aliyun_clone_output_path"]).strip()

    aliyun_videoretalk_video_path = str(config["aliyun_videoretalk_video_path"]).strip()
    aliyun_videoretalk_audio_path = str(config["aliyun_videoretalk_audio_path"]).strip()
    aliyun_videoretalk_output_video_path = str(config["aliyun_videoretalk_output_video_path"]).strip()
    aliyun_videoretalk_output_json_path = str(config["aliyun_videoretalk_output_json_path"]).strip()
    aliyun_videoretalk_video_extension = config["aliyun_videoretalk_video_extension"]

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

    if not isinstance(aliyun_tts_text, str):
        raise ValueError("`aliyun_tts_text` must be a string.")
    if not aliyun_tts_model:
        raise ValueError("`aliyun_tts_model` cannot be empty.")
    if not aliyun_tts_voice:
        raise ValueError("`aliyun_tts_voice` cannot be empty.")
    if aliyun_tts_format not in {"mp3", "pcm", "wav", "opus"}:
        raise ValueError("`aliyun_tts_format` must be one of `mp3`, `pcm`, `wav`, `opus`.")
    if not isinstance(aliyun_tts_sample_rate, int) or aliyun_tts_sample_rate <= 0:
        raise ValueError("`aliyun_tts_sample_rate` must be a positive integer.")
    if not aliyun_tts_output_path:
        raise ValueError("`aliyun_tts_output_path` cannot be empty.")
    if not aliyun_tts_api_key and not aliyun_tts_api_key_env:
        raise ValueError("`aliyun_tts_api_key` and `aliyun_tts_api_key_env` cannot both be empty.")
    if aliyun_tts_api_key and not aliyun_tts_api_key.startswith("sk-"):
        raise ValueError("`aliyun_tts_api_key` must start with `sk-`.")
    if not aliyun_tts_api_key_env:
        raise ValueError("`aliyun_tts_api_key_env` cannot be empty.")

    if not aliyun_clone_target_model:
        raise ValueError("`aliyun_clone_target_model` cannot be empty.")
    if not aliyun_clone_prefix:
        raise ValueError("`aliyun_clone_prefix` cannot be empty.")
    if len(aliyun_clone_prefix) > 10 or not all(char.isalnum() or char == "_" for char in aliyun_clone_prefix):
        raise ValueError("`aliyun_clone_prefix` must be <= 10 chars and contain only letters, numbers, or underscores.")
    if not aliyun_clone_language_hint:
        raise ValueError("`aliyun_clone_language_hint` cannot be empty.")
    if not isinstance(aliyun_clone_enable_preprocess, bool):
        raise ValueError("`aliyun_clone_enable_preprocess` must be a boolean.")
    if not isinstance(aliyun_clone_max_prompt_audio_length, (int, float)) or not (3.0 <= aliyun_clone_max_prompt_audio_length <= 30.0):
        raise ValueError("`aliyun_clone_max_prompt_audio_length` must be a number in [3.0, 30.0].")
    if not aliyun_clone_output_path:
        raise ValueError("`aliyun_clone_output_path` cannot be empty.")

    if not aliyun_videoretalk_video_path:
        raise ValueError("`aliyun_videoretalk_video_path` cannot be empty.")
    if not aliyun_videoretalk_audio_path:
        raise ValueError("`aliyun_videoretalk_audio_path` cannot be empty.")
    if not aliyun_videoretalk_output_video_path:
        raise ValueError("`aliyun_videoretalk_output_video_path` cannot be empty.")
    if not aliyun_videoretalk_output_json_path:
        raise ValueError("`aliyun_videoretalk_output_json_path` cannot be empty.")
    if not isinstance(aliyun_videoretalk_video_extension, bool):
        raise ValueError("`aliyun_videoretalk_video_extension` must be a boolean.")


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
    print(f"  aliyun_tts_text: {'<configured>' if config['aliyun_tts_text'] else '<empty>'}")
    print(f"  aliyun_tts_model: {config['aliyun_tts_model']}")
    print(f"  aliyun_tts_voice: {config['aliyun_tts_voice']}")
    print(f"  aliyun_tts_format: {config['aliyun_tts_format']}")
    print(f"  aliyun_tts_sample_rate: {config['aliyun_tts_sample_rate']}")
    print(f"  aliyun_tts_output_path: {config['aliyun_tts_output_path']}")
    print(f"  aliyun_tts_api_key: {'<configured>' if config['aliyun_tts_api_key'] else '<empty>'}")
    print(f"  aliyun_tts_api_key_env: {config['aliyun_tts_api_key_env']}")
    print(f"  aliyun_clone_target_model: {config['aliyun_clone_target_model']}")
    print(f"  aliyun_clone_prefix: {config['aliyun_clone_prefix']}")
    print(f"  aliyun_clone_language_hint: {config['aliyun_clone_language_hint']}")
    print(f"  aliyun_clone_enable_preprocess: {config['aliyun_clone_enable_preprocess']}")
    print(f"  aliyun_clone_max_prompt_audio_length: {config['aliyun_clone_max_prompt_audio_length']}")
    print(f"  aliyun_clone_output_path: {config['aliyun_clone_output_path']}")
    print(f"  aliyun_videoretalk_video_path: {config['aliyun_videoretalk_video_path']}")
    print(f"  aliyun_videoretalk_audio_path: {config['aliyun_videoretalk_audio_path']}")
    print(f"  aliyun_videoretalk_output_video_path: {config['aliyun_videoretalk_output_video_path']}")
    print(f"  aliyun_videoretalk_output_json_path: {config['aliyun_videoretalk_output_json_path']}")
    print(f"  aliyun_videoretalk_video_extension: {config['aliyun_videoretalk_video_extension']}")


def get_run_artifact_paths(config: dict) -> dict:
    output_dir = Path(config["output_dir"])
    artifact_dir = output_dir / "_artifacts"
    return {
        "artifact_dir": str(artifact_dir),
        "temp_audio_path": str(artifact_dir / "_temp_audio.wav"),
        "transcript_path": str(artifact_dir / "transcript.json"),
        "segments_path": str(artifact_dir / "segments.json"),
        "temp_clips_dir": str(artifact_dir / "temp_clips"),
    }


def get_secret_from_env(var_name: str) -> str:
    value = os.getenv(var_name, "").strip()
    if value:
        return value

    if os.name != "nt":
        return ""

    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
            registry_value, _ = winreg.QueryValueEx(key, var_name)
            return str(registry_value).strip()
    except OSError:
        return ""


def get_aliyun_api_key(config: dict) -> str:
    direct_value = str(config.get("aliyun_tts_api_key", "")).strip()
    if direct_value:
        return direct_value
    return get_secret_from_env(str(config["aliyun_tts_api_key_env"]).strip())
