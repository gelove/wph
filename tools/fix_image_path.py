#!/usr/bin/env python3
import json
from pathlib import Path
import sys


"""
修改 imagePath 与 shapes[0].label

usage:
python tools/fix_image_path.py datasets/test/check_cuff/images check_cuff
"""


def update_json(root_dir: str, new_label: str):
    root = Path(root_dir)

    for json_file in root.rglob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))

            if "imagePath" not in data:
                continue

            # 1. update imagePath
            if "imagePath" in data:
                data["imagePath"] = json_file.stem + ".png"

            # 2. update shapes[0].label
            shapes = data.get("shapes")
            if isinstance(shapes, list) and len(shapes) > 0:
                if isinstance(shapes[0], dict):
                    shapes[0]["label"] = new_label

            json_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            print(f"updated: {json_file}")

        except Exception as e:
            print(f"failed: {json_file} ({e})")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: python fix_image_path.py <folder> <label>")
        sys.exit(1)

    update_json(sys.argv[1], sys.argv[2])
