# Rex-Omni 自动标注工具

基于 Rex-Omni 多模态大模型的自动标注工具，快速为 YOLO 训练数据集生成标签，减少 70-80% 人工标注工作量。

## 特性

- ✅ 自动标注图片和视频
- ✅ 支持检测（detection）和分割（segmentation）任务
- ✅ 统一的命令接口（`annotate`）
- ✅ 自动生成标准 YOLO 数据集结构
- ✅ 支持多类别同时标注
- ✅ 可选后端：transformers / vllm

## 快速开始

### 安装

```bash
# 运行自动安装脚本
./tools/auto_annotator/setup.sh

# 验证安装
./tools/auto_annotator/check.sh
```

**首次运行**会自动下载 Rex-Omni 模型（约 8GB）。

### 基础用法

#### 标注图片文件夹

```bash
./tools/auto_annotate annotate <图片文件夹> \
  --type image \
  --categories "garment,tag"
```

#### 处理视频文件夹

```bash
./tools/auto_annotate annotate <视频文件夹> \
  --type video \
  --output <输出目录> \
  --categories "garment,tag"
```

## 命令参考

### annotate 命令

**语法：**
```bash
./tools/auto_annotate annotate <input_dir> \
  --type {image|video} \
  --categories <类别> \
  [选项]
```

**必需参数：**
- `<input_dir>` - 输入文件夹路径或单个文件
- `--type` - 文件类型：`image` 或 `video`
- `--categories` - 类别名称，逗号分隔（如 `"garment,tag,sleeve"`）

**视频专用参数：**
- `--output` - 输出目录（视频处理时必需）
- `--fps` - 每秒提取帧数（默认：1.0）
- `--max-frames` - 每个视频最大帧数（默认：无限制）
- `--split` - 数据集分割：`train` 或 `val`（默认：train）

**通用选项：**
- `--task` - 任务类型：`detect` 或 `segment`（默认：detect）
- `--confidence` - 置信度阈值（默认：0.3）
- `--model-path` - Rex-Omni 模型路径（默认：IDEA-Research/Rex-Omni）
- `--backend` - 推理后端：`transformers` 或 `vllm`（默认：transformers）

## 使用场景

### 场景 1：标注已有图片

```bash
./tools/auto_annotate annotate datasets/yolo/test_garment/images/train \
  --type image \
  --categories "garment"
```

**输出：**
- 标签文件：`datasets/yolo/test_garment/labels/train/*.txt`
- 摘要文件：`datasets/yolo/test_garment/annotation_summary.json`

### 场景 2：从视频生成数据集

```bash
./tools/auto_annotate annotate videos/workstation \
  --type video \
  --output datasets/yolo/garment_dataset \
  --categories "garment,tag" \
  --fps 1.0
```

**输出：**
```
datasets/yolo/garment_dataset/
├── data.yaml               # YOLO 配置
├── images/train/           # 训练集图片
├── labels/train/           # 训练集标签
└── train_summary.json      # 处理摘要
```

### 场景 3：生成训练集和验证集

```bash
# 训练集
./tools/auto_annotate annotate videos/train \
  --type video \
  --output datasets/yolo/production \
  --categories "garment,tag" \
  --split train

# 验证集
./tools/auto_annotate annotate videos/val \
  --type video \
  --output datasets/yolo/production \
  --categories "garment,tag" \
  --split val
```

## 输出格式

### 检测任务（Detection）

每行一个对象：`class_id x_center y_center width height`

```
0 0.470470 0.671672 0.244244 0.424424
0 0.731732 0.546046 0.302302 0.815816
```

所有坐标归一化到 [0, 1]。

### 分割任务（Segmentation）

每行一个对象：`class_id x1 y1 x2 y2 ... xn yn`

```
0 0.1234 0.2345 0.3456 0.2345 0.3567 0.8123 0.1234 0.8234
```

多边形顶点坐标，归一化到 [0, 1]。

## 训练 YOLO 模型

```bash
# 检测任务
yolo detect train \
  data=datasets/yolo/garment_dataset/data.yaml \
  model=yolo26n.pt \
  epochs=100 \
  imgsz=640 \
  batch=16
```

## 性能参考

### 标注速度

| 后端         | GPU      | 速度（fps） | 100 图片耗时 |
| ------------ | -------- | ----------- | ------------ |
| transformers | RTX 3090 | ~2          | ~50 秒       |
| vllm         | RTX 3090 | ~5          | ~20 秒       |
| vllm         | A100     | ~10         | ~10 秒       |

### 显存使用

| 模型         | 后端         | 显存需求 |
| ------------ | ------------ | -------- |
| Rex-Omni     | transformers | ~8GB     |
| Rex-Omni     | vllm         | ~6GB     |
| Rex-Omni-AWQ | vllm         | ~4GB     |

### 标注质量

| 场景     | 准确率 |
| -------- | ------ |
| 清晰图像 | 90-95% |
| 一般场景 | 85-90% |
| 复杂场景 | 80-85% |

**建议**：人工抽查 10-20% 并校正。

## 故障排查

### 环境未安装

```
Error: Rex-Omni virtual environment not found
```

**解决**：运行安装脚本
```bash
./tools/auto_annotator/setup.sh
```

### CUDA 内存不足

```
RuntimeError: CUDA out of memory
```

**解决**：使用量化模型
```bash
--model-path IDEA-Research/Rex-Omni-AWQ
```

### 视频处理缺少 --output

```
Error: --output is required when processing videos
```

**解决**：添加 `--output` 参数
```bash
./tools/auto_annotate annotate videos/ \
  --type video \
  --output datasets/yolo/my_dataset \
  --categories "garment"
```

### 类别名称包含空格

**错误**：`--categories "garment, tag"`

**正确**：`--categories "garment,tag"`（逗号后无空格）

## 系统要求

- GPU：推荐 RTX 3090 或更好（最低 GTX 1080 Ti 11GB）
- CUDA：11.8+ 推荐
- Python：3.10
- 显存：8GB+ 推荐（AWQ 量化版本可降至 4GB）

## 更多资源

- [QUICKSTART.md](QUICKSTART.md) - 5 分钟快速上手指南
- [ADVANCED.md](ADVANCED.md) - 高级功能和最佳实践
- [Rex-Omni GitHub](https://github.com/IDEA-Research/Rex-Omni)
- [Rex-Omni Paper](https://arxiv.org/abs/2510.12798)

## 推荐工作流

**视频抽帧 → Rex-Omni 自动标注 → 抽查校验（10-20%） → YOLO 训练**

减少 70-80% 标注时间，保持 90%+ 标注质量。
