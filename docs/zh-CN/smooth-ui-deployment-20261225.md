# Smooth UI 安装纠正记录

2026-12-25 的首次安装操作没有遵循本仓库的引导链路和部署约定。曾将候选 EFI 放入内置盘 OpenCore 的 Tools，并修改内置盘 H:/EFI/OC/config.plist。该位置不属于本仓库所示的三系统 GRUB 引导介质安装路径。

## 撤销结果

- 已用操作前备份恢复 H:/EFI/OC/config.plist，恢复后的文件 SHA-256 与备份一致。
- 已删除本次创建的 H:/EFI/OC/Tools/TribootSnap/ 目录及其中三个候选文件。
- 内置 EFI 上本次误加的 OpenCore 入口已撤销。
- 没有重启，也没有修改 BCD、固件启动顺序或默认启动项。

## 按仓库核对的正确位置

项目首页的引导链路示意图和部署说明要求图形选择器由既有外置介质上的 GRUB 包装层启动，目标文件为 EFI/TribootSnap/Picker.efi。仓库当前正式部署流程仅对已核验介质执行单文件替换，并要求先核验设备身份、既有文件清单和回滚内容，再独立无缓冲读回。

本次连接的 SanDisk 目前是名为 MACOS26_USB 的 32 GB FAT32 分区。只读检查显示它没有 EFI/TribootSnap/Picker.efi、配套 assets.bin、choice.env 或 boot/grub/grub.cfg。它的磁盘序列号与历史记录中的 SanDisk 相同，但当前分区 GUID、分区大小和卷身份与仓库部署回执不一致。仓库部署脚本会拒绝在此状态下写入。

因此，本次没有把 Smooth UI 安装到该介质，也没有改写它现有的 macOS 安装器内容。candidates/smooth-ui-20261211/ 仍是候选版本，不能将其标记成已部署或实体验收通过。要按仓库示意图启用它，需要先恢复或准备带有本项目既有 GRUB 包装层、素材和环境块的授权外置介质，并完成该候选对应的构建与隔离验证，再执行受保护的单文件或经审阅的配套资产更新流程。
