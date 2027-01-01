# Project Starsea · 星海

星海是一个 Windows LED 桌面模拟器。默认的 L 形桌面由 1,708 个完整六边形组成。鼠标或摄像头追踪到的手掌可以同时点亮多个单元，产生蓝绿紫渐变、光迹、余辉、邻近扩散和径向波纹。

## 安装与运行

1. 安装 [64 位 Python 3.10](https://www.python.org/downloads/release/python-31011/)，保留 Python Launcher、pip 和 Tcl/Tk 组件。
2. 双击 `install.bat`。脚本在本目录创建 `.venv`、安装 OpenCV 和 MediaPipe，并在需要时下载离线模型。
3. 双击 `run.bat`。软件默认以鼠标模式启动。移动鼠标绘制光迹，右键固定或取消光点。可以固定多个光点，同时用鼠标移动另一个光点。按 F11 全屏，按 Esc 返回。右侧控件可滚动。

只使用鼠标时，可直接运行 `py -3.10 main.py`，只需要 Python 自带的 Tkinter。摄像头预览依赖 OpenCV，手部识别使用 [Google 官方 MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/python)，可同时点亮两只手的掌面，掌面大小和方向随画面中的手掌变化。模型在本机运行，星海默认只在内存处理画面。

如果自动下载失败，从 [Google 官方地址](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) 下载文件，保存为 `models/hand_landmarker.task`，再重新连接摄像头。脚本会检查模型包中的文件和 ZIP 校验值，已下载的模型可以离线使用。

## 用 iPhone 当摄像头

1. Windows 端安装 Camo Studio，iPhone 安装 Camo Camera。首次联调优先用能传数据的 USB 线。也可以按 Camo 的提示无线配对。安装入口见 [Camo 官方下载页](https://camo.com/studio#downloads)。
2. 打开两端应用，允许 iPhone 摄像头权限。若 Camo Studio 提示启用供其他程序使用的摄像头组件，在界面中按提示启用。将 iPhone 固定在桌面上方，用后置摄像头拍完整桌面，确认 Camo Studio 内已有画面。长时间使用时，可从 720p、30 FPS 开始测试。参见 [Camo 的 iPhone 接入指南](https://camo.com/support/how-to/use-iphone-as-webcam)。
3. 在星海点击「枚举」，选一个设备编号后点击「连接」。从预览确认画面来自 iPhone。如果列表或画面不对，先断开，再到摄像头「设置」中切换 DirectShow / Media Foundation，重新枚举并连接。也可以手动输入设备编号。
4. 无线方案可用 [Iriun Webcam](https://iriun.com/) 替换 Camo，手机与电脑端都安装并启动之后，再在星海里枚举。

枚举会检查当前后端的设备编号 0–7，其他编号可以手动输入。预览下显示实际收到的分辨率、采集 FPS 和推理 FPS。采集和推理解耦，处理线程读取最近帧。设备断开或读帧失败后会重试连接。Camo、Iriun 的配对和虚拟摄像头由各自软件管理。

已有 OBS Studio 时，可以在 iPhone 安装 DroidCam，在电脑安装与 OBS 版本匹配的 [DroidCam OBS 插件](https://droidcam.app/obs/)。在 OBS 中添加 DroidCam 源，确认手机画面后点击「启动虚拟摄像机」，再在星海里用 DirectShow 选择 OBS Virtual Camera 对应的编号。具体配对见 [DroidCam 官方说明](https://droidcam.app/help/)。

## 四点校准

1. 固定相机和桌面，先设好分辨率、旋转及镜像。预览应清楚看到四个定位点，四点尽量分散。
2. 点击「四点校准」。选「是」会在模拟桌面标出主桌面矩形的四点，顺序是左上、右上、右下、左下。默认物理坐标依次为 `(0,0)`、`(1600,0)`、`(1600,700)`、`(0,700)` 毫米。选「否」则可在模拟桌面上沿顺时针或逆时针自选四个凸四边形角点。
3. 按屏幕标记顺序，在摄像头预览点击真实桌面上的对应四点。检查淡紫色 L 形轮廓是否贴合桌沿，然后将手掌贴近桌面并移动。地图转换按桌面平面计算，悬停高度或相机广角畸变都会影响落点。
4. 点击「保存」，使用默认路径 `config/starsea.json` 可在下次启动时自动载入。其他 JSON 文件可手动「载入」。重新固定相机、移动桌面、切换设备或改变画面裁切后，请复查轮廓并按需重做校准。

## 桌面尺寸与灯光

尺寸以毫米计。默认总宽度 1600，主桌面深度 700，右侧前边缘 800，左侧总深度 1140，左侧末端宽度 600。内凹转角用与两条直线相切的四分之一圆近似，默认半径 200 mm，由 `A − C − E` 决定。「几何尺寸」可修改这五项和六边形对边距，程序保留落在桌面内的完整单元。

可切换 Starsea、Aurora、Nebula、Rainbow 配色。余辉时间是指数衰减时间常数，以秒为单位。扩散控制向邻接单元的传递强度，亮度控制整帧输出，平滑控制摄像头掌面轨迹的响应速度，半径控制鼠标光斑大小和掌面边缘的柔光范围。进入光区会发出径向波纹。点位丢失后停止添加光迹，现有余辉按实际时间继续衰减。

## 迁移与排障

- 将整个项目文件夹复制到另一台电脑，保留 `src`、`models` 和 `config`，可跳过 `.venv`。在新电脑运行 `install.bat` 重建环境，之后通过 `run.bat` 启动。
- **画面黑屏或无设备**。先确认 Camo Studio 或 Iriun 有画面，再排查 Windows 摄像头权限、其他占用摄像头的程序或当前枚举后端。
- **能预览但识别不到手**。先查看预览下方是否提示模型或依赖缺失。如果无提示，检查光照、手部尺寸和遮挡。
- **识别到了手但桌面没亮**。确认选中「摄像头」模式、预览轮廓贴合桌沿，以及掌面投影在桌面范围内。
- **延迟偏高**。先将 iPhone 改为 USB，检查实际采集和推理帧率，再试 720p 或较低分辨率。

## 测试与扩展

运行 `py -3.10 -m unittest discover -s tests -v`，检查网格、相邻关系、透视映射、跟踪丢失、帧率独立的指数衰减及配置读写。

`src/starsea/lighting.py` 中的 `LedOutput.write(frame)` 接收按单元 ID 排序的 RGB 帧。现有 `VirtualLedOutput` 将数据送到界面。接入真实硬件时，可在单独的输出类中管理物理布线顺序、发送队列和串口或网络协议。六边形 ID 会随网格重新生成，硬件接线表应绑定已确定的桌面尺寸。需要镜头去畸变时，可给 `Camera` 注入 `undistort` 函数；它在旋转、镜像及识别之前应用，启用后应重新校准。

## 工程记录

- [软件原始需求](req.md)
- [项目交接记录](docs/PROJECT_HANDOFF.md)
- [软件归档及联调记录](docs/SOFTWARE_HANDOFF.md)
- [硬件装配日志](docs/HARDWARE_LOG.md)
- [设计取舍](docs/DESIGN_TRADEOFFS.md)

`docs/` 收录项目已有的工程记录，记录里的状态以撰写日期为准。当前源码位于 `src/`，安装及使用步骤见本文前文。
