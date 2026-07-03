# 退货质检 SOP 合规监控 MVP 执行计划与任务清单

## 1. 总体执行策略

先完成数据闭环，再做推理闭环，最后做 Dashboard。不要先做复杂动作模型，也不要在没有样本和规则验证前建设重平台。

推荐顺序：

1. 固化 SOP 视觉证据表和类别配置。
2. 用现有 `tools/auto_annotator` 跑通视频抽帧、自动标注、人工复核、训练。
3. 实现离线视频推理，输出标准 JSONL。
4. 实现 tracking、temporal buffer、feature builder。
5. 实现 rule engine 和 SOP 状态输出。
6. 建立 API 和最小 Dashboard。
7. 用标准视频和违规视频做端到端验收。

## 2. 里程碑

### M0：项目工程化准备

目标：让后续开发有稳定目录、配置和测试入口。

任务：

- [ ] 新增 `src/wph` Python 包结构。
- [ ] 新增 `tests` 目录和测试运行方式。
- [ ] 新增 `configs/sop_return_inspection.yaml`。
- [ ] 新增 `configs/yolo_classes_return_inspection.yaml`。
- [ ] 修正或替换 `configs/tags.yaml` 中旧项目绝对路径。
- [ ] 将 `train.py` 改为参数化 CLI，避免硬编码数据集和模型路径。
- [ ] 补充 `.gitignore`，排除数据集、模型权重、runs、缓存文件。

验收：

- [ ] `python -m pytest` 能运行空测试或基础测试。
- [ ] `python train.py --help` 可查看训练参数。
- [ ] 配置文件能被 Python 正常解析。

### M1：数据闭环

目标：从工位视频生成可训练、可复核的数据集。

任务：

- [ ] 扩展 `tools/auto_annotator` 支持从 YAML 读取类别。
- [ ] 扩展自动标注摘要，增加类别分布、零检测样本、异常高检测样本。
- [ ] 新增复核报告 `review_report.json`。
- [ ] 保存视频源和抽帧图片之间的映射。
- [ ] 增加样本 metadata：工位、日期、样本类型、SOP 类型。
- [ ] 编写 `tools/auto_annotator/examples/workflow.py` 端到端示例。
- [ ] 用 1 条测试视频生成 train 数据集。
- [ ] 用另一条测试视频生成 val 数据集。

验收：

- [ ] 能生成 `datasets/yolo/return_inspection/data.yaml`。
- [ ] 能生成 `images/train`、`images/val`、`labels/train`、`labels/val`。
- [ ] `review_report.json` 能指出优先人工复核样本。
- [ ] 人工复核后标签仍能被 YOLO 读取。

### M2：YOLO 训练与评估

目标：训练第一版可用检测模型。

任务：

- [ ] 参数化训练脚本支持 `--data`、`--model`、`--project`、`--name`、`--epochs`、`--batch`、`--imgsz`。
- [ ] 新增验证脚本或 CLI 子命令。
- [ ] 归档训练配置、权重路径、验证指标。
- [ ] 输出 per-class precision、recall、mAP。
- [ ] 收集误检、漏检、零检测样本到 hard cases 列表。
- [ ] 建立模型版本命名规则。

验收：

- [ ] 能完成一次 YOLO detect train。
- [ ] 能使用 `best.pt` 对验证集运行 val。
- [ ] 产出模型评估报告。

### M3：离线推理 JSONL

目标：把模型推理结果转成后续规则系统的稳定输入。

任务：

- [ ] 实现 `src/wph/inference/frame_sampler.py`。
- [ ] 实现 `src/wph/inference/yolo_runner.py`。
- [ ] 实现离线推理 CLI：`python -m wph.infer video ...`。
- [ ] 输出 `detections.jsonl`，每行一个 frame。
- [ ] 支持 `--model-path`、`--source`、`--fps`、`--confidence`、`--output`。
- [ ] 支持无 GPU 时读取已有 `detections.jsonl` 继续跑后续模块。

验收：

- [ ] 对测试视频运行后生成逐帧 detection JSONL。
- [ ] JSONL 包含 source、frame_id、timestamp、class、confidence、bbox。
- [ ] 后续模块可直接读取 JSONL。

### M4：Tracking 与时序缓存

