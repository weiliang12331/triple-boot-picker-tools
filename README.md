# 三系统图形引导菜单｜2026-12-11 齿轮对齐已部署版

面向 **Windows、macOS（OpenCore）和已安装 Ubuntu** 的 x86_64 UEFI 图形选择器，供已有三系统引导介质使用。主页以五项轮播呈现 Windows、macOS、Ubuntu、FirPE 和工具齿轮；用户可临时选择启动项、保存以后使用的默认系统，或进入安装与恢复工具页。项目同时保存生产 C 源码、原生渲染检查、隔离 EFI/GRUB 验证和各阶段部署证据。

**当前版本是 2026-12-11「设置齿轮与圆环对齐版」。** 该版于当日 **12:43（北京时间）**部署到已核验身份的既定 SanDisk U 盘，并完成独立进程的无缓冲读回复核。此次只替换 `EFI/TribootSnap/Picker.efi`，其余 **832 个受保护文件未变**，默认系统仍为 **Windows**。文件部署、隔离启动与实体画面验收是三件事：**本版尚未重启主机、未完成实体 UEFI 画面和三系统真实启动验收，不能宣称实体屏幕无闪烁。**

[使用说明](docs/zh-CN/使用说明.md) · [开发与验证](docs/zh-CN/开发与验证.md) · [当前候选说明](candidates/gear-align-20261211/README.md) · [部署摘要](candidates/gear-align-20261211/deployment-summary.json) · [隔离集成摘要](candidates/gear-align-20261211/integration-summary.json) · [历史预览与来源](docs/preview/README.md) · [任务收尾规范](docs/zh-CN/任务收尾规范.md) · [本次清理与收尾记录](docs/maintenance/20261211-任务收尾记录.md)

## 当前 EFI 界面

下图是**当前已部署二进制在隔离 QEMU/OVMF 中实际运行的 EFI 截图**，2560 × 1600，齿轮选中、默认 Windows。它展示菜单与齿轮位置，**不是浏览器概念图，也不是实体机照片**。

![2026-12-11 齿轮对齐版：实际 EFI 在隔离 QEMU/OVMF 中选中工具齿轮，默认 Windows](candidates/gear-align-20261211/evidence/integration-qemu-gear-selected.png)

[同一 EFI 的 Windows 主菜单截图](candidates/gear-align-20261211/evidence/integration-qemu-menu.png) · [F2 诊断页截图](candidates/gear-align-20261211/evidence/integration-qemu-diagnostic.png) · [截图对应运行报告](candidates/gear-align-20261211/evidence/integration-qemu-report.json)

用于确认设计的[齿轮选中图](candidates/gear-align-20261211/design-review/gear-selected_2560x1600.png)和[齿轮侧边图](candidates/gear-align-20261211/design-review/gear-side_2560x1600.png)另由实际 C 合成器与 RAM 模拟 GOP 导出，只进行了无损 PPM→PNG 转换。设计审查图、虚拟机截图和实体屏幕证据各有来源；来源与限制见[预览说明](docs/preview/README.md)。

## 用途与功能

选择器负责**菜单、键盘输入和选择结果**；后续 GRUB、Windows Boot Manager、OpenCore 或 Ubuntu 内核加载链负责真正的系统启动。它适合在已有加载器与恢复方案的外置测试介质上统一选择入口，也方便在不启动真实 OS 的隔离环境中核查菜单行为。

| 功能 | 当前行为 |
| --- | --- |
| 五项主页 | Windows → macOS → Ubuntu → FirPE → 工具齿轮，可双向环绕切换 |
| 工具页 | 选中齿轮按 Enter，进入 Ubuntu 安装入口、安全图形安装入口和 FirPE 三项工具 |
| 本次启动 | 普通 Enter 写入一次性选择，返回 GRUB；保持已保存默认系统 |
| 持久默认 | 主页面选中三套系统之一后按 Ctrl+Enter；写后读回一致才显示保存成功，并留在菜单 |
| 无人操作 | 首屏完成后开始 15 秒倒计时，使用已保存默认系统；无有效默认值时回退 Windows |
| 中文状态 | 显示默认系统、保存结果、工具不可设为默认和组合键支持状态 |
| 屏幕诊断 | 本次部署的是诊断开启版，F2 显示 GOP、显示模式与帧提交信息；诊断页不启动或保存系统 |
| 回退入口 | 主页面 Esc 返回既有 GRUB 文字菜单；工具页 Esc 返回主页 |

