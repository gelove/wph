"""CLI for Rex-Omni automatic annotation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .annotator import (
    annotate_dataset_batch,
    create_class_mapping,
    save_annotation_summary,
)
from .video_processor import process_videos_batch


def main(argv: list[str] | None = None) -> int:
    """Main entry point for the auto annotator CLI."""
    parser = argparse.ArgumentParser(
        prog="auto_annotator",
        description="Automatically annotate images/videos using Rex-Omni for YOLO training",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # annotate command (新的统一命令)
    annotate = subparsers.add_parser(
        "annotate",
        help="annotate images or videos in a directory",
    )
    annotate.add_argument(
        "input_dir",
        help="directory containing images or videos to annotate",
    )
    annotate.add_argument(
        "--type",
        required=True,
        choices=["image", "video"],
        help="type of files to process: image or video",
    )
    annotate.add_argument(
        "--output",
        help="output directory for YOLO dataset (required for videos)",
    )
    annotate.add_argument(
        "--categories",
        required=True,
        help="comma-separated category names (e.g., garment,tag,sleeve)",
    )
    annotate.add_argument(
        "--task",
        default="detect",
        choices=["detect", "segment"],
        help="task type: detect or segment (default: detect)",
    )
    annotate.add_argument(
        "--fps",
        type=float,
        default=1.0,
        help="frames per second to extract from videos (default: 1.0)",
    )
    annotate.add_argument(
        "--max-frames",
        type=int,
        default=None,
        help="maximum frames to extract per video",
    )
    annotate.add_argument(
        "--split",
        default="train",
        choices=["train", "val"],
        help="dataset split name for videos (default: train)",
    )
    annotate.add_argument(
        "--model-path",
        default="IDEA-Research/Rex-Omni",
        help="Rex-Omni model path or HuggingFace repo ID",
    )
    annotate.add_argument(
        "--backend",
        default="transformers",
        choices=["transformers", "vllm"],
        help="inference backend (default: transformers)",
    )
    annotate.add_argument(
        "--confidence",
        type=float,
        default=0.3,
        help="minimum confidence threshold (default: 0.3)",
    )
    annotate.add_argument(
        "--summary",
        default=None,
        help="path to save annotation summary JSON",
    )

    # 保留旧命令以向后兼容
    auto_label = subparsers.add_parser(
        "auto-label",
        help="[legacy] automatically label extracted frames using Rex-Omni",
    )
    auto_label.add_argument("image_dir", help="directory containing images to annotate")
    auto_label.add_argument(
        "--categories", required=True, help="comma-separated category names"
    )
    auto_label.add_argument("--task", default="detect", choices=["detect", "segment"])
    auto_label.add_argument("--model-path", default="IDEA-Research/Rex-Omni")
    auto_label.add_argument(
        "--backend", default="transformers", choices=["transformers", "vllm"]
    )
    auto_label.add_argument("--confidence", type=float, default=0.3)
    auto_label.add_argument("--summary", default=None)

    auto_label_videos = subparsers.add_parser(
        "auto-label-videos",
        help="[legacy] extract frames from videos and automatically label them",
    )
    auto_label_videos.add_argument("video_dir", help="directory containing video files")
    auto_label_videos.add_argument("--output", required=True)
    auto_label_videos.add_argument("--categories", required=True)
    auto_label_videos.add_argument("--fps", type=float, default=1.0)
    auto_label_videos.add_argument(
        "--task", default="detect", choices=["detect", "segment"]
    )
    auto_label_videos.add_argument("--model-path", default="IDEA-Research/Rex-Omni")
    auto_label_videos.add_argument(
        "--backend", default="transformers", choices=["transformers", "vllm"]
    )
    auto_label_videos.add_argument("--confidence", type=float, default=0.3)
    auto_label_videos.add_argument("--max-frames", type=int, default=None)
    auto_label_videos.add_argument("--split", default="train", choices=["train", "val"])

    args = parser.parse_args(argv)

    if args.command == "annotate":
        return handle_annotate(args)
    elif args.command == "auto-label":
        return handle_auto_label(args)
    elif args.command == "auto-label-videos":
        return handle_auto_label_videos(args)

    parser.error(f"unknown command: {args.command}")
    return 2


def handle_annotate(args: argparse.Namespace) -> int:
    """Handle unified annotate command."""

    # 验证参数
    if args.type == "video" and not args.output:
        print("Error: --output is required when processing videos", flush=True)
        return 1

    # 根据类型调用相应的处理函数
    if args.type == "image":
        print("=" * 60, flush=True)
        print("Rex-Omni Image Annotation Tool", flush=True)
        print("=" * 60, flush=True)
        return process_images(args)
    elif args.type == "video":
        print("=" * 60, flush=True)
        print("Rex-Omni Video Annotation Tool", flush=True)
        print("=" * 60, flush=True)
        return process_videos(args)

    return 1


def process_images(args: argparse.Namespace) -> int:
    """Process images in a directory."""

    try:
        from rex_omni import RexOmniWrapper
    except ImportError:
        print("Error: Rex-Omni is not installed.", flush=True)
        print("\nTo install Rex-Omni:", flush=True)
        print("  git clone https://github.com/IDEA-Research/Rex-Omni.git", flush=True)
        print("  cd Rex-Omni", flush=True)
        print("  pip install -r requirements.txt", flush=True)
        print("  pip install -v -e .", flush=True)
        return 1

    # Parse categories
    categories = [c.strip() for c in args.categories.split(",") if c.strip()]
    if not categories:
        print("Error: No categories provided", flush=True)
        return 1

    # Create class mapping
    class_mapping = create_class_mapping(categories)

    print(f"\nConfiguration:", flush=True)
    print(f"  Input directory: {args.input_dir}", flush=True)
    print(f"  File type: images", flush=True)
    print(f"  Model: {args.model_path}", flush=True)
    print(f"  Backend: {args.backend}", flush=True)
    print(f"  Task: {args.task}", flush=True)
    print(f"  Categories: {categories}", flush=True)
    print(f"  Class mapping: {class_mapping}", flush=True)
    print(f"  Confidence threshold: {args.confidence}", flush=True)

    print(f"\nInitializing Rex-Omni model...", flush=True)
    print(
        "(First run will download model weights, this may take several minutes)",
        flush=True,
    )
    sys.stdout.flush()

    # Initialize Rex-Omni
    try:
        rex = RexOmniWrapper(
            model_path=args.model_path,
            backend=args.backend,
            max_tokens=2048,
            temperature=0.0,
            top_p=0.05,
            top_k=1,
            repetition_penalty=1.05,
        )
        print("✓ Model initialized successfully", flush=True)
    except Exception as e:
        print(f"✗ Model initialization failed: {e}", flush=True)
        import traceback

        traceback.print_exc()
        return 1

    # Progress callback
    def progress_callback(current: int, total: int, image_path: str) -> None:
        print(f"[{current}/{total}] Annotating: {Path(image_path).name}", flush=True)

    # Run annotation
    print(f"\nAnnotating images...", flush=True)
    sys.stdout.flush()

    try:
        results = annotate_dataset_batch(
            rex_wrapper=rex,
            image_dir=args.input_dir,
            categories=categories,
            class_mapping=class_mapping,
            task=args.task,
            confidence_threshold=args.confidence,
            progress_callback=progress_callback,
        )
    except Exception as e:
        print(f"\n✗ Annotation failed: {e}", flush=True)
        import traceback

        traceback.print_exc()
        return 1

    # Save summary
    if args.summary:
        summary_path = args.summary
    else:
        summary_path = str(Path(args.input_dir).parent / "annotation_summary.json")

    save_annotation_summary(
        output_path=summary_path,
        results=results,
        categories=categories,
        class_mapping=class_mapping,
    )

    # Print summary
    total_detections = sum(len(r.detections) for r in results)
    print(f"\n{'=' * 60}", flush=True)
    print("Annotation Complete", flush=True)
    print(f"{'=' * 60}", flush=True)
    print(f"Images annotated: {len(results)}", flush=True)
    print(f"Total detections: {total_detections}", flush=True)
    print(
        f"Average detections per image: {total_detections / len(results):.1f}",
        flush=True,
    )
    print(f"Summary saved to: {summary_path}", flush=True)
    print(f"\nNext steps:", flush=True)
    print(
        f"  1. Review labels in: {Path(args.input_dir).parent / 'labels'}", flush=True
    )
    print(f"  2. Manually verify and correct annotations if needed", flush=True)
    print(f"  3. Train YOLO model using the generated labels", flush=True)

    return 0


def process_videos(args: argparse.Namespace) -> int:
    """Process videos in a directory."""

    try:
        from rex_omni import RexOmniWrapper
    except ImportError:
        print("Error: Rex-Omni is not installed.", flush=True)
        return 1

    # Parse categories
    categories = [c.strip() for c in args.categories.split(",") if c.strip()]
    if not categories:
        print("Error: No categories provided", flush=True)
        return 1

    # Create class mapping
    class_mapping = create_class_mapping(categories)

    print(f"\nConfiguration:", flush=True)
    print(f"  Input directory: {args.input_dir}", flush=True)
    print(f"  File type: videos", flush=True)
    print(f"  Output: {args.output}", flush=True)
    print(f"  Model: {args.model_path}", flush=True)
    print(f"  Backend: {args.backend}", flush=True)
    print(f"  Task: {args.task}", flush=True)
    print(f"  Categories: {categories}", flush=True)
    print(f"  FPS: {args.fps}", flush=True)
    print(f"  Max frames per video: {args.max_frames or 'unlimited'}", flush=True)
    print(f"  Split: {args.split}", flush=True)
    print(f"  Confidence threshold: {args.confidence}", flush=True)

    print(f"\nInitializing Rex-Omni model...", flush=True)
    print(
        "(First run will download model weights, this may take several minutes)",
        flush=True,
    )
    sys.stdout.flush()

    # Initialize Rex-Omni
    try:
        rex = RexOmniWrapper(
            model_path=args.model_path,
            backend=args.backend,
            max_tokens=2048,
            temperature=0.0,
            top_p=0.05,
            top_k=1,
            repetition_penalty=1.05,
        )
        print("✓ Model initialized successfully", flush=True)
    except Exception as e:
        print(f"✗ Model initialization failed: {e}", flush=True)
        import traceback

        traceback.print_exc()
        return 1

    # Process videos
    print(f"\nProcessing videos...", flush=True)
    sys.stdout.flush()

    try:
        summary = process_videos_batch(
            video_path=args.input_dir,
            output_dir=args.output,
            rex_wrapper=rex,
            categories=categories,
            class_mapping=class_mapping,
            fps=args.fps,
            max_frames=args.max_frames,
            split_name=args.split,
            task=args.task,
            confidence_threshold=args.confidence,
        )
    except Exception as e:
        print(f"\n✗ Video processing failed: {e}", flush=True)
        import traceback

        traceback.print_exc()
        return 1

    # Print summary
    print(f"\n{'=' * 60}", flush=True)
    print("Video Processing Complete", flush=True)
    print(f"{'=' * 60}", flush=True)
    print(f"Videos processed: {summary['videos_processed']}", flush=True)
    print(f"Total frames extracted: {summary['total_frames']}", flush=True)
    print(f"Total detections: {summary['total_detections']}", flush=True)
    print(
        f"Average detections per frame: {summary['avg_detections_per_frame']:.2f}",
        flush=True,
    )
    print(f"\nDataset created at: {args.output}", flush=True)
    print(f"Data config: {summary['data_yaml']}", flush=True)
    print(f"\nNext steps:", flush=True)
    print(
        f"  1. Review generated labels in: {args.output}/labels/{args.split}/",
        flush=True,
    )
    print(f"  2. Manually verify and correct annotations if needed", flush=True)
    print(f"  3. Train YOLO model:", flush=True)
    print(
        f"     yolo {args.task} train data={summary['data_yaml']} model=yolo26n-{'seg' if args.task == 'segment' else ''}.pt epochs=100",
        flush=True,
    )

    return 0


def handle_auto_label(args: argparse.Namespace) -> int:
    """Handle legacy auto-label command."""
    print(
        "Note: 'auto-label' is deprecated. Use 'annotate --type image' instead.",
        flush=True,
    )
    print("", flush=True)

    # 转换为新格式
    class Args:
        input_dir = args.image_dir
        type = "image"
        output = None
        categories = args.categories
        task = args.task
        model_path = args.model_path
        backend = args.backend
        confidence = args.confidence
        summary = args.summary
        fps = None
        max_frames = None
        split = None

    return process_images(Args())


def handle_auto_label_videos(args: argparse.Namespace) -> int:
    """Handle legacy auto-label-videos command."""
    print(
        "Note: 'auto-label-videos' is deprecated. Use 'annotate --type video' instead.",
        flush=True,
    )
    print("", flush=True)

    # 转换为新格式
    class Args:
        input_dir = args.video_dir
        type = "video"
        output = args.output
        categories = args.categories
        task = args.task
        model_path = args.model_path
        backend = args.backend
        confidence = args.confidence
        summary = None
        fps = args.fps
        max_frames = args.max_frames
        split = args.split

    return process_videos(Args())


if __name__ == "__main__":
    raise SystemExit(main())
