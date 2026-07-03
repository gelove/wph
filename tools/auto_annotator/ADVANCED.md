# 高级功能和最佳实践

本文档介绍 Rex-Omni 自动标注工具的高级功能、性能优化和最佳实践。

## 高级功能

### 1. 使用 VLLM 后端（推荐）

VLLM 后端提供更高的推理吞吐量：

```bash
./tools/auto_annotate annotate datasets/yolo/tags/images/train \
    --type image \
    --categories tag \
    --backend vllm
```

**优势：**
- 速度提升 2-3 倍
- 更低延迟
- 更好的 GPU 利用率

### 2. 使用量化模型（节省显存）

AWQ 量化模型可节省 50% 显存：

```bash
./tools/auto_annotate annotate datasets/yolo/tags/images/train \
    --type image \
    --categories tag \
    --backend vllm \
    --model-path IDEA-Research/Rex-Omni-AWQ
```

### 3. 调整置信度阈值

根据场景调整置信度：

```bash
# 降低阈值（减少漏检）
--confidence 0.2

# 提高阈值（减少误检）
--confidence 0.5
```

### 4. 多类别同时标注

一次标注多个类别：

```bash
./tools/auto_annotate annotate datasets/yolo/garment_seg/images/train \
    --type image \
    --categories garment,sleeve,pocket,collar \
    --task segment
```

## 性能优化

### 推理速度对比

| 后端         | GPU      | 速度（图片/秒） | 优化建议             |
| ------------ | -------- | --------------- | -------------------- |
| transformers | RTX 3090 | ~2              | 切换到 vllm          |
| vllm         | RTX 3090 | ~5              | 已优化               |
| vllm + AWQ   | RTX 3090 | ~5              | 显存不足时使用       |
| vllm         | A100     | ~10             | 大批量处理的最佳选择 |

### 显存优化策略

| 模型         | 后端         | 显存需求 | 适用场景       |
| ------------ | ------------ | -------- | -------------- |
| Rex-Omni     | transformers | ~8GB     | 标准配置       |
| Rex-Omni     | vllm         | ~6GB     | 推荐配置       |
| Rex-Omni-AWQ | vllm         | ~4GB     | 显存受限时使用 |

### 批量标注优化

```bash
# 1. 先标注一小批验证效果
./tools/auto_annotate annotate datasets/yolo/test_batch/images/train \
    --type image \
    --categories tag \
    --confidence 0.3

# 2. 人工审核标注质量

# 3. 调整参数后全量标注
./tools/auto_annotate annotate datasets/yolo/full_batch/images/train \
    --type image \
    --categories tag \
    --confidence 0.4 \
    --backend vllm
```

## 最佳实践

### 1. 分阶段标注策略

**阶段 1：快速原型**
- 使用 `--fps 0.5` 降低抽帧率
- 限制 `--max-frames 50`
- 快速验证效果

```bash
./tools/auto_annotate annotate videos/test \
    --type video \
    --output datasets/yolo/prototype \
    --categories garment \
    --fps 0.5 \
    --max-frames 50
```

**阶段 2：中量标注**
- Rex-Omni 标注全部数据
- 人工抽查 10-20%
- 重点校正置信度低的样本

```bash
./tools/auto_annotate annotate videos/train \
    --type video \
    --output datasets/yolo/production \
    --categories garment,tag \
    --fps 1.0 \
    --max-frames 300
```

**阶段 3：精细优化**
- 人工校正误检和漏检
- 补充困难样本
- 重新训练并验证

### 2. 数据准备建议

**抽帧策略：**
- 初期测试：`--fps 0.5`
- 标准训练：`--fps 1.0`
- 高质量数据：`--fps 2.0`

**数据量建议：**
- 快速验证：50-100 张
- 初期训练：200-500 张
- 生产部署：1000+ 张

**类别设计：**
- 从粗到细（garment → sleeve, pocket）
- 避免过于细分的类别
- 确保类别之间有明显区分

### 3. 质量控制流程

#### 自动评估

