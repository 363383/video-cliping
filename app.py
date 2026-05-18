from __future__ import annotations
import subprocess
import sys
from pathlib import Path

import torch

from PySide6.QtCore import Qt, QSettings
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pipeline import PipelineWorker
from utils import load_config


class CollapsibleBox(QWidget):
    """A simple collapsible group box."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self._toggle_btn = QPushButton(f"▶ {title}")
        self._toggle_btn.setStyleSheet(
            "QPushButton { border: none; text-align: left; padding: 4px; font-weight: bold; } "
            "QPushButton:hover { background-color: #e0e0e0; }"
        )
        self._toggle_btn.setCursor(Qt.PointingHandCursor)
        self._content_widget = QWidget()
        self._content_layout = QVBoxLayout(self._content_widget)
        self._content_layout.setContentsMargins(0, 0, 0, 0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._toggle_btn)
        layout.addWidget(self._content_widget)

        self._toggle_btn.clicked.connect(self._toggle)
        self._collapsed = False

    def content_layout(self) -> QVBoxLayout:
        return self._content_layout

    def _toggle(self):
        self._collapsed = not self._collapsed
        self._content_widget.setVisible(not self._collapsed)
        prefix = "▶" if self._collapsed else "▼"
        self._toggle_btn.setText(f"{prefix} {self._toggle_btn.text()[2:]}")


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.worker: PipelineWorker | None = None
        self.settings = QSettings("VideoClipping", "VideoClipping")
        self._build_ui()
        self._load_settings()

    def _build_ui(self):
        self.setWindowTitle("Video Clipping Tool")
        self.setMinimumSize(960, 720)
        self.setStyleSheet(
            "QGroupBox { font-weight: bold; } "
            "QPlainTextEdit { font-family: Consolas, monospace; font-size: 10pt; }"
        )

        main_layout = QHBoxLayout(self)

        # ── Left: Form ──
        left_panel = QVBoxLayout()
        left_panel.setSpacing(8)

        # Basic settings group
        basic_group = QGroupBox("Basic Settings")
        basic_grid = QGridLayout(basic_group)
        basic_grid.setVerticalSpacing(6)

        basic_grid.addWidget(QLabel("Input Video:"), 0, 0)
        self.video_path = QLineEdit()
        self.video_path.setPlaceholderText("Select video file...")
        basic_grid.addWidget(self.video_path, 0, 1)
        btn_video = QPushButton("Browse...")
        btn_video.clicked.connect(self._pick_video)
        basic_grid.addWidget(btn_video, 0, 2)

        basic_grid.addWidget(QLabel("Keywords:"), 1, 0)
        self.keywords_edit = QPlainTextEdit()
        self.keywords_edit.setPlaceholderText("One keyword per line")
        self.keywords_edit.setMaximumHeight(80)
        basic_grid.addWidget(self.keywords_edit, 1, 1, 1, 2)

        basic_grid.addWidget(QLabel("Background Image:"), 2, 0)
        self.background_path = QLineEdit()
        self.background_path.setPlaceholderText("Select background image...")
        basic_grid.addWidget(self.background_path, 2, 1)
        btn_bg = QPushButton("Browse...")
        btn_bg.clicked.connect(self._pick_background)
        basic_grid.addWidget(btn_bg, 2, 2)

        basic_grid.addWidget(QLabel("Output Directory:"), 3, 0)
        self.output_dir = QLineEdit()
        self.output_dir.setPlaceholderText("Select output directory...")
        basic_grid.addWidget(self.output_dir, 3, 1)
        btn_out = QPushButton("Browse...")
        btn_out.clicked.connect(self._pick_output)
        basic_grid.addWidget(btn_out, 3, 2)

        basic_grid.addWidget(QLabel("Clip Window (sec):"), 4, 0)
        self.clip_window = QDoubleSpinBox()
        self.clip_window.setRange(0.0, 60.0)
        self.clip_window.setValue(8.0)
        self.clip_window.setSingleStep(0.5)
        basic_grid.addWidget(self.clip_window, 4, 1)

        basic_grid.addWidget(QLabel("Max Clips:"), 5, 0)
        self.max_clips = QSpinBox()
        self.max_clips.setRange(1, 100)
        self.max_clips.setValue(10)
        basic_grid.addWidget(self.max_clips, 5, 1)

        left_panel.addWidget(basic_group)

        # Advanced settings (collapsible)
        adv_box = CollapsibleBox("Advanced Settings")
        adv_layout = adv_box.content_layout()

        self.enable_bg_replace = QCheckBox("Enable Background Replacement")
        self.enable_bg_replace.setChecked(True)
        adv_layout.addWidget(self.enable_bg_replace)

        downsample_row = QHBoxLayout()
        downsample_row.addWidget(QLabel("RVM Downsample Ratio:"))
        self.rvm_ratio = QDoubleSpinBox()
        self.rvm_ratio.setRange(0.1, 1.0)
        self.rvm_ratio.setSingleStep(0.025)
        self.rvm_ratio.setValue(0.375)
        downsample_row.addWidget(self.rvm_ratio)
        downsample_row.addStretch()
        adv_layout.addLayout(downsample_row)

        self.keep_artifacts = QCheckBox("Keep Intermediate Artifacts")
        self.keep_artifacts.setChecked(True)
        adv_layout.addWidget(self.keep_artifacts)

        left_panel.addWidget(adv_box)

        # Action buttons
        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("Start Processing")
        self.start_btn.setStyleSheet(
            "QPushButton { background-color: #0078d4; color: white; padding: 8px 24px; "
            "font-weight: bold; border-radius: 4px; } "
            "QPushButton:hover { background-color: #106ebe; } "
            "QPushButton:disabled { background-color: #ccc; color: #888; }"
        )
        self.start_btn.clicked.connect(self._start_pipeline)
        btn_row.addWidget(self.start_btn)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_pipeline)
        btn_row.addWidget(self.cancel_btn)

        left_panel.addLayout(btn_row)
        left_panel.addStretch()

        # ── Right: Results ──
        right_panel = QVBoxLayout()
        right_panel.setSpacing(6)

        self.step_label = QLabel("Ready")
        self.step_label.setStyleSheet("font-weight: bold; font-size: 12pt;")
        right_panel.addWidget(self.step_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # indeterminate initially
        self.progress_bar.setVisible(False)
        right_panel.addWidget(self.progress_bar)

        right_panel.addWidget(QLabel("Log:"))
        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        right_panel.addWidget(self.log_output, stretch=2)

        right_panel.addWidget(QLabel("Matched Segments:"))
        self.segment_list = QListWidget()
        right_panel.addWidget(self.segment_list, stretch=1)

        btn_open_output = QPushButton("Open Output Directory")
        btn_open_output.clicked.connect(self._open_output)
        right_panel.addWidget(btn_open_output)

        # Split left/right
        left_widget = QWidget()
        left_widget.setLayout(left_panel)
        left_widget.setMaximumWidth(480)

        right_widget = QWidget()
        right_widget.setLayout(right_panel)

        splitter = QHBoxLayout()
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget, stretch=1)
        main_layout.addLayout(splitter)

        self._last_output_dir = ""

    def _pick_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Video", "", "Video Files (*.mp4 *.mov *.avi);;All Files (*)"
        )
        if path:
            self.video_path.setText(path)

    def _pick_background(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Background Image", "", "Image Files (*.png *.jpg *.jpeg);;All Files (*)"
        )
        if path:
            self.background_path.setText(path)

    def _pick_output(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Output Directory")
        if directory:
            self.output_dir.setText(directory)

    def _load_settings(self):
        self.video_path.setText(self.settings.value("video_path", ""))
        self.output_dir.setText(self.settings.value("output_dir", ""))
        self.background_path.setText(self.settings.value("background_image_path", ""))
        self.clip_window.setValue(float(self.settings.value("clip_window_sec", 8.0)))
        self.max_clips.setValue(int(self.settings.value("max_clip_count", 10)))
        self.enable_bg_replace.setChecked(
            self.settings.value("enable_background_replace", "true") == "true"
        )
        self.rvm_ratio.setValue(float(self.settings.value("rvm_downsample_ratio", 0.375)))
        self.keep_artifacts.setChecked(
            self.settings.value("keep_artifacts", "true") == "true"
        )
        keywords = self.settings.value("keywords", "")
        if keywords:
            self.keywords_edit.setPlainText(keywords)

    def _save_settings(self):
        self.settings.setValue("video_path", self.video_path.text())
        self.settings.setValue("output_dir", self.output_dir.text())
        self.settings.setValue("background_image_path", self.background_path.text())
        self.settings.setValue("clip_window_sec", str(self.clip_window.value()))
        self.settings.setValue("max_clip_count", str(self.max_clips.value()))
        self.settings.setValue(
            "enable_background_replace", "true" if self.enable_bg_replace.isChecked() else "false"
        )
        self.settings.setValue("rvm_downsample_ratio", str(self.rvm_ratio.value()))
        self.settings.setValue("keep_artifacts", "true" if self.keep_artifacts.isChecked() else "false")
        self.settings.setValue("keywords", self.keywords_edit.toPlainText())

    def _validate(self) -> str | None:
        if not self.video_path.text().strip():
            return "Please select an input video."
        video = Path(self.video_path.text().strip())
        if not video.exists():
            return f"Video file not found:\n{video}"
        if self.enable_bg_replace.isChecked() and not self.background_path.text().strip():
            return "Background replacement is enabled but no background image is selected."
        if not self.keywords_edit.toPlainText().strip():
            return "Please enter at least one keyword."

    def _build_config(self) -> dict:
        keywords = [
            kw.strip()
            for kw in self.keywords_edit.toPlainText().strip().splitlines()
            if kw.strip()
        ]
        return {
            "video_path": self.video_path.text().strip(),
            "output_dir": self.output_dir.text().strip() or "outputs/run",
            "keywords": keywords,
            "clip_window_sec": self.clip_window.value(),
            "max_clip_count": self.max_clips.value(),
            "enable_background_replace": self.enable_bg_replace.isChecked(),
            "background_image_path": self.background_path.text().strip(),
            "rvm_model_path": "models/rvm_mobilenetv3.pth",
            "rvm_variant": "mobilenetv3",
            "rvm_downsample_ratio": self.rvm_ratio.value(),
            "keep_artifacts": self.keep_artifacts.isChecked(),
        }

    def _start_pipeline(self):
        error = self._validate()
        if error:
            QMessageBox.warning(self, "Validation Error", error)
            return

        self._save_settings()
        self.segment_list.clear()
        self.log_output.clear()
        self.progress_bar.setVisible(True)

        config = self._build_config()
        self.worker = PipelineWorker(config)
        self.worker.step_changed.connect(self._on_step_changed)
        self.worker.log_message.connect(self._on_log_message)
        self.worker.progress_updated.connect(self._on_progress_updated)
        self.worker.preview_ready.connect(self._on_preview_ready)
        self.worker.task_finished.connect(self._on_task_finished)
        self.worker.task_failed.connect(self._on_task_failed)

        self._last_output_dir = config["output_dir"]

        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.step_label.setText("Processing...")
        self.progress_bar.setRange(0, 0)

        self.worker.start()

    def _cancel_pipeline(self):
        if self.worker:
            self.worker.request_cancel()
            self.cancel_btn.setEnabled(False)
            self.log_message.emit("Cancelling...")

    def _on_step_changed(self, step: str):
        labels = {
            "extracting_audio": "Extracting audio from video...",
            "transcribing": "Transcribing speech (Whisper)...",
            "matching_keywords": "Matching keywords...",
            "cutting_clips": "Cutting clips...",
        }
        self.step_label.setText(labels.get(step, step))

    def _on_log_message(self, msg: str):
        self.log_output.appendPlainText(msg)
        # Auto-scroll to bottom
        cursor = self.log_output.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.log_output.setTextCursor(cursor)

    def _on_progress_updated(self, current: int, total: int):
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(current)
        if current >= total:
            self.step_label.setText("Cutting complete.")

    def _on_preview_ready(self, clips: list):
        self.segment_list.clear()
        for clip in clips:
            keywords = ", ".join(clip.get("hit_keywords", []))
            text = clip.get("text", "")[:60]
            start = clip.get("start", 0)
            end = clip.get("end", 0)
            score = clip.get("score", 0)
            item_text = (
                f"[{start:.1f}s - {end:.1f}s] Score: {score}\n"
                f"  Keywords: {keywords}\n"
                f"  Text: {text}..."
            )
            item = QListWidgetItem(item_text)
            item.setToolTip(clip.get("text", ""))
            self.segment_list.addItem(item)

    def _on_task_finished(self, output_dir: str):
        self._reset_ui()
        self.step_label.setText("Done!")
        self.log_output.appendPlainText(f"\nTask completed. Output in: {output_dir}")

    def _on_task_failed(self, error_msg: str):
        self._reset_ui()
        self.step_label.setText("Failed!")
        self.log_output.appendPlainText(f"\nError: {error_msg}")
        QMessageBox.critical(self, "Processing Failed", error_msg)

    def _reset_ui(self):
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setVisible(False)

    def _open_output(self):
        if self._last_output_dir:
            path = Path(self._last_output_dir)
            if path.exists():
                subprocess.Popen(["explorer" if sys.platform == "win32" else "open", str(path.resolve())])


def check_gpu():
    if not torch.cuda.is_available():
        QMessageBox.critical(
            None,
            "GPU Not Detected",
            "This application requires an NVIDIA GPU with CUDA support.\n\n"
            "No CUDA-capable GPU was found. The application will exit.\n\n"
            "Please make sure:\n"
            "  - An NVIDIA GPU (4+ GB VRAM) is installed\n"
            "  - NVIDIA drivers are up to date\n"
            "  - CUDA 12.x is available",
        )
        sys.exit(1)
    gpu_name = torch.cuda.get_device_name(0)
    return gpu_name


def main():
    app = QApplication(sys.argv)
    app.setOrganizationName("VideoClipping")
    app.setApplicationName("VideoClippingTool")
    gpu_name = check_gpu()
    window = MainWindow()
    window.setWindowTitle(f"Video Clipping Tool — GPU: {gpu_name}")
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
