# 退货质检 SOP 合规监控 MVP 详细设计文档

## 1. 设计原则

1. YOLO 只负责检测视觉证据，Rule Engine 负责解释关系。
2. MVP 阶段只做 detection，不默认引入 segmentation 或动作识别模型。
3. 所有 SOP 步骤都转为可见证据、空间关系、持续时间和状态变化。
4. 规则与阈值必须配置化，避免散落在代码里。
5. 优先打通数据闭环，再优化模型和实时性能。

## 2. 总体架构

```text
Video / RTSP
  -> Frame Sampler
  -> YOLO Inference
  -> Object Tracking
  -> Temporal Buffer
  -> Feature Builder
  -> Rule Engine
  -> SOP State Store
  -> API / Dashboard / Alert
```

现有仓库已经覆盖：

- `tools/auto_annotator/cli.py`：统一标注 CLI。
- `tools/auto_annotator/video_processor.py`：视频抽帧、YOLO 数据集结构生成。
- `tools/auto_annotator/annotator.py`：Rex-Omni 推理结果转 YOLO label。
- `train.py`：Ultralytics YOLO 训练脚本雏形。

需要新增：

- 推理 CLI。
- tracking 模块。
- temporal buffer 模块。
- feature builder 模块。
- rule engine 模块。
- SOP 状态输出模块。
- API 与 Dashboard。
- 测试与回放 fixtures。

## 3. 推荐目录结构

```text
configs/
  sop_return_inspection.yaml
  yolo_classes_return_inspection.yaml
  runtime.local.yaml

tools/
  auto_annotator/
    ...

src/
  wph/
    __init__.py
    config.py
    inference/
      yolo_runner.py
      frame_sampler.py
      video_source.py
    tracking/
      tracker.py
      bytetrack_adapter.py
    features/
      geometry.py
      temporal_buffer.py
      feature_builder.py
    rules/
      sop_config.py
      rule_engine.py
      rules.py
    state/
      models.py
      state_store.py
      events.py
    api/
      app.py
      schemas.py
    dashboard/
      README.md

tests/
  fixtures/
    detections/
    features/
  test_geometry.py
  test_temporal_buffer.py
  test_feature_builder.py
  test_rule_engine.py
```

如果暂时不引入正式 Python 包，也可以先在 `tools/` 下做原型。但一旦进入 API 和多模块协作，建议建立 `src/wph` 包，避免脚本化代码继续膨胀。

## 4. 配置设计

### 4.1 YOLO 类别配置

文件：`configs/yolo_classes_return_inspection.yaml`

```yaml
names:
  0: person
  1: hand
  2: garment
  3: bag
  4: tag
  5: pocket_region
  6: sleeve_region
  7: garment_flat
  8: garment_folded
  9: garment_spread
  10: hand_near_tag
  11: hand_touch_tag
  12: hand_in_pocket
  13: hand_inside_sleeve
  14: garment_inside_bag
```

### 4.2 SOP 配置

文件：`configs/sop_return_inspection.yaml`

```yaml
sop_id: return_inspection_v1
window:
  fps: 10
  seconds: 5
thresholds:
  iou_touch: 0.3
  containment_inside: 0.7
  near_distance_norm: 0.2
steps:
  - id: tag_check
    label: 吊牌核验
    rules:
      - type: duration_threshold
        feature: duration_touch_tag
        min_seconds: 1.5
    order: 10
  - id: pocket_check
    label: 口袋检查
    rules:
      - type: duration_threshold
        feature: duration_pocket_touch
        min_seconds: 2.0
    order: 20
  - id: sleeve_check
    label: 袖筒检查
    rules:
      - type: duration_threshold
        feature: duration_sleeve_touch
        min_seconds: 2.0
    order: 30
  - id: unfold_check
    label: 展开检查
    rules:
      - type: presence_threshold
        feature: garment_flat_presence
        min_ratio: 0.5
    order: 40
  - id: fold_check
    label: 折叠完成
    rules:
      - type: state_transition
        feature: garment_shape_transition
        from: flat
        to: folded
    order: 50
  - id: pack_check
    label: 装袋完成
    rules:
      - type: boolean
        feature: garment_inside_bag
    order: 60
```

