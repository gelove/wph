# 快速开始

5 分钟上手 Rex-Omni 自动标注！

## 前提条件

- GPU 机器（推荐 RTX 3090 或更好）
- 已安装 CUDA（推荐 11.8+）

## 安装（仅需一次）

```bash
cd /path/to/wph

# 运行自动安装脚本
./tools/auto_annotator/setup.sh

# 验证安装
./tools/auto_annotator/check.sh
```

**预计时间**: 5-10 分钟（取决于网速）

输出应该显示：
```
✓ Rex-Omni 环境已找到
✓ Rex-Omni 包安装正确
✓ PyTorch 已安装
✓ CUDA 可用
```

## 完整工作流

### 步骤 1: 提取视频帧

```bash
uv run wph yolo prep-detect output.mp4 \
    --output datasets/yolo/tags \
    --classes tag \
    --fps 0.5
```

### 步骤 2: 自动标注

```bash
./tools/auto_annotate annotate datasets/tags/images/train --type image --categories tag

./tools/auto_annotate annotate datasets/test/images --type image --categories 触碰到的衣服的双手,扫码器附近的吊牌
```

### 步骤 3: 查看结果

```bash
cat datasets/yolo/tags/annotation_summary.json
```

### 步骤 4: 人工抽查（推荐 10-20%）

```bash
labelme datasets/yolo/tags/images/train
```

### 步骤 5: 训练 YOLO

```bash
yolo detect train \
    data=datasets/yolo/tags/data.yaml \
    model=yolo26n.pt \
    epochs=100
```

## 常用场景

### 场景 1：吊牌检测

```bash
# 提取帧
uv run wph yolo prep-detect video.mp4 \
    --output datasets/yolo/tags \
    --classes tag \
    --fps 0.5

# 自动标注
./tools/auto_annotate annotate datasets/yolo/tags/images/train \
    --type image \
    --categories tag
```

### 场景 2：衣物分割

```bash
# 提取帧
uv run wph yolo prep-segment video.mp4 \
    --output datasets/yolo/garments \
    --classes garment,sleeve,pocket \
    --fps 1.0

# 自动标注
./tools/auto_annotate annotate datasets/yolo/garments/images/train \
    --type image \
    --categories garment,sleeve,pocket \
    --task segment
```

### 场景 3：从视频直接生成数据集

```bash
# 一步完成：提取帧 + 自动标注
./tools/auto_annotate annotate videos/workstation \
    --type video \
    --output datasets/yolo/garment_dataset \
    --categories garment,tag \
    --fps 1.0 \
    --max-frames 300
```

### 场景 4：多类别检测

```bash
./tools/auto_annotate annotate datasets/yolo/multi/images/train \
    --type image \
    --categories tag,barcode,label \
    --confidence 0.4
```

## 快速参考

### 必需参数

| 参数           | 说明                         | 示例                         |
| -------------- | ---------------------------- | ---------------------------- |
| `<input_dir>`  | 输入文件夹路径               | `videos/train/`              |
| `--type`       | 文件类型：`image` 或 `video` | `--type video`               |
| `--categories` | 类别名称（逗号分隔）         | `--categories "garment,tag"` |

### 视频专用参数

| 参数           | 默认值 | 说明                  |
| -------------- | ------ | --------------------- |
| `--output`     | 必需   | 输出数据集目录        |
| `--fps`        | 1.0    | 每秒提取帧数          |
| `--max-frames` | 无限   | 每个视频最大帧数      |
| `--split`      | train  | 数据集分割：train/val |

### 可选参数

| 参数           | 默认值                 | 说明                        |
| -------------- | ---------------------- | --------------------------- |
| `--task`       | detect                 | 任务类型：detect/segment    |
| `--confidence` | 0.3                    | 置信度阈值                  |
| `--model-path` | IDEA-Research/Rex-Omni | Rex-Omni 模型路径           |
| `--backend`    | transformers           | 推理后端：transformers/vllm |

## 性能参考

### 标注速度

| 后端         | GPU      | 速度    | 100 张耗时 |
| ------------ | -------- | ------- | ---------- |
| transformers | RTX 3090 | ~2 fps  | ~50 秒     |
| vllm         | RTX 3090 | ~5 fps  | ~20 秒     |
| vllm         | A100     | ~10 fps | ~10 秒     |

### 标注质量

| 场景     | 准确率 |
| -------- | ------ |
| 清晰图像 | 90-95% |
| 一般场景 | 85-90% |
| 复杂场景 | 80-85% |

**建议**: 人工抽查 10-20% 并校正

## 常见问题

### Q: 命令找不到

```bash
bash: ./tools/auto_annotate: No such file or directory
```

**解决**: 确保在项目根目录
```bash
cd /path/to/wph
./tools/auto_annotate ...
```

### Q: 环境未安装

```
Error: Rex-Omni virtual environment not found
```

**解决**: 运行安装脚本
```bash
./tools/auto_annotator/setup.sh
```

### Q: CUDA 内存不足

```
RuntimeError: CUDA out of memory
```

**解决**: 使用量化模型
```bash
./tools/auto_annotate annotate <dir> \
    --type image \
    --categories "garment" \
    --model-path IDEA-Research/Rex-Omni-AWQ
```

### Q: 标注质量不佳

**解决办法**:
1. 调整置信度: `--confidence 0.4`
2. 使用更清晰的视频源
3. 更具体的类别描述
4. 增加人工校验比例

## 下一步

- [README.md](README.md) - 完整命令参考
- [ADVANCED.md](ADVANCED.md) - 高级功能和最佳实践
- [Rex-Omni GitHub](https://github.com/IDEA-Research/Rex-Omni)
