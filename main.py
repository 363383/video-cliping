from cutter import cut_video
from segment import extract_segments
from transcribe import extract_audio, get_runtime_info, transcribe_video
from utils import get_run_artifact_paths, load_config, print_config, write_json
from pathlib import Path


def main() -> None:
    config = load_config()
    artifacts = get_run_artifact_paths(config)
    print_config(config)
    runtime_info = get_runtime_info()
    print(f"  model: {runtime_info['model_name']}")
    print(f"  language: {runtime_info['language']}")
    print(f"  device: {runtime_info['device']}")
    if runtime_info.get("gpu_name"):
        print(f"  gpu: {runtime_info['gpu_name']}")

    print("Step 1/4: extracting audio...")
    extract_audio(config["video_path"], artifacts["temp_audio_path"])

    print("Step 2/4: transcribing audio...")
    transcript = transcribe_video(artifacts["temp_audio_path"])
    write_json(artifacts["transcript_path"], transcript)
    temp_audio_path = Path(artifacts["temp_audio_path"])
    if temp_audio_path.exists():
        temp_audio_path.unlink()
    print(f"Transcript segments: {len(transcript)}")
    print(f"Transcript saved: {artifacts['transcript_path']}")

    print("Step 3/4: extracting clips...")
    clips = extract_segments(
        transcript=transcript,
        keywords=config["keywords"],
        clip_window_sec=config["clip_window_sec"],
        max_clip_count=config["max_clip_count"],
    )
    write_json(artifacts["segments_path"], clips)
    print(f"Clips selected: {len(clips)}")
    print(f"Segments saved: {artifacts['segments_path']}")

    if not clips:
        print("No clips matched the current keywords.")
        return

    print("Step 4/4: cutting clips...")
    cut_video(
        video_path=config["video_path"],
        segments=clips,
        output_dir=config["output_dir"],
        config=config,
    )
    print(f"Done. Check `{config['output_dir']}`.")


if __name__ == "__main__":
    main()
