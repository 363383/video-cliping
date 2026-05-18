import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter

from utils import get_ffmpeg_bin, get_ffprobe_bin, get_resource_path


RVM_BACKGROUND_BLUR_RADIUS = 2.0
ALPHA_BIN_THRESHOLD = 0.5
ALPHA_HOLE_FILL_KERNEL = 9
ALPHA_HOLE_MIN_VALUE = 0.7
ALPHA_EDGE_BIAS = 0.08


RVM_ROOT = Path(get_resource_path("third_party/RVM"))
if str(RVM_ROOT) not in sys.path:
    sys.path.insert(0, str(RVM_ROOT))

from model import MattingNetwork  # noqa: E402


def probe_video(ffprobe_bin: str, video_path: str) -> dict:
    """Get video metadata (width, height, fps) using ffprobe."""
    result = subprocess.run(
        [
            ffprobe_bin,
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate",
            "-of", "json",
            video_path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(result.stdout)
    stream = info.get("streams", [{}])[0]
    width = int(stream.get("width", 0))
    height = int(stream.get("height", 0))
    fps_str = stream.get("r_frame_rate", "30/1")
    num, den = fps_str.split("/")
    fps = float(num) / float(den) if float(den) > 0 else 30.0
    return {"width": width, "height": height, "fps": fps}


class RVMBackgroundReplacer:
    def __init__(self, config: dict):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.ffmpeg_bin = get_ffmpeg_bin()
        self.ffprobe_bin = get_ffprobe_bin()
        self.variant = config["rvm_variant"]
        self.downsample_ratio = float(config["rvm_downsample_ratio"])
        self.model = load_rvm_model(
            model_path=get_resource_path(config["rvm_model_path"]),
            variant=self.variant,
            device=self.device,
        )
        self.background_path = Path(get_resource_path(config["background_image_path"]))
        if not self.background_path.exists():
            raise FileNotFoundError(
                f"Background image not found: {self.background_path}"
            )
        self._background_cache: dict[tuple[int, int], np.ndarray] = {}

    def render(self, input_clip_path: str, output_clip_path: str) -> None:
        clip_info = probe_video(self.ffprobe_bin, input_clip_path)
        width = clip_info["width"]
        height = clip_info["height"]
        fps = clip_info["fps"]
        background = self._get_background(width, height)

        frame_size = width * height * 3
        read_command = [
            self.ffmpeg_bin,
            "-v",
            "error",
            "-i",
            input_clip_path,
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-an",
            "-",
        ]
        write_command = [
            self.ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{width}x{height}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-i",
            input_clip_path,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0?",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            output_clip_path,
        ]

        reader = subprocess.Popen(
            read_command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        writer = subprocess.Popen(
            write_command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        reader_stderr = b""
        writer_stderr = b""
        rec = [None] * 4

        try:
            while True:
                chunk = reader.stdout.read(frame_size)
                if not chunk:
                    break
                if len(chunk) != frame_size:
                    raise RuntimeError("Unexpected raw frame size while rendering clip.")

                frame = np.frombuffer(chunk, np.uint8).reshape((height, width, 3)).copy()
                composite, rec = render_rvm_frame(
                    model=self.model,
                    frame=frame,
                    background=background,
                    rec=rec,
                    device=self.device,
                    downsample_ratio=self.downsample_ratio,
                )
                writer.stdin.write(composite.tobytes())

            writer.stdin.close()
            if reader.stderr:
                reader_stderr = reader.stderr.read()
            if writer.stderr:
                writer_stderr = writer.stderr.read()
            reader.wait()
            writer.wait()
        finally:
            if reader.stdout:
                reader.stdout.close()
            if reader.stderr:
                reader.stderr.close()
            if writer.stdout:
                writer.stdout.close()
            if writer.stderr:
                writer.stderr.close()

        if reader.returncode != 0:
            raise RuntimeError(
                f"ffmpeg frame decode failed: {reader_stderr.decode('utf-8', errors='ignore')}"
            )
        if writer.returncode != 0:
            raise RuntimeError(
                f"ffmpeg render encode failed: {writer_stderr.decode('utf-8', errors='ignore')}"
            )

    def _get_background(self, width: int, height: int) -> np.ndarray:
        cache_key = (width, height)
        if cache_key in self._background_cache:
            return self._background_cache[cache_key]

        with Image.open(self.background_path) as image:
            rgb_image = image.convert("RGB")
            if rgb_image.size != (width, height):
                # Auto-resize background to match clip resolution
                rgb_image = rgb_image.resize((width, height), Image.LANCZOS)
            softened = rgb_image.filter(ImageFilter.GaussianBlur(RVM_BACKGROUND_BLUR_RADIUS))
            background = np.array(softened, dtype=np.uint8)

        self._background_cache[cache_key] = background
        return background


def load_rvm_model(model_path: str, variant: str, device: str):
    path = Path(model_path)
    if not path.exists():
        raise FileNotFoundError(f"RVM model not found: {path}")

    model = MattingNetwork(variant).eval().to(device)
    state_dict = torch.load(path, map_location=device)
    model.load_state_dict(state_dict)
    return model


def render_rvm_frame(
    model,
    frame: np.ndarray,
    background: np.ndarray,
    rec: list,
    device: str,
    downsample_ratio: float,
) -> tuple[np.ndarray, list]:
    src = torch.from_numpy(frame).permute(2, 0, 1).float().div(255.0)
    src = src.unsqueeze(0).unsqueeze(0).to(device)

    with torch.no_grad():
        fgr, pha, *next_rec = model(src, *rec, downsample_ratio=downsample_ratio)

    fgr_np = (
        fgr[0, 0].detach().clamp(0.0, 1.0).cpu().permute(1, 2, 0).numpy().astype(np.float32)
    )
    pha_np = pha[0, 0, 0].detach().clamp(0.0, 1.0).cpu().numpy().astype(np.float32)
    pha_np = postprocess_rvm_alpha(pha_np)

    alpha = np.expand_dims(pha_np, axis=-1)
    background_f = background.astype(np.float32) / 255.0
    composed = fgr_np * alpha + background_f * (1.0 - alpha)
    composed = np.clip(composed * 255.0, 0, 255).astype(np.uint8)

    return composed, next_rec


def postprocess_rvm_alpha(alpha: np.ndarray) -> np.ndarray:
    alpha_tensor = torch.from_numpy(alpha.copy()).float().unsqueeze(0).unsqueeze(0)
    binary = (alpha_tensor >= ALPHA_BIN_THRESHOLD).float()

    closed = erode_mask(
        dilate_mask(binary, ALPHA_HOLE_FILL_KERNEL), ALPHA_HOLE_FILL_KERNEL
    )
    hole_mask = (closed > 0.5) & (binary < 0.5)

    alpha_tensor = torch.where(
        hole_mask,
        torch.maximum(alpha_tensor, torch.full_like(alpha_tensor, ALPHA_HOLE_MIN_VALUE)),
        alpha_tensor,
    )

    edge_mask = ((alpha_tensor > 0.0) & (alpha_tensor < 1.0)).float()
    alpha_tensor = alpha_tensor + edge_mask * ALPHA_EDGE_BIAS * (1.0 - alpha_tensor)
    alpha_tensor = alpha_tensor.clamp(0.0, 1.0)
    return alpha_tensor.squeeze().cpu().numpy().astype(np.float32)


def dilate_mask(mask: torch.Tensor, kernel_size: int) -> torch.Tensor:
    return F.max_pool2d(mask, kernel_size=kernel_size, stride=1, padding=kernel_size // 2)


def erode_mask(mask: torch.Tensor, kernel_size: int) -> torch.Tensor:
    return -F.max_pool2d(-mask, kernel_size=kernel_size, stride=1, padding=kernel_size // 2)
