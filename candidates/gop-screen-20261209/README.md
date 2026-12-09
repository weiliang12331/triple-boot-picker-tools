# GOP 屏幕诊断候选 G1

这是定位三系统菜单实机切换闪动的诊断候选，不是已证明消除撕裂的同步修复。发布基线位于 `releases/five-item-picker-20261209`。2026-12-10 已将 G1 写入授权 SanDisk 的 `EFI/TribootSnap/Picker.efi` 并通过无缓冲读回；保留旧程序备份，尚未执行实机 UEFI 画面验证。

保留五项平滑轮播、三项工具菜单和 Ctrl+Enter 保存默认系统。按 F2 打开诊断页并取消自动启动；诊断页内 Enter、Ctrl+Enter、方向键不会启动或保存，F2 或 Esc 返回原菜单。返回后可正常保存、启动和退出。普通实机 F2 不启用串口端口读写。

页面显示实际使用的 GOP 及其 PCI 关联方式、PCI ID、地址、显示模式、EDID 尺寸和动画 RAM 绘制/GOP Blt 提交耗时。只读取 PCI 配置偏移 0、8 和 GetLocation；没有 BAR/MMIO、GPU 寄存器、显卡属性或中断写入，不测量活动管线、扫描线、面板帧率，也不保证垂直同步。

设备关联先尝试同 GOP 句柄，再经该句柄设备路径找到 PCI 控制器。若控制台使用 GOP 代理，仅在枚举完整且有唯一一个 GOP 与当前帧缓冲地址、大小、模式、步长、格式全部相同时查询其 PCI 身份，页面单独标为 GOP alias；无法证明或存在歧义时显示 UNKNOWN，不选择任意 GPU。

## 实机取证

1. 从该候选启动，底部应显示 `F2: DISPLAY DIAGNOSTIC / G1`。
2. 初始先按 F2 拍下整个诊断页，确认 PCI ID、PCI LINK、MODE、EDID。
3. F2 返回；单次左右切换、连续左右切换、快速反向各做几次。
4. 等轮播停稳后按 F2，再拍下 DRAW US、BLT US、RECTS、PIXELS 所在完整页面。
5. Esc 返回菜单；Esc 的菜单原有行为继续生效。仅按方向键和 F2 不改变保存的默认系统。实机取证时无需 Ctrl+Enter。

记录中的微秒值使用启动时校准的 TSC。统计只包含菜单动画渲染，排除了诊断页和从诊断页返回的全屏重绘；它反映 CPU/固件调用耗时，不能直接换算为面板刷新率。看到本页也不等于确认活动显示管线。

## 已通过验证

- Zig 0.14.1、x86_64-uefi、O2、Wall/Wextra/Werror 编译。
- 关闭屏幕诊断后，去除 PE 链接时间和调试标识的可执行内容与基线完全一致。
- 35 个元数据关联、歧义拒绝、按键隔离及绘制边界案例。
- 54 个默认项/失败处理案例，26 组运动检查、2,780,875 项断言。
- 四种分辨率、2644 帧、47,658 项 RAM/实际提交图像对照断言，0 失败。
- 实际候选 EFI 的隔离 QEMU：五项双向轮播和反向输入、F2 显示、16 秒停留不启动、页内按键隔离、返回后保存 macOS 默认、退出和 FAT 环境块读回通过。
- QEMU 中通过唯一相同帧缓冲 GOP alias 识别模拟 PCI `1234:1111`，不能用于推断本机显卡身份或证明实机闪动消失。
- 真实 GRUB → 候选 EFI → GRUB 包装层的五项集成验证全部通过：保存后 Esc 返回、单次 Windows 分派、Ubuntu 超时分派、工具页 FirPE 和主菜单 FirPE；环境块中的单次选择均被清除，持久默认值符合预期。该验证以桩替代实际 OS 加载，未连接宿主磁盘、实体 U 盘或网络，也不是实机画面验证。

最终 GRUB 原始报告 SHA256 为 `5de66cd25c24bb5bcf31b7736d56d28b8ad24f82ea19a3833ba954ef156d8bdc`。`finalize.py` 在打包前核对准确的五个用例、源码与二进制哈希、配置哈希和隔离条件，交付包中的 `evidence/` 保留构建、原生、QEMU 与 GRUB 原始 JSON。`verification.json` 保存对应摘要和证据哈希；`SHA256SUMS.txt` 覆盖交付文件，ZIP 生成后逐文件回读核对。

源码和结果绑定见 `verification.json`。候选二进制 SHA256：`b40d3a082b56cce37b2ebc40b78ddecfce66ca12458eeecf974195a1299c176d`，400384 字节。

## U 盘部署与回读

授权 SanDisk 的设备序列号、GPT 分区和卷身份均在写入前后复核。`patch_usb.py --prepare` 只在本地备份，`--apply` 仅替换已限定哈希的菜单程序；运行日志存在时拒绝重放。部署回执确认 831 个受保护文件中仅程序改变，其他 830 个与 Windows 默认项环境块保持原样，未改内部磁盘、BCD、NVRAM 或启动顺序，也未重启宿主。

旧程序保存在 U 盘的 `triboot-backup-g1-20261210/Picker.efi.before-G1`，本地 `usb-g1-backup/` 同时保留程序和默认项备份用于回滚。`usb-readback/` 是无缓冲读取的四文件快照；部署后的隔离验证只使用该本地快照和 OS 分派桩，结果记录于 `usb-readback-grub-report.json`。它不等同于从实体 U 盘启动，也不能证明闪动已经消失。

最终交付包在 `evidence/` 中包含部署回执和读回 GRUB 报告。读回副本的五个用例全部通过，原始报告 SHA256 为 `4702cad7e95b6f73098d99030c113a70bd8bd3fb693fc1752381ff7d42e5200d`。`finalize.py` 会核对部署前证据哈希、准确的五个读回用例、读回程序/素材/配置/默认项，并限制归档文件集合；重新生成的 `verification.json` 明确标记 `usbWritten=true`、`physicalUEFITest=false` 和 `vsyncImplemented=false`，保留 `preDeploymentVerificationSHA256` 关联原部署记录，部署计划与回执不改写。

## 构建与验证

脚本默认使用既有本地 Zig/QEMU/OVMF 和真实素材快照；不会下载依赖或访问实体磁盘。`build.py --tools <工具目录> --output <ASCII输出目录>` 建立私有编译器副本和缓存，编译基线、关闭诊断、开启诊断三个变体。`tests/run_native.py` 运行 RAM-only 检查；`tests/run_qemu.py --binary <候选EFI> --assets <本地素材>` 只连接新建 FAT 镜像、私有 OVMF 变量和 localhost QMP，不连接宿主磁盘或网络。默认路径是当前工作站的历史资源位置，可在其他工作站调整后使用。

生成二进制、第三方工具、缓存和大型测试镜像不纳入 Git。源码审阅发现的诊断页返回统计污染、GOP 枚举不完整误判唯一和失败 alias 的关联标签均已修正并有回归检查。