目标：让规则判断有持续时间和目标连续性。

任务：

- [ ] 实现 `src/wph/tracking/tracker.py` 抽象接口。
- [ ] 接入 ByteTrack 或先实现轻量 IOU tracker。
- [ ] 实现 `src/wph/features/temporal_buffer.py`。
- [ ] 支持按 source_id 维护独立滑动窗口。
- [ ] 为每帧检测补充 track_id。
- [ ] 增加 tracking JSONL 输出。

验收：

- [ ] 同一短时目标拥有稳定 track_id。
- [ ] buffer 能维护 3-10 秒窗口。
- [ ] 多 source 不串状态。

### M5：Feature Builder

目标：把检测序列转成规则可消费的窗口特征。

任务：

- [ ] 实现 `src/wph/features/geometry.py`。
- [ ] 实现 IOU、containment、center distance、aspect ratio。
- [ ] 实现 `src/wph/features/feature_builder.py`。
- [ ] 计算手与吊牌、口袋、袖筒的 IOU 和持续时间。
- [ ] 计算袋子存在、衣物在袋内、衣物形态变化。
- [ ] 输出 `features.jsonl` 供调试和回放。
- [ ] 编写 geometry 和 feature builder 单元测试。

验收：

- [ ] 给定检测 fixtures，能稳定输出窗口特征。
- [ ] 短暂手部经过不会产生长持续时间。
- [ ] shape transition 能从平铺到折叠样本中触发。

### M6：Rule Engine 与 SOP 状态

目标：输出可解释的 SOP 步骤状态和告警。

任务：

- [ ] 实现 `src/wph/rules/sop_config.py`。
- [ ] 实现 `src/wph/rules/rule_engine.py`。
- [ ] 支持 duration、presence、boolean、state_transition、order、timeout 规则。
- [ ] 实现软分数更新逻辑。
- [ ] 实现步骤状态：pending、completed、missing、violated。
- [ ] 输出告警事件，包含证据窗口、触发规则、视频时间段。
- [ ] 编写正常 SOP、跳口袋、假检查、装袋完成测试。

验收：

- [ ] 标准视频最终关键步骤 completed。
- [ ] 跳过关键步骤会产生 missing 或 violated。
- [ ] 假检查不应只因手经过就完成。
- [ ] 告警可解释到具体规则。

### M7：状态 API

目标：让 Dashboard 和外部系统能读取当前状态。

任务：

- [ ] 引入 FastAPI。
- [ ] 实现 `src/wph/state/models.py`。
- [ ] 实现内存版 `StateStore`。
- [ ] 实现 `GET /health`。
- [ ] 实现 `GET /sources`。
- [ ] 实现 `GET /sources/{source_id}/state`。
- [ ] 实现 `GET /sources/{source_id}/alerts`。
- [ ] 实现 `POST /replay`，用于离线视频回放。
- [ ] 增加 API schema 测试。

验收：

- [ ] 启动 API 后可查询健康状态。
- [ ] 回放视频后可查询 source 当前 SOP 状态。
- [ ] 告警接口返回证据信息。

### M8：最小 Dashboard

目标：让业务方可以看到 MVP 效果。

任务：

- [ ] 选择 Streamlit 或 React。MVP 建议先用 Streamlit。
- [ ] 展示视频源列表。
- [ ] 展示每个 SOP 步骤状态和分数。
- [ ] 展示告警列表。
- [ ] 展示告警证据帧或视频时间段。
- [ ] 展示规则解释。

验收：

- [ ] 主管能看到某个工位是否完成 SOP。
- [ ] 告警能定位到视频时间段。
- [ ] Dashboard 不需要直接理解模型细节。

### M9：端到端验收与迭代

目标：用真实或半真实视频验证 MVP 是否值得继续投入。

任务：

- [ ] 准备至少 1 条标准 SOP 视频。
- [ ] 准备至少 1 条跳步骤视频。
- [ ] 准备至少 1 条遮挡或快速动作困难视频。
- [ ] 跑完整数据闭环和推理闭环。
- [ ] 记录误报、漏报、耗时、检测质量。
- [ ] 建立 hard cases 回流清单。
- [ ] 决定是否引入更复杂模型或继续优化规则。

验收：

- [ ] 端到端链路可重复运行。
- [ ] 输出验收报告。
- [ ] 明确下一轮优化优先级。

