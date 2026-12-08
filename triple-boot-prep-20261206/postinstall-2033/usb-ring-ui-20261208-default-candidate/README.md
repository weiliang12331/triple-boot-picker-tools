# Ctrl+Enter 持久默认项候选版

这是 2026-12-08 新增快捷键的独立候选目录。尚未写入真实 U 盘，尚未完成实机 USB 启动验收。原 usb-ring-ui-20261207 发布文件保持不变。

## 操作

- 左右键选中 Windows、macOS 或已安装的 Ubuntu，按 Ctrl+Enter 保存为以后默认项。保存成功后留在菜单，不立即启动。
- 普通 Enter 只决定这一次启动，保留已保存的默认项。
- 菜单首次焦点和 15 秒无人操作倒计时均使用持久默认项。没有有效默认项时使用 Windows。
- 下方只显示简洁中文状态：当前默认系统、已设为默认、保存失败或组合键不可用；不再显示英文帮助行。
- 工具页的安装器、安全图形安装器、FirPE 和齿轮入口不可设为持久默认项。返回主菜单时选中保存的默认系统。
- 固件必须提供控制台 Simple Text Input Ex 接口，才能可靠识别 Ctrl 修饰键。若无该接口，底部会显示“当前固件不支持组合键”；普通键盘导航和 Enter 仍可用。
- 保存后按 Esc 回到 GRUB 文字菜单，也会刷新该文字菜单的默认系统。

## 数据与构建

持久值为同一映像设备上已有的 EFI/TribootRing/choice.env 中的 triboot_default=windows|macos|ubuntu。环境块保持 1024 字节；旧式仅含 triboot_choice 的环境块兼容。程序只打开既有文件，不创建、不调整大小、不遍历其他磁盘。其他有效环境记录在更新时保留。一次启动值 triboot_choice 在 GRUB 使用前后重置，避免复用上次启动。

build.py 使用本地已有 Zig 0.14.1，把此目录 src 编译为 x86_64 UEFI，无 CRT、无外部导入，使用 -O2 -Wall -Wextra -Werror。构建仅写候选 build、stage、build-report.json 和缓存。

stage 只包含需要评审的候选 Picker.efi、assets.bin、choice.env 与 GRUB 配置。它依赖既有 USB GRUB、主题和系统加载器，不能作为完整可启动 U 盘镜像使用。这个目录没有部署脚本。

## 验证记录

- build-report.json：源文件和二进制哈希、编译命令、EFI PE 检查。
- native-tests/report.json：49 个直接调用生产 C 函数的本地行为与故障用例。另有 build-tools/motion-native-runs 下的动画专项原生报告，覆盖细步单调、快速反向、周期环绕、末帧脏区和中文字模解码。
- review/review.json、review/candidate.diff：构建与测试源码一致、原发布源码与四个 stage 文件未变的复核及差异。
- test-results 与 integration-tests：隔离 QEMU 实际 EFI/GRUB 运行的报告、截图和日志。以每份报告的状态为准；失败的测试保留原始证据。动画改为 360ms smoothstep 起停，并以原始串口帧计时核对；预览不把稀疏截图伪称硬件帧率。
- preview：实际 EFI 的中文状态帧与无损 WebP 连续采样动画。采样保留在工作区 `test-results/cc-6f74e20038`；v2 ZIP 收录 WebP、中文保存截图、状态裁图和报告，不收录大量原始 PPM。QMP 可能漏采 GOP 帧，不据此推断完整帧覆盖、物理刷新率或实机启动结果。

本地测试仅挂载候选目录下的文件镜像，OVMF 变量也是私有文件；不连接主机真实磁盘、USB 或网络。OS 分发用标记函数替代，不能证明 Windows/macOS/Ubuntu/FirPE 的真实系统启动。

## 当前边界

此功能尚未部署到 U 盘；不自动重启、不修改内置 EFI、BCD、NVRAM 或启动顺序。已有 Ring + FirPE 的历史 USB 写入读回记录不代表本候选已部署。只有原有 USB 实机启动验收通过后，才继续讨论内置盘迁移。
