# 机械革命 耀世 16 Ultra (Core Ultra 7 255HX + RTX 5060 + AX211) · macOS 26 Tahoe 定制 EFI

- **生成引擎**：NullMoth `1401 v3.2.0` + `OpenCore 1.0.9`（已通过同版本官方 `ocvalidate` 与 1401 结构不变量零报错校验）
- **显卡方案**：`NullMoth v3.2`（适配 RTX 5060 Laptop `10DE:2D19` 独显直连 eDP，已注入 `acpi-wake-type=1`、`nvfb=1 nvaccel=1 nvrmacpibl=1 nvfbhidpi=1 gfxrst=4`；核显 `8086:7D67` 已 `disable-gpu` 屏蔽）
- **无线与隔空投送方案**：`ForbiddenItlwm v0.7.0-beta.2 (Tahoe)` + `BTLEAdvFixup v0.9.11 (Tahoe)` + `BlueToolFixup v2.7.3` + `IntelBluetoothFirmware v2.5.0`
  - 已严格按官方加载顺序配置：`Lilu` → `IntelBluetoothFirmware` → `BlueToolFixup` → `BTLEAdvFixup` → `ForbiddenItlwm`
  - 已移除冲突的 `IntelBTPatcher.kext`、`AirportItlwm.kext` 与 `itlwm.kext`
  - 已开启双向 AirDrop（隔空投送）、接力（Handoff）、通用剪贴板、即时热点（`-btleadv -btleadvnodupfilter -btleadvlocalkeys -btleadvirklist`）、合盖唤醒快连（`-itlwmlidwake`）与 Wi-Fi 6（`itlwm_he=1`）
- **SMBIOS 机型与三码**：`MacBookPro16,2`（已沿用你当前 `H:` 分区正在使用的序列号/MLB/UUID/ROM，切换引导不掉 Apple ID / iCloud）

## 使用与验证步骤

1. **推荐先用 U 盘测试引导**：将压缩包内的 `EFI` 文件夹复制到 FAT32 格式 U 盘根目录，开机按启动菜单选 U 盘进入 macOS 26 Tahoe（不动内置 `H:` 盘原 EFI，确认稳妥后再覆盖）。
2. **macOS 版本说明**：
   - `ForbiddenItlwm 0.7.0-beta.2 (Tahoe)` 仅在 **macOS 26 Tahoe（Darwin 25.x）** 加载（`MinKernel=25.0.0`, `MaxKernel=25.99.99`）。
   - 官方已核验支持双向 AirDrop 的 Tahoe 版本：**26.7 (`25G229`)、26.7.1 (`25G241`)、26.7.2 (`25G330`/`25G332`)、26.7.3 (`25G342`)、26.7.4 Beta (`25G422`)**（其他小版本自动降级为纯原生 Wi-Fi）。
   - 如曾使用过 OCLP 无线根补丁，需先 Revert 根补丁。
3. **进系统后一键检查 AirDrop 状态**：
   直接在 macOS 系统设置连接 5GHz Wi-Fi（无需 HeliPort），约 1 分钟后在终端执行：
   ```bash
   ioreg -l -w0 | grep -E '"ItlwmAWDL(InterfaceBuild|BuildCheck)"|"ITLAWDLCoex(Added|Channel|CountryLearned)"'
   ```
   出现 `forbidden-0.7.0-beta.2`、`BuildCheck = verified`、`Added = Yes` 即代表双向隔空投送就绪。
4. **显卡与声卡驱动提示**：建议在 macOS 26 中升级安装本机已备好的 `D:\刷机\黑苹果\1401-3.2.0\1401\NullMoth\nullmoth-nvidia-3.2.tar.gz`（自带 RTX 50 系 Metal 加速与 macOS 26 专用 `NMXAudio.kext` 声卡驱动）。
5. **OTA 更新提示**：日后增量更新 macOS 系统前，先临时移除 `boot-args` 中的 `-btleadv*` 参数启动一次完成更新，更新后再恢复。
