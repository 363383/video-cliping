import threading
import time
import traceback
from pathlib import Path
from PySide6.QtCore import QThread, Signal

from cutter import cut_video
from segment import extract_segments
from transcribe import extract_audio, transcribe_video
from utils import get_run_artifact_paths, load_config, write_json


class PipelineSignals(QThread):
    step_changed = Signal(str)
    log_message = Signal(str)
    progress_updated = Signal(int, int)
    preview_ready = Signal(list)
    task_finished = Signal(str)
    task_failed = Signal(str)


class PipelineWorker(QThread):
    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.config = config
        self._cancel_event = threading.Event()

    def request_cancel(self):
        self._cancel_event.set()

    def run(self):
        try:
            self._run_pipeline()
        except Exception as exc:
            tb = traceback.format_exc()
            self.log_message.emit(tb)
            self.task_failed.emit(str(exc))

    def _check_cancelled(self) -> bool:
        if self._cancel_event.is_set():
            self.log_message.emit("--- Task cancelled by user ---")
            return True
        return False

    def _run_pipeline(self):
        config = self.config
        artifacts = get_run_artifact_paths(config)
        output_dir = config["output_dir"]

        # Step 1: extract audio
        self.step_changed.emit("extracting_audio")
        self.log_message.emit("Step 1/4: extracting audio from video...")
        extract_audio(config["video_path"], artifacts["temp_audio_path"])
        if self._check_cancelled():
            return
        self.log_message.emit("Audio extracted.")

        # Step 2: transcribe
        self.step_changed.emit("transcribing")
        self.log_message.emit("Step 2/4: transcribing audio (Whisper)...")
        self.log_message.emit("This may take several minutes...")
        transcript = transcribe_video(artifacts["temp_audio_path"])
        if self._check_cancelled():
            return

        temp_audio = Path(artifacts["temp_audio_path"])
        if temp_audio.exists():
            temp_audio.unlink()

        write_json(artifacts["transcript_path"], transcript)
        self.log_message.emit(f"Transcript segments: {len(transcript)}")

        # Step 3: keyword matching
        self.step_changed.emit("matching_keywords")
        self.log_message.emit("Step 3/4: matching keywords...")
        clips = extract_segments(
            transcript=transcript,
            keywords=config["keywords"],
            clip_window_sec=config["clip_window_sec"],
            max_clip_count=config["max_clip_count"],
        )
        if self._check_cancelled():
            return

        write_json(artifacts["segments_path"], clips)
        self.log_message.emit(f"Matched {len(clips)} clips.")

        if not clips:
            self.log_message.emit("No clips matched the current keywords.")
            self.task_finished.emit(output_dir)
            return

        # Emit preview for GUI to display
        self.preview_ready.emit(clips)

        # Step 4: cut clips
        self.step_changed.emit("cutting_clips")
        self.log_message.emit("Step 4/4: cutting clips...")
        total = len(clips)
        for i, clip in enumerate(clips):
            if self._check_cancelled():
                return

            self.progress_updated.emit(i + 1, total)
            segment = [clip]
            cut_video(
                video_path=config["video_path"],
                segments=segment,
                output_dir=output_dir,
                config=config,
            )
            self.log_message.emit(f"  Clip {i+1}/{total}: clip_{i:03d}.mp4")

        self.log_message.emit(f"Done. Output in: {output_dir}")
        self.task_finished.emit(output_dir)
