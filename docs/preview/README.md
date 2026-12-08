# 三系统中文候选预览来源

这组图片来自本项目 `v2026.12.08` 发布附件 `TriBoot-CtrlEnter-20261208-v2-final.zip` 的 `preview/` 目录。复制时核对 ZIP、图片和其中实际 EFI 的 SHA-256；没有重绘或重新采集，原发布候选程序保持不变。

| 文件 | 内容 |
| --- | --- |
| [saved-default.png](saved-default.png) | 2560 × 1600 实际 EFI 截图：选中 macOS 并成功保存默认项后仍留在菜单 |
| [saved-default-status.png](saved-default-status.png) | 中文“已设为默认 · macOS”状态区域裁图 |
| [candidate-carousel.webp](candidate-carousel.webp) | 无损连续采样动画，约 9.9 MB |
| [evidence.json](evidence.json) | 原交付包预览证据、测试摘要与历史报告索引，逐字节保留 |
| [source.json](source.json) | 本次复制来源、附件名、文件大小与 SHA-256 |

![保存 macOS 为默认系统后的实际 EFI 画面](saved-default.png)

原候选 ZIP SHA-256：

```text
39645e6b52e7c5e2e2d0dc80eb326e722dfbb3391538c1e9bdd9fee3124e2b51
```

与图像对应的 `stage/EFI/TribootRing/Picker.efi` SHA-256：

```text
b7bcb334fdb5edba2d78c9f9b51243d4b773ac7251f06ec6b6f66ce6c23c7381
```

图像来自隔离的 QEMU/OVMF、文件磁盘镜像和独立固件变量文件。动画约 4.123 秒，记录 296 次捕获，采用无损 WebP；报告明确注明 QMP 可以漏采 GOP 画面，因此不保证完整帧覆盖，也未测量物理显示刷新率。旧英文版 GIF 属于历史候选，没有作为此中文版本的预览使用。

证据中的报告索引相对原候选目录；可以从原发布 ZIP 中查找，不代表这些测试报告全部复制到了本目录。分发真实操作系统的步骤在隔离测试里被标记函数替代。它们证明的是被测环境中的 EFI/GRUB 行为，未证明实体机 USB 启动或 Windows、macOS、Ubuntu 的真实加载。此次整理只核对现有字节和记录，没有重新运行固件或修改任何启动配置。

[返回详细项目介绍](../../README.md) · [打开私有发布区](https://github.com/weiliang12331/triple-boot-picker-tools/releases/tag/v2026.12.08)