## 3. 编程任务拆分

### P0 必做任务

- [ ] `configs/sop_return_inspection.yaml`
- [ ] `configs/yolo_classes_return_inspection.yaml`
- [ ] 参数化 `train.py`
- [ ] `src/wph/features/geometry.py`
- [ ] `src/wph/features/temporal_buffer.py`
- [ ] `src/wph/features/feature_builder.py`
- [ ] `src/wph/rules/rule_engine.py`
- [ ] `tests/test_geometry.py`
- [ ] `tests/test_temporal_buffer.py`
- [ ] `tests/test_feature_builder.py`
- [ ] `tests/test_rule_engine.py`

### P1 重要任务

- [ ] 扩展 auto annotator 的 review report。
- [ ] 离线视频推理 CLI。
- [ ] tracking adapter。
- [ ] SOP 状态 store。
- [ ] FastAPI 状态接口。
- [ ] 端到端 replay CLI。
- [ ] 示例 workflow。

### P2 可后置任务

- [ ] 多路 RTSP 管理。
- [ ] Kafka/Redis queue。
- [ ] React Dashboard。
- [ ] 数据库持久化。
- [ ] 用户权限。
- [ ] 高级模型或动作分类器。

## 4. 推荐第一周开发安排

### Day 1

- [ ] 建立 `src/wph` 和 `tests`。
- [ ] 新增 SOP 和类别配置。
- [ ] 参数化 `train.py`。
- [ ] 修正旧路径配置。

### Day 2

- [ ] 实现 geometry。
- [ ] 实现 temporal buffer。
- [ ] 写单元测试。

### Day 3

- [ ] 实现 feature builder。
- [ ] 用手写 fixtures 验证 tag、pocket、sleeve 交互持续时间。

### Day 4

- [ ] 实现 rule engine。
- [ ] 覆盖正常、跳步骤、假检查测试。

### Day 5

- [ ] 实现离线 JSONL 推理输入和 replay。
- [ ] 串联 detection JSONL -> features -> SOP state。
- [ ] 输出第一版验收报告。

## 5. Definition of Done

每个编程任务完成时必须满足：

- [ ] 有明确输入和输出。
- [ ] 有单元测试或可重复的离线 fixture。
- [ ] 配置项不硬编码在业务逻辑里。
- [ ] 输出可序列化，便于回放。
- [ ] 错误场景有清晰报错。
- [ ] 文档或示例命令同步更新。

## 6. 关键命令草案

### 自动标注

```bash
./tools/auto_annotate annotate videos/train \
  --type video \
  --output datasets/yolo/return_inspection \
  --categories "person,hand,garment,bag,tag,pocket_region,sleeve_region,garment_flat,garment_folded,garment_spread,hand_near_tag,hand_touch_tag,hand_in_pocket,hand_inside_sleeve,garment_inside_bag" \
  --fps 1.0 \
  --max-frames 300 \
  --split train
```

### 训练

```bash
python train.py \
  --data datasets/yolo/return_inspection/data.yaml \
  --model weights/yolo26n.pt \
  --project runs/return_inspection \
  --name yolo_evidence_v1 \
  --epochs 100 \
  --batch 16 \
  --imgsz 640
```

### 离线推理

```bash
python -m wph.infer \
  --source videos/station1.mp4 \
  --model-path runs/return_inspection/yolo_evidence_v1/weights/best.pt \
  --fps 10 \
  --confidence 0.3 \
  --output runs/replay/station1/detections.jsonl
```

### 规则回放

```bash
python -m wph.replay \
  --detections runs/replay/station1/detections.jsonl \
  --sop-config configs/sop_return_inspection.yaml \
  --output runs/replay/station1/sop_state.jsonl
```

## 7. 风险控制清单

- [ ] 不把动作语义设计成 YOLO 类别。
- [ ] 先验证 `hand` 检测质量，再扩展交互类。
- [ ] 所有交互必须用持续时间过滤。
- [ ] 自动标注结果必须有人审，不直接进入生产模型。
- [ ] 每条告警必须保存证据窗口。
- [ ] 每轮训练必须记录数据版本和模型版本。
- [ ] 每次规则阈值调整必须用标准视频和违规视频回归。
