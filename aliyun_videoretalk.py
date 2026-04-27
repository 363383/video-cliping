import argparse
import json
import mimetypes
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from utils import get_aliyun_api_key, load_config, write_json


UPLOAD_POLICY_URL = "https://dashscope.aliyuncs.com/api/v1/uploads"
VIDEOTALK_SUBMIT_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/image2video/video-synthesis/"
TASK_URL_TEMPLATE = "https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}"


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


def get_upload_policy(api_key: str, model: str) -> dict:
    params = urlencode({"action": "getPolicy", "model": model})
    headers = {"Authorization": f"Bearer {api_key}"}
    return request_json(f"{UPLOAD_POLICY_URL}?{params}", headers, payload=None, method="GET")


def upload_temp_file(api_key: str, local_path: str, model: str) -> str:
    policy_response = get_upload_policy(api_key, model)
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


def download_file(url: str, output_path: str) -> str:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urlopen(url, timeout=300) as response:
            target.write_bytes(response.read())
    except HTTPError as error:
        content = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Video download failed: HTTP {error.code}: {content}") from error
    except URLError as error:
        raise RuntimeError(f"Video download failed: {error}") from error
    return str(target.resolve())


def submit_task(api_key: str, video_url: str, audio_url: str, video_extension: bool = False) -> dict:
    payload = {
        "model": "videoretalk",
        "input": {
            "video_url": video_url,
            "audio_url": audio_url,
        },
        "parameters": {
            "video_extension": video_extension,
        },
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-DashScope-Async": "enable",
        "X-DashScope-OssResourceResolve": "enable",
    }
    return request_json(VIDEOTALK_SUBMIT_URL, headers, payload, method="POST")


def query_task(api_key: str, task_id: str) -> dict:
    headers = {"Authorization": f"Bearer {api_key}"}
    return request_json(TASK_URL_TEMPLATE.format(task_id=task_id), headers, payload=None, method="GET")


def run_videoretalk(
    video_path: str,
    audio_path: str,
    output_video_path: str,
    output_json_path: str | None = None,
    video_extension: bool = False,
    poll_interval_sec: float = 5.0,
    timeout_sec: float = 1800.0,
    config_path: str = "config.json",
) -> dict:
    config = load_config(config_path)
    api_key = get_aliyun_api_key(config)
    if not api_key:
        raise RuntimeError(
            f"Missing API key. Configure `aliyun_tts_api_key` or set environment variable `{config['aliyun_tts_api_key_env']}`."
        )

    if not Path(video_path).exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not Path(audio_path).exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    video_url = upload_temp_file(api_key, video_path, "videoretalk")
    audio_url = upload_temp_file(api_key, audio_path, "videoretalk")

    submit_result = submit_task(api_key, video_url, audio_url, video_extension=video_extension)
    task_id = submit_result.get("output", {}).get("task_id", "").strip()
    if not task_id:
        raise RuntimeError(f"VideoRetalk returned no task id: {json.dumps(submit_result, ensure_ascii=False)}")

    started = time.time()
    last_result = submit_result
    while True:
        current = query_task(api_key, task_id)
        last_result = current
        status = current.get("output", {}).get("task_status", "").strip()
        print(f"VideoRetalk task {task_id}: {status}")

        if status == "SUCCEEDED":
            video_result_url = current.get("output", {}).get("video_url", "").strip()
            if not video_result_url:
                raise RuntimeError(f"VideoRetalk succeeded but returned no video_url: {json.dumps(current, ensure_ascii=False)}")
            final_path = download_file(video_result_url, output_video_path)
            current["local_output_video"] = final_path
            break

        if status == "FAILED":
            code = current.get("output", {}).get("code", "")
            message = current.get("output", {}).get("message", "")
            raise RuntimeError(f"VideoRetalk failed: {code} {message}".strip())

        if time.time() - started > timeout_sec:
            raise TimeoutError(f"VideoRetalk timed out after {timeout_sec} seconds.")

        time.sleep(poll_interval_sec)

    if output_json_path:
        write_json(output_json_path, last_result)
    return last_result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Alibaba Cloud VideoRetalk with a local video and audio.")
    parser.add_argument("--video", help="Local input video path. Falls back to `aliyun_videoretalk_video_path` in config.")
    parser.add_argument("--audio", help="Local input audio path. Falls back to `aliyun_videoretalk_audio_path` in config.")
    parser.add_argument("--output-video", help="Local output video path. Falls back to `aliyun_videoretalk_output_video_path` in config.")
    parser.add_argument("--output-json", help="JSON result path. Falls back to `aliyun_videoretalk_output_json_path` in config.")
    parser.add_argument(
        "--video-extension",
        action="store_true",
        help="Extend video when audio is longer than video. Overrides config when provided.",
    )
    parser.add_argument("--poll-interval", type=float, default=5.0, help="Task poll interval in seconds.")
    parser.add_argument("--timeout", type=float, default=1800.0, help="Overall timeout in seconds.")
    parser.add_argument("--config", default="config.json", help="Config file path.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    video_path = args.video or config["aliyun_videoretalk_video_path"]
    audio_path = args.audio or config["aliyun_videoretalk_audio_path"]
    output_video_path = args.output_video or config["aliyun_videoretalk_output_video_path"]
    output_json_path = args.output_json or config["aliyun_videoretalk_output_json_path"]
    video_extension = args.video_extension or config["aliyun_videoretalk_video_extension"]

    result = run_videoretalk(
        video_path=video_path,
        audio_path=audio_path,
        output_video_path=output_video_path,
        output_json_path=output_json_path,
        video_extension=video_extension,
        poll_interval_sec=args.poll_interval,
        timeout_sec=args.timeout,
        config_path=args.config,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
