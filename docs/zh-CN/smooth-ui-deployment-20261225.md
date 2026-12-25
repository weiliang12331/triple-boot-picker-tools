# Smooth UI 部署记录

日期为 2026-12-25。本次使用 candidates/smooth-ui-20261211/stage 中的候选文件，在检测到的实际 EFI 分区 H: 上完成可回滚安装。

## 本机检测

- 系统为 Windows 11 专业工作站版 Insider Preview。
- 当前使用的 EFI 分区为 Disk 0 Partition 4，FAT32，挂载盘符为 H:。
- H:/EFI 中存在 Microsoft、OpenCore 和 Ubuntu 相关启动文件。
- 未检测到目标 SanDisk U 盘，因此采用 OpenCore Tools 入口部署。

## 写入内容

文件写入到 H:/EFI/OC/Tools/TribootSnap/。

- Picker.efi，574464 字节，SHA-256 为 31e5e107428ed287fe71bde836ff0da740cc047bc23c9548765aae2521f26598
- assets.bin，10043608 字节，SHA-256 为 99ccedbdb6da4c74df94d7bb3481c4c386db98b0fcee34edc9b39ff1c1d381b3
- choice.env，1024 字节，SHA-256 为 debdcd240dec3bde2ae825518de88cefed80f43b10c27fe8be0507ece5f56a34

OpenCore 的 Misc -> Tools 已追加入口 TriBoot Smooth Picker，路径为 TribootSnap/Picker.efi，已启用且未标记为 Auxiliary。

安装前已备份原始 config.plist。本次没有覆盖 BOOTX64.EFI，没有修改 Windows、Ubuntu 或 OpenCore 原有文件，没有修改 BCD、固件启动顺序或默认启动项，也没有重启电脑。

## 验证结果

- generate_ui_masks.py --check 通过。
- pack_assets.py --check 通过。
- config.plist 通过 XML 解析，Tools 入口查询通过。
- 写入后的三个文件哈希与候选产物一致。
- 候选实现使用旧帧与当前帧的紧凑脏区合成，并在 RAM 中完成合成后再向线性 BGRX framebuffer 逐行写入。非标准 framebuffer 回退 GOP Blt。

候选本身没有实现垂直同步，隔离环境也不能模拟实体面板的扫描线。软件路径已经减少了全屏重绘和快速反向时的闪烁风险，实体 UEFI 屏幕效果需要下一次进入 OpenCore Tools 选择该入口后验收。

本次运行目录、EFI 备份和本机设备信息保留在本机工作区，没有提交到仓库。
