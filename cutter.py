from __future__ import annotations
from pathlib import Path

from utils import ensure_parent_dir, get_ffmpeg_bin


def cut_video(
    video_path: str, segments: list[dict], output_dir: str, config: dict | None = None
) -> None:
    ensure_parent_dir(output_dir)
    ffmpeg_bin = get_ffmpeg_bin()
    config = config or {}
    enable_background_replace = bool(config.get("enable_background_replace", False))
    temp_clips_dir = Path(output_dir) / "_artifacts" / "temp_clips"
    temp_clips_dir.mkdir(parents=True, exist_ok=True)
    renderer = None
    if enable_background_replace:
        from rvm_background_replace import RVMBackgroundReplacer

        renderer = RVMBackgroundReplacer(config)

    for index, segment in enumerate(segments):
        start = segment["start"]
        end = segment["end"]
        output_path = Path(output_dir) / f"clip_{index:03d}.mp4"
        temp_clip_path = temp_clips_dir / f"clip_{index:03d}_raw.mp4"

        command = [
            ffmpeg_bin,
            "-y",
            "-ss",
            str(start),
            "-to",
            str(end),
            "-i",
            video_path,
            "-c",
            "copy",
            str(temp_clip_path),
        ]

        try:
            import subprocess

            subprocess.run(command, check=True, capture_output=True, text=True)
        except FileNotFoundError as exc:
            raise RuntimeError("ffmpeg not found. Install ffmpeg and retry.") from exc
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"ffmpeg failed for segment {index} ({start}-{end}): {exc.stderr}"
            ) from exc

        if renderer is not None:
            renderer.render(str(temp_clip_path), str(output_path))
            print(f"Saved with background replace: {output_path}")
        else:
            if output_path.exists():
                output_path.unlink()
            temp_clip_path.replace(output_path)
            print(f"Saved: {output_path}")
