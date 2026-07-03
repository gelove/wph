"""Automatic annotation using Rex-Omni for YOLO training data generation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from PIL import Image


@dataclass(frozen=True, slots=True)
class AnnotationResult:
    """Result of automatic annotation."""

    image_path: str
    label_path: str
    detections: list[dict[str, Any]]
    raw_output: str


def convert_box_to_yolo(
    box: list[float],
    image_width: int,
    image_height: int,
) -> tuple[float, float, float, float]:
    """
    Convert absolute box coordinates to YOLO format (normalized).

    Args:
        box: [x0, y0, x1, y1] in absolute coordinates
        image_width: Image width in pixels
        image_height: Image height in pixels

    Returns:
        (x_center, y_center, width, height) normalized to [0, 1]
    """
    x0, y0, x1, y1 = box
    x_center = (x0 + x1) / 2 / image_width
    y_center = (y0 + y1) / 2 / image_height
    width = (x1 - x0) / image_width
    height = (y1 - y0) / image_height
    return (x_center, y_center, width, height)


def convert_polygon_to_yolo(
    coords: list[float],
    image_width: int,
    image_height: int,
) -> list[float]:
    """
    Convert absolute polygon coordinates to YOLO format (normalized).

    Args:
        coords: [x0, y0, x1, y1, ...] in absolute coordinates
        image_width: Image width
        image_height: Image height

    Returns:
        Normalized polygon coordinates [x0, y0, x1, y1, ...]
    """
    normalized = []
    for i in range(0, len(coords), 2):
        x = coords[i] / image_width
        y = coords[i + 1] / image_height
        normalized.extend([x, y])
    return normalized


def write_yolo_label(
    label_path: str,
    detections: list[dict[str, Any]],
    class_mapping: dict[str, int],
    image_width: int,
    image_height: int,
    task: Literal["detect", "segment"],
) -> None:
    """
    Write YOLO format label file.

    Args:
        label_path: Output label file path
        detections: List of detections from Rex-Omni
        class_mapping: Mapping from class name to class ID
        image_width: Image width
        image_height: Image height
        task: "detect" or "segment"
    """
    lines = []

    for det in detections:
        category = det.get("category", "unknown")
        class_id = class_mapping.get(category)
        if class_id is None:
            continue

        if task == "detect":
            # Detection format: class_id x_center y_center width height
            box = det.get("coords")
            if not box or len(box) != 4:
                continue
            x_center, y_center, width, height = convert_box_to_yolo(
                box, image_width, image_height
            )
            lines.append(f"{class_id} {x_center:.6f} {y_center:.6f} {width:.6f} {height:.6f}")

        elif task == "segment":
            # Segmentation format: class_id x1 y1 x2 y2 ...
            coords = det.get("coords")
            if not coords or len(coords) < 6:  # At least 3 points
                continue
            normalized = convert_polygon_to_yolo(coords, image_width, image_height)
            coords_str = " ".join(f"{c:.6f}" for c in normalized)
            lines.append(f"{class_id} {coords_str}")

    Path(label_path).write_text("\n".join(lines) + "\n" if lines else "", encoding="utf-8")


def annotate_with_rex_omni(
    rex_wrapper: Any,
    image_path: str,
    categories: list[str],
    class_mapping: dict[str, int],
    task: Literal["detect", "segment"] = "detect",
    output_label_path: str | None = None,
    confidence_threshold: float = 0.3,
) -> AnnotationResult:
    """
    Annotate a single image using Rex-Omni.

    Args:
        rex_wrapper: RexOmniWrapper instance
        image_path: Path to input image
        categories: List of category names
        class_mapping: Mapping from category name to class ID
        task: "detect" or "segment"
        output_label_path: Output label file path (auto-generated if None)
        confidence_threshold: Minimum confidence threshold

    Returns:
        AnnotationResult with detection info
    """
    # Load image
    image = Image.open(image_path).convert("RGB")
    width, height = image.size

    # Run Rex-Omni inference
    rex_task = "detection" if task == "detect" else "detection"  # For segmentation, we'll use detection first
    results = rex_wrapper.inference(images=image, task=rex_task, categories=categories)
    result = results[0]

    # Extract detections
    raw_predictions = result.get("extracted_predictions", {})
    detections = []

    for category, preds in raw_predictions.items():
        for pred in preds:
            if pred.get("type") == "box":
                coords = pred.get("coords")
                if coords:
                    detections.append({
                        "category": category,
                        "coords": coords,
                        "type": "box",
                    })

    # Generate label file path if not provided
    if output_label_path is None:
        image_path_obj = Path(image_path)
        image_stem = image_path_obj.stem
        
        # 查找 'images' 目录在路径中的位置
        parts = image_path_obj.parts
        try:
            images_idx = parts.index('images')
            # 获取 images 之前的基础路径
            base_dir = Path(*parts[:images_idx])
            # 获取 images 之后的相对子路径（如 'train'）
            relative_subdir = Path(*parts[images_idx+1:-1]) if len(parts) > images_idx + 2 else Path()
            # 构建标签目录: base_dir/labels/relative_subdir
            label_dir = base_dir / "labels" / relative_subdir
        except (ValueError, IndexError):
            # 如果路径中没有 'images' 目录，回退到原有逻辑
            label_dir = image_path_obj.parent.parent / "labels" / image_path_obj.parent.name
        
        label_dir.mkdir(parents=True, exist_ok=True)
        output_label_path = str(label_dir / f"{image_stem}.txt")

    # Write YOLO label
    write_yolo_label(
        label_path=output_label_path,
        detections=detections,
        class_mapping=class_mapping,
        image_width=width,
        image_height=height,
        task=task,
    )

    return AnnotationResult(
        image_path=image_path,
        label_path=output_label_path,
        detections=detections,
        raw_output=result.get("raw_output", ""),
    )


def annotate_dataset_batch(
    rex_wrapper: Any,
    image_dir: str,
    categories: list[str],
    class_mapping: dict[str, int],
    task: Literal["detect", "segment"] = "detect",
    output_dir: str | None = None,
    confidence_threshold: float = 0.3,
    progress_callback: callable | None = None,
) -> list[AnnotationResult]:
    """
    Annotate a batch of images using Rex-Omni.

    Args:
        rex_wrapper: RexOmniWrapper instance
        image_dir: Directory containing images
        categories: List of category names
        class_mapping: Mapping from category name to class ID
        task: "detect" or "segment"
        output_dir: Output directory for labels (auto-generated if None)
        confidence_threshold: Minimum confidence threshold
        progress_callback: Optional callback(current, total, image_path)

    Returns:
        List of AnnotationResults
    """
    image_paths = sorted(Path(image_dir).glob("*.jpg")) + sorted(Path(image_dir).glob("*.png"))
    results = []

    for i, image_path in enumerate(image_paths, 1):
        if progress_callback:
            progress_callback(i, len(image_paths), str(image_path))

        try:
            result = annotate_with_rex_omni(
                rex_wrapper=rex_wrapper,
                image_path=str(image_path),
                categories=categories,
                class_mapping=class_mapping,
                task=task,
                confidence_threshold=confidence_threshold,
            )
            results.append(result)
        except Exception as e:
            print(f"Error annotating {image_path}: {e}")
            continue

    return results


def create_class_mapping(categories: list[str]) -> dict[str, int]:
    """Create a mapping from category names to class IDs."""
    return {cat: i for i, cat in enumerate(categories)}


def save_annotation_summary(
    output_path: str,
    results: list[AnnotationResult],
    categories: list[str],
    class_mapping: dict[str, int],
) -> None:
    """Save annotation summary to JSON."""
    summary = {
        "total_images": len(results),
        "categories": categories,
        "class_mapping": class_mapping,
        "detections_per_image": [
            {
                "image": r.image_path,
                "label": r.label_path,
                "detection_count": len(r.detections),
            }
            for r in results
        ],
        "total_detections": sum(len(r.detections) for r in results),
    }
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
