import os
import subprocess
import wave
from pathlib import Path

import numpy as np
import torch
import whisper

try:
    import imageio_ffmpeg
except ImportError:
    imageio_ffmpeg = None


MODEL_NAME = "medium"
SAMPLE_RATE = 16000
LANGUAGE = "zh"
WHISPER_CACHE_DIR = Path(".cache") / "whisper"


def transcribe_video(audio_path: str) -> list[dict]:
    path = Path(audio_path)
    if not path.exists():
        raise FileNotFoundError(f"Audio file not found: {path}")

    device = get_whisper_device()
    WHISPER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    model = whisper.load_model(
        MODEL_NAME,
        device=device,
        download_root=str(WHISPER_CACHE_DIR),
    )
    audio = load_wav_audio(path)
    result = model.transcribe(audio, fp16=device == "cuda", language=LANGUAGE)

    segments = []
    for segment in result.get("segments", []):
        text = segment.get("text", "").strip()
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", 0.0))

        if not text or start >= end:
            continue

        segments.append(
            {
                "start": start,
                "end": end,
                "text": text,
            }
        )

    return segments


def extract_audio(video_path: str, audio_path: str, sample_rate: int = SAMPLE_RATE) -> None:
    source = Path(video_path)
    if not source.exists():
        raise FileNotFoundError(f"Video file not found: {source}")

    target = Path(audio_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg_bin = resolve_ffmpeg_bin()
    command = [
        ffmpeg_bin,
        "-y",
        "-nostdin",
        "-threads",
        "0",
        "-i",
        str(source),
        "-vn",
        "-f",
        "wav",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        str(target),
    ]

    try:
        subprocess.run(
            command,
            check=True,
            capture_output=True,
        ).stdout
    except FileNotFoundError as exc:
        raise RuntimeError("ffmpeg not found. Install ffmpeg and retry.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.decode("utf-8", errors="ignore")
        raise RuntimeError(f"Failed to load audio: {stderr}") from exc


def resolve_ffmpeg_bin() -> str:
    ffmpeg_bin = os.environ.get("FFMPEG_BIN", "").strip()
    if ffmpeg_bin:
        return ffmpeg_bin

    if imageio_ffmpeg is not None:
        return imageio_ffmpeg.get_ffmpeg_exe()

    return "ffmpeg"


def load_wav_audio(audio_path: Path) -> np.ndarray:
    with wave.open(str(audio_path), "rb") as wav_file:
        sample_width = wav_file.getsampwidth()
        channels = wav_file.getnchannels()
        if sample_width != 2:
            raise RuntimeError(f"Unsupported WAV sample width: {sample_width}")
        if channels != 1:
            raise RuntimeError(f"Expected mono WAV audio, got {channels} channels")

        frames = wav_file.readframes(wav_file.getnframes())

    return np.frombuffer(frames, np.int16).astype(np.float32) / 32768.0


def get_whisper_device() -> str:
    return "cuda" if torch.cuda.is_available() else "cpu"


def get_runtime_info() -> dict:
    return {
        "model_name": MODEL_NAME,
        "language": LANGUAGE,
        "torch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_version": torch.version.cuda,
        "device": get_whisper_device(),
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    }