## 5. 数据模型

### 5.1 Detection

```python
@dataclass(frozen=True, slots=True)
class Detection:
    frame_id: int
    timestamp_ms: int
    class_id: int
    class_name: str
    confidence: float
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2 normalized
    track_id: int | None = None
```

### 5.2 FrameDetections

```python
@dataclass(frozen=True, slots=True)
class FrameDetections:
    source_id: str
    frame_id: int
    timestamp_ms: int
    detections: list[Detection]
```

### 5.3 WindowFeatures

```python
@dataclass(frozen=True, slots=True)
class WindowFeatures:
    source_id: str
    window_start_ms: int
    window_end_ms: int
    values: dict[str, float | bool | str]
```

### 5.4 SopStepState

```python
@dataclass(frozen=True, slots=True)
class SopStepState:
    step_id: str
    label: str
    score: float
    status: Literal["pending", "completed", "missing", "violated"]
    evidence: list[dict[str, Any]]
```

### 5.5 SopState

```python
@dataclass(frozen=True, slots=True)
class SopState:
    source_id: str
    sop_id: str
    timestamp_ms: int
    steps: list[SopStepState]
    alerts: list[dict[str, Any]]
```

## 6. 模块设计

### 6.1 Frame Sampler

职责：

- 从本地视频或 RTSP 输入读取帧。
- 按配置 FPS 输出帧。
- 保留 `source_id`、`frame_id`、`timestamp_ms`。

接口：

```python
class FrameSampler:
    def iter_frames(self, source: str) -> Iterator[Frame]:
        ...
```

### 6.2 YOLO Runner

职责：

- 加载 Ultralytics YOLO 模型。
- 对帧进行推理。
- 统一输出 `FrameDetections`。

接口：

```python
class YoloRunner:
    def predict(self, frame: Frame) -> FrameDetections:
        ...
```

实现要求：

- 支持 `model_path`、`confidence`、`device`、`imgsz` 配置。
- 输出归一化 bbox，便于规则统一计算。
- 支持离线 JSONL 输出，便于无 GPU 环境调试后续模块。

### 6.3 Tracker

职责：

- 给检测目标分配短时稳定 `track_id`。
- 首选 ByteTrack；原型阶段可先用 SORT 或轻量 IOU tracker。

接口：

```python
class Tracker:
    def update(self, frame: FrameDetections) -> FrameDetections:
        ...
```

### 6.4 Temporal Buffer

职责：

- 维护每个 `source_id` 最近 N 秒的 `FrameDetections`。
- 输出窗口统计所需的检测序列。

接口：

```python
class TemporalBuffer:
    def add(self, frame: FrameDetections) -> None:
        ...

    def current_window(self, source_id: str) -> list[FrameDetections]:
        ...
```

### 6.5 Geometry

职责：

- 计算 IOU、中心点距离、bbox containment、aspect ratio。
- 所有空间规则共用该模块，避免阈值含义不一致。

接口：

```python
def iou(a: BBox, b: BBox) -> float:
    ...

def containment(inner: BBox, outer: BBox) -> float:
    ...

def normalized_center_distance(a: BBox, b: BBox) -> float:
    ...

def aspect_ratio(box: BBox) -> float:
    ...
```

### 6.6 Feature Builder

职责：

- 将窗口内检测序列转换为窗口级特征。
- 负责“看到什么”和“规则判断”之间的中间层。

核心特征：

- `hand_tag_iou_max`
- `hand_pocket_iou_max`
- `hand_sleeve_iou_max`
- `duration_touch_tag`
- `duration_pocket_touch`
- `duration_sleeve_touch`
- `garment_flat_presence`
- `garment_folded_presence`
- `garment_aspect_ratio_change`
- `garment_inside_bag`
- `bag_present`

接口：

```python
class FeatureBuilder:
    def build(self, window: list[FrameDetections]) -> WindowFeatures:
        ...
```

### 6.7 Rule Engine

职责：

- 读取 SOP 配置。
- 基于窗口特征输出步骤软分数和状态。
- 生成违规事件和解释。

接口：

```python
class RuleEngine:
    def evaluate(self, features: WindowFeatures, previous_state: SopState | None) -> SopState:
        ...
```

