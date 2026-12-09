# 三系统引导与图形菜单工具

> **2026-12-10：** [G1 屏幕诊断候选](candidates/gop-screen-20261209/README.md)已完成构建、原生回归、EFI 诊断页和 GRUB 五项隔离验证，已写入授权 SanDisk 并通过无缓冲读回及读回副本五项 GRUB 验证。保留平滑轮播与 Ctrl+Enter，增加 F2 取证页和旧程序回滚备份；尚未实现垂直同步，也未确认实机闪动消失。源码、部署摘要和交付证据收集脚本位于该候选目录。

> **2026-12-09 更新：** [五项轮播 EFI 生产源码与验证记录](releases/five-item-picker-20261209/README.md)已加入。Windows / macOS / Ubuntu / FirPE / 齿轮同属主轮播，已更新授权 SanDisk 并完成绕缓存读回及隔离启动验证。下文第二版浏览器预览和旧候选说明为历史记录；实体屏幕效果与真实 OS 启动尚需实机确认。

面向 **Windows、macOS（OpenCore）和已安装 Ubuntu** 的三系统引导与图形菜单项目，同时保存介质检查、本地化、隔离测试及恢复辅助源码。当前首页主预览采用 **第二版 · 高光吸附**：保持图标居中轮转，高光圈轻微迎接、回弹，再贴合落位，支持点按、左右切换和触屏滑动。

第二版目前是 HTML/SVG/JavaScript 交互效果预览，**尚未写入 EFI 或真实 U 盘**。仓库另有 Ctrl+Enter 持久默认项的实际 EFI 候选及测试记录；其文件名中的 `v2-final` 是该候选内部修订名，不能等同于这里的“第二版 · 高光吸附”。

## 界面预览：第二版 · 高光吸附

下图从原第二版交互页面导出，页面中明确选中“第二版 · 高光吸附”。它是浏览器效果预览截图，不是固件或实体机画面。

![第二版高光吸附：原交互页面截图](docs/preview/v2/v2-desktop-page.png)

![第二版高光圈迎接、回弹与贴合动效](docs/preview/v2/v2-highlight-motion.webp)

