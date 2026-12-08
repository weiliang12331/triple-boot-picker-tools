# 内置图形菜单修复候选：尚未应用

此包从现有150 GiB Ubuntu分区的实际文件只读生成，当前没有写入Linux系统、BCD、NVRAM、EFI二进制或分区。它用于U盘修正版实际启动验收之后处理内置菜单，不能替代U盘实机结果，也不会修复固件BootOrder回退。

候选修改仅包括：Windows/macOS两项链式启动前把GRUB当前根卷切到共享EFI UUID `48D3-39D7`；正常及recordfail超时均设15秒；保留现有mac风格主题、默认Windows及其他Ubuntu入口。持久来源是`/etc/grub.d/06_triboot`和`/etc/default/grub.d/99-triboot.cfg`，随后生成并校验新的`/boot/grub/grub.cfg`。

目标必须是现有Ubuntu根UUID `bd9d6bb5-d821-4b1b-bd57-11da8e6ea6b6`、PARTUUID `d3029082-0e07-4125-ad27-d8df9e35579a`，共享ESP UUID `48D3-39D7`、PARTUUID `41da0cd0-3d14-4b4a-b951-ad0241214134`。脚本核对挂载身份、三份当前文件摘要、原17项主题和Windows/OpenCore保护文件摘要；内容变化会先停止，不会自动覆盖新配置。

在Windows可执行下列纯包完整性检查；它不应用修改：

```text
python apply-native-root-fix.py --check-package
```

进入上述现有Ubuntu后，普通用户打开此目录，可先检查包，再用本人本地sudo进行原生预检：

```bash
python3 apply-native-root-fix.py --check-package
sudo python3 apply-native-root-fix.py
```

预检不写启动配置。实际应用模式必须已完成U盘实机验证，并由本次任务依据真实反馈建立同目录`USB-PHYSICAL-ACCEPTANCE.json`：对应菜单SHA256须为`e7671a50d1939b44ddad226d24d0dcfd3a150c88e524771c4cb62b4b0a65ee82`，图形菜单可见、15秒倒计时、Windows和OpenCore入口实机通过。当前该文件尚不存在；不要用虚构结果创建它。

完成上述真实验收后，才可使用：

```bash
sudo python3 apply-native-root-fix.py --apply
```

应用时先锁定同一修复任务，再将三项原文件及权限备份到新的`/var/backups/triboot-root-context-20261207-*`目录。先生成候选并通过`grub-script-check`和入口/主题/超时核验，随后原子发布新生成菜单。异常会只针对本次仍匹配候选摘要的文件尝试回退，并保留逐项回执；遇到并发变化不会覆盖未知内容。

启动源和备份回执提交成功后，尝试原子创建`/var/lib/dsh-triboot-native-root-repair-20261207.json`；附加标记或终端输出失败不回退已成功提交的配置，备份目录中的回执仍为主要依据。禁止盲目重跑。本包不调用`efibootmgr`、`bcdedit`、`bcdboot`、`grub-install`、迁移脚本或重启。生成和读回通过只说明配置处理成功，仍须后续真实启动验收；固件优先顺序持久性、桌面、显示、输入、网络、应用窗口和本人账户/模型调用仍需分别验证。账户凭据只在本机输入，不发送聊天。
