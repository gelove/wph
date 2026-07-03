#!/usr/bin/env python3
"""
统计指定文件夹中所有 JSON 标注文件的 shapes[0].label 数量。

usage:
python tools/count_json_labels.py datasets/detect/images/val
"""

import json
import sys
from collections import Counter
from pathlib import Path


def usage(exit_code: int = 0):
    """输出命令行帮助信息，并按指定退出码结束程序。"""
    print(
        "usage: python tools/count_json_labels.py <folder>\n\n"
        "参数:\n"
        "  <folder>  需要递归统计 JSON 文件的目标文件夹\n\n"
        "示例:\n"
        "  python tools/count_json_labels.py datasets/detect/images/val"
    )
    sys.exit(exit_code)


def read_first_label(json_file: Path):
    """读取单个 JSON 文件中的 shapes[0].label。

    返回值:
      - str: 成功读取到的 label
      - None: JSON 结构不符合预期，或者 label 为空

    这里不直接抛出结构错误，是为了让统计任务尽量跑完整个目录。
    """
    data = json.loads(json_file.read_text(encoding="utf-8"))

    # Labelme 风格标注文件中，shapes 通常是一个列表。
    shapes = data.get("shapes")
    if not isinstance(shapes, list) or len(shapes) == 0:
        return None

    # 本工具只统计用户指定的 shapes[0].label，也就是第一个标注框/区域的类型。
    first_shape = shapes[0]
    if not isinstance(first_shape, dict):
        return None

    label = first_shape.get("label")
    if not isinstance(label, str) or label == "":
        return None

    return label


def count_labels(root_dir: str):
    """递归统计 root_dir 下所有 JSON 文件的 shapes[0].label 数量。"""
    root = Path(root_dir)
    if not root.is_dir():
        print(f"错误: 路径不存在或不是文件夹: {root}")
        sys.exit(1)

    label_counter = Counter()
    total_files = 0
    skipped_files = 0
    failed_files = 0

    # rglob("*.json") 会递归遍历目标目录及所有子目录中的 JSON 文件。
    for json_file in sorted(root.rglob("*.json")):
        total_files += 1

        try:
            label = read_first_label(json_file)
        except Exception as e:
            failed_files += 1
            print(f"读取失败: {json_file} ({e})")
            continue

        if label is None:
            skipped_files += 1
            continue

        label_counter[label] += 1

    print(f"扫描目录: {root}")
    print(f"JSON 文件总数: {total_files}")
    print(f"有效 label 文件数: {sum(label_counter.values())}")
    print(f"跳过文件数: {skipped_files}")
    print(f"读取失败数: {failed_files}")

    if not label_counter:
        print("未统计到任何 shapes[0].label")
        return

    print("\n类型统计:")
    for label, count in label_counter.most_common():
        print(f"{label}: {count}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] in ("-h", "--help"):
        usage(0 if len(sys.argv) == 2 else 1)

    count_labels(sys.argv[1])