本轮生产修正集中在齿轮与底盘中心计算：消除原逻辑纵向偏移及缩放取整产生的横向偏差，保持文字原来的同排位置。11 种缩放下底盘整数中心偏差为 `(0,0)`；运动中的弹性圆环仍有自己的位移。完整技术说明见[当前候选说明](candidates/gear-align-20261211/README.md)。

## 引导链路

```mermaid
flowchart TD
    F["UEFI 固件：既有外置介质入口"] --> G["既有 GRUB 包装层"]
    G --> P["EFI/TribootSnap/Picker.efi"]
    E["同介质 choice.env：默认项与一次性选择"] -->|读取默认项| P
    P -->|Ctrl+Enter 保存默认，留在菜单| E
    P -->|Enter 或超时：写入本次选择后返回| R["GRUB 重新读取环境块并清除一次性选择"]
    E --> R
    R -->|Windows| W["Windows Boot Manager"]
    R -->|macOS| M["OpenCore"]
    R -->|Ubuntu| U["已安装 Ubuntu 内核与 initrd"]
    R -->|安装 / 安全图形 / FirPE| T["既有安装与恢复加载链"]
    P -->|主页 Esc 或错误返回| C["GRUB 文字菜单 / 恢复入口"]
    R -->|未得到有效分发结果| C
```

图示描述现有职责关系，不是可复制到任意机器的安装配置。部署目标的 GRUB 中包含本机文件系统定位、内核及加载器约定；隔离测试将真正的系统分发替换为标记函数。

## 键盘操作

菜单以键盘为操作入口，历史网页预览的鼠标点击和触屏滑动不能套用到此 EFI。

| 按键 | 当前 EFI 行为 |
| --- | --- |
| 左 / 右 | 在主页五项或工具页三项中切换，支持首尾环绕 |
| 下 | 主页直接选中齿轮；不会直接打开工具页 |
| 上 | 主页已选齿轮时返回已保存的默认系统；在其他主页项或工具页不切换项目 |
| Tab | 主页在齿轮与已保存默认系统之间切换；工具页返回主页并选中默认系统 |
| Enter | 主页系统或 FirPE / 工具页项目：请求本次启动；主页齿轮：打开工具页 |
| 左或右 Ctrl + Enter | 仅主页 Windows、macOS、Ubuntu 可保存默认；FirPE、齿轮及工具页项目均不可保存 |
| Esc | 工具页返回主页；主页退出选择器回到 GRUB 文字菜单 |
| F2 | 在本次诊断开启版中进入或退出诊断页；诊断页 Esc 也返回菜单，其余导航、启动和保存键被忽略 |

任意被读到的非空按键都会取消初始倒计时，取消后不会因返回主页而自动重启。Ctrl+Enter 依赖固件 **Simple Text Input Ex** 提供有效 Ctrl 状态；不支持时界面会提示组合键不可用，不能把按下组合键等同于保存成功。具体使用步骤、固件退化行为和例子见[使用说明](docs/zh-CN/使用说明.md)。

## 默认项与当前文件约定

当前路径是 **`EFI/TribootSnap/`**。旧文档中的 `EFI/TribootRing/` 属于 12 月 8 日历史候选，不能作为本版运行路径。

| 介质内路径 | 作用 |
| --- | --- |
| `EFI/TribootSnap/Picker.efi` | 当前图形选择器；12 月 11 日唯一替换的目标 |
| `EFI/TribootSnap/assets.bin` | 与当前程序配套的图像素材，部署时未更改 |
| `EFI/TribootSnap/choice.env` | 已存在的固定 1024 字节 GRUB 环境块，部署时逐字节未变 |
| `boot/grub/grub.cfg` | 包装、分发与文字回退菜单，部署时未更改 |

`triboot_default=windows|macos|ubuntu` 保存以后使用的默认系统；`triboot_choice` 记录本次分发，GRUB 使用前后会重置，防止重复使用旧选择。EFI 只打开**自身映像所在设备上已经存在**的环境块，不搜索其他盘、不创建或调整文件大小。更新会保留其他有效记录，并在写入、Flush、关闭后重新打开读回，匹配才报告成功。环境块有固定头、格式和填充，不能用普通文本编辑器随意另存。

本机制的默认项来自介质文件，不写主板 NVRAM。例：保存 macOS 后临时选 Windows 按 Enter，本次请求 Windows，下次进入仍以 macOS 为默认。当前实体介质的部署记录仍为 Windows；隔离测试中保存 macOS 不代表修改了实体介质。

