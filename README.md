# Project Starsea 星海桌面

摄像头定位手部 → 电脑计算蓝绿紫渐变与逐渐消退的光效 → 控制真实 RGB LED 阵列 → 亚克力扩散层。目标是可维护的桌面覆盖层，而非高分辨率显示器。

## 从这里继续
- [项目接续说明（当前状态、需求、下一步）](docs/PROJECT_HANDOFF.md)
- [硬件装配日志（器材、逐针接线、电气测试）](docs/HARDWARE_LOG.md)
- [设计分支、成本测算及采购审查](docs/DESIGN_TRADEOFFS.md)
- [软件归档与集成约定](docs/SOFTWARE_HANDOFF.md)

状态（2027-01-01）：一米 LED 灯带与扩散板原型通过初步测试；视觉识别程序用户报告已成功，尚未与真实灯带联调。全桌方案未选定，暂停采购。摄像头及模拟器源码已归档至 [software/](software/README.md)，9项单元测试通过；真实硬件实时输出仍待联调；[ESP32 星流测试固件](firmware/README.md) 已原样归档。
