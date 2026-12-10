# 三系统图形菜单 R2

R2 修正主菜单文字、倒计时和帧提交调度，保留五项轮播、三项工具菜单、Ctrl+Enter 保存默认系统与 F2 诊断页。该版本已通过原生回归、两个 EFI 变体的隔离编译、QEMU 诊断与保存测试，以及 GRUB 五项集成验证；结果由 `verification-r2.json` 及其原始证据给出。R2 尚无本机实体 UEFI 画面证据，不能据此宣称实机闪动已经消失。

## 本轮行为

- 主菜单移除英文 F2 诊断提示。系统产品名保留 Windows、macOS、Ubuntu、FirPE，工具入口显示“工具”；工具页标签为“安装/修复”“安全图形”“FirPE”。标签与中文状态使用抗锯齿字模，不覆盖 FirPE 图标内的 PE 标识。
- 首帧完整显示后开始完整 15 秒倒计时，整行显示“15 秒后自动启动”。个位数显示“9”“1”，没有前导零；任意有效按键取消倒计时并清除整行。
- `render_frame()` 统一执行 16,667 微秒的帧预算。预算未到时保留待绘区域；到点后先完成一个包围矩形的 RAM 合成，再调用一次 GOP Blt。终帧即使运动已经结束也会补传。
- 当前显示模式与目标模式相同时跳过 `SetMode`；EDID 与固定偏好重复时不会对失败模式重复尝试。退出仅在模式实际改变时恢复原模式。
- F2 进入诊断页并取消倒计时，F2 或 Esc 返回。页内 Enter、Ctrl+Enter 和方向键不启动或保存；延期的进入/返回全屏帧不会污染动画统计，Blt 失败后排除标志持续到成功上传。

普通实机 F2 不启用串口端口读写。GOP/PCI 关联按同句柄、设备路径控制器、唯一相同帧缓存 GOP 依次核对；不确定时显示“未知”。诊断页只读取 PCI 配置身份与位置，不访问 BAR/MMIO 或 GPU 寄存器，不测量扫描线、活动显示管线或面板帧率。GOP Blt 没有垂直同步保证。

## 当前验证

冻结的 `src/picker.c` SHA256：

```text
afe73448a36ff7f0658568929bc37996094681f0f1691b63853abbd3618a5878
```

- Zig 0.14.1、`x86_64-uefi`、O2、Wall/Wextra/Werror；诊断开启/关闭两个变体均通过 PE32+、EFI 子系统、入口可执行与无外部导入检查。R2 两个变体都含行为修正，不再要求关闭诊断后等同旧 G1/发布基线。
- 原生四项编译和执行全部返回 0：35 个元数据/输入隔离/绘制边界案例、54 个默认项/失败案例、26 组运动案例，以及四分辨率 compositor 回归。
- compositor：64,239 项断言、2,808 帧、17,189,092,632 次像素比较，0 失败。360 次提交间隔检查的最小值为 16,667 微秒；440 次延期、32 次空输入刷新。Blt 总数还包含失败重试与直接边界测试，不能用它除以帧数推断一次动画帧的提交次数。
- 新增覆盖：11 个分离脏矩形不丢失；EDID 与固定偏好重复的失败模式只尝试一次；诊断进入/返回的预算延期与 Blt 失败重试、统计恢复。
- 实际 C compositor 与 GOP RAM 上传导出的 20 张 PNG：1024×768、1280×800、1920×1080、2560×1600，各含 15/10/9/1 秒和取消状态。PNG 仅由原始 PPM 无损转换，不是浏览器重绘或实体屏幕照片。

原生与构建报告包含源码、测试、编译器及素材哈希；通过门槛要求运行后源码与快照相同、发布基线与只读素材保持原样。首次直接使用深层路径 Zig 的 AccessDenied 与首次 D 盘 QEMU 输出失败均保留为环境失败记录，不计作通过，也不冒充 EFI 行为失败。

## 重建和本地验证

所有 PowerShell 包装脚本要求 PowerShell 7。默认工具路径绑定当前工作站既有的 Zig/QEMU/OVMF 和只读素材，可通过 Python 参数调整；不下载依赖。源码与缓存按新建 ASCII run 目录隔离，已存在的 run-id 会拒绝覆盖。

```powershell
# 在此候选目录执行；请使用 PowerShell 7
.\tests\invoke_r2.ps1 -Task build -RunId <新的构建标识>
.\tests\invoke_r2.ps1 -Task native -RunId <新的原生标识>
.\tests\verify_r2.ps1 -BuildReport <通过的build-report.json>
```

`build_r2.py` 构建两个 EFI；`tests/run_native_r2.py` 使用当前候选 render oracle 和发布基线的默认项/运动测试。`tests/verify_r2.ps1` 先核对当前源码与构建哈希，仅更新候选目录内的 stage，然后调用 `tests/run_qemu.py` 和 `tests/run_grub.py`。QEMU 使用既有 LocalLow ASCII 输出根目录、新 FAT 镜像、私有 OVMF 变量和 localhost QMP，无宿主磁盘、实体 USB 或网络。GRUB 的五个用例为保存后退出、Windows 单次分派、Ubuntu 超时分派、工具页 FirPE、主菜单 FirPE，实际 OS 加载均使用分派桩。

`finalize_r2.py` 接收本轮 build/native/QEMU/GRUB 四份报告，核对源码、二进制、测试、图片及隔离条件后生成 EFI、20 张截图、原始 JSON/日志和 SHA256 清单；ZIP 按文件集合、CRC 与逐文件 SHA256 回读核对。生成二进制、第三方工具、缓存和大型测试镜像不纳入 Git。

## 部署状态与历史

R2 已于 2026-12-10 13:01:30（UTC+08:00）写入授权 SanDisk，仅替换菜单程序，并通过无缓冲读回与随后独立只读复核。`EFI/**`、`boot/**` 和 `md5sum.txt` 共 833 个文件中，除 Picker 外 832 个文件保持一致，Windows 默认环境块逐字节未变；未改内置 ESP、BCD、NVRAM 或启动顺序，未重启宿主。详见 [部署记录](usb-r2-deployment.md) 和 [去设备身份摘要](usb-r2-summary.json)。原 `verification-r2.json` 保留隔离验证时点的 `usbWritten=false`，本次真实部署事实由单独回执补充。

实体 UEFI 画面仍未验收。需从本次 R2 启动，检查中文提示和倒计时、单次/连续/快速反向切换及 F2 诊断页，记录完整画面；不能用 CPU 耗时推算面板刷新率，不能据读回通过宣称实机闪动已消失。

`verification.json`、`finalize.py`、`patch_usb.py` 与 `usb-readback-grub-report.json` 属于 G1 历史证据/一次性部署工具，绑定旧二进制 `b40d3a082b56cce37b2ebc40b78ddecfce66ca12458eeecf974195a1299c176d`。G1 曾写入授权 SanDisk 并完成无缓冲读回和五项读回副本测试；该事实不能转用为 R2 已部署或实机修复证明。旧 G1 回滚备份仍有恢复用途，保留至后续部署及实机验收完成。