## 当前状态与证据

| 层次 | 已有结果 | 能支持的结论与边界 |
| --- | --- | --- |
| 原生生产函数与 RAM 渲染 | 6 套检查通过；4 分辨率共 75,665 项渲染断言、3,216 帧，0 失败；11 种缩放中心偏差均为零 | 覆盖函数、几何、合成与模拟 GOP 请求；不是实体面板输出测量 |
| EFI 构建 | 诊断开启 / 关闭两种 x86_64 UEFI 镜像均编译与 PE 结构检查通过 | 当前部署的是诊断开启版；关闭版仅作构建验证 |
| 实际 EFI 隔离启动 | QEMU/OVMF 中完成双向环绕、快速反向、诊断页保持与忽略启动键、默认保存及返回 | 私有 FAT/OVMF；没有暴露宿主磁盘、真实 USB 或网络 |
| GRUB 包装层 | 5/5：保存后退出、一次 Windows、Ubuntu 超时、工具页 FirPE、主页 FirPE | 运行真实包装层；OS/FirPE 分发使用测试桩，未启动真实系统 |
| SanDisk 文件部署 | 指定设备身份及上一版清单匹配；单文件替换、独立无缓冲读回通过 | 保护范围为 `EFI/**`、`boot/**`、`md5sum.txt`；971 个条目 / 833 个文件中只有 Picker 改变 |
| 实体 UEFI / 无闪烁 / 真实 OS | **尚未完成** | 未重启主机；`physicalUEFITest=false`、`vsyncImplemented=false`，不能由上述结果推定通过 |

原始证据按阶段保留，不把早期预览的 `usbWritten=false` 改写为后来的部署结果：

- [预览与原生摘要](candidates/gear-align-20261211/preview-summary.json)：源码、素材、渲染、几何与两种 EFI 哈希。
- [只读证据审计](candidates/gear-align-20261211/evidence/final-audit.json)：源码与测试/构建快照一致性、归档哈希及本机 56 张修前/修后 PNG 的像素往返核对。
- [隔离集成摘要](candidates/gear-align-20261211/integration-summary.json)：同一二进制的 QEMU 与 GRUB 结果、截图和测试脚本哈希；6 个 guest 已停止。
- [部署摘要](candidates/gear-align-20261211/deployment-summary.json)：真实 U 盘写入、独立读回、832 文件保护、Windows 默认及未修改 BCD/NVRAM/启动顺序的记录。
- [捕获纠正记录](candidates/gear-align-20261211/evidence/integration-capture-correction.json)：早期固件启动画面误判已排除，通过截图采用实际菜单连续帧和齿轮图标核对。

当前已部署 EFI 为 **570,880 字节**，SHA-256：

```text
fbd237aa39eba2ea3401924222858a34bc7d9f97262a88634927cd8bebe2e07f
```

部署来源源码记录为 `21be7a4a40a849916aae50c7809aaebb94eaa203`；本轮文档整理以已推送基线 `9465ce3` 为起点。源码提交、归档提交和 EFI 哈希分别标识不同对象，不能互相替代。

## 目录与阅读顺序

```text
README.md                                当前版本、操作速览与证据导航
docs/zh-CN/使用说明.md                    当前 EFI 的操作、状态与恢复说明
docs/zh-CN/开发与验证.md                  源码、依赖、复现条件与验证边界
docs/preview/                            当前截图来源索引与历史网页 / EFI 预览
candidates/gear-align-20261211/           当前齿轮对齐源码、测试和已归档证据
candidates/gop-screen-r3-20261210/        R3 时序 / 末帧修订历史
candidates/gop-screen-20261209/           GOP / R2 修订历史
releases/five-item-picker-20261209/       五项主页生产基线与共用测试来源
triple-boot-prep-20261206/                早期介质、引导、本地化与恢复研究源码
SOURCE_SNAPSHOT.json                      分仓时原始路径与 SHA-256 索引
```

使用者先读[使用说明](docs/zh-CN/使用说明.md)；开发者再读[开发与验证](docs/zh-CN/开发与验证.md)，从当前[生产入口](candidates/gear-align-20261211/src/picker.c)、[环境块实现](candidates/gear-align-20261211/src/choice_env.h)、[构建入口](candidates/gear-align-20261211/build_align.py)与[原生验证入口](candidates/gear-align-20261211/tests/run_native_align.py)了解实际行为。

## 环境依赖与可复现限制

