import argparse
import json
import mimetypes
import subprocess
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from transcribe import resolve_ffmpeg_bin
from utils import get_aliyun_api_key, load_config, write_json


UPLOAD_POLICY_URL = "https://dashscope.aliyuncs.com/api/v1/uploads"
VOICE_URL = "https://dashscope.aliyuncs.com/api/v1/services/audio/tts/customization"


def request_json(url: str, headers: dict[str, str], payload: dict | None = None, method: str = "POST") -> dict:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url=url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Aliyun request failed: HTTP {error.code}: {content}") from error
    except URLError as error:
        raise RuntimeError(f"Aliyun request failed: {error}") from error


def encode_multipart(fields: dict[str, str], file_path: str, file_field: str = "file") -> tuple[bytes, str]:
    boundary = f"----CodexBoundary{uuid.uuid4().hex}"
    lines: list[bytes] = []

    for key, value in fields.items():
        lines.extend(
            [
                f"--{boundary}\r\n".encode("utf-8"),
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"),
                f"{value}\r\n".encode("utf-8"),
            ]
        )

    filename = Path(file_path).name
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    file_bytes = Path(file_path).read_bytes()
    lines.extend(
        [
            f"--{boundary}\r\n".encode("utf-8"),
            (
                f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n"
            ).encode("utf-8"),
            file_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode("utf-8"),
        ]
    )
    return b"".join(lines), boundary


def get_upload_policy(api_key: str) -> dict:
    params = urlencode({"action": "getPolicy", "model": "voice-enrollment"})
    headers = {"Authorization": f"Bearer {api_key}"}
    return request_json(f"{UPLOAD_POLICY_URL}?{params}", headers, payload=None, method="GET")


def upload_temp_file(api_key: str, local_path: str) -> str:
    policy_response = get_upload_policy(api_key)
    data = policy_response.get("data", {})
    upload_host = data.get("upload_host", "").strip()
    upload_dir = data.get("upload_dir", "").strip()
    if not upload_host or not upload_dir:
        raise RuntimeError(f"Invalid upload policy response: {json.dumps(policy_response, ensure_ascii=False)}")

    object_key = f"{upload_dir.rstrip('/')}/{uuid.uuid4().hex}_{Path(local_path).name}"
    fields = {
        "OSSAccessKeyId": data["oss_access_key_id"],
        "Signature": data["signature"],
        "policy": data["policy"],
        "key": object_key,
        "x-oss-object-acl": data["x_oss_object_acl"],
        "x-oss-forbid-overwrite": data["x_oss_forbid_overwrite"],
        "success_action_status": "200",
    }

    body, boundary = encode_multipart(fields, local_path)
    request = Request(
        url=upload_host,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=120) as response:
            response.read()
    except HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Temp file upload failed: HTTP {error.code}: {content}") from error
    except URLError as error:
        raise RuntimeError(f"Temp file upload failed: {error}") from error

    return f"oss://{object_key}"


def extract_reference_audio(video_path: str, output_path: str, start: float = 0.0, duration: float = 20.0) -> str:
    source = Path(video_path)
    if not source.exists():
        raise FileNotFoundError(f"Video file not found: {source}")

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = resolve_ffmpeg_bin()
    command = [
        ffmpeg_bin,
        "-y",
        "-nostdin",
        "-threads",
        "0",
        "-ss",
        str(start),
        "-t",
        str(duration),
        "-i",
        str(source),
        "-vn",
        "-f",
        "wav",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(target),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True)
    except FileNotFoundError as error:
        raise RuntimeError("ffmpeg not found. Install ffmpeg and retry.") from error
    except subprocess.CalledProcessError as error:
        stderr = error.stderr.decode("utf-8", errors="ignore")
        raise RuntimeError(f"Failed to extract reference audio: {stderr}") from error
    return str(target)


def create_voice(
    audio_path: str | None = None,
    video_path: str | None = None,
    start: float = 0.0,
    duration: float | None = None,
    output_path: str | None = None,
    config_path: str = "config.json",
) -> dict:
    config = load_config(config_path)
    api_key = get_aliyun_api_key(config)
    if not api_key:
        raise RuntimeError(
            f"Missing API key. Configure `aliyun_tts_api_key` or set environment variable `{config['aliyun_tts_api_key_env']}`."
        )

    if not audio_path and not video_path:
        raise ValueError("Provide either `audio_path` or `video_path`.")

    temp_audio_path = None
    if video_path:
        clip_duration = duration or float(config["aliyun_clone_max_prompt_audio_length"])
        temp_audio_path = Path(config["output_dir"]) / "_artifacts" / "_clone_reference.wav"
        audio_path = extract_reference_audio(video_path, str(temp_audio_path), start, clip_duration)

    assert audio_path is not None
    uploaded_url = upload_temp_file(api_key, audio_path)

    payload = {
        "model": "voice-enrollment",
        "input": {
            "action": "create_voice",
            "target_model": config["aliyun_clone_target_model"],
            "prefix": config["aliyun_clone_prefix"],
            "url": uploaded_url,
            "language_hints": [config["aliyun_clone_language_hint"]],
            "enable_preprocess": config["aliyun_clone_enable_preprocess"],
            "max_prompt_audio_length": config["aliyun_clone_max_prompt_audio_length"],
        },
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-DashScope-OssResourceResolve": "enable",
    }
    result = request_json(VOICE_URL, headers, payload, method="POST")

    if temp_audio_path and temp_audio_path.exists():
        temp_audio_path.unlink()

    target_output = output_path or config["aliyun_clone_output_path"]
    write_json(target_output, result)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create an Alibaba Cloud CosyVoice cloned voice.")
    parser.add_argument("--audio", help="Local reference audio path.")
    parser.add_argument("--video", help="Local reference video path. A short audio segment will be extracted.")
    parser.add_argument("--start", type=float, default=0.0, help="Start time in seconds when using --video.")
    parser.add_argument("--duration", type=float, help="Duration in seconds when using --video.")
    parser.add_argument("--output", help="Optional JSON output path.")
    parser.add_argument("--config", default="config.json", help="Config file path.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = create_voice(
        audio_path=args.audio,
        video_path=args.video,
        start=args.start,
        duration=args.duration,
        output_path=args.output,
        config_path=args.config,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
