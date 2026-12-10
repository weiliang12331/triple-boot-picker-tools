# R2 SanDisk 部署记录

2026-12-10 13:01:30（UTC+08:00），已按用户既有授权，将诊断开启的 R2 写入指定 SanDisk，仅替换 `G:\EFI\TribootSnap\Picker.efi`。成功回执状态为 `R2_USB_WRITTEN_UNBUFFERED_READBACK_VERIFIED`；随后另一只读核验脚本再次读取实体 U 盘并核对清单，通过 `R2_USB_POSTWRITE_INDEPENDENT_REVIEW_PASSED`。这证明部署和读回，实体 UEFI 画面尚未验收。

| 项目 | 结果 |
| --- | --- |
| 写入 R2 大小 | 570,368 字节 |
| R2 SHA256 | `3015a8c00f581b53b78a649306beb6d284fac3f39057609a0eafbab9242c98fe` |
| 写入前 G1 大小 | 400,384 字节 |
| G1 SHA256 | `b40d3a082b56cce37b2ebc40b78ddecfce66ca12458eeecf974195a1299c176d` |
| 清点范围 | `EFI/**`、`boot/**`、根目录 `md5sum.txt` |
| 清点结果 | 971 个条目，含 833 个文件；除 Picker 外 832 个文件及目录结构保持一致 |
| 默认系统 | Windows，环境块逐字节保持原样 |
| 环境块 SHA256 | `debdcd240dec3bde2ae825518de88cefed80f43b10c27fe8be0507ece5f56a34` |
| 临时文件 | 同目录临时文件替换后已消失；未新增 U 盘 R2 永久备份 |
| 操作边界 | 未修改内置 ESP、BCD、NVRAM 或启动顺序，未重启宿主 |

清点只覆盖上表范围，不代表整块 U 盘的所有其他文件均已扫描。写入过程经确认的卷 GUID 路径访问，G: 用于再次核验磁盘/分区身份；检查序列号、分区 GUID、卷序列、USB/GPT/FAT32、盘容量、分区范围、扇区对齐，以及非系统/非启动/非只读/非离线状态。身份未知或目标字节不符时拒绝写入。

## 回执与回滚

完整本机回执保留在：

```text
D:\DSH\project\三系统\gop-screen-R2-20261210\r2-usb-deployment\r2-receipt.json
```

R2 写入前的 G1 程序回滚副本和默认环境块在：

```text
D:\DSH\project\三系统\gop-screen-R2-20261210\r2-usb-deployment\r2-local-backup\EFI\TribootSnap\Picker.efi
D:\DSH\project\三系统\gop-screen-R2-20261210\r2-usb-deployment\r2-local-backup\EFI\TribootSnap\choice.env
```

上述回滚程序仍有恢复用途，保留至实体画面验收和回滚需求消失。需要恢复时应重新核对目标设备、确认当前 R2 哈希，再仅用该副本替换菜单程序；本次没有执行回滚，也不恢复或改写默认环境块。更早的 G1 部署前回滚副本仍单独保留。

完整计划保存部署前文件清单；`r2-readback` 保留四份关键文件的无缓冲读回副本。完整设备身份、计划、回执和二进制备份只保留本机。仓库的 `usb-r2-summary.json` 提供哈希、清点范围及结果，不含本次设备序列号/GUID；`patch_usb_r2.py` 归档部署逻辑，其四项设备身份改由必填的本机环境变量提供。

## 部署工具与检查

本次执行源码 SHA256：

```text
9c221d02a5875bf15bcf9ce9986b25a7adb9285155fce5d50ab14ffceb1a789e
```

仓库归档源码只将四项私有设备身份常量改成以下环境变量；逆向替换后 AST 与实际执行版本完全一致，未改事务逻辑：

```text
TRIBOOT_USB_VOLUME_PATH
TRIBOOT_USB_SERIAL
TRIBOOT_USB_PARTITION_GUID
TRIBOOT_USB_VOLUME_SERIAL
```

这是本机、指定版本的一次性部署工具，仍固定 G: 身份入口、磁盘/分区范围和版本哈希。使用 PowerShell 7 执行 Python，先 `--prepare` 再 `--apply`。已有准备目录、事务日志或回执时拒绝重放；当前部署已经成功，不要再次执行这两个步骤。工具不自动重启。

写入前排他建立本机事务日志、验证本地回滚副本与全清单，临时文件排他创建并 flush/fsync 后无缓冲读回，再同目录替换；只清理本次文件身份可确认的临时文件。仅本次尝试替换后的核验失败才有回滚权。USB 核验通过后，本地回执持久化异常会保留 R2 并要求只读核查，避免成功回执与回滚后的目标矛盾。

部署前的六项本机临时目录模拟均通过：正常 apply；写入后清单异常恢复 Picker；回执持久化失败保留已核验 R2；重复 apply 拒绝；已有临时文件保留；日志和错误输出均失败不阻止恢复流程。此模拟不代替真实 Win32 I/O 故障注入。实体 U 盘上的卷 GUID 访问、文件身份和无缓冲 I/O 由实际只读预检、写入读回与随后独立复核确认。

## 仍需实体画面验收

原 `verification-r2.json` 保留隔离验证时点的 `usbWritten=false`；本次部署事实由独立 R2 回执及摘要补充，不改写原始证据。当前仍为 `physicalUEFITest=false`、`vsyncImplemented=false`；未访问 GPU 寄存器，GOP Blt 不提供垂直同步保证。不能据此宣称实机切换闪动已经消失。

用户下次从该 U 盘启动时，需核对：主菜单和工具入口中文提示；15→10→9→1 秒显示及按键取消后的清除；单次左右切换、连续切换和快速反向切换；F2 诊断页及返回。记录视频和完整诊断页，并说明实际显示现象。诊断页的 CPU/上传耗时不等同面板刷新率。Ctrl+Enter 会保存默认系统；本轮以保留现有 Windows 默认项为准，不要求为验收专门改默认项。
