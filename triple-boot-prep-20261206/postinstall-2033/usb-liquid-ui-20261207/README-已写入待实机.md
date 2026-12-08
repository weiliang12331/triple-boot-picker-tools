# U盘深色液态玻璃版：已写入读回，待实机验收

写入完成 2026-12-07T20:46:14.891816+08:00；外部刷盘后的只读验证 2026-12-07T20:48:38.725974+08:00；证据发布 2026-12-07T20:50:12.316395+08:00。
菜单 SHA256 `9a58c352e396522b5df3b3a507e6d781c39f58b9f841a0bdec0f40b7f64401c8`；生产 Picker SHA256 `8ac4ff3f66bbddc499ed3b51ba314b9f01babd6a34c9ce0471f396b811245079`。

用户已确认带系统 logo 的深色液态玻璃确认稿，并明确授权按稿制作。确认图是设计渲染，不能冒充固件截图。`artwork-approved-staging.json` 将确认图和实际发布资产绑定；旧 `artwork-staging.json` 与 initial-artwork 是已拒绝的初稿历史，未列为本版发布素材证据。确认图旧 render-review-v2 中 awaiting 状态是当时记录，后续授权见 approved-artwork 记录。

通过范围：validation-summary 中列明的同一四文件发布测试及其 SHA256 证据；生产 EFI、模拟输出模式与缩放、键盘/救援/15秒倒计时、GRUB 返回分派、Esc 和资源/环境异常回退。附加性能测试若存在，只按报告所列模拟环境与测量口径解释。集成测试的系统入口使用记录端点，没有实际启动操作系统。

四个发布文件已写入并定向刷盘读回；原948条清单只改 grub.cfg 唯一一行，没有重新全读6GB安装内容。旧 Motion 的 Picker/assets 与完整目录保留，旧运行态 choice.env 原样在工作区和 USB 双备份；合法运行态变化不要求等于旧 release 的 none 摘要。四代旧备份、两代主题、20个模块及受保护 EFI 已按本版 receipt/postflush 核对。活动 BCD 只检查存在，没有直接摘要验收。

物理 UEFI 显示比例、动画流畅度、实际 FPS/掉帧、屏幕15秒和 Windows/Ubuntu/OpenCore/macOS实际启动均未验收。用户报告旧 Motion 黑块消失只是历史反馈，不能作为新 Liquid 通过证据。没有通过模拟器帧推断物理240Hz或无掉帧；physicalUEFITest=false，physicalHardwareFPSMeasured=false，actualOSBootTested=false，wholeAcceptance=false。

后续由现场从固件一次性菜单选择 UEFI SanDisk/USB，观察连续按键、快速反向与救援进入/返回；单独观察无操作15秒默认 Windows，再分别验证已有 Ubuntu 和 macOS。文件读回和回到 Windows 都不证明经过本版菜单。没有改分区、内置 EFI、BCD、NVRAM 或自动重启。

publication-manifest.json 逐项记录来源路径、复制字节数、摘要和用途。设计素材、源码、workspace故障测试与运行证据按用途标记；不把确认图或workspace测试当物理通过。未复制编译器、QEMU运行时或 FAT 大镜像。

部署与发布均 doNotReplay。发生中断先检查本次 receipt 和已落盘文件，不自动恢复、不重放。整个三系统现场验收目标仍待完成。
