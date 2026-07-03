"""Video batch processing for Rex-Omni automatic annotation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Literal

from .annotator import (
    AnnotationResult,
    annotate_with_rex_omni,
)


def get_video_info(video_path: str) -> dict[str, Any]:
    """Extract video metadata using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,duration",
        "-of",
        "json",
        video_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    stream = data["streams"][0]

    # Parse frame rate (e.g., "30/1" -> 30.0)
    fps_parts = stream["r_frame_rate"].split("/")
    fps = float(fps_parts[0]) / float(fps_parts[1])

    return {
        "width": int(stream["width"]),
        "height": int(stream["height"]),
        "fps": fps,
        "duration": float(stream.get("duration", 0.0)),
    }


def extract_frames_from_video(
    video_path: str,
    output_dir: str,
    fps: float = 1.0,
    max_frames: int | None = None,
) -> list[str]:
    """
    Extract frames from a video file.

    Args:
        video_path: Source video file path
        output_dir: Directory to save extracted frames
        fps: Frames per second to extract
        max_frames: Maximum frames to extract

    Returns:
        List of extracted frame paths
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Get video name for frame naming
    video_name = Path(video_path).stem

    # Build ffmpeg command
    cmd = [
        "ffmpeg",
        "-i",
        video_path,
        "-vf",
        f"fps={fps}",
        "-q:v",
        "2",  # High quality JPEG
    ]

    # Add frame limit if specified
    if max_frames is not None:
        cmd.extend(["-frames:v", str(max_frames)])

    # Output pattern: video_name_frame_000001.jpg
    output_pattern = str(output_path / f"{video_name}_frame_%06d.jpg")
    cmd.append(output_pattern)

    print(f"  Extracting frames from: {Path(video_path).name}", flush=True)
    print(f"    FPS: {fps}, Max frames: {max_frames or 'unlimited'}", flush=True)

    subprocess.run(cmd, check=True, capture_output=True)

    # Get list of extracted frames
    extracted_frames = sorted(output_path.glob(f"{video_name}_frame_*.jpg"))
    print(f"    ✓ Extracted {len(extracted_frames)} frames", flush=True)

    return [str(f) for f in extracted_frames]


def create_yolo_dataset_structure(
    root_dir: str,
    task: Literal["detect", "segment"],
    classes: list[str],
) -> dict[str, str]:
    """
    Create YOLO dataset directory structure.

    Structure:
        {root_dir}/
            images/
                train/
                val/
            labels/
                train/
                val/
            data.yaml
    """
    root = Path(root_dir)
    root.mkdir(parents=True, exist_ok=True)

    # Create directories
    dirs = {
        "images_train": root / "images" / "train",
        "images_val": root / "images" / "val",
        "labels_train": root / "labels" / "train",
        "labels_val": root / "labels" / "val",
    }

    for dir_path in dirs.values():
        dir_path.mkdir(parents=True, exist_ok=True)

    # Create data.yaml
    data_yaml_content = f"""path: {root.absolute()}
