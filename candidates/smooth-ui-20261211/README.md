# 紧凑刷新与四图标候选｜2026-12-11

本候选基于 `gear-align-20261211`，用于审阅菜单切换、倒计时与新图标。旧候选的源码、素材、截图及部署证据均保留。本阶段只生成本地文件和隔离测试盘，**未写实体 U 盘，未更改内置磁盘、ESP、BCD、主机 NVRAM 或启动顺序**。这是待用户审阅的候选；已部署版本仍为旧齿轮对齐版。

## 变化与使用

- 动画改为 **240ms cubic ease-out**，仍先采样旧曲线再响应快速反向。侧项亮度从 80 改为 **128**；弹性圆环保留轻微变形，方向牵引幅度从 24 降到 6，取消 `Snap.Gain` 驱动的第二次发光合成。
- 每帧使用前次已呈现与当前图块正文、标签和圆环的紧凑边界。矩形精确求并且互不重叠，远处的状态与倒计时区域分别提交；所有区域在 RAM 中完成合成后才开始输出。
- 对标准 BGRX 线性 framebuffer，复核当前模式、格式、stride、容量、地址与整数边界，按行将最终 RAM 像素写入显存。其他格式或元数据不合要求时回退标准 GOP Blt。没有实现垂直同步；写入方式不能证明实体面板无闪烁。
- 倒计时由[生成器](generate_ui_masks.py)重新绘制为 24px 原始字号，数字与“秒后自动启动”统一 32px 原始画布、baseline 25，数字单元宽 16px，固定预留两个数字单元。2560×1600 时保持 24px 字号；其他模式随逻辑画布缩放。数字与后缀使用同一低调灰色和相同 Y。
- [四张原始 PNG](artwork/)直接替换素材 id13–16；删除运行时齿轮底盘与位移加工，继续使用共同的标签排齐。id1、2、3、10、11、12 逐字节保留，整个 `TBUI0001` 十记录表、384×448 图块尺寸和偏移不变。

按键沿用原版：左右轮播；下选齿轮，上返回默认系统；主页 Tab 在齿轮与默认系统间切换，工具页 Tab 返回主页；Enter 本次启动或打开工具页；左右 Ctrl+Enter 仅保存三套系统的默认项；工具页 Esc 回主页，主页 Esc 回 GRUB；诊断开启版 F2 查看/退出诊断页。任意有效键取消初始 15 秒倒计时。固定 1024 字节环境块验证、单次写入、Flush、关闭后重开读回与 GRUB 协议保持原实现。

```mermaid
flowchart LR
  K[按键或计时] --> M[按实际时间采样240ms曲线]
  M --> D[前次已呈现与当前视觉边界求并]
  D --> R[全部脏区先在RAM完成合成]
  R --> V{当前BGRX线性显存通过检查}
  V -->|是| F[逐行复制最终像素]
  V -->|否| B[GOP Blt逐矩形上传]
  F --> P[成功后保存视觉边界与统计]
  B --> P
```

## 目录与依赖

| 路径 | 用途 |
| --- | --- |
| [src](src/) | Freestanding x86_64 UEFI C；包括重新生成的中文字模 |
| [artwork](artwork/) | 用户四张原始 PNG，保持输入哈希 |
| [artifacts](artifacts/) | 两种 EFI 与新素材包，均供审阅；不是通用安装介质 |
| [generate_ui_masks.py](generate_ui_masks.py) | 字模重建、RLE 往返与只读核验 |
| [pack_assets.py](pack_assets.py) | 十记录素材打包与保留区域核验 |
| [assets-report.json](assets-report.json) | 全部素材记录、输入及输出哈希 |
| [design-review](design-review/) | 字模审阅与原生 C 合成器导出预览 |
| [tests](tests/) | 原生几何/渲染、直写与回退、QEMU/GRUB 隔离测试 |

