"""Realtime YOLO detection for local videos, webcams, and RTSP streams."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_MODEL_PATH = PROJECT_ROOT / "weights" / "best.pt"
STREAM_PREFIXES = ("rtsp://", "rtmp://", "http://", "https://", "udp://", "tcp://")
CONF_THRESH = 0.9
DEFAULT_SOP_CONFIG_PATH = PROJECT_ROOT / "configs" / "sop_runtime_settings.json"
PANEL_WIDTH = 360
PANEL_PADDING = 18
PANEL_FONT_SIZE = 22
PANEL_SMALL_FONT_SIZE = 16

DEFAULT_WAIT_GARMENT_SECONDS = 60
DEFAULT_ACTION_STEP_DEFINITIONS = (
    {
        "key": "smell",
        "label": "闻味检测",
        "model_labels": ("smell",),
        "required_frames": 5,
        "quality_threshold": 60,
    },
    {
        "key": "scan_tag",
        "label": "扫码录入",
        "model_labels": ("scan_tag",),
        "required_frames": 15,
        "quality_threshold": 80,
    },
    {
        "key": "check_tag",
        "label": "吊牌检查",
        "model_labels": ("check_tag",),
        "required_frames": 45,
        "quality_threshold": 60,
    },
    {
        "key": "check_sleeve",
        "label": "袖口检查(2个)",
        "model_labels": ("check_sleeve", "check_cuff"),
        "required_frames": 5,
        "quality_threshold": 60,
    },
    {
        "key": "check_pocket",
        "label": "口袋检查(2个)",
        "model_labels": ("check_pocket",),
        "required_frames": 10,
        "quality_threshold": 60,
    },
    {
        "key": "check_garment",
        "label": "外观检查",
        "model_labels": ("check_garment",),
        "required_frames": 60,
        "quality_threshold": 60,
    },
    {
        "key": "fold_store",
        "label": "折叠入库",
        "model_labels": ("fold", "pack"),
        "required_frames": 20,
        "quality_threshold": 40,
    },
)


@dataclass(frozen=True)
class ActionStep:
    key: str
    label: str
    model_labels: tuple[str, ...]
    required_frames: int
    quality_threshold: int


def default_sop_settings() -> dict[str, Any]:
    return {
        "wait_garment_seconds": DEFAULT_WAIT_GARMENT_SECONDS,
        "actions": {
            str(step["key"]): {
                "label": str(step["label"]),
                "model_labels": list(step["model_labels"]),
                "required_frames": int(step["required_frames"]),
                "quality_threshold": int(step["quality_threshold"]),
            }
            for step in DEFAULT_ACTION_STEP_DEFINITIONS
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

    for key, default_action in settings["actions"].items():
        raw_action = raw_actions.get(key)
        if not isinstance(raw_action, dict):
            continue

        if "required_frames" in raw_action:
            default_action["required_frames"] = max(
                1,
                min(600, int(raw_action["required_frames"])),
            )
        if "quality_threshold" in raw_action:
            default_action["quality_threshold"] = max(
                0,
                min(100, int(raw_action["quality_threshold"])),
            )

    return settings


def load_sop_settings(config_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(config_path or DEFAULT_SOP_CONFIG_PATH)
    if not path.exists():
        return default_sop_settings()

    with path.open("r", encoding="utf-8") as file:
        return normalize_sop_settings(json.load(file))


def save_sop_settings(
    settings: dict[str, Any], config_path: str | Path | None = None
) -> None:
    path = Path(config_path or DEFAULT_SOP_CONFIG_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = normalize_sop_settings(settings)
    with path.open("w", encoding="utf-8") as file:
        json.dump(normalized, file, ensure_ascii=False, indent=2)
        file.write("\n")


def settings_to_action_steps(settings: dict[str, Any]) -> tuple[ActionStep, ...]:
    normalized = normalize_sop_settings(settings)
    actions = normalized["actions"]
    steps: list[ActionStep] = []
    for definition in DEFAULT_ACTION_STEP_DEFINITIONS:
        key = str(definition["key"])
        action = actions[key]
        steps.append(
            ActionStep(
                key=key,
                label=str(action["label"]),
                model_labels=tuple(
                    str(label).strip().lower() for label in action["model_labels"]
                ),
                required_frames=int(action["required_frames"]),
                quality_threshold=int(action["quality_threshold"]),
            )
        )
    return tuple(steps)


runtime_sop_settings = default_sop_settings()
runtime_action_steps = settings_to_action_steps(runtime_sop_settings)
action_windows = {
    step.key: deque(maxlen=step.required_frames) for step in runtime_action_steps
}
action_detected = {step.key: False for step in runtime_action_steps}


def configure_sop_settings(settings: dict[str, Any]) -> None:
    global runtime_sop_settings, runtime_action_steps, action_windows, action_detected

    runtime_sop_settings = normalize_sop_settings(settings)
    runtime_action_steps = settings_to_action_steps(runtime_sop_settings)
    action_windows = {
        step.key: deque(maxlen=step.required_frames) for step in runtime_action_steps
    }
    action_detected = {step.key: False for step in runtime_action_steps}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run realtime YOLO detection on a local video path, webcam index, "
            "or RTSP/video stream URL."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "source",
        help='video file path, RTSP/HTTP stream URL, or webcam index such as "0"',
    )
    parser.add_argument(
        "--model",
        default=str(DEFAULT_MODEL_PATH),
        help="YOLO model weights path",
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=0.25,
        help="minimum detection confidence",
    )
    parser.add_argument(
        "--iou",
        type=float,
        default=0.7,
        help="NMS IOU threshold",
    )
    parser.add_argument(
        "--imgsz",
        type=int,
        default=640,
        help="inference image size",
    )
    parser.add_argument(
        "--device",
        default=None,
        help='inference device, for example "cpu", "0", or "cuda:0"',
    )
    parser.add_argument(
        "--vid-stride",
        type=int,
        default=1,
        help="process every Nth frame",
    )
    parser.add_argument(
        "--max-det",
        type=int,
        default=300,
        help="maximum detections per frame",
    )
    parser.add_argument(
        "--half",
        action="store_true",
        help="use FP16 inference when supported by the selected device",
    )
    parser.add_argument(
        "--window-name",
        default="YOLO realtime detection",
        help="OpenCV display window title",
    )
    parser.add_argument(
        "--no-display",
        action="store_true",
        help="run inference without opening a display window",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=None,
        help="stop after processing this many frames",
    )
    parser.add_argument(
        "--sop-config",
        default=str(DEFAULT_SOP_CONFIG_PATH),
        help="SOP runtime settings JSON path",
    )
    return parser.parse_args(argv)


def load_runtime_dependencies() -> tuple[Any, Any]:
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency: opencv-python. Install dependencies with "
            "`uv sync` or `pip install ultralytics opencv-python`."
        ) from exc

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency: ultralytics. Install dependencies with "
            "`uv sync` or `pip install ultralytics opencv-python`."
        ) from exc

    return cv2, YOLO


def normalize_model_path(raw_model_path: str) -> Path:
    model_path = Path(raw_model_path).expanduser()
    if not model_path.exists():
        raise FileNotFoundError(f"Model file not found: {model_path}")
    if not model_path.is_file():
        raise FileNotFoundError(f"Model path is not a file: {model_path}")
    return model_path


def normalize_source(raw_source: str) -> int | str:
    source = raw_source.strip()
    if not source:
        raise ValueError("Source cannot be empty.")

    if source.isdecimal():
        return int(source)

    if source.lower().startswith(STREAM_PREFIXES):
        return source

    source_path = Path(source).expanduser()
    if not source_path.exists():
        raise FileNotFoundError(f"Video source not found: {source_path}")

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
) -> tuple[Any, int, list[tuple[str, float]]]:
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return frame, 0, []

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
        detected_actions.append((class_name, float(confidence)))
        label = f"{class_name} {float(confidence):.2f}"
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)
        # 日志输出
        print(f"[DETECT] {label}")

        (text_width, text_height), baseline = cv2.getTextSize(
            label,
            font,
            font_scale,
            thickness,
        )
        label_padding = 4
        text_y = y1 - 8
        if text_y - text_height - baseline - label_padding < 0:
            text_y = min(height - baseline - label_padding, y1 + text_height + 8)

        rect_top = max(0, text_y - text_height - baseline - label_padding)
        rect_bottom = min(height - 1, text_y + baseline + label_padding)
        rect_right = min(width - 1, x1 + text_width + label_padding * 2)
        cv2.rectangle(
            annotated,
            (x1, rect_top),
            (rect_right, rect_bottom),
            color,
            cv2.FILLED,
        )
        cv2.putText(
            annotated,
            label,
            (x1 + label_padding, text_y),
            font,
            font_scale,
            (255, 255, 255),
            thickness,
            cv2.LINE_AA,
        )

    return annotated, len(class_ids), detected_actions


def reset_action_state() -> None:
    for window in action_windows.values():
        window.clear()
    for key in action_detected:
        action_detected[key] = False


def update_action_state(detected_actions: list[tuple[str, float]]) -> None:
    detected_scores: dict[str, float] = {}
    for label, confidence in detected_actions:
        normalized_label = label.strip().lower()
        detected_scores[normalized_label] = max(
            detected_scores.get(normalized_label, 0.0),
            float(confidence) * 100,
        )

    for step in runtime_action_steps:
        window = action_windows[step.key]
        is_detected = any(
            detected_scores.get(label, 0.0) >= step.quality_threshold
            for label in step.model_labels
        )
        window.append(1 if is_detected else 0)
        if len(window) == step.required_frames and sum(window) >= step.required_frames:
            action_detected[step.key] = True


@lru_cache(maxsize=4)
def load_panel_font(font_size: int) -> Any | None:
    try:
        from PIL import ImageFont
    except ImportError:
        return None

    font_paths = (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    )
    for font_path in font_paths:
        if Path(font_path).exists():
            return ImageFont.truetype(font_path, font_size)
    return None


def draw_action_panel_with_pil(
    cv2: Any,
    frame: Any,
    rows: list[tuple[str, tuple[int, int, int]]],
    x: int,
) -> Any | None:
    font = load_panel_font(PANEL_FONT_SIZE)
    small_font = load_panel_font(PANEL_SMALL_FONT_SIZE)
    if font is None or small_font is None:
        return None

    try:
        import numpy as np
        from PIL import Image, ImageDraw
    except ImportError:
        return None

    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    image = Image.fromarray(rgb_frame)
    draw = ImageDraw.Draw(image)

    draw.text(
        (x + PANEL_PADDING, 18),
        "待检测动作",
        fill=(255, 255, 255),
        font=font,
    )
    # draw.text(
    #     (x + PANEL_PADDING, 48),
    #     f"连续 {WINDOW_SIZE} 帧后标记完成",
    #     fill=(190, 190, 190),
    #     font=small_font,
    # )

    y = 82
    for text, bgr_color in rows:
        rgb_color = (bgr_color[2], bgr_color[1], bgr_color[0])
        draw.text((x + PANEL_PADDING, y), text, fill=rgb_color, font=font)
        y += 38

    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def draw_action_panel(cv2: Any, frame: Any) -> Any:
    frame = cv2.copyMakeBorder(
        frame,
        0,
        0,
        0,
        PANEL_WIDTH,
        cv2.BORDER_CONSTANT,
        value=(24, 24, 24),
    )
    height, width = frame.shape[:2]
    panel_x = width - PANEL_WIDTH

    rows: list[tuple[str, tuple[int, int, int]]] = []
    for step in runtime_action_steps:
        if action_detected[step.key]:
            color = (0, 210, 80)
        else:
            color = (0, 0, 255)
        rows.append((f"{step.label}({step.required_frames}帧)", color))

    pil_frame = draw_action_panel_with_pil(cv2, frame, rows, panel_x)
    if pil_frame is not None:
        return pil_frame

    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(
        frame,
        "Action checklist",
        (panel_x + PANEL_PADDING, 32),
        font,
        0.72,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        frame,
        f"Wait garment: {runtime_sop_settings['wait_garment_seconds']}s",
        (panel_x + PANEL_PADDING, 58),
        font,
        0.45,
        (190, 190, 190),
        1,
        cv2.LINE_AA,
    )

    y = 92
    for row_text, color in rows:
        ascii_text = row_text.encode("ascii", errors="ignore").decode("ascii").strip()
        cv2.putText(
            frame,
            ascii_text,
            (panel_x + PANEL_PADDING, min(y, height - 10)),
            font,
            0.52,
            color,
            2,
            cv2.LINE_AA,
        )
        y += 34

    return frame


def draw_status(cv2: Any, frame: Any, fps: float | None, detections: int) -> Any:
    label = f"FPS: {fps:.1f}  Det: {detections}" if fps else f"Det: {detections}"
    cv2.rectangle(frame, (8, 8), (230, 42), (0, 0, 0), cv2.FILLED)
    cv2.putText(
        frame,
        label,
        (14, 32),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )
    return frame


def timestamped_video_path() -> Path:
    return PROJECT_ROOT / time.strftime("%Y%m%d%H%M%S.mp4")


def output_fps(cap: Any, cv2: Any, vid_stride: int) -> float:
    source_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
    if source_fps <= 0:
        source_fps = 30.0
    return max(1.0, source_fps / vid_stride)


def create_video_writer(
    cv2: Any,
    output_path: Path,
    frame: Any,
    fps: float,
) -> Any:
    height, width = frame.shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_path), fourcc, fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Could not create output video: {output_path}")
    return writer


def run_detection(
    args: argparse.Namespace,
    frame_callback: Any | None = None,
    stop_callback: Any | None = None,
) -> int:
    cv2, YOLO = load_runtime_dependencies()
    model_path = normalize_model_path(args.model)
    source = normalize_source(args.source)
    configure_sop_settings(load_sop_settings(args.sop_config))

    if args.vid_stride < 1:
        raise ValueError("--vid-stride must be >= 1")
    if args.max_frames is not None and args.max_frames < 1:
        raise ValueError("--max-frames must be >= 1")

    print(f"Loading model: {model_path}", flush=True)
    model = YOLO(str(model_path))
    names = model_names(model)
    reset_action_state()

    cap = cv2.VideoCapture(source)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video source: {args.source}")

    use_cv_window = not args.no_display and frame_callback is None

    if use_cv_window:
        cv2.namedWindow(args.window_name, cv2.WINDOW_NORMAL)
        print("Press q or ESC in the video window to exit.", flush=True)

    predict_kwargs: dict[str, Any] = {
        "conf": args.conf,
        "iou": args.iou,
        "imgsz": args.imgsz,
        "max_det": args.max_det,
        "half": args.half,
        "verbose": False,
    }
    if args.device:
        predict_kwargs["device"] = args.device

    processed_frames = 0
    read_frames = 0
    fps_ema: float | None = None
    previous_time = time.perf_counter()
    save_path = timestamped_video_path()
    save_fps = output_fps(cap, cv2, args.vid_stride)
    video_writer: Any | None = None
    print(f"Saving annotated video to: {save_path}", flush=True)

    try:
        while True:
            if stop_callback is not None and stop_callback():
                break

            ok, frame = cap.read()
            if not ok:
                break

            read_frames += 1
            if read_frames % args.vid_stride != 0:
                continue

            results = model.predict(frame, **predict_kwargs)
            annotated, detections, detected_actions = draw_detections(
                cv2,
                frame,
                results[0],
                names,
            )
            update_action_state(detected_actions)

            now = time.perf_counter()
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
            annotated = draw_status(cv2, annotated, fps_ema, detections)
            annotated = draw_action_panel(cv2, annotated)
            if video_writer is None:
                video_writer = create_video_writer(cv2, save_path, annotated, save_fps)
            video_writer.write(annotated)

            if frame_callback is not None:
                frame_callback(annotated.copy())

            if args.no_display:
                print(
                    f"frame={read_frames} processed={processed_frames} "
                    f"detections={detections}",
                    flush=True,
                )
            elif use_cv_window:
                cv2.imshow(args.window_name, annotated)
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q")):
                    break

            if args.max_frames is not None and processed_frames >= args.max_frames:
                break
    finally:
        if video_writer is not None:
            video_writer.release()
        cap.release()
        if use_cv_window:
            cv2.destroyAllWindows()

    print(f"Processed {processed_frames} frame(s).", flush=True)
    if processed_frames > 0:
        print(f"Saved annotated video: {save_path}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return run_detection(args)
    except KeyboardInterrupt:
        print("\nInterrupted.", flush=True)
        return 130
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
