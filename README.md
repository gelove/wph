# 电商退货 SOP 质检视觉系统

本项目面向电商退货人工质检产线，用计算机视觉检测员工是否按标准 SOP 检查退货衣物。每个工位默认对应一名员工和一个固定摄像头，系统持续分析视频流，识别异味检查、吊牌核验、口袋检查、袖筒检查、叠衣服、装袋等动作事件，并通过状态机判断流程是否合规。

## 2. 总体架构

```text
Video / RTSP stream
  -> Frame Sampler
  -> YOLO Inference
  -> Object Tracking
  -> Temporal Buffer
  -> Feature Builder
  -> Rule Engine
  -> SOP State Store
  -> API / Dashboard / Alert
```

## YOLO 识别

- check_collar: 检查衣服领口
- check_cuff: 检查衣服袖口
- check_garment: 检查衣服外观
- check_pocket: 检查衣服口袋
- check_sleeve: 检查衣服袖筒
- check_tag: 检查衣服吊牌
- fold: 折叠整齐衣服
- lift_garment: 抓举衣服
- pack: 将衣服装袋
- scan_tag: 扫码衣服吊牌
- smell: 异味检查闻衣服味道

## 实时视频检测

程序默认使用 `weights/best.pt`，支持本地视频、摄像头编号和 RTSP/HTTP 视频流。画面中会实时叠加检测矩形框、类别名称和置信度。

安装依赖：

```bash
# 安装 CPU 依赖
# 推荐的现代项目管理方式
uv sync --extra cpu
# 或使用传统的 pip 兼容方式安装依赖
uv pip install -e ".[cpu]"

# 安装 GPU 依赖
# 推荐的现代项目管理方式
uv sync --extra gpu
# 或使用传统的 pip 兼容方式安装依赖
uv pip install -e ".[gpu]"
```

运行本地视频：

```bash
uv run detect-video videos/1.mp4
```

运行 RTSP 视频流：

```bash
uv run detect-video rtsp://user:password@192.168.1.10:554/stream1
```

运行本机摄像头：

```bash
uv run detect-video 0
```

常用参数：

```bash
uv run detect-video videos/1.mp4 --conf 0.35 --imgsz 640 --device 0
```

在视频窗口中按 `q` 或 `Esc` 退出。没有显示环境时，可以加 `--no-display` 做命令行检测验证。

## 数据预处理

### 截取视频
```sh
# -ss 00:03:00 : 从3分钟开始
# -t 35 : 时长35秒
ffmpeg -ss 00:02:12 -i t1.mp4 -t 80 -c copy output.mp4
```

### 抽帧 每秒取10帧
```sh
ffmpeg -i t1.mp4 -vf "fps=10" t1/t1_%05d.png
ffmpeg -i t5.mp4 -vf "fps=10" t5/t5_%05d.png
```

### 将视频画面顺时针旋转 90 度并将旋转后的画面从中裁剪出64%的部分

```sh
# transpose=1：将视频画面顺时针旋转 90 度
# crop=iw:ih*0.64:0:ih*0.22：对旋转后的画面进行裁剪。crop 滤镜的参数格式为 宽:高:起始X坐标:起始Y坐标。
ffmpeg -i 1.mp4 -vf "transpose=1,crop=iw:ih*0.64:0:ih*0.22" -c:v libx264 -crf 18 -preset slow -an v1.mp4
```

### 将视频缩放为高度 640、宽度等比例缩放，尽量保持高画质
```sh
# 去除音频
ffmpeg -i 1.mp4 -vf "scale=-2:640" -c:v libx264 -crf 18 -preset slow -an v1.mp4
# 包含音频
ffmpeg -i input.mp4 -vf "scale=-2:640" -c:v libx264 -crf 18 -preset slow -c:a copy output.mp4
```
