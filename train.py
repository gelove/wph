from ultralytics import YOLO

# 分类模型训练
# 图像分类器的输出是单一类别标签和置信度分数。当你只需要知道图像属于哪一类，而不需要知道该类对象的位置或确切形状时使用。
# model = YOLO('yolov11n-cls.pt')
# results = model.train(data='mnist160', epochs=1000, imgsz=64)


# 加载预训练模型 训练模型时推荐
model = YOLO("weights/yolo26m.pt")

# The 'data' parameter specifies the path to the YAML file that contains the dataset information.
# The 'workers' parameter specifies the number of subprocesses to use for data loading. 0 means that the data will be loaded in the main process.
# The 'epochs' parameter specifies the number of times the learning algorithm will work through the entire training dataset.
# The 'batch' parameter specifies the number of training examples utilized in one iteration.
# 'data' 参数指定了包含数据集信息的YAML文件的路径
# 'workers' 参数指定了用于加载数据的子进程数量。0 表示数据将在主进程中加载。
# 'epochs' 参数指定学习算法遍历整个训练数据集的次数
# 'batch' 参数指定单次迭代中使用的训练样本数量
# model.train(
#     data="config/type.yaml",
#     project="runs/obb",
#     name="type",
#     workers=0,
#     epochs=500,
#     batch=16,
#     imgsz=640,
# )

# 使用自定义数据增强超参数进行训练
# fliplr：水平翻转概率为50%
# scale：图像缩放倍数
# 查看默认参数 /ultralytics/cfg/default.yaml
results = model.train(
    data="configs/sop.yaml",
    project="sop",
    # name="train",
    workers=0,
    epochs=300,
    batch=16,
    patience=50,
    fliplr=0.5,  # 左右翻转
    flipud=0.5,  # 上下翻转
    scale=0.3,  # 随机缩放
    hsv_h=0.015,  # 色调变化
    hsv_s=0.7,  # 饱和度变化
    hsv_v=0.4,  # 亮度变化
    degrees=10,  # 随机旋转角度
    translate=0.1,  # 随机平移
    shear=2,  # 随机错切变换 模拟斜拍
    perspective=0.0005,  # 随机透视变换 模拟俯拍角度变化
    mosaic=0.3,  # 4张图拼接
    mixup=0.0,  # 两张图融合 对服装SOP检测不推荐
    copy_paste=0.0,  # 复制目标到另一张图, 仅 Segmentation 有价值
    erasing=0.3,  # 随机遮挡
)
