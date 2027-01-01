# Starsea ESP32 firmware — 星流验证版

本目录保存 2027-01-01 实际用户 PlatformIO 工程中的 main.cpp、platformio.ini、.gitignore 原始字节。对应已验证的一米灯带蓝绿紫渐变拖尾效果，非最终实时控制固件。

- 板型 esp32dev (ESP32-WROOM-32UE)，Arduino 框架，GPIO18，144 WS2812B，GRB / 800kHz。
- 24 像素拖尾、40ms 帧延时、二次衰减。USB 串口 115200。
- 本机实际安装 Adafruit NeoPixel 1.16.0，PlatformIO espressif32 7.0.1。原配置未限定版本；归档未改变。需要复现确切依赖时可在新工作副本指定这些版本。
- 在 VS Code + PlatformIO 打开 firmware/ 目录，使用 Build；或运行 `pio run`。烧录前将灯带和外部供电断开，按 [硬件日志](../docs/HARDWARE_LOG.md) 核对供电、共地、线序与保护。再使用 `pio run -t upload`；串口监视器 `pio device monitor`。
- 原始本机目录有编译产物；本次未重新编译或烧录。没有上传 .pio、个人资料或机器配置。
- 此版本无摄像头/电脑实时帧接收逻辑；下一阶段基于 [软件接续记录](../docs/SOFTWARE_HANDOFF.md) 联调。历史初始化/逐灯程序未留作独立源码。
