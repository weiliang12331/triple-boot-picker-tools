# AI 接手指南：三系统图形引导工具

## 项目本质与目标
包含 x86_64 UEFI 图形选择器、Windows/macOS/Ubuntu 引导准备工具、候选源码与隔离验证证据。

## 技术栈、环境与硬性红线
C、Python、PowerShell、UEFI GOP、OpenCore/GRUB/QEMU。禁止直接改写主机 ESP；先读 `docs/zh-CN/` 部署边界。隔离截图不能冒充实体屏验收。

## 目录与关键文件
`candidates/` 保存候选与测试；`docs/` 为使用/开发说明；`releases/` 为历史候选；`SOURCE_SNAPSHOT.json` 记录来源。

## 常用检查命令
```sh
git status --short
rg --files candidates docs
```
具体构建命令依候选版本而异，必须先查其 README 与测试入口；不要运行全部历史部署脚本。

## 当前进度
README 记录历史候选部署及隔离验证；未证明实体 UEFI 无闪烁或三系统均可启动。处理新问题先确定目标版本。

## 协作修改与提交
只改目标候选和对应断言；运行该候选全部测试并保留报告、哈希。未经明确授权不得部署到实体 ESP/U 盘。提交信息用简体中文。