train: images/train
val: images/val
"""

    if task == "segment":
        data_yaml_content += "task: segment\n"

    data_yaml_content += "\nnames:\n"
    for i, class_name in enumerate(classes):
        data_yaml_content += f"  {i}: {class_name}\n"

    yaml_path = root / "data.yaml"
    yaml_path.write_text(data_yaml_content, encoding="utf-8")

    return {
        "root": str(root),
        "data_yaml": str(yaml_path),
        **{k: str(v) for k, v in dirs.items()},
    }


def process_single_video(
    video_path: str,
    output_images_dir: str,
    rex_wrapper: Any,
    categories: list[str],
    class_mapping: dict[str, int],
    fps: float,
    max_frames: int | None,
    task: Literal["detect", "segment"],
    confidence_threshold: float,
) -> tuple[list[str], list[AnnotationResult]]:
    """
    Process a single video: extract frames and annotate them.

    Returns:
        Tuple of (extracted_frame_paths, annotation_results)
    """
    # Extract frames
    frame_paths = extract_frames_from_video(
        video_path=video_path,
        output_dir=output_images_dir,
        fps=fps,
        max_frames=max_frames,
    )

    if not frame_paths:
        print(f"  ✗ No frames extracted from {Path(video_path).name}", flush=True)
        return [], []

    # Annotate frames
    print(f"  Annotating {len(frame_paths)} frames...", flush=True)
    results = []

    for i, frame_path in enumerate(frame_paths, 1):
        try:
            if i % 10 == 0 or i == len(frame_paths):
                print(
                    f"    [{i}/{len(frame_paths)}] {Path(frame_path).name}", flush=True
                )

            result = annotate_with_rex_omni(
                rex_wrapper=rex_wrapper,
                image_path=frame_path,
                categories=categories,
                class_mapping=class_mapping,
                task=task,
                confidence_threshold=confidence_threshold,
            )
            results.append(result)
        except Exception as e:
            print(f"    ✗ Error annotating {Path(frame_path).name}: {e}", flush=True)
            continue

    total_detections = sum(len(r.detections) for r in results)
    print(
        f"  ✓ Annotated {len(results)} frames, {total_detections} detections",
        flush=True,
    )

    return frame_paths, results


def process_videos_batch(
    video_path: str,
    output_dir: str,
    rex_wrapper: Any,
    categories: list[str],
    class_mapping: dict[str, int],
    fps: float = 1.0,
    max_frames: int | None = None,
    split_name: str = "train",
    task: Literal["detect", "segment"] = "detect",
    confidence_threshold: float = 0.3,
) -> dict[str, Any]:
    """
    Process multiple videos or a single video.

    Args:
        video_path: Path to video file or directory containing videos
        output_dir: Output directory for YOLO dataset
        rex_wrapper: RexOmniWrapper instance
        categories: List of category names
        class_mapping: Category to class ID mapping
        fps: Frames per second to extract
        max_frames: Maximum frames per video
        split_name: Dataset split name (train/val)
        task: Detection or segmentation task
        confidence_threshold: Minimum confidence for detections

    Returns:
        Summary dictionary with processing statistics
    """
    # Create YOLO dataset structure
    paths = create_yolo_dataset_structure(
        root_dir=output_dir,
        task=task,
        classes=categories,
    )

    # Get video files
    video_path_obj = Path(video_path)
    if video_path_obj.is_file():
        video_files = [video_path_obj]
    elif video_path_obj.is_dir():
        video_files = []
        for ext in [
            "*.mp4",
            "*.avi",
            "*.mov",
            "*.mkv",
            "*.MP4",
            "*.AVI",
            "*.MOV",
            "*.MKV",
        ]:
            video_files.extend(video_path_obj.glob(ext))
        video_files = sorted(video_files)
    else:
        raise ValueError(f"Invalid video path: {video_path}")

    if not video_files:
        raise ValueError(f"No video files found in: {video_path}")

    print(f"\nFound {len(video_files)} video(s) to process", flush=True)
    print("=" * 60, flush=True)

    # Process each video
    all_frames = []
    all_results = []

    output_images_dir = Path(paths[f"images_{split_name}"])

    for i, video_file in enumerate(video_files, 1):
        print(f"\n[Video {i}/{len(video_files)}] {video_file.name}", flush=True)
        print("-" * 60, flush=True)

        try:
            frames, results = process_single_video(
                video_path=str(video_file),
                output_images_dir=str(output_images_dir),
                rex_wrapper=rex_wrapper,
                categories=categories,
                class_mapping=class_mapping,
                fps=fps,
                max_frames=max_frames,
                task=task,
                confidence_threshold=confidence_threshold,
            )
            all_frames.extend(frames)
            all_results.extend(results)
        except Exception as e:
            print(f"  ✗ Failed to process {video_file.name}: {e}", flush=True)
            import traceback

            traceback.print_exc()
            continue

    # Create summary
    total_detections = sum(len(r.detections) for r in all_results)
    avg_detections = total_detections / len(all_results) if all_results else 0

    summary = {
        "videos_processed": len(video_files),
        "total_frames": len(all_frames),
        "frames_annotated": len(all_results),
        "total_detections": total_detections,
        "avg_detections_per_frame": avg_detections,
        "data_yaml": paths["data_yaml"],
        "output_dir": output_dir,
        "split": split_name,
        "categories": categories,
        "class_mapping": class_mapping,
    }

    # Save summary
    summary_path = Path(output_dir) / f"{split_name}_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    return summary
