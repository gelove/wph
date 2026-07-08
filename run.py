import numpy as np
import cv2
import threading
import time
import queue
from ultralytics import YOLO

# 1. 初始化配置
MODEL_PATH = "weights/best.engine"  # 使用导出的 TensorRT 模型
BATCH_SIZE = 16  # 推荐设置 16 或 32
# 模拟 16 路摄像头 RTSP 地址（这里用本地视频或 0 代替测试）
# VIDEO_SOURCES = ["test1.mp4", "test2.mp4", "rtsp://...", ...] * 4  # 凑满 16 路
VIDEO_SOURCES = [
    "test1.mp4",
    "test2.mp4",
    "test3.mp4",
    "test4.mp4",
    "test1_1.mp4",
    "test2_1.mp4",
    "test3_1.mp4",
    "test4_1.mp4",
    "test1_2.mp4",
    "test2_2.mp4",
    "test3_2.mp4",
    "test4_2.mp4",
    "test1_3.mp4",
    "test2_3.mp4",
    "test3_3.mp4",
    "test4_3.mp4",
]

# 队列用于存放各个摄像头抓取到的最新帧
frame_queue = queue.Queue(maxsize=BATCH_SIZE * 2)


# 2. 摄像头数据抓取线程（生产者）

def video_capture_thread(source, stream_id):
    cap = cv2.VideoCapture(source)
    frame_count = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            # 如果视频结束, 重头循环（用于测试）
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue
            
        frame_count += 1
        # 每 3 帧抽 1 帧
        if frame_count % 3 != 0:
            continue

        # 将帧和对应的通道 ID 塞入队列
        try:
            frame_queue.put((stream_id, frame), timeout=1)
        except queue.Full:
            pass  # 队列满则丢帧, 确保实时性
    cap.release()



# 启动所有摄像头的抓取线程
for i, source in enumerate(VIDEO_SOURCES[:BATCH_SIZE]):
    t = threading.Thread(target=video_capture_thread, args=(source, i), daemon=True)
    t.start()

# 3. TensorRT 批量推理主循环（消费者）

print("正在加载 TensorRT 模型...")
model = YOLO(MODEL_PATH, task="detect")

# 动态获取模型实际的 max batch size, 避免硬编码
try:
    engine_max_batch_size = model.model.bindings["images"].shape[0]
except:
    engine_max_batch_size = 16

print(f"TensorRT 引擎的最大 batch size 为: {engine_max_batch_size}")
print("开始并行推理...")



# 4. 视频墙展示相关
display_grid = np.zeros((1080, 1920, 3), dtype=np.uint8)  # 16路 (4x4) 的画布
grid_rows, grid_cols = 4, 4
cell_w, cell_h = 1920 // grid_cols, 1080 // grid_rows
# 记录最新帧以更新视频墙
latest_display_frames = {i: np.zeros((cell_h, cell_w, 3), dtype=np.uint8) for i in range(BATCH_SIZE)}

fps_counter = 0
start_time = time.time()

while True:
    batch_frames = []
    batch_stream_ids = []

    # 从队列中一次性取出 BATCH_SIZE 张图片
    while len(batch_frames) < BATCH_SIZE:
        try:
            # 采用非阻塞或极短超时的形式获取数据
            stream_id, frame = frame_queue.get(timeout=0.1)
            batch_frames.append(frame)
            batch_stream_ids.append(stream_id)
        except queue.Empty:
            break  # 队列暂时没满也直接送去推理, 保证低延迟

    if not batch_frames:
        continue

    valid_frames = len(batch_frames)

    # pad to max engine batch size
    # 当实际获取到的画面数量不足 engine_max_batch_size 时, 使用空图片（黑图）将数据补齐, 以满足 TensorRT 引擎死板的 Shape 要求；等推理完成后再把那些占位的假数据剔除掉
    target_batch = engine_max_batch_size
    if valid_frames < target_batch:
        pad_frame = np.zeros_like(batch_frames[0])
        batch_frames.extend([pad_frame] * (target_batch - valid_frames))

    # 执行 TensorRT 批量推理
    # verbose=False 可以关闭打印, 提升速度
    results = model.predict(
        batch_frames, batch=target_batch, quantize="fp16", verbose=False
    )

    # Only keep results for valid frames
    results = results[:valid_frames]

    # 统计 FPS
    fps_counter += len(batch_frames)

    if time.time() - start_time >= 1.0:
        print(f"当前实际推理吞吐量: {fps_counter / (time.time() - start_time):.2f} FPS")
        fps_counter = 0
        start_time = time.time()


    # 处理结果 (results 是一个列表, 长度等于当前 batch 的大小)
    for stream_id, result, frame in zip(batch_stream_ids, results, batch_frames[:valid_frames]):
        boxes = result.boxes
        
        # 绘制检测框
        annotated_frame = result.plot()
        
        # 缩放到单元格大小
        resized_frame = cv2.resize(annotated_frame, (cell_w, cell_h))
        latest_display_frames[stream_id] = resized_frame

    # 更新并显示视频墙
    for i in range(BATCH_SIZE):
        row, col = i // grid_cols, i % grid_cols
        y, x = row * cell_h, col * cell_w
        display_grid[y:y+cell_h, x:x+cell_w] = latest_display_frames[i]
        
        # 绘制路号
        cv2.putText(display_grid, f"CH: {i}", (x + 10, y + 30), 
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv2.rectangle(display_grid, (x, y), (x+cell_w, y+cell_h), (255, 255, 255), 1)

    cv2.imshow("16-Channel Object Detection", display_grid)
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

