# R3 SanDisk 部署记录

2026-12-10 23:47（UTC+08:00），按既有授权，将已通过构建、原生和隔离 QEMU/GRUB 验证的 R3 写入先前部署 R2 的 SanDisk，仅替换 `EFI/TribootSnap/Picker.efi`。事务脚本在写前按 R2 成功回执和 R2 计划重建完整预期清单，核对设备身份、971 个受保护条目和本机 R2 回滚副本。写后事务检查及另一独立只读脚本都通过。

| 检查项 | 写后结果 |
| --- | --- |
| R3 Picker | 570,880 字节，SHA256 `7e4bb9366079a79a8f52f4e58839b68d33786841147a2add58d4c0411c562532` |
| 被替换 R2 | 570,368 字节，SHA256 `3015a8c00f581b53b78a649306beb6d284fac3f39057609a0eafbab9242c98fe` |
| 清单范围 | `EFI/**`、`boot/**`、根目录 `md5sum.txt` |
| 受保护条目 | 971 条，包括 833 个文件；除 Picker 外 832 个文件未变 |
| 默认环境块 | 1024 字节、逐字节一致；`triboot_choice=none`、`triboot_default=windows` |
| 无缓冲读回 | Picker、assets、choice.env、grub.cfg 均逐字节与本机读回副本一致 |
| U 盘临时替换文件 | 不存在；未新增 U 盘永久备份 |
| 宿主/启动配置 | 未写内部磁盘，未修改 BCD、NVRAM、启动顺序，未重启 |
| 实体画面验收 | 未执行；没有屏幕录像或实体 UEFI 画面证据 |

完整私有设备身份、操作计划、事务日志、回执、本机回滚副本及无缓冲读回文件保存在交付目录的 `r3-usb-deployment` 下，不纳入 Git 或 ZIP。R2 与更早 G1 回滚副本仍保留在本机；不要按临时文件清理。

隔离验证文件 `verification-r3.json` 记录生成时的 `usbWritten=false`，没有改写以覆盖实体部署事实。最终部署状态由本机回执及本仓库的 `usb-r3-summary.json` 补充。无缓冲读回证明 Windows 文件缓存外的读回一致，不证明断电耐久性或实体屏显示行为。

## 回滚和中断处理

R3 写前的 R2 EFI 保存在本机 `gop-screen-R3-20261210-final/r3-usb-deployment/r3-local-backup/EFI/TribootSnap/Picker.efi`。脚本在替换后核验失败且当前菜单完整等于新 R3 时尝试恢复 R2；进程中断、目标丢失或内容未知时不保证自动恢复。处理前必须只读核对设备身份、当前菜单哈希、临时文件和本地事务记录；来源未知时停止覆盖。回滚只替换菜单，不改默认环境块。

## 实体 UEFI 仍需验收

`physicalUEFITest=false`、`vsyncImplemented=false`，未访问 GPU 寄存器或测量扫描线。RAM、模拟 GOP 上传矩形、QEMU 和文件读回均不能证明实体 UEFI 面板已经无闪动。宿主未重启。后续需在用户安排下从该 U 盘实际启动，观察中文提示、15→10→9→1 秒倒计时与按键清除、单次/连续/快速反向切换及 F2 诊断页，并保存实体录像和完整诊断页；不得以本地 PNG 或模拟器截图代替。
