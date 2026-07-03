from ultralytics import YOLO

# Load the model
model = YOLO("weights/best.pt")

# 导出并运行 OpenVINO（Intel CPU 极力推荐）
# 导出为 OpenVINO 格式（推荐开启 half=True 开启 FP16 进一步提速）
# model.export(format="openvino", half=True)

# 导出并运行 ONNX（AMD 或通用场景）
# CPU 部署 ONNX 千万不要加 half=True
model.export(format="onnx")

# 在 GPU 上运行 ONNX, 强烈推荐开启 half=True
# model.export(format="onnx", half=True)

# Export the model to TensorRT format (creates 'yolo26n.engine')
# This step optimizes the computational graph for your specific GPU
# model.export(format="engine")
