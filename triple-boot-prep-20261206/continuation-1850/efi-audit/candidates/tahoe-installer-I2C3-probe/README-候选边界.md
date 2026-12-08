# 两套完整 EFI 诊断候选：未部署、未启动验收

此目录下两套候选都包含完整 `EFI/OC` 和 `EFI/BOOT` 文件树。它们用于后续单独测试，当前没有写入 H:、G:、APFS、BCD 或固件，也没有重启。它们不是“全部硬件已适配”的成品。

| 候选 | 基线与用途 | 相对基线的文件变化 | 必须保留的边界 |
|---|---|---|---|
| `candidates/sequoia-diagnostic-I2C3-probe/EFI` | 现用 H: 的 Sequoia / 已安装 NullMoth 路径 | 配置、CPU PLUG 表、I²C 注入器 Info 共3文件 | 保留现用 IONDRVSupport 排除。不能当网络恢复安装器 EFI。保留原 AirportItlwm 路线，未安装任何新 GPU/音频驱动。 |
| `candidates/tahoe-installer-I2C3-probe/EFI` | 旧 Tahoe 的固件帧缓冲安装态路径 | CPU PLUG 表、I²C 注入器 Info 共2文件；配置字节不变 | 不排除 IONDRVSupport。ForbiddenItlwm / BTLEAdvFixup 仅 Darwin25。进入已安装 NullMoth 的独显系统前必须按对应驱动流程处理显示策略、NVAccel 和 AuxKC。 |

CPU 表修正把原表在 Darwin 下宣告存在的48个合成处理器减为20个，UID与本次 MADT 的启用集合0–19一致。旧 Tahoe 原有28条 PR20–PR47隐藏补丁保留；Sequoia诊断候选补入同样的精确28条补丁。编译保留原有 legacy `Processor()` 风格，iASL为0错误、20条“旧式Processor关键词”警告；没有隐去警告，也不把编译成功当作CPU调度或省电验收。

I²C 候选只改现有 codeless 注入器：IOClass 从当前二进制不存在的 `VoodooI2CPCILakeController` 改为实际存在的 `VoodooI2CPCIController`，IOPCIMatch 缩到本机触控板实际控制器 `0x7f4f8086`。保留原133MHz、SDA hold42ns、SDA fall171ns、SCL fall208ns。上游说明较新通用类已吸收D0处理，但本轮没有认证本地二进制的精确源码血缘，也没有读取macOS下COMP_TYPE/PMCSR或跑HID事件。这里只是匹配候选，没有新增D0驱动实现，没有承诺触控板或睡醒能工作。I2C0/1/2/4/5没有被假设存在某种需要适配的下游设备。

Sequoia配置还补齐 GPI0 的精确 `_STA→XSTA` 改名，使现有SSDТ-GPI0的原方法调用有对应目标；该补丁在本次DSDT中只匹配1处。这不会给 INTC1082/INTC1084 实现GPIO寄存器和中断域，触控板仍按轮询路线验证。其音频属性仅把错误 `PciRoot(0x2)` 迁到实际 `PciRoot(0x80)`，保留旧layout39与7AD0仿冒，便于隔离路径错误；这不证明layout39适合本机引脚，也不实现Intel SST/DSP。若正确路径导致新的音频probe问题，应先回基线，单独审查是否需要移除仿冒或改声卡方案。

USB依然是USBToolBox+UTBDefault通用枚举，尚无全插口探测映射。GPIO中断、USB4完整隧道、NPU/GNA、OEM EC风扇和无线Sidecar/Universal Control均未被此候选补成可用功能。摄像头/蓝牙所在HS08/HS14已实读定位，但其Mac端口名、类型与完整端口取舍仍须实测。

后续测试应先保存当前基线和原生Windows回退路径，由现场人员明确选择目标系统，在另一只现成可用的测试介质上使用完整候选文件树。当前G:是Ubuntu安装盘，本任务没有授权覆盖它。先用当前H:建立实机基线，再单独测试候选，才能把实际行为差异与修改对应起来；不要直接覆盖唯一启动盘，不要重置NVRAM，不要运行菜单中移除驱动的工具来代替只读验收。

进入macOS后执行本目录的 `macos-readonly-acceptance.sh`，它只查询已启动系统和Apple主机TLS可达性，不提权、不写NVRAM、不挂载卷、不加载kext、不重建KC、不自动睡眠或重启。它不读或导出Wi-Fi配置，不输出序列号/MAC；输出可重定向到用户选择的数据目录。Metal渲染、双向AirDrop、音频录放、摄像头帧流、每口USB与控制睡眠需要人工实测，该脚本不会自动替用户完成这些动作。

每套候选旁有逐文件SHA256清单及候选验证JSON。完整EFI保留本机既有SMBIOS身份和可能存在的预设网络信息，按私有启动备份保管；公开报告和矩阵不包含这些值，勿将完整EFI公开上传。
