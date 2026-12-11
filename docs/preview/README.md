# 三系统菜单图像来源：当前 EFI 与历史预览

[项目首页](../../README.md)现以 **2026-12-11 齿轮对齐已部署版**为准，主图引用当前候选目录里的实际 EFI 隔离截图。本目录继续保存 12 月 8 日网页「第二版 · 高光吸附」与第一版实际 EFI 候选预览，供追溯设计与来源；它们不是当前部署版本。

## 当前齿轮对齐版：实际 EFI 隔离截图

![2026-12-11 齿轮对齐版：QEMU/OVMF 中实际 EFI 的齿轮选中画面](../../candidates/gear-align-20261211/evidence/integration-qemu-gear-selected.png)

这张 2560 × 1600 原图来自当前二进制在私有 QEMU/OVMF、FAT 文件镜像和独立固件变量文件中的实际运行。当前默认显示 Windows，选中齿轮显示中文「工具」。测试没有暴露真实磁盘、USB 或网络，**截图不能替代实体 UEFI 屏幕验收，也不能证明真实系统已启动或实体显示无闪烁**。

| 当前文件 | 内容与证据关系 |
| --- | --- |
| [齿轮选中截图](../../candidates/gear-align-20261211/evidence/integration-qemu-gear-selected.png) | 首页主图；实际 EFI 隔离运行，SHA-256 `6b131b15957e7d52cd1ac47bd34e4f69ebcb7162e43c25f50a618107060cb5e0` |
| [Windows 主菜单截图](../../candidates/gear-align-20261211/evidence/integration-qemu-menu.png) | 同次运行的主页，取消倒计时后显示默认 Windows |
| [诊断页截图](../../candidates/gear-align-20261211/evidence/integration-qemu-diagnostic.png) | 当前诊断开启版 F2 信息页 |
| [QEMU 原始运行报告](../../candidates/gear-align-20261211/evidence/integration-qemu-report.json) | 二进制哈希、实际菜单就绪检查、键盘操作、齿轮图标核对与 guest 停止记录 |
| [隔离集成摘要](../../candidates/gear-align-20261211/integration-summary.json) | 上述截图与 QEMU / 真实 GRUB 包装层五场景的归档哈希 |
| [捕获纠正记录](../../candidates/gear-align-20261211/evidence/integration-capture-correction.json) | 早期固件启动画面误判被排除，未作为通过截图使用 |

同版本还有用户确认过的 [C 合成器齿轮选中图](../../candidates/gear-align-20261211/design-review/gear-selected_2560x1600.png)和[齿轮侧边图](../../candidates/gear-align-20261211/design-review/gear-side_2560x1600.png)。这两图来自实际生产 C 合成器、RAM 模拟 GOP 上传，仅作无损 PPM→PNG 转换。隔离 EFI 截图另检查齿轮图标区域与确认图逐像素一致；不能把 RAM 图的来源描述成固件截图。

[当前候选说明](../../candidates/gear-align-20261211/README.md)、[预览摘要](../../candidates/gear-align-20261211/preview-summary.json)和[部署摘要](../../candidates/gear-align-20261211/deployment-summary.json)分别记录原生预览、隔离启动与之后的实体文件部署。较早摘要中的 `usbWritten=false` 只描述其测试阶段；真实 U 盘单文件部署以部署摘要为准。所有阶段均未完成实体 UEFI 验收，未实现垂直同步。

## 历史网页：第二版 · 高光吸附（2026-12-08）

以下文件来自此前发布的「三系统 吸附预览」第 13 个页面版本。[v2 目录](v2/index.html)保存原始 HTML/SVG/JavaScript、浏览器截图和演示动画；导出不含网页服务注入的运行时或连接凭据。**本节是历史网页效果方案，不是当前 EFI 的截图、源码或操作手册。**