规则类型：

- `duration_threshold`
- `presence_threshold`
- `state_transition`
- `boolean`
- `order_check`
- `timeout`

分数策略：

```text
score = clamp(observed_duration / required_duration, 0.0, 1.0)
status = completed if score >= 0.8 else pending
```

对高风险步骤可以使用更高阈值。

### 6.8 State Store

职责：

- 保存每路视频的最新 SOP 状态。
- 保存告警事件。
- 支持 API 查询和 Dashboard 展示。

MVP 可先使用内存存储，后续改 SQLite/PostgreSQL。

接口：

```python
class StateStore:
    def update(self, state: SopState) -> None:
        ...

    def get_current(self, source_id: str) -> SopState | None:
        ...

    def list_alerts(self, source_id: str | None = None) -> list[AlertEvent]:
        ...
```

### 6.9 API

建议使用 FastAPI。

接口：

```text
GET /health
GET /sources
GET /sources/{source_id}/state
GET /sources/{source_id}/alerts
GET /sources/{source_id}/events/{event_id}
POST /replay
```

`POST /replay` 用于离线视频回放调试：

```json
{
  "source": "videos/station1.mp4",
  "model_path": "runs/detect/train/weights/best.pt",
  "sop_config": "configs/sop_return_inspection.yaml"
}
```

## 7. 端到端流程

### 7.1 数据闭环

```text
采集工位视频
  -> 抽帧
  -> Rex-Omni 自动标注
  -> 人工抽查 10%-20%
  -> 修正标签
  -> YOLO 训练
  -> 验证集评估
  -> 困难样本回流
```

### 7.2 推理闭环

```text
视频输入
  -> 帧采样
  -> YOLO 检测
  -> Tracking
  -> Temporal Buffer
  -> Feature Builder
  -> Rule Engine
  -> 状态 API / Dashboard / 告警
```

## 8. 当前代码适配点

### 8.1 `tools/auto_annotator`

保留现有 `annotate` 命令，补充：

- `--review-report`：输出人工复核优先级报告。
- `--source-meta`：记录工位、日期、场景类型。
- `--classes-config`：从 YAML 读取类别，避免手写长字符串。
- `--jsonl`：保存 Rex-Omni 原始检测结果，便于质检和回放。

### 8.2 `train.py`

建议改成参数化训练 CLI：

```bash
python train.py \
  --data datasets/yolo/return_inspection/data.yaml \
  --model weights/yolo26n.pt \
  --project runs/return_inspection \
  --epochs 100
```

当前 `configs/tags.yaml` 的 `path` 指向旧项目路径，进入执行阶段前需要修正为当前仓库或生成式数据路径。

### 8.3 缺失示例

IDE 中打开的 `tools/auto_annotator/examples/workflow.py` 当前不存在，建议补一个端到端脚本，覆盖：

1. 从视频抽帧并自动标注。
2. 生成复核报告。
3. 训练 YOLO。
4. 对样例视频推理。
5. 输出 SOP 状态 JSON。

## 9. 测试设计

### 单元测试

- `geometry`：IOU、containment、distance、aspect ratio。
- `temporal_buffer`：窗口长度、过期帧清理、多 source 隔离。
- `feature_builder`：从检测 fixtures 计算交互持续时间。
- `rule_engine`：正常、跳步骤、假检查、装袋完成、超时。

### 集成测试

- 使用固定 JSONL 检测结果，不依赖 GPU。
- 回放一段正常 SOP，断言最终所有步骤 completed。
- 回放一段跳过口袋检查的视频，断言 `pocket_check` missing 或 violated。

### 手工验收

- 使用 1 条标准视频和 1 条违规视频跑端到端。
- Dashboard 能展示步骤状态和告警解释。
- 告警能定位到视频时间段。

## 10. 关键实现约束

- 不要把 `hand_fold_garment`、`inspect_pocket_action` 这类动作组合训练成类别。
- 交互标签必须有可见证据和持续帧确认。
- 手部检测是最高优先级，优先保证召回。
- 所有规则阈值必须可配置。
- 每个告警必须保留证据，不能只输出布尔结果。
