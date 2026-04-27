import argparse
import json
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from utils import get_aliyun_api_key, load_config


TTS_URL = "https://dashscope.aliyuncs.com/api/v1/services/audio/tts/SpeechSynthesizer"


def build_payload(config: dict, text: str) -> dict[str, Any]:
    return {
        "model": config["aliyun_tts_model"],
        "input": {
            "text": text,
            "voice": config["aliyun_tts_voice"],
            "format": config["aliyun_tts_format"],
            "sample_rate": config["aliyun_tts_sample_rate"],
        },
    }


def fetch_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    request = Request(
        url=url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Aliyun TTS request failed: HTTP {error.code}: {body}") from error
    except URLError as error:
        raise RuntimeError(f"Aliyun TTS request failed: {error}") from error


def download_file(url: str, output_path: str) -> None:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urlopen(url, timeout=120) as response:
            target.write_bytes(response.read())
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Aliyun TTS audio download failed: HTTP {error.code}: {body}") from error
    except URLError as error:
        raise RuntimeError(f"Aliyun TTS audio download failed: {error}") from error


def synthesize_text(text: str | None = None, output_path: str | None = None, config_path: str = "config.json") -> str:
    config = load_config(config_path)
    text = (text or config["aliyun_tts_text"]).strip()
    if not text:
        raise ValueError("`text` cannot be empty. Pass `--text` or set `aliyun_tts_text` in config.")
    api_key = get_aliyun_api_key(config)
    if not api_key:
        raise RuntimeError(
            f"Missing API key. Configure `aliyun_tts_api_key` or set environment variable `{config['aliyun_tts_api_key_env']}`."
        )

    payload = build_payload(config, text)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    result = fetch_json(TTS_URL, headers, payload)

    audio = result.get("output", {}).get("audio", {})
    audio_url = audio.get("url", "").strip()
    if not audio_url:
        raise RuntimeError(f"Aliyun TTS returned no downloadable audio URL: {json.dumps(result, ensure_ascii=False)}")

    target_path = output_path or config["aliyun_tts_output_path"]
    download_file(audio_url, target_path)
    return str(Path(target_path).resolve())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Synthesize speech with Alibaba Cloud TTS.")
    parser.add_argument("--text", help="Text to synthesize. Falls back to `aliyun_tts_text` in config.")
    parser.add_argument("--output", help="Optional output audio path.")
    parser.add_argument("--config", default="config.json", help="Config file path.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_path = synthesize_text(args.text, args.output, args.config)
    print(f"TTS audio saved: {output_path}")


if __name__ == "__main__":
    main()