本机使用 Windows、PowerShell 7.6.9、Python 3.12.14、Pillow 12.3.0、Zig 0.14.1；EFI 目标为 `x86_64-uefi`，开启 `-Wall -Wextra -Werror`，无 CRT/普通或延迟外部导入。字模重建需要哈希匹配的微软雅黑字体，不随仓库分发。完整测试还依赖本机已审阅的 FAT 帮助脚本、QEMU/OVMF 与本地 GRUB 加载器快照，详见项目[开发与验证](../../docs/zh-CN/开发与验证.md)。这些依赖路径仍按原工作站约定，克隆后需调整，不是跨机器一键安装器。

## 复核步骤

先在 PowerShell 7 中使用本机 Python；两项 `--check` 只在内存重建核对，正常运行会重新生成对应候选成品。

```powershell
$py = 'C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
& $py -B -X utf8 candidates/smooth-ui-20261211/generate_ui_masks.py --check
& $py -B -X utf8 candidates/smooth-ui-20261211/pack_assets.py --check
& $py -B -X utf8 candidates/smooth-ui-20261211/build_align.py
& $py -B -X utf8 candidates/smooth-ui-20261211/tests/run_native_align.py
& $py -B -X utf8 candidates/smooth-ui-20261211/tests/run_isolated.py
```

构建和原生测试将输入快照到独立 ASCII 输出目录，冻结源码/编译命令/日志/哈希。QEMU 仅附加新建私有 FAT 文件与私有 OVMF 变量副本，禁用网络，不附加宿主磁盘或物理 USB。GRUB 测试需候选目录下准备经审阅的 `stage` 及预期 EFI 哈希；它保持真实包装层，把系统分派函数换成测试标记。

## 验证边界与恢复

原生像素 oracle 检查实际 C 合成器和上传覆盖；QEMU 截图展示实际 EFI 的模拟 framebuffer。两者都不等于实体机屏幕照片。时间为软件绘制和提交耗时，像素数为软件实际提交面积；没有测量扫描线、面板刷新率或实体显存吞吐。

## 2026-12-25 本机复核

- `generate_ui_masks.py --check` 与 `pack_assets.py --check` 通过。
- 诊断开启和关闭两种 UEFI 镜像均重新构建通过。
- 原生检查通过。屏幕、默认值、运动、framebuffer、合成、过渡及布局检查均无失败，截图矩阵为 4 种分辨率 × 10 个状态，共 40 张。
- 修正了运动测试的反向目标断言、渲染等价性测试的轮播 surface 初始化、framebuffer 测试宽高宏冲突，以及截图矩阵旧计数。
- QEMU/OVMF 测试未重跑。当前主机没有该测试所需的 OVMF_CODE 文件，旧测试工具路径也已不存在。

本次没有把 Smooth 写入实体介质。历史部署回执对应的 SanDisk 现已是 macOS/OpenCore 安装盘，分区身份与历史记录不同，且没有仓库配置要求的 GRUB 启动目录。历史读回仅含四个菜单更新文件，不含可恢复的完整启动链。仓库既有单文件部署程序会因设备身份不符而拒绝写入。为保持现有 macOS 启动介质不被覆盖，本次未改写它的 EFI、分区、BCD、NVRAM 或启动顺序，也未重启。

需要恢复符合仓库示意图的安装时，目标介质需具备既有 GRUB 包装层和对应三系统分发路径。安装时只替换 `EFI/TribootSnap/Picker.efi`，并按仓库部署程序核验设备身份、受保护清单和无缓冲读回。当前主机的实体 UEFI 画面与无闪烁效果仍未验收。

常见问题：关闭诊断版没有 F2 页面；Ctrl+Enter 依赖固件 Simple Text Input Ex；VM 的直写耗时不代表实体 VRAM，曲线缩短也不能直接换算为 FPS；未提供的本机 GRUB/字体/加载器应先满足依赖，不能从未知磁盘补取。
