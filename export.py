from ultralytics import YOLO

# Load the model
model = YOLO("weights/best.pt")

# 导出并运行 OpenVINO (Intel CPU 极力推荐)
# 导出为 OpenVINO 格式(推荐打开 quantize="fp16" 开启 FP16 加速)
# model.export(format="openvino", quantize="fp16")

# 导出并运行 ONNX (AMD 或通用场景)
# CPU 部署 ONNX 千万不要加 quantize="fp16"
# model.export(format="onnx")

# 使用 quantize="int8" 导出适用于 CPU 的量化模型
# 注意：INT8 量化通常需要少量的校准数据（data='coco8.yaml'）来保证精度不暴跌
# model.export(format="onnx", quantize="int8", data="coco8.yaml")

# 在 GPU 上运行 ONNX, 推荐打开 quantize="fp16" 开启 FP16 加速
# model.export(format="onnx", quantize="fp16")

# 导出为 TensorRT 格式 (生成 'best.engine')
# 此步骤会针对您的特定 GPU 优化计算图
# batch=16 表示最大支持的批量大小，quantize="fp16" 开启 FP16 加速
model.export(format="engine", batch=16, quantize="fp16", device=0)
