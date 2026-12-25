# 2026-12-25 部署记录

本次按用户要求，将候选补写到当前可见的 FAT32 USB 卷 `F:`。该卷原有 macOS/OpenCore 文件被保留，新增并更新了以下链路。

```text
EFI/BOOT/bootx64.efi
  -> EFI/BOOT/grubx64.efi
  -> boot/grub/grub.cfg
  -> EFI/TribootSnap/Picker.efi
```

写入文件包括 `EFI/BOOT/bootx64.efi`、`EFI/BOOT/grubx64.efi`、`EFI/BOOT/mmx64.efi`、`EFI/TribootSnap/Picker.efi`、`EFI/TribootSnap/assets.bin`、`EFI/TribootSnap/choice.env` 和 `boot/grub/grub.cfg`。

`grub.cfg` 已按当前机器的实际路径调整。Windows 使用内部 EFI 卷序列 `48D3-39D7`，Ubuntu 使用内部 Ubuntu EFI 卷序列 `1A01-6CD5`，macOS 使用 USB 上原有的 `EFI/OC/OpenCore.efi`。USB 自身使用当前卷序列 `8AD1-C6E8`。

写入前已将原有 `F:/EFI/BOOT` 复制到本机备份目录。写入后已逐文件重新计算大小和 SHA-256，且已确认 `F:/EFI/OC/OpenCore.efi`、`F:/EFI/OC/config.plist` 与 `F:/EFI/OC/Tools/NullMothSafe.efi` 仍存在。

当前记录只证明文件已经写入并读回一致。实体 UEFI 菜单、左右切换、闪烁表现以及三系统入口仍需在重启后的真实固件环境中验收。