```python
# 读取标注摘要
import json
summary = json.load(open("annotation_summary.json"))

# 检查标注分布
detection_counts = [d["detection_count"] for d in summary["detections_per_image"]]
print(f"平均检测数: {sum(detection_counts) / len(detection_counts):.1f}")
print(f"最大检测数: {max(detection_counts)}")
print(f"零检测图片: {detection_counts.count(0)}")

# 找出异常图片
zero_detection_images = [
    d["image"] for d in summary["detections_per_image"]
    if d["detection_count"] == 0
]
print(f"需要人工检查的图片: {len(zero_detection_images)}")
```

#### 人工抽查建议

1. **随机抽查**：每 100 张抽查 10-20 张
2. **边缘案例**：检测数量为 0 或异常高的图片
3. **关键场景**：遮挡、光照变化、特殊角度

### 4. 迭代优化策略

**第一轮：**
- Rex-Omni 标注 + 快速训练
- 评估模型效果

**第二轮：**
- 人工校正误检
- 补充漏检样本
- 重新训练

**第三轮：**
- 部署验证
- 收集困难样本
- 持续优化

## 完整工作流示例

### 电商退货质检数据生成

```bash
# 1. 收集工位视频
videos/
├── station1_morning.mp4
├── station1_afternoon.mp4
└── station2_morning.mp4

# 2. 生成训练数据
./tools/auto_annotate annotate videos/ \
  --type video \
  --output datasets/yolo/return_inspection \
  --categories "garment,tag" \
  --fps 1.0 \
  --max-frames 200 \
  --split train

# 3. 生成验证数据
./tools/auto_annotate annotate videos_val/ \
  --type video \
  --output datasets/yolo/return_inspection \
  --categories "garment,tag" \
  --fps 1.0 \
  --max-frames 50 \
  --split val

# 4. 人工抽查 10%
labelme datasets/yolo/return_inspection/images/train

# 5. 训练模型
yolo detect train \
  data=datasets/yolo/return_inspection/data.yaml \
  model=yolo26n.pt \
  epochs=100 \
  imgsz=640 \
  batch=16

# 6. 评估和迭代
yolo detect val \
  data=datasets/yolo/return_inspection/data.yaml \
  model=runs/detect/train/weights/best.pt
```

## 故障排查进阶

### 1. 标注质量不理想

**问题分析：**
- 检查置信度阈值是否合适
- 验证类别描述是否准确
- 确认输入图片质量

**解决方案：**
```bash
# 降低置信度
--confidence 0.2

# 使用更具体的类别名
--categories "clothing_tag"  # 而不是 "tag"

# 提高输入图片分辨率
--fps 1.0  # 从视频提取更多帧
```

### 2. 处理速度慢

**优化方案：**
```bash
# 1. 使用 VLLM 后端
--backend vllm

# 2. 限制处理帧数
--max-frames 200

# 3. 降低抽帧率
--fps 0.5
```

### 3. GPU 资源管理

**多任务并行：**
```bash
# 使用不同 GPU
CUDA_VISIBLE_DEVICES=0 ./tools/auto_annotate annotate batch1/ ... &
CUDA_VISIBLE_DEVICES=1 ./tools/auto_annotate annotate batch2/ ... &
wait
```

## 与传统标注方法对比

| 方法                | 时间成本 | 准确率  | 适用场景             |
| ------------------- | -------- | ------- | -------------------- |
| 纯人工标注          | 100%     | 95-100% | 小数据集，高质量要求 |
| Rex-Omni + 人工校验 | 20-30%   | 90-95%  | 中大型数据集（推荐） |
| 纯 Rex-Omni         | 5%       | 85-90%  | 快速原型验证         |

## 参考资料

- [Rex-Omni GitHub](https://github.com/IDEA-Research/Rex-Omni)
- [Rex-Omni Paper](https://arxiv.org/abs/2510.12798)
- [Rex-Omni Demo](https://huggingface.co/spaces/Mountchicken/Rex-Omni)
- [YOLO 文档](https://docs.ultralytics.com/)

## 总结

使用 Rex-Omni 自动标注可以：
- ✅ 减少 70-80% 标注工作量
- ✅ 加快数据准备速度
- ✅ 保持较高标注质量
- ✅ 降低标注成本

**推荐配置：**
- 后端：vllm
- 置信度：0.3-0.4
- 人工抽查：10-20%
- 工作流：Rex-Omni 自动标注 → 人工抽查校验 → YOLO 训练 → 迭代优化
