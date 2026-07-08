"""PySide6 GUI for the SOP action detection demo."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Qt, QTime, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont, QImage, QPalette, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL_PATH = PROJECT_ROOT / "weights" / "best.onnx"
DEFAULT_SOP_CONFIG_PATH = PROJECT_ROOT / "configs" / "sop_runtime_settings.json"
STREAM_PREFIXES = ("rtsp://", "rtmp://", "http://", "https://", "udp://", "tcp://")
SOP_WINDOW_SECONDS = 3.0


@dataclass(frozen=True)
class ActionSetting:
    key: str
    label: str
    model_labels: tuple[str, ...]
    default_required_frames: int
    default_quality_threshold: int
    required_checks: int = 1
    optional: bool = False
    open_ended_checks: bool = False


@dataclass(frozen=True)
class SopUpdateResult:
    advanced: bool = False
    cycle_completed: bool = False
    garment_recorded: bool = False
    completed_action: str | None = None
    next_action: str | None = None
    check_count: int = 0
    required_checks: int = 1


# pack 装袋自动完成的前置条件：至少有一个已检测完成
AUTO_COMPLETE_PREREQUISITES = {"check_tag", "scan_tag", "smell", "check_garment"}


@dataclass
class GarmentRecord:
    timestamp: str
    status: dict[str, bool]
    start_time: str
    end_time: str


ACTION_SETTINGS = (
    ActionSetting("check_tag", "吊牌检查", ("check_tag",), 20, 90),
    ActionSetting("scan_tag", "扫码录入", ("scan_tag",), 20, 90),
    ActionSetting("smell", "异味检测", ("smell",), 20, 90),
    ActionSetting(
        "check_pocket",
        "口袋检查",
        ("check_pocket",),
        30,
        90,
        required_checks=1,
        optional=True,
        open_ended_checks=True,
    ),
    ActionSetting(
        "check_sleeve",
        "袖筒检查",
        ("check_sleeve",),
        30,
        90,
        required_checks=2,
        optional=True,
    ),
    ActionSetting("check_garment", "外观检查", ("check_garment",), 90, 90),
    ActionSetting("fold", "折叠", ("fold",), 20, 90),
    ActionSetting("pack", "装袋", ("pack",), 20, 90),
)


def default_sop_settings() -> dict[str, Any]:
    return {
        "wait_garment_seconds": 60,
        "actions": {
            action.key: {
                "label": action.label,
                "model_labels": list(action.model_labels),
                "required_frames": action.default_required_frames,
                "quality_threshold": action.default_quality_threshold,
            }
            for action in ACTION_SETTINGS
        },
    }


def normalize_sop_settings(raw_settings: dict[str, Any] | None) -> dict[str, Any]:
    settings = default_sop_settings()
    if not isinstance(raw_settings, dict):
        return settings

    raw_wait = raw_settings.get("wait_garment_seconds")
    if raw_wait is not None:
        settings["wait_garment_seconds"] = max(1, int(raw_wait))

    raw_actions = raw_settings.get("actions")
    if not isinstance(raw_actions, dict):
        return settings

    for action in ACTION_SETTINGS:
        raw_action = raw_actions.get(action.key)
        if not isinstance(raw_action, dict):
            continue

        target = settings["actions"][action.key]
        if "required_frames" in raw_action:
            target["required_frames"] = max(
                1,
                min(600, int(raw_action["required_frames"])),
            )
        if "quality_threshold" in raw_action:
            target["quality_threshold"] = max(
                0,
                min(100, int(raw_action["quality_threshold"])),
            )

    return settings


def load_sop_settings(
    config_path: str | Path = DEFAULT_SOP_CONFIG_PATH,
) -> dict[str, Any]:
    path = Path(config_path)
    if not path.exists():
        return default_sop_settings()

    with path.open("r", encoding="utf-8") as file:
        return normalize_sop_settings(json.load(file))


def min_action_quality_threshold(settings: dict[str, Any]) -> int:
    actions = normalize_sop_settings(settings)["actions"].values()
    return min(int(action["quality_threshold"]) for action in actions)


def normalize_conf_percent(raw_conf: float | None) -> int | None:
    if raw_conf is None:
        return None
    percent = raw_conf * 100 if raw_conf <= 1 else raw_conf
    return max(1, min(100, round(percent)))


def save_sop_settings(
    settings: dict[str, Any],
    config_path: str | Path = DEFAULT_SOP_CONFIG_PATH,
) -> None:
    path = Path(config_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = normalize_sop_settings(settings)
    with path.open("w", encoding="utf-8") as file:
        json.dump(normalized, file, ensure_ascii=False, indent=2)
        file.write("\n")


def normalize_model_path(raw_model_path: str) -> Path:
    model_path = Path(raw_model_path).expanduser()
    if not model_path.exists():
        raise FileNotFoundError(f"模型文件不存在: {model_path}")
    if not model_path.is_file():
        raise FileNotFoundError(f"模型路径不是文件: {model_path}")
    return model_path


def normalize_source(raw_source: str) -> int | str:
    source = raw_source.strip()
    if not source:
        raise ValueError("数据源不能为空。")
    if source.isdecimal():
        return int(source)
    if source.lower().startswith(STREAM_PREFIXES):
        return source

    source_path = Path(source).expanduser()
    if not source_path.exists():
        raise FileNotFoundError(f"视频源不存在: {source_path}")
    return str(source_path)


def class_color(class_id: int) -> tuple[int, int, int]:
    palette = (
        (56, 56, 255),
        (151, 157, 255),
        (31, 112, 255),
        (29, 178, 255),
        (49, 210, 207),
        (10, 249, 72),
        (23, 204, 146),
        (134, 219, 61),
        (52, 147, 26),
        (187, 212, 0),
        (168, 153, 44),
        (255, 194, 0),
        (147, 69, 52),
        (255, 115, 100),
        (236, 24, 0),
        (255, 56, 132),
    )
    return palette[class_id % len(palette)]


def model_names(model: Any) -> dict[int, str]:
    names = getattr(model, "names", {})
    if isinstance(names, dict):
        return {int(key): str(value) for key, value in names.items()}
    return {index: str(value) for index, value in enumerate(names)}


def draw_detections(
    cv2: Any,
    frame: Any,
    result: Any,
    names: dict[int, str],
) -> tuple[Any, list[tuple[str, float]]]:
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return frame.copy(), []

    annotated = frame.copy()
    height, width = annotated.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = max(0.5, min(0.8, width / 1280 * 0.7))
    thickness = max(1, round(width / 640))

    xyxy = boxes.xyxy.detach().cpu().numpy()
    confidences = boxes.conf.detach().cpu().numpy()
    class_ids = boxes.cls.detach().cpu().numpy().astype(int)
    detected_actions: list[tuple[str, float]] = []

    for box, confidence, class_id in zip(xyxy, confidences, class_ids, strict=False):
        x1, y1, x2, y2 = [int(round(value)) for value in box]
        x1 = max(0, min(x1, width - 1))
        y1 = max(0, min(y1, height - 1))
        x2 = max(0, min(x2, width - 1))
        y2 = max(0, min(y2, height - 1))

        color = class_color(class_id)
        class_name = names.get(class_id, str(class_id))
        detected_actions.append((class_name, float(confidence) * 100))
        label = f"{class_name} {float(confidence):.2f}"
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)
        cv2.putText(
            annotated,
            label,
            (x1, max(24, y1 - 8)),
            font,
            font_scale,
            color,
            thickness,
            cv2.LINE_AA,
        )

    return annotated, detected_actions


class SopFlowController:
    def __init__(self, settings: dict[str, Any]) -> None:
        self.settings = normalize_sop_settings(settings)
        self.actions = tuple(ACTION_SETTINGS)
        self.hit_windows = {action.key: deque() for action in self.actions}
        self.check_counts = {action.key: 0 for action in self.actions}
        self.cycle_active = False
        self.cycle_start_time: str | None = None
        self.cycle_ready_signaled = False
        self.records: list[GarmentRecord] = []

    def _trim_window(self, action_key: str, now: float) -> None:
        hits = self.hit_windows[action_key]
        while hits and now - hits[0] > SOP_WINDOW_SECONDS:
            hits.popleft()

    def status(self, now: float | None = None) -> dict[str, dict[str, Any]]:
        if now is None:
            now = time.perf_counter()
        result: dict[str, dict[str, Any]] = {}
        actions = self.settings["actions"]
        for action in self.actions:
            self._trim_window(action.key, now)
            action_settings = actions[action.key]
            if (
                not action.open_ended_checks
                and self.check_counts[action.key] >= action.required_checks
            ):
                state = "done"
            elif self.cycle_active:
                state = "active"
            else:
                state = "pending"
            result[action.key] = {
                "state": state,
                "label": action.label,
                "progress": len(self.hit_windows[action.key]),
                "required": int(action_settings["required_frames"]),
                "quality": int(action_settings["quality_threshold"]),
                "window_seconds": SOP_WINDOW_SECONDS,
                "check_count": self.check_counts[action.key],
                "required_checks": action.required_checks,
                "optional": action.optional,
                "open_ended_checks": action.open_ended_checks,
            }
        return result

    def finalize_current_cycle(self) -> bool:
        if self.cycle_active and self.cycle_start_time is not None:
            end_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            status = {}
            for action in self.actions:
                status[action.key] = (
                    self.check_counts[action.key] >= action.required_checks
                )

            record = GarmentRecord(
                timestamp=self.cycle_start_time,
                status=status,
                start_time=self.cycle_start_time,
                end_time=end_time,
            )
            self.records.append(record)
            self.cycle_active = False
            self.cycle_start_time = None
            return True

        return False

    def reset_cycle(self) -> bool:
        recorded = self.finalize_current_cycle()

        for hits in self.hit_windows.values():
            hits.clear()
        for key in self.check_counts:
            self.check_counts[key] = 0
        self.cycle_active = False
        self.cycle_start_time = None
        self.cycle_ready_signaled = False
        return recorded

    def start_new_cycle(self) -> bool:
        recorded = self.reset_cycle()
        self.cycle_active = True
        self.cycle_start_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return recorded

    def export_to_csv(self, file_path: str | Path) -> None:
        self.reset_cycle()
        if not self.records:
            raise ValueError("没有可导出的检测记录")

        path = Path(file_path)
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            fieldnames = ["序号", "开始时间", "结束时间"]
            for action in self.actions:
                fieldnames.append(action.label)
            fieldnames.append("结果")

            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()

            for index, record in enumerate(self.records, start=1):
                row = {
                    "序号": index,
                    "开始时间": record.start_time,
                    "结束时间": record.end_time,
                }
                all_required_done = True
                for action in self.actions:
                    status = record.status.get(action.key, False)
                    row[action.label] = "✓" if status else "✗"
                    if not action.optional and not status:
                        all_required_done = False
                row["结果"] = "合格" if all_required_done else "不合格"
                writer.writerow(row)

    def current_action(self) -> ActionSetting | None:
        return None

    def skip_current_optional(self) -> SopUpdateResult:
        return SopUpdateResult()

    def update(
        self,
        detected_actions: list[tuple[str, float]],
        now: float,
    ) -> SopUpdateResult:
        if not self.cycle_active:
            return SopUpdateResult()

        detected_scores: dict[str, float] = {}
        for label, score in detected_actions:
            key = label.strip().lower()
            detected_scores[key] = max(detected_scores.get(key, 0.0), score)

        # 哪些动作刚好在这一帧达成通过条件(滑动窗口内检测到的帧数和置信度)
        # 应该就是一个元素的数组
        detected_in_frame: list[str] = []

        for action in self.actions:
            action_settings = self.settings["actions"][action.key]
            required = int(action_settings["required_frames"])
            quality = int(action_settings["quality_threshold"])
            self._trim_window(action.key, now)

            matched = any(
                detected_scores.get(label, 0.0) >= quality
                for label in action.model_labels
            )

            if matched:
                self.hit_windows[action.key].append(now)

            if len(self.hit_windows[action.key]) >= required:
                self.check_counts[action.key] += 1
                self.hit_windows[action.key].clear()
                detected_in_frame.append(action.label)

        if not detected_in_frame:
            return SopUpdateResult()

        # 检查所有必选动作是否都已检测到至少 required_checks 次
        all_required_done = True
        for action in self.actions:
            if action.optional or action.open_ended_checks:
                continue
            if self.check_counts[action.key] < action.required_checks:
                all_required_done = False
                break

        # print("detected_in_frame:", detected_in_frame)
        # 自动完成：装袋是当前最新通过的步骤 且 至少有一个前置动作本轮之前已满足
        pack_is_last = "装袋" in detected_in_frame
        has_prerequisite = any(
            self.check_counts[key] >= 1 for key in AUTO_COMPLETE_PREREQUISITES
        )

        if pack_is_last and has_prerequisite:
            recorded = self.start_new_cycle()
            return SopUpdateResult(
                advanced=True,
                cycle_completed=True,
                garment_recorded=recorded,
                completed_action="、".join(detected_in_frame),
                next_action="自动进入下一轮",
            )

        if all_required_done:
            already_signaled = self.cycle_ready_signaled
            if not already_signaled:
                self.cycle_ready_signaled = True
            return SopUpdateResult(
                advanced=True,
                cycle_completed=not already_signaled,
                completed_action="、".join(detected_in_frame),
                next_action="请点击「开始新一轮」",
            )
        else:
            return SopUpdateResult(
                advanced=True,
                completed_action="、".join(detected_in_frame),
                next_action="继续检测",
            )


class DetectionThread(QThread):
    frame_ready = Signal(QImage)
    log_ready = Signal(str)
    status_ready = Signal(dict)
    cycle_completed = Signal()
    garment_recorded = Signal()
    finished_result = Signal(int, str)
    stats_updated = Signal(int, int, int)

    def __init__(self, args: argparse.Namespace, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._args = args
        self._stop_requested = False
        self._start_cycle_requested = False
        self._finish_report_requested = False
        self._record_requested = False
        self._record_stop_requested = False
        self._record_path = ""
        self._video_writer = None
        self.controller = SopFlowController(self._args.sop_settings)
        print("self._args:", self._args)

    def stop(self) -> None:
        self._stop_requested = True

    def start_new_cycle(self) -> None:
        self._start_cycle_requested = True

    def request_finish_report(self) -> None:
        self._finish_report_requested = True

    def start_recording(self, path: str) -> None:
        self._record_path = path
        self._record_requested = True

    def stop_recording(self) -> None:
        self._record_stop_requested = True

    def run(self) -> None:
        try:
            exit_code = self._run_detection()
        except Exception as exc:
            self.finished_result.emit(1, str(exc))
            return

        message = "检测已停止。" if self._stop_requested else "检测已结束。"
        self.finished_result.emit(exit_code, message)

    def _run_detection(self) -> int:
        # try:
        #     import cv2
        #     from ultralytics import YOLO
        # except ImportError as exc:
        #     raise RuntimeError("缺少依赖，请先运行 `uv sync`。") from exc

        # 此处只是为了让 Pyinstaller 能够静态识别到，实际运行不影响
        import cv2
        from ultralytics import YOLO

        model_path = normalize_model_path(self._args.model)
        source = normalize_source(self._args.source)
        controller = self.controller
        self.status_ready.emit(controller.status())
        self.log_ready.emit(f"正在加载模型: {model_path.name} ...")
        model = YOLO(str(model_path), task="detect")
        names = model_names(model)

        device_info = str(self._args.device).strip() if self._args.device else ""
        # if not device_info:
        #     device_info = "自动 (Auto)"
        # elif device_info == "0":
        #     device_info = "GPU"
        # else:
        #     device_info = device_info.upper()

        # ultralytics model object may have device attribute if PyTorch
        if hasattr(model, "device") and model.device is not None:
            if hasattr(model.device, "type"):
                device_info = str(model.device.type).upper()
            else:
                device_info = str(model.device).upper()
        self.log_ready.emit(f"模型加载完成，当前推理设备: {device_info}")

        cap = cv2.VideoCapture(source)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not cap.isOpened():
            raise RuntimeError(f"无法打开视频源: {self._args.source}")

        predict_kwargs: dict[str, Any] = {
            "conf": self._args.conf,
            "iou": self._args.iou,
            "imgsz": self._args.imgsz,
            "max_det": self._args.max_det,
            "quantize": "fp16",
            "verbose": False,
        }
        if self._args.device:
            predict_kwargs["device"] = self._args.device

        processed_frames = 0
        read_frames = 0
        previous_time = time.perf_counter()
        fps_ema: float | None = None

        # 自动开始第一件衣物的检测
        controller.start_new_cycle()
        self.status_ready.emit(controller.status())
        self.log_ready.emit("已自动开始第一件衣物检测。")

        try:
            while not self._stop_requested:
                ok, frame = cap.read()
                if not ok:
                    break

                read_frames += 1
                if read_frames % self._args.vid_stride != 0:
                    continue

                now = time.perf_counter()
                if self._start_cycle_requested:
                    self._start_cycle_requested = False
                    recorded = controller.start_new_cycle()
                    self.status_ready.emit(controller.status(now))
                    if recorded:
                        self.garment_recorded.emit()
                    self.log_ready.emit("开始新一轮检测")

                if self._finish_report_requested:
                    self._finish_report_requested = False
                    if controller.finalize_current_cycle():
                        self.garment_recorded.emit()
                        self.log_ready.emit("已手动结算当前衣物。")
                    else:
                        self.log_ready.emit("当前没有可结算的检测周期。")
                    self.status_ready.emit(controller.status(now))

                results = model.predict(
                    frame,
                    **predict_kwargs,
                )
                annotated, detections = draw_detections(cv2, frame, results[0], names)
                now = time.perf_counter()
                update_result = controller.update(detections, now)
                self.status_ready.emit(controller.status(now))

                if self._record_requested:
                    self._record_requested = False
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    fps = cap.get(cv2.CAP_PROP_FPS)
                    if not fps or fps <= 0 or fps != fps:
                        fps = 25.0
                    write_fps = fps / max(1, self._args.vid_stride)
                    h, w = annotated.shape[:2]
                    self._video_writer = cv2.VideoWriter(
                        self._record_path, fourcc, write_fps, (w, h)
                    )
                    if not self._video_writer.isOpened():
                        self.log_ready.emit(
                            f"警告: 无法创建视频文件 {self._record_path}"
                        )
                        self._video_writer = None

                if self._record_stop_requested:
                    self._record_stop_requested = False
                    if self._video_writer is not None:
                        self._video_writer.release()
                        self._video_writer = None

                if self._video_writer is not None:
                    self._video_writer.write(annotated)

                delta = now - previous_time
                previous_time = now
                if delta > 0:
                    instant_fps = 1.0 / delta
                    fps_ema = (
                        instant_fps
                        if fps_ema is None
                        else fps_ema * 0.9 + instant_fps * 0.1
                    )

                processed_frames += 1
                cv2.putText(
                    annotated,
                    f"FPS: {fps_ema:.1f}" if fps_ema else "FPS: --",
                    (14, 32),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA,
                )
                # annotated = controller.draw_panel(cv2, annotated)
                self._emit_frame(annotated)

                if update_result.advanced:
                    if update_result.garment_recorded:
                        self.garment_recorded.emit()
                        # 自动完成时立即刷新状态面板，确保显示新周期
                        self.status_ready.emit(controller.status(time.perf_counter()))
                    if update_result.cycle_completed:
                        self.cycle_completed.emit()
                        self.log_ready.emit(
                            f"{update_result.completed_action}完成，"
                            f"{update_result.next_action}"
                        )
                    else:
                        self.log_ready.emit(f"{update_result.completed_action}完成")

                if (
                    self._args.max_frames is not None
                    and processed_frames >= self._args.max_frames
                ):
                    break
        finally:
            if self._video_writer is not None:
                self._video_writer.release()
                self._video_writer = None
            controller.finalize_current_cycle()
            cap.release()

        self.log_ready.emit(f"已处理 {processed_frames} 帧。")
        return 0

    def _emit_frame(self, frame: Any) -> None:
        height, width, channels = frame.shape
        bytes_per_line = channels * width
        image = QImage(
            frame.data,
            width,
            height,
            bytes_per_line,
            QImage.Format.Format_BGR888,
        ).copy()
        self.frame_ready.emit(image)


class ProcessParameterDialog(QWidget):
    def __init__(
        self,
        settings: dict[str, Any],
        parent: QWidget | None = None,
        previous_settings: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Dialog)
        self.setWindowTitle("工序参数设置")
        self.setMinimumSize(760, 500)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)

        self._last_settings = previous_settings
        self._frame_spins: dict[str, QSpinBox] = {}
        self._quality_spins: dict[str, QSpinBox] = {}
        self._ratio_guard = False

        self._build_ui()
        self.set_settings(settings)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(14)

        columns = QHBoxLayout()
        columns.setSpacing(42)
        columns.addWidget(self._build_frame_group(), stretch=1)
        columns.addWidget(self._build_quality_group(), stretch=1)
        root.addLayout(columns, stretch=1)

        wait_layout = QHBoxLayout()
        wait_label = QLabel("等待新衣物 — 衣服间隔帧数:")
        self.wait_spin = QSpinBox()
        self.wait_spin.setRange(1, 3600)
        # self.wait_spin.setSuffix("")
        self.wait_spin.setFixedWidth(150)
        wait_layout.addWidget(wait_label)
        wait_layout.addWidget(self.wait_spin)
        wait_layout.addStretch(1)
        root.addLayout(wait_layout)

        self.ratio_checkbox = QCheckBox("等比应用（修改任一项时等比例调整其余项）")
        root.addWidget(self.ratio_checkbox)

        bottom = QHBoxLayout()
        self.default_button = QPushButton("恢复默认")
        self.previous_button = QPushButton("恢复上次")
        self.cancel_button = QPushButton("取消")
        self.ok_button = QPushButton("确定")
        self.ok_button.setDefault(True)
        bottom.addWidget(self.default_button)
        bottom.addWidget(self.previous_button)
        bottom.addStretch(1)
        bottom.addWidget(self.cancel_button)
        bottom.addWidget(self.ok_button)
        root.addLayout(bottom)

        self.default_button.clicked.connect(self.restore_defaults)
        self.previous_button.clicked.connect(self.restore_previous)
        self.cancel_button.clicked.connect(self.close)
        self.ok_button.clicked.connect(self.accept)

    def _build_frame_group(self) -> QGroupBox:
        group = QGroupBox("动作检测帧数设置（3秒滑动窗）")
        group.setToolTip("最近 3 秒内累计识别到指定帧数后，标记该工序完成。")
        layout = QFormLayout(group)
        layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setHorizontalSpacing(20)
        layout.setVerticalSpacing(12)

        for action in ACTION_SETTINGS:
            spin = QSpinBox()
            spin.setRange(1, 600)
            spin.setSingleStep(1)
            spin.setFixedWidth(130)
            spin.valueChanged.connect(
                lambda value, key=action.key: self._apply_ratio(
                    key,
                    value,
                    self._frame_spins,
                    minimum=1,
                    maximum=600,
                )
            )
            self._frame_spins[action.key] = spin
            layout.addRow(QLabel(action.label), spin)

        return group

    def _build_quality_group(self) -> QGroupBox:
        group = QGroupBox("动作阈值设置（动作质量）")
        group.setToolTip("百分数越高，对该工序动作质量要求越严格。")
        layout = QFormLayout(group)
        layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        layout.setHorizontalSpacing(20)
        layout.setVerticalSpacing(12)

        for action in ACTION_SETTINGS:
            spin = QSpinBox()
            spin.setRange(0, 100)
            spin.setSingleStep(5)
            spin.setSuffix(" %")
            spin.setFixedWidth(130)
            spin.valueChanged.connect(
                lambda value, key=action.key: self._apply_ratio(
                    key,
                    value,
                    self._quality_spins,
                    minimum=0,
                    maximum=100,
                )
            )
            self._quality_spins[action.key] = spin
            layout.addRow(QLabel(action.label), spin)

        return group

    def _apply_ratio(
        self,
        changed_key: str,
        value: int,
        spins: dict[str, QSpinBox],
        *,
        minimum: int,
        maximum: int,
    ) -> None:
        if self._ratio_guard:
            return
        if not self.ratio_checkbox.isChecked():
            spins[changed_key].setProperty("last_ratio_value", value)
            return

        old_value = spins[changed_key].property("last_ratio_value")
        if not isinstance(old_value, int) or old_value <= 0:
            old_value = max(value, 1)
        ratio = value / old_value if old_value else 1

        self._ratio_guard = True
        try:
            for key, spin in spins.items():
                current = spin.value()
                if key != changed_key:
                    spin.setValue(max(minimum, min(maximum, round(current * ratio))))
                spin.setProperty("last_ratio_value", spin.value())
        finally:
            self._ratio_guard = False

    def set_settings(self, settings: dict[str, Any]) -> None:
        normalized = normalize_sop_settings(settings)
        actions = normalized["actions"]
        self.wait_spin.setValue(int(normalized["wait_garment_seconds"]))

        self._ratio_guard = True
        try:
            for action in ACTION_SETTINGS:
                action_settings = actions[action.key]
                frame_spin = self._frame_spins[action.key]
                quality_spin = self._quality_spins[action.key]
                frame_spin.setValue(int(action_settings["required_frames"]))
                quality_spin.setValue(int(action_settings["quality_threshold"]))
                frame_spin.setProperty("last_ratio_value", frame_spin.value())
                quality_spin.setProperty("last_ratio_value", quality_spin.value())
        finally:
            self._ratio_guard = False

    def settings(self) -> dict[str, Any]:
        settings = normalize_sop_settings(default_sop_settings())
        settings["wait_garment_seconds"] = self.wait_spin.value()
        for action in ACTION_SETTINGS:
            settings["actions"][action.key]["required_frames"] = self._frame_spins[
                action.key
            ].value()
            settings["actions"][action.key]["quality_threshold"] = self._quality_spins[
                action.key
            ].value()
        return settings

    def restore_defaults(self) -> None:
        self.set_settings(default_sop_settings())

    def restore_previous(self) -> None:
        if self._last_settings is None:
            QMessageBox.information(self, "恢复上次", "当前没有可恢复的上次设置。")
            return
        self.set_settings(self._last_settings)

    def accept(self) -> None:
        parent = self.parent()
        if isinstance(parent, MainWindow):
            parent.apply_process_settings(self.settings())
        self.close()


class MainWindow(QMainWindow):
    def __init__(self, device: str = "") -> None:
        super().__init__()
        self.setWindowTitle("AI 服装动作质检系统")
        self.resize(1180, 760)

        self.device = device if device else None
        self.settings_path = DEFAULT_SOP_CONFIG_PATH
        self.current_settings = load_sop_settings(self.settings_path)
        self.previous_settings: dict[str, Any] | None = None
        self.detection_thread: DetectionThread | None = None
        self.last_controller: SopFlowController | None = None
        self.current_frame: QImage | None = None
        self.is_recording = False

        self._build_ui()
        self._apply_theme()
        self.refresh_status_panel()

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self.update_clock()

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)
        self.setCentralWidget(central)

        header = QHBoxLayout()
        title = QLabel("AI 服装动作质检系统")
        title.setObjectName("titleLabel")
        self.clock_label = QLabel()
        self.clock_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        header.addWidget(title)
        header.addWidget(self.clock_label, stretch=1)
        root.addLayout(header)

        content = QGridLayout()
        content.setColumnStretch(0, 0)
        content.setColumnStretch(1, 1)
        content.setColumnStretch(2, 0)
        content.setHorizontalSpacing(14)
        root.addLayout(content, stretch=1)

        content.addWidget(self._build_left_panel(), 0, 0)
        content.addWidget(self._build_center_panel(), 0, 1)
        content.addWidget(self._build_right_panel(), 0, 2)

    def _build_left_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setMinimumWidth(300)
        layout = QVBoxLayout(panel)
        layout.setSpacing(12)

        source_group = QGroupBox("数据源设置")
        source_layout = QVBoxLayout(source_group)
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("摄像头地址、视频路径或 0")
        self.source_edit.setText("0")
        self.import_button = QPushButton("导入视频")
        self.camera_button = QPushButton("开启相机")
        self.stop_button = QPushButton("停止检测")
        self.stop_button.setEnabled(False)
        source_layout.addWidget(QLabel("数据源地址"))
        source_layout.addWidget(self.source_edit)
        source_layout.addWidget(self.import_button)
        source_layout.addWidget(self.camera_button)
        layout.addWidget(source_group)

        detect_group = QGroupBox("检测参数")
        detect_layout = QFormLayout(detect_group)
        self.model_edit = QLineEdit(str(DEFAULT_MODEL_PATH))
        self.model_button = QPushButton("选择模型")
        # self.model_edit.setVisible(False)
        # self.model_button.setVisible(False)
        model_row = QHBoxLayout()
        model_row.addWidget(self.model_edit)
        model_row.addWidget(self.model_button)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 60)
        self.interval_spin.setValue(1)
        self.interval_spin.setToolTip("1 为每帧检测；3 为推荐值；更大值可降低负载。")

        self.conf_spin = QSpinBox()
        self.conf_spin.setRange(1, 100)
        self.conf_spin.setValue(80)
        self.conf_spin.setSuffix(" %")

        # detect_layout.addRow(QLabel("模型文件"), model_row)
        detect_layout.addRow("检测间隔", self.interval_spin)
        detect_layout.addRow("识别置信度", self.conf_spin)
        layout.addWidget(detect_group)

        action_group = QGroupBox("功能")
        action_layout = QVBoxLayout(action_group)
        self.detect_button = QPushButton("开启检测")
        self.start_cycle_button = QPushButton("开始新一轮")
        self.start_cycle_button.setEnabled(False)
        self.report_button = QPushButton("结算报表")
        self.export_button = QPushButton("导出 Excel")
        self.record_button = QPushButton("开始录像")
        self.record_button.setEnabled(False)
        self.settings_button = QPushButton("参数设置")
        action_layout.addWidget(self.detect_button)
        action_layout.addWidget(self.start_cycle_button)
        action_layout.addWidget(self.report_button)
        action_layout.addWidget(self.export_button)
        action_layout.addWidget(self.record_button)
        action_layout.addWidget(self.settings_button)
        layout.addWidget(action_group)

        stats_group = QGroupBox("生产统计")
        stats_layout = QFormLayout(stats_group)
        self.total_label = QLabel("0")
        self.ok_label = QLabel("0")
        self.ng_label = QLabel("0")
        stats_layout.addRow("今日检测", self.total_label)
        stats_layout.addRow("合格", self.ok_label)
        stats_layout.addRow("不合格", self.ng_label)
        layout.addWidget(stats_group)
        layout.addStretch(1)

        self.import_button.clicked.connect(self.import_video)
        self.camera_button.clicked.connect(self.use_camera)
        self.model_button.clicked.connect(self.choose_model)
        self.detect_button.clicked.connect(self.toggle_detection)
        self.start_cycle_button.clicked.connect(self.start_new_cycle)
        self.settings_button.clicked.connect(self.open_process_settings)
        self.report_button.clicked.connect(self.finish_report)
        self.export_button.clicked.connect(self.export_excel)
        self.record_button.clicked.connect(self.toggle_recording)

        return panel

    def _build_center_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("mainPanel")
        layout = QVBoxLayout(panel)
        layout.setSpacing(10)

        self.video_placeholder = QLabel("视频画面将在这里显示")
        self.video_placeholder.setObjectName("videoPlaceholder")
        self.video_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_placeholder.setMinimumHeight(420)
        layout.addWidget(self.video_placeholder, stretch=2)

        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMinimumHeight(180)
        layout.addWidget(self.log_output, stretch=1)
        return panel

    def _build_right_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setMinimumWidth(260)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("工序完成状态"))

        self.status_labels: dict[str, QLabel] = {}
        for action in ACTION_SETTINGS:
            label = QLabel()
            label.setObjectName("statusItem")
            label.setMinimumHeight(34)
            self.status_labels[action.key] = label
            layout.addWidget(label)

        layout.addStretch(1)
        return panel

    def _apply_theme(self) -> None:
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor("#17191d"))
        palette.setColor(QPalette.ColorRole.WindowText, QColor("#f3f4f6"))
        palette.setColor(QPalette.ColorRole.Base, QColor("#111318"))
        palette.setColor(QPalette.ColorRole.Text, QColor("#f3f4f6"))
        palette.setColor(QPalette.ColorRole.Button, QColor("#2b3340"))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor("#f3f4f6"))
        self.setPalette(palette)

        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background: #17191d;
                color: #f3f4f6;
                font-size: 14px;
            }
            #titleLabel {
                font-size: 24px;
                font-weight: 700;
                color: #58a6ff;
            }
            QFrame#sidePanel, QFrame#mainPanel, QGroupBox {
                border: 1px solid #343b47;
                border-radius: 6px;
                background: #20232a;
            }
            QGroupBox {
                margin-top: 14px;
                padding: 12px;
                font-weight: 700;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
                color: #58a6ff;
            }
            QLineEdit, QTextEdit, QSpinBox {
                background: #111318;
                border: 1px solid #4b5563;
                border-radius: 4px;
                padding: 6px;
                color: #7CFC4A;
                selection-background-color: #285f9b;
            }
            QPushButton {
                background: #3b4656;
                border: 1px solid #556173;
                border-radius: 4px;
                padding: 8px 12px;
                min-height: 28px;
            }
            QPushButton:hover {
                background: #4b596d;
            }
            QPushButton:disabled {
                color: #8b949e;
                background: #2b3038;
            }
            #videoPlaceholder {
                border: 1px solid #343b47;
                border-radius: 6px;
                background: #0f1115;
                color: #9ca3af;
                font-size: 18px;
            }
            QLabel#statusItem {
                border-bottom: 1px solid #343b47;
                padding: 6px 4px;
                font-size: 15px;
            }
            """
        )

        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        self.findChild(QLabel, "titleLabel").setFont(title_font)

    def update_clock(self) -> None:
        self.clock_label.setText(QTime.currentTime().toString("HH:mm:ss"))

    def append_log(self, message: str) -> None:
        self.log_output.append(message.rstrip())

    def refresh_status_panel(self) -> None:
        self.update_status_panel(SopFlowController(self.current_settings).status())

    @Slot(dict)
    def update_status_panel(self, status: dict[str, dict[str, Any]]) -> None:
        for action in ACTION_SETTINGS:
            item = status[action.key]
            if item["state"] == "done":
                marker = "●"
                color = "#33d17a"
            elif item["state"] == "active":
                marker = "▶"
                color = "#ffb454"
            else:
                marker = "○"
                color = "#9ca3af"

            if item["required_checks"] > 1:
                count_text = f" / 已检{item['check_count']}/{item['required_checks']}次"
            elif item["open_ended_checks"]:
                count_text = f" / 已检{item['check_count']}次"
            else:
                count_text = f" / 已检{item['check_count']}次"
            self.status_labels[action.key].setText(
                f"{marker} {action.label}  "
                f"{item['progress']}/{item['required']}帧 / "
                f"{item['quality']}% / {item['window_seconds']:.0f}秒"
                f"{count_text}"
            )
            self.status_labels[action.key].setStyleSheet(f"color: {color};")

    def import_video(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择视频文件",
            str(PROJECT_ROOT),
            "Video Files (*.mp4 *.avi *.mov *.mkv);;All Files (*)",
        )
        if file_path:
            self.source_edit.setText(file_path)
            self.append_log(f"已导入视频: {file_path}")

    def use_camera(self) -> None:
        if not self.source_edit.text().strip():
            self.source_edit.setText("0")
        self.append_log(f"已设置相机源: {self.source_edit.text().strip()}")

    def choose_model(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择模型文件",
            str(PROJECT_ROOT / "weights"),
            "Model Files (*.pt *.onnx);;All Files (*)",
        )
        if file_path:
            self.model_edit.setText(file_path)

    def open_process_settings(self) -> None:
        dialog = ProcessParameterDialog(
            self.current_settings,
            self,
            previous_settings=self.previous_settings,
        )
        dialog.show()

    def apply_process_settings(self, settings: dict[str, Any]) -> None:
        self.previous_settings = self.current_settings
        self.current_settings = normalize_sop_settings(settings)
        save_sop_settings(self.current_settings, self.settings_path)
        self.refresh_status_panel()
        self.append_log(f"工序参数已保存: {self.settings_path}")

    def toggle_recording(self) -> None:
        if not self.is_recording:
            if self.detection_thread is None or not self.detection_thread.isRunning():
                return
            default_path = str(
                PROJECT_ROOT / f"record_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
            )
            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "保存录像",
                default_path,
                "MP4 Video (*.mp4);;AVI Video (*.avi);;All Files (*)",
            )
            if file_path:
                self.detection_thread.start_recording(file_path)
                self.is_recording = True
                self.record_button.setText("停止录像")
                self.record_button.setStyleSheet("color: #ffb454;")
                self.append_log(f"开始录制视频: {file_path}")
        else:
            if self.detection_thread is not None:
                self.detection_thread.stop_recording()
            self.is_recording = False
            self.record_button.setText("开始录像")
            self.record_button.setStyleSheet("")
            self.append_log("已停止录制视频。")

    def toggle_detection(self) -> None:
        if self.detection_thread is not None and self.detection_thread.isRunning():
            self.stop_detection()
        else:
            self.start_detection()

    def start_detection(self) -> None:
        if self.detection_thread is not None and self.detection_thread.isRunning():
            QMessageBox.information(self, "检测运行中", "当前检测线程仍在运行。")
            return

        source = self.source_edit.text().strip()
        if not source:
            QMessageBox.warning(self, "缺少数据源", "请输入摄像头地址、视频路径或 0。")
            return

        save_sop_settings(self.current_settings, self.settings_path)
        args = argparse.Namespace(
            source=source,
            model=self.model_edit.text().strip(),
            conf=self.conf_spin.value() / 100,
            iou=0.7,
            imgsz=640,
            device=self.device,
            vid_stride=self.interval_spin.value(),
            max_det=5,
            # quantize="fp16",
            window_name="YOLO realtime detection",
            no_display=False,
            max_frames=None,
            sop_settings=self.current_settings,
        )

        self.current_frame = None
        self.video_placeholder.setText("正在加载模型和视频源...")
        self.video_placeholder.setPixmap(QPixmap())
        self.detection_thread = DetectionThread(args, self)
        self.last_controller = self.detection_thread.controller
        self.detection_thread.frame_ready.connect(self.update_video_frame)
        self.detection_thread.log_ready.connect(self.append_log)
        self.detection_thread.status_ready.connect(self.update_status_panel)
        self.detection_thread.cycle_completed.connect(self.on_cycle_ready)
        self.detection_thread.garment_recorded.connect(self.on_garment_recorded)
        self.detection_thread.finished_result.connect(self.on_detection_finished)
        self.detection_thread.start()

        self.detect_button.setText("停止检测")
        self.start_cycle_button.setEnabled(True)
        self.record_button.setEnabled(True)
        self.is_recording = False
        self.record_button.setText("开始录像")
        self.record_button.setStyleSheet("")
        self.append_log("检测已在 GUI 中启动。")

    def stop_detection(self) -> None:
        if self.detection_thread is None:
            return
        if self.detection_thread.isRunning():
            self.detection_thread.stop()
            self.append_log("正在停止检测...")
            self.detect_button.setText("开启检测")
            self.start_cycle_button.setEnabled(False)

    def start_new_cycle(self) -> None:
        if self.detection_thread is None or not self.detection_thread.isRunning():
            return
        self.detection_thread.start_new_cycle()

    @Slot(QImage)
    def update_video_frame(self, image: QImage) -> None:
        self.current_frame = image
        self.render_current_frame()

    def render_current_frame(self) -> None:
        if self.current_frame is None:
            return

        pixmap = QPixmap.fromImage(self.current_frame)
        scaled = pixmap.scaled(
            self.video_placeholder.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.video_placeholder.setPixmap(scaled)

    @Slot(int, str)
    def on_detection_finished(self, exit_code: int, message: str) -> None:
        self.detect_button.setText("开启检测")
        self.detect_button.setEnabled(True)
        self.start_cycle_button.setEnabled(False)
        self.record_button.setEnabled(False)
        if self.is_recording:
            self.is_recording = False
            self.record_button.setText("开始录像")
            self.record_button.setStyleSheet("")
            self.append_log("视频录制已随检测停止而结束。")
        if self.current_frame is None:
            self.video_placeholder.setText("视频画面将在这里显示")
        self.append_log(f"{message} code={exit_code}")
        if self.detection_thread is not None:
            self.detection_thread.deleteLater()
            self.detection_thread = None

    @Slot()
    def on_cycle_ready(self) -> None:
        """所有必选工序已完成，等待用户手动操作。"""
        self.append_log("所有必选工序已完成，请点击「开始新一轮」或「结算报表」。")

    @Slot()
    def on_garment_recorded(self) -> None:
        """一件衣物的检测记录已保存到数组中。"""
        self.total_label.setText(str(int(self.total_label.text()) + 1))
        self.ok_label.setText(str(int(self.ok_label.text()) + 1))

    def finish_report(self) -> None:
        if self.detection_thread is None or not self.detection_thread.isRunning():
            QMessageBox.warning(self, "无法结算", "检测线程未运行。")
            return
        self.detection_thread.request_finish_report()

    def export_excel(self) -> None:
        controller = None
        if self.detection_thread is not None:
            controller = self.detection_thread.controller
        elif self.last_controller is not None:
            controller = self.last_controller

        if controller is None:
            QMessageBox.warning(self, "导出失败", "没有可导出的检测记录。")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出 Excel",
            str(
                PROJECT_ROOT
                / f"检测记录_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            ),
            "CSV Files (*.csv);;All Files (*)",
        )

        if file_path:
            try:
                controller.export_to_csv(file_path)
                self.append_log(f"检测记录已导出: {file_path}")
                QMessageBox.information(
                    self, "导出成功", f"检测记录已导出到:\n{file_path}"
                )
            except Exception as e:
                self.append_log(f"导出失败: {e}")
                QMessageBox.critical(self, "导出失败", f"导出时发生错误:\n{e}")

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self.render_current_frame()

    def closeEvent(self, event: Any) -> None:
        self.stop_detection()
        if self.detection_thread is not None and self.detection_thread.isRunning():
            self.detection_thread.wait(3000)
        event.accept()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI 服装动作质检系统 GUI")
    parser.add_argument(
        "--device",
        type=str,
        default="cpu",
        help="运行设备，例如 'cpu', '0' (用于 GPU), 或者 'mps'。留空表示自动选择。",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    app = QApplication(sys.argv)
    window = MainWindow(args.device)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