| 第二版网页文件 | 内容 |
| --- | --- |
| [原页面源码](v2/index.html) | 默认选中第二版；图片内嵌，可作为离线审查副本 |
| [完整页面截图](v2/v2-desktop-page.png) | 含「第二版 · 高光吸附」选中按钮；已从当前首页主图移至历史入口 |
| [场景区域截图](v2/v2-highlight-snap.png) | 第二版网页场景 |
| [浏览器演示动画](v2/v2-highlight-motion.webp) | 原网页录制采样，不是 EFI 动画采样 |
| [移动端截图](v2/v2-mobile-page.png) | 原网页此前保存的移动端画面 |
| [源码来源与哈希](v2/source.json) | 原页面版本、源码与文件 SHA-256 |
| [录制记录](v2/capture-report.json) | 浏览器录制状态与检查记录 |

网页表现为图标居中轮转、高光圈迎接、回弹和贴合，支持点按、左右键与触屏滑动。录制采用固定步长取样并按 50 ms/帧重编码作演示，截图耗时不是物理或 EFI 帧时钟。该网页没有启动操作系统或持久保存介质默认项的实现；这份页面源码没有作为当前 U 盘 EFI 部署。

[原第二版交互页面](https://usemagpie.ai/a/jqigajnhmzjxh3em)仍保留历史地址。GitHub 展示静态图像和源码，网页交互可从原地址体验，不能用其鼠标/触屏行为推断当前 EFI 支持情况。

## 历史 EFI：第一版默认保存候选（2026-12-08）

下面这组图片来自历史 `v2026.12.08` 发布附件 `TriBoot-CtrlEnter-20261208-v2-final.zip` 的 `preview/` 目录。候选 ZIP 名称中的 `v2-final` 是该 EFI 候选内部修订名，**不等于上面的第二版网页「高光吸附」**。复制时核对了 ZIP、图片与实际 EFI 的 SHA-256；保留原字节，没有重绘或重新采集。

| 历史 EFI 文件 | 内容 |
| --- | --- |
| [保存默认项截图](saved-default.png) | 2560 × 1600；旧 EFI 候选选中 macOS 并成功保存默认项后仍留在菜单 |
| [中文保存状态裁图](saved-default-status.png) | 旧候选的「已设为默认 · macOS」状态区域 |
| [连续采样动画](candidate-carousel.webp) | 无损动画，约 9.9 MB |
| [原预览证据](evidence.json) | 原交付包证据、测试摘要与历史报告索引，逐字节保留 |
| [复制来源与哈希](source.json) | 附件名、来源、文件大小与 SHA-256 |

<details>
<summary>展开查看 12 月 8 日历史 EFI 截图与哈希</summary>

![2026-12-08 历史 EFI 候选：保存 macOS 为默认后留在菜单](saved-default.png)

原候选 ZIP SHA-256：

```text
39645e6b52e7c5e2e2d0dc80eb326e722dfbb3391538c1e9bdd9fee3124e2b51
```

图像对应的旧介质路径为 `stage/EFI/TribootRing/Picker.efi`，其 SHA-256：

```text
b7bcb334fdb5edba2d78c9f9b51243d4b773ac7251f06ec6b6f66ce6c23c7381
```

</details>

旧图同样来自隔离 QEMU/OVMF、文件磁盘镜像和独立固件变量。动画原记录约 4.123 秒、296 次捕获，采用无损 WebP；报告注明 QMP 可能漏采 GOP 画面，不保证完整帧覆盖，也未测量物理刷新率。旧英文 GIF 属于另外的历史候选，没有作为此中文版本预览。

历史报告索引相对原候选目录；可从旧发布 ZIP 查找，不代表全部报告复制在本目录。测试的真实 OS 分发被标记函数替代，不能证明实体机 USB 启动或三套系统的真实加载。12 月 8 日候选的操作、哈希和路径不应与 12 月 11 日 TribootSnap 版本混用。

[返回当前项目首页](../../README.md) · [当前 EFI 使用说明](../zh-CN/使用说明.md) · [开发与验证](../zh-CN/开发与验证.md) · [历史 v2026.12.08 发布区](https://github.com/weiliang12331/triple-boot-picker-tools/releases/tag/v2026.12.08)