[打开原第二版交互预览](https://usemagpie.ai/a/jqigajnhmzjxh3em) · [查看第二版原页面源码](docs/preview/v2/index.html) · [第二版来源与录制说明](docs/preview/README.md)

第二版可点击系统图标、使用左右键/按钮切换，也支持左右滑动。动画取自原页面在浏览器中的录制采样，按固定时长重编码作演示，不用于推断 EFI 或物理显示帧率。

<details>
<summary>第一版 EFI 候选的实际截图与采样（历史保留）</summary>

![第一版 EFI 候选：macOS 已设为默认](docs/preview/saved-default.png)

[第一版实际 EFI 采样动画](docs/preview/candidate-carousel.webp) · [中文保存状态图](docs/preview/saved-default-status.png) · [原始证据](docs/preview/evidence.json)

这些文件逐字节保留自 `TriBoot-CtrlEnter-20261208-v2-final.zip`，对应的是第一版实际 EFI 候选。该候选未完成实体机三系统启动验收，其隔离测试结果不适用于第二版高光吸附预览。

</details>

## 现有 EFI 候选的功能与使用

以下保存默认项、构建及测试章节描述现有 EFI 候选。第二版交互预览只演示视觉和选择操作，不会实际启动系统或保存固件默认项。

## 项目能做什么

| 能力 | 具体行为 | 生效条件 |
| --- | --- | --- |
| 三系统选择 | 主页面轮转 Windows、macOS、Ubuntu，中心卡片高亮 | 已有 UEFI/GRUB 和对应系统加载链 |
| 单次选择 | Enter 写入 `triboot_choice`，返回 GRUB 进行分发 | 既有环境块可写、GRUB 配置匹配 |
| 持久默认 | Ctrl+Enter 写入 `triboot_default`，提示成功后停留菜单 | 固件支持 Simple Text Input Ex，写后读回成功 |
| 无人操作启动 | 首次焦点及 15 秒倒计时使用已保存默认项，无有效项时回退 Windows | 没有键盘操作取消倒计时 |
| 工具页 | 提供安装器、安全图形安装器、FirPE 等既有入口 | 相应工具和配置已存在于目标介质 |
| 中文状态 | 显示默认系统、已保存、保存失败、组合键不可用等状态 | 配套的字模/资源与 EFI 一致 |
| 故障处理研究 | 保存原生函数故障用例、环境块异常和 GRUB 包装层检查 | 在独立文件镜像中运行测试 |

选择器本身负责界面和环境值，**真正的系统加载由后续 GRUB/OpenCore/Windows Boot Manager 等链路完成**。测试使用系统分发标记替代真实 OS 加载，因此不能据菜单可见就判断三套系统都能启动。

## 键盘怎么用

| 按键 | 主页面效果 |
| --- | --- |
| 左 / 右 | 切换系统卡片；任意有效按键会取消无人操作倒计时 |
| Enter | 只启动本次选中系统，保留已保存的默认系统 |
| 左或右 Ctrl + Enter | 保存当前系统为以后默认项；成功后留在菜单 |
| 下 / Tab | 将焦点移到齿轮等工具入口；具体焦点行为见生产 C 源码 |
| 上 / Tab | 从工具入口返回系统焦点 |
| Esc | 从工具页返回主页面；在主页面退出选择器回到 GRUB 文字菜单 |

工具页的安装器、安全图形安装器、FirPE 和齿轮不能设为持久默认项。返回主页面时重新选中保存的默认系统。固件没有 Simple Text Input Ex 时会提示“当前固件不支持组合键”，普通导航和 Enter 仍可用。

例如：原默认 Windows → 左右键选 macOS → Ctrl+Enter → 出现“已设为默认 · macOS”，仍停留菜单 → 再临时选 Windows 按 Enter，本次启动 Windows，下次进入菜单仍默认 macOS。保存失败时只按界面提示处理，不能把按下组合键等同于已写入。

## 下载哪一份

[打开本项目 Releases 发布区](https://github.com/weiliang12331/triple-boot-picker-tools/releases/tag/v2026.12.08)。附件名称与用途如下：

| 附件 | 内容与用途 |
| --- | --- |
| `TriBoot-CtrlEnter-20261208-v2-final.zip` | 第一版实际 EFI 候选的内部 v2-final 修订；包含 stage、源码、报告，保留原哈希，不含第二版高光吸附实现 |
| `triple-boot-picker-tools-v2026.12.08-final.zip` | 多阶段完整源码合集，新增本中文说明与首页预览；适合阅读历史、审查和继续开发 |
| `Project-Guide.zh-CN.md` | 可单独下载的本项目中文使用说明 |
| `TriBoot-Preview.png` | 第二版“高光吸附”交互页面截图，可单独下载 |
| `TriBoot-Motion.webp` | 第二版网页高光吸附录制演示，不是 EFI 实测动画 |
| `TriBoot-V2-Preview.zip` | 第二版原页面源码、截图、动效和来源记录；与 EFI 候选包分开 |
| `SHA256SUMS.txt` | 以上附件的 SHA-256 清单 |

GitHub 自动生成的 “Source code” 是标签处的源码快照，不能代替上面人工整理的候选 ZIP。第二版网页预览及新增说明包含在完整源码 ZIP 和独立预览 ZIP 内；原 EFI 候选程序及原候选 ZIP 不变。

下载后可在 PowerShell 核对单个附件：

```powershell
Get-FileHash '.\TriBoot-CtrlEnter-20261208-v2-final.zip' -Algorithm SHA256
```

原候选 ZIP 的 SHA-256：

```text
39645e6b52e7c5e2e2d0dc80eb326e722dfbb3391538c1e9bdd9fee3124e2b51
```

Linux 在下载目录执行 `sha256sum -c SHA256SUMS.txt`；应同时下载校验表所列全部附件，或者只对自己下载的附件比对对应行。检查通过只说明文件完整，不会安装系统或更改启动项。

## 仓库结构与阅读顺序

```text
README.md                         详细中文说明与预览入口
docs/preview/                     第二版网页预览（v2/）及第一版EFI历史证据
SOURCE_SNAPSHOT.json              分仓时的原路径与 SHA-256
finish_graphical_boot.py          历史图形菜单收尾脚本
localize_boot_menu_zh.py           历史中文菜单与图像生成辅助
triple-boot-prep-20261206/
  agent-efi/                      EFI、硬件配置与来源交叉检查
  agent-ubuntu/                   Ubuntu 引导、介质、签名核查
  continuation-1850/              继续核查和辅助软件准备源码
  postinstall-2033/               多阶段选择器、恢复与隔离测试
```

推荐从候选目录的[说明](triple-boot-prep-20261206/postinstall-2033/usb-ring-ui-20261208-default-candidate/README.md)开始，再读 [src/picker.c](triple-boot-prep-20261206/postinstall-2033/usb-ring-ui-20261208-default-candidate/src/picker.c)、[环境块实现](triple-boot-prep-20261206/postinstall-2033/usb-ring-ui-20261208-default-candidate/src/choice_env.h)、[构建入口](triple-boot-prep-20261206/postinstall-2033/usb-ring-ui-20261208-default-candidate/build.py)和 [QEMU 测试说明](triple-boot-prep-20261206/postinstall-2033/usb-ring-ui-20261208-default-candidate/tests/README.md)。

各阶段均在 `triple-boot-prep-20261206/postinstall-2033/`，用途不同：

| 阶段目录 | 用途与关系 |
| --- | --- |
| `usb-motion-ui-20261207` | 早期动画选择器、工具链路径和输入/分发检查来源 |
| `usb-liquid-ui-20261207` | 液态视觉方案及本地验证工具 |
| `usb-ring-ui-20261207` | 原 Ring 方案；有自己的历史 USB 写入记录 |
| `usb-ring-orbit-preview-20261208` | 轨道效果独立候选，不能替代本发布候选 |
| `usb-ring-ui-20261208-default-candidate` | 本次重点：中文状态、360 ms 动效、Ctrl+Enter 持久默认 |

保留层级是为了追踪历史相对路径。历史目录的“已写入”只描述当时版本，不能转用到本页展示的未部署候选上。

## 默认项保存在哪里

程序只打开 **同一 EFI 映像设备上已经存在**的 `EFI/TribootRing/choice.env`，不搜索其他磁盘、不创建文件、不调整文件大小。该文件是固定 **1024 字节 GRUB 环境块**，不能用普通文本编辑器随意另存。

- `triboot_default=windows|macos|ubuntu`：以后默认系统。
- `triboot_choice`：本次分发值。GRUB 使用前后重置，防止复用上次选择。
- 更新保留其他有效环境记录；写入、Flush、关闭后重新读取比较，确认一致才报告保存成功。
- 兼容旧式只有 `triboot_choice` 的合法环境块；畸形、错误尺寸或只读文件会被相应用例检查。

本机制不把默认项写入主板 NVRAM；其持久性来自目标介质中的环境块。因此换 U 盘、换文件、恢复旧备份都会影响默认值。`choice.env`、EFI 程序与 GRUB 包装配置需要作为一组审查。

## 阅读源码、重建和隔离测试

开发依赖包括 **Windows、Python 3、Zig 0.14.1（x86_64 UEFI）**；图像资源脚本还需要 Pillow、字体和原资源输入。QEMU 验证需要匹配的 QEMU/OVMF 和受审查的 FAT 镜像辅助代码。源码合集不包含这些工具安装器、完整依赖缓存或系统镜像；历史源码快照保留少量生成的 Zig 缓存源码文件。

构建入口使用 `-target x86_64-uefi -std=c11 -O2 -Wall -Wextra -Werror`，输出无 CRT、无外部导入的 EFI 应用，并检查 PE 架构和子系统。输出是候选 `build/Picker.efi`、stage 以及构建报告，不是整盘镜像。

**`build.py` 和部分原生/历史辅助脚本绑定原工作区绝对路径**；`tests/candidate_qemu.py` 则从自身位置按相对目录查找 stage、QEMU/OVMF 和 FAT 辅助模块。克隆后直接执行 `python build.py` 会因根目录检查失败退出；需要先审查 `EXPECTED_ROOT`、`TOOLCHAIN` 及所用测试的路径和依赖，准备缺失输入后在隔离开发副本中适配。不能只改一个盘符就推断所有运行条件已满足。`apply-picker-default.py` 等属于一次性历史源码变换，也不是安装器，不应在成品源码上反复运行。

在路径和依赖已由开发者核对的隔离副本中，测试入口示例如下（在候选目录执行）：

```powershell
python -B .\tests\candidate_qemu.py --case ctrl-enter --choice macos --ctrl right
python -B .\tests\candidate_qemu.py --case plain-enter --choice macos
python -B .\tests\candidate_qemu.py --case reboot-timeout --choice macos
python -B .\tests\candidate_qemu.py --case malformed
python -B .\tests\candidate_qemu.py --case readonly
```

测试为每个 guest 创建可丢弃的 FAT32 文件镜像和独立 OVMF 变量文件，并写入报告、环境块读回和截图。不要把真实磁盘、USB、主机 ESP 或网络设备接入此测试来“复现”隔离用例。完整测试参数及依赖见候选测试说明；失败用例保留证据，先看报告中的版本和断言再判断。

## 已有验证覆盖到哪一层

下表是与中文 v2-final 对应的历史证据摘要；此次文档更新只做来源、内容和哈希核对，没有重新启动虚拟机或实体机。

| 层级 | 历史结果 | 能说明什么 |
| --- | --- | --- |
| 生产 C 原生函数 | 49 项行为与故障用例通过 | 环境块解析、输入、写入失败与状态处理等函数行为 |
| 动画原生专项 | 22 项、2,381,384 次检查 | 细步单调、反向、周期环绕、末帧脏区、中文字模等逻辑 |
| 直接 EFI 隔离运行 | 13/13 用例通过 | QEMU 中组合键保存、普通 Enter、重启默认、工具拒绝、异常输入等 |
| 实际 GRUB 包装层 | 3/3 用例通过 | 环境值传递、一次启动与持久默认分离、超时路径；OS 分发仍为替身 |
| 动效采样 | 296 次捕获、约 4.123 秒 | 有真实连续像素状态，不能据此推导物理显示 FPS |
| 实机 USB / 三系统启动 | 未完成 | 不宣称实体机加载、键盘兼容、磁盘识别和系统稳定性通过 |

[预览来源证据](docs/preview/evidence.json)保留旧版本失败尝试的索引；这些历史失败和最终通过报告分开记录，不能跨二进制版本合并统计。

## 常见问题与后续验收

| 现象 | 应先检查什么 |
| --- | --- |
| 只有源码，没有可直接启动的镜像 | 下载原候选 ZIP；stage 仍依赖既有 GRUB、主题和各系统加载器，不是完整介质 |
| 按 Ctrl+Enter 没有保存 | 确认焦点是主页面系统、固件有 Input Ex、环境块存在且可写，并看中文状态 |
| 普通 Enter 后默认项没变 | 这是预期行为；Enter 只决定本次启动 |
| 下次仍回到 Windows | 查看默认项是否保存、环境块是否被恢复或损坏、GRUB 与 EFI 是否为配套版本 |
| 动效与录制帧率不一致 | 固件 GOP、分辨率和采样都会影响观察；预览没有测量真实硬件帧率 |
| 构建提示路径不允许 | 原脚本锁定原 Windows 目录，先做开发路径适配和依赖审查 |
| 图形菜单能显示但系统进不去 | 分别检查 GRUB 分发、Windows Boot Manager、OpenCore 或 Ubuntu 加载链；界面成功不等于系统成功 |

实体机下一步应在可恢复的外置测试介质上逐项验收：图形显示、左右 Ctrl、保存读回、重启默认、普通 Enter、Esc 回退和每套系统的真实加载。此前先备份原有 EFI/GRUB/环境块，并保留原固件启动入口；本仓库文档不提供直接覆盖内置 ESP 的一键步骤。

## 保存范围与版本追踪

本仓库由私有汇总仓库已核对的提交 `0d6fbbcd7dd97fd75306e52fe96c92b1d28b3e6f` 拆分。[SOURCE_SNAPSHOT.json](SOURCE_SNAPSHOT.json)描述分仓时的原路径与哈希；后来新增的中文文档和预览由独立 Git 提交及预览来源记录追踪，不把它们冒充为原快照文件。

账号、真实会话、系统镜像、固件变量文件、测试盘镜像、个人资料和完整依赖缓存不在本仓库；历史快照保留少量生成的 Zig 缓存源码文件。部分历史脚本能写引导或磁盘，且包含原设备标识；运行前必须读清目标与恢复逻辑。本次文档与预览整理没有执行这些维护脚本，也没有修改真实启动配置。

仓库和发布区保持 Private，需在浏览器登录 `weiliang12331` 访问；其他登录状态可能看到 404。