构建使用 **Windows、Python 3、Zig 0.14.1**，目标为 `x86_64-uefi`，产物不依赖 CRT 或普通外部导入。隔离启动还需要配套的 QEMU、OVMF、FAT 镜像辅助代码、GRUB 加载器及经过哈希核对的素材、环境块与配置快照；图像审查脚本部分依赖 Pillow。PowerShell 按本机已验证的 **7.6.9** 显式运行。

**本仓库不是克隆后即可一键安装或完整复现的介质包。** 当前脚本保留原工作站的 Python、编译器、素材、输出与隔离快照绝对路径，部分输入未纳入 Git；本地集成 `stage`、FAT 镜像、OVMF 变量及可重建缓存已按记录清理。不能将旧 `stage` 当作仍在的交付件，也不能直接重放一次性部署事务。需要复现时先在独立开发副本核对输入、路径和哈希，再进行原生检查与文件镜像测试，详见[开发与验证](docs/zh-CN/开发与验证.md)。

## 升级、回退与恢复

当前部署事务仅适用于已审查的本机、指定 SanDisk 和固定版本，成功事务不可重放。本仓库不提供面向任意真实磁盘或内置 ESP 的覆盖命令。后续升级仍应先核对设备身份、已知清单、目标二进制和恢复备份，再以单文件范围审查；未知盘面或环境块变化不能自动纳入新基线。

R3 旧 EFI 与默认环境块备份、设备身份和事务原始记录保留在**本机已忽略的部署目录**，没有随 Git 分发。必要恢复需要这些原始资料；克隆仓库不能替代恢复备份。R3 旧 EFI SHA-256 为 `7e4bb9366079a79a8f52f4e58839b68d33786841147a2add58d4c0411c562532`。恢复前先只读核对当前版本、事务状态与保护清单，再由维护者针对同一设备制定步骤；目标丢失、内容未知或身份不一致时停止自动覆盖。

菜单仍可使用时，工具页 Esc 返回主页，主页 Esc 返回既有 GRUB 文字菜单；这只是回退操作，不代表已验证所有恢复入口或真实 OS。实体验收与恢复记录见[使用说明](docs/zh-CN/使用说明.md)。

## 历史版本与网页预览

| 入口 | 保存内容与当前关系 |
| --- | --- |
| [12 月 11 日齿轮对齐版](candidates/gear-align-20261211/README.md) | 当前已部署版，本页说明对象 |
| [12 月 10 日 R3](candidates/gop-screen-r3-20261210/README.md) | 输入时序、末帧补传和状态区修订；当前版的直接基线与回滚来源 |
| [GOP / R2 历史](candidates/gop-screen-20261209/README.md) | 显示模式、中文工具标签、帧提交等阶段记录 |
| [12 月 9 日五项主页](releases/five-item-picker-20261209/README.md) | 五项轮播生产快照及共用回归工具 |
| [12 月 8 日实际 EFI 候选](triple-boot-prep-20261206/postinstall-2033/usb-ring-ui-20261208-default-candidate/README.md) | 使用旧 TribootRing 路径的历史默认保存候选 |
| [历史预览与来源](docs/preview/README.md) | 12 月 8 日网页「第二版 · 高光吸附」和第一版 EFI 预览；分别注明来源 |
| [历史交互网页](https://usemagpie.ai/a/jqigajnhmzjxh3em) | HTML/SVG/JavaScript 视觉方案，支持点按和滑动；不是当前 EFI，不会启动系统或保存介质默认项 |
| [历史 v2026.12.08 发布区](https://github.com/weiliang12331/triple-boot-picker-tools/releases/tag/v2026.12.08) | 旧附件与校验表，不是本版完整安装包，不能据其标题推定为最新部署版本 |

[分仓来源索引](SOURCE_SNAPSHOT.json)对应原始汇总仓库提交 `0d6fbbcd7dd97fd75306e52fe96c92b1d28b3e6f`。后续候选、中文说明和预览由各自 Git 提交及证据追踪。账号会话、系统镜像、固件变量、测试盘镜像、私有设备身份和完整依赖缓存不作为本项目源码交付；必要本机回滚材料继续保留。本仓库已按用户要求于 2026-12-11 转为公开，仓库内容和历史发布区无需登录即可访问。可通过 GitHub 的 Code → Download ZIP 下载当前分支，或[直接下载源码 ZIP](https://github.com/weiliang12331/triple-boot-picker-tools/archive/refs/heads/main.zip)；访问方式和变更记录见[仓库公开记录](docs/maintenance/20261211-仓库公开记录.md)。
