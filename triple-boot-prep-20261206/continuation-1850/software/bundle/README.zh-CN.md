# Ubuntu 三件套：Magpie、官方 Codex CLI、DSH Web

准备日期：2026-12-06。适用 **Ubuntu 26.04 标准桌面 amd64/x86_64**，使用普通桌面用户。Windows 侧已完成下载、厂商/registry摘要校验、Linux ELF和归档内容核查、严格隔离的离线依赖重建；**尚未在 Ubuntu 原生安装或打开软件窗口**。

## 最快使用

完整复制本目录的三个 `.sh` 入口、`三件套清单.sha256` 和整个 `三件套离线安装包`；也可以只复制单文件 `Ubuntu三件套离线安装包-20261206.tar`，在 Ubuntu 解包后进入其目录。不能只拿一个sh。

在 Ubuntu 文件管理器打开所在目录，右键“在终端中打开”，运行：

```bash
bash 检查三件套.sh
bash 一键安装三件套.sh
```

第二条默认安装 Magpie + **独立官方 Codex CLI 0.174.0** + DSH Web。默认全程离线，不会因为缺包偷偷联网。无需 sudo 整个入口。用户级文件放在 `~/.local/share/ubuntu-ai-kit/releases/日期-编号/`，生成应用菜单入口，不覆盖系统 Node/npm、不改 Windows 软件、不碰分区、EFI/BCD，不重启。

安装后启动三个软件：

```bash
bash 启动三件套.sh
```

Codex CLI和DSH各开一个终端，Magpie开GUI。DSH只监听127.0.0.1，随机空闲端口，并尝试打开浏览器；地址以终端实际打印为准。关闭DSH终端会停止该实例。软件账户、API和模型在Ubuntu里配置，本包没有迁移Windows认证信息。

## 现场检查与缺系统库处理

```bash
# 真实加载原生模块、执行 Codex --version；实际启动临时DSH并请求HTTP首页，随后停止临时进程
bash 一键安装三件套.sh --diagnose --web-smoke

# 若刚才安装部分失败，诊断最近一次尝试（仍继续检查其他软件）
bash 一键安装三件套.sh --diagnose --last-attempt --web-smoke

# 只有明确选择此项才允许sudo APT联网补系统依赖；DSH pnpm仍强制offline
bash 一键安装三件套.sh --online-fallback
```

一项失败会保留日志并继续其余项目；总体有失败时返回非零。失败重试不会把旧的完整成功版本设为失败版本；最近尝试由`last-attempt.json`记录。只有通过检查的项目发布应用菜单。日志在每次安装目录的`logs/`，逐项结果在`installation-result.json`。

**系统依赖的准确边界**：Node的`libatomic1/libstdc++6/libgcc-s1/libc6`，Magpie的GTK3、WebKitGTK4.1、libsoup3、GLib、Wayland、X11等，在本次目标Ubuntu标准安装镜像的manifest中都有对应包；已随包保存证据。这是依赖已安装的标准Ubuntu桌面的应用离线包，不是自带整个Linux根文件系统。Windows未执行APT完整依赖闭包解算，因此不保证任意裁剪/不同版本Ubuntu在断网时补齐系统库。`--check`会实际调用本机dpkg查询和`apt-get -s --no-download --no-remove`，安装会实际`ldd`；若缺库且本机APT缓存没有，默认明确报缺，不宣称可断网修复。可选`--online-fallback`从Ubuntu自己的APT源补齐；不会下载来历不明客户端。

APT模拟成功本身不保证归档缓存齐全；真正可选deb离线安装还使用`--no-download`。未调用磁盘、引导或重启命令。

## 可选官方桌面包，与Codex CLI的关系

已有`chatgpt_amd64.deb`来自OpenAI官方域名、版本26.1201.41126。实际解包证据显示：外层deb包名和菜单仍为ChatGPT；内部`app.asar/package.json`为`openai-codex-electron`，`productName=Codex`，`codexBuildFlavor=prod`。因此保留为“OpenAI官方桌面包（外层ChatGPT、内部Codex）”，不再仅凭名称猜测，也不把它替代独立CLI。

默认不安装这个可选桌面包。需要时：

```bash
# 严格离线安装，可缺APT依赖而失败
bash 一键安装三件套.sh --with-chatgpt

# 允许APT联网补依赖
bash 一键安装三件套.sh --with-chatgpt --online-fallback
```

ChatGPT/Codex桌面deb中旧名libasound2、libgtk-3-0、libglib2.0-0、libssl3等，已实读Ubuntu26.04仓库中的**版本化Provides**（t64）记录，保存于`provenance/software-dependency-provides.json`；现场最终以APT解析实际已安装状态为准。

## 随包实物与来源

- Magpie **0.1.5824**：与本机运行版本同为`github.com/yetone/magpie`项目；真正ELF64 x86_64 GUI，官方GitHub发布页的SHA256与实物一致。随附SHA256SUMS和sig文件，但没有独立完成签名公钥认证，不能称已验证签名。
- Codex CLI **0.174.0**：`@openai/codex`和其固定`0.174.0-linux-x64`官方npm平台包，二者均校验registry SHA512 integrity。包含真正静态musl Codex、rg、bwrap、code-mode-host及平台资源，无需现场npm联网安装。语音等额外功能仍取决于系统、服务与后续资源。
- DSH **0.2.2-rc.5**：官方npm发行，Node **26.14.0** Linux x64（满足Node>=24.9声明）、pnpm **11.28.5**、锁文件、完整599包store、656份全量公共registry packument元数据。package lifecycle scripts一律禁用，不自动批准构建脚本。
- 所有上述包和入口由`三件套离线安装包/SHA256SUMS`及`manifest.json`逐文件校验；入口先校验整包再运行。摘要防传输损坏，不能抵抗攻击者同时篡改文件与清单。

## 本次真正完成的验证

1. Codex/pnpm/DSH与registry integrity一致；Node与保存的官方SHASUMS一致；Magpie与官方发布页的厂商摘要一致。OpenAI桌面包只有官方HTTPS来源和本地SHA256，没有另外的厂商签名链。
2. 实读Linux ELF架构、动态依赖、glibc符号需求；Codex主程序为静态musl ELF；node-pty Linux预构建为N-API，未在Windows伪装加载Linux库。
3. 发现旧DSH准备仅有store和旧用户cache，搬迁会出现`NO_OFFLINE_META`。已补齐全锁范围656份官方full metadata。最终用**新项目、新home、新缓存、重新解包的本交付store/meta/pnpm**，保留供应链策略、没有跳检缓存，实际执行pnpm `--offline --frozen-lockfile --ignore-scripts`：**exit0，667条供应链检查通过，599 reused/0 downloaded/599 added，锁文件未变**。这在Windows执行、目标Linux包，证明搬迁重建，**不等于Ubuntu原生实装验收**。
4. 入口的Bash语法、Python语法、Node脚本语法和整包SHA验证见随附`VALIDATION.md`。Linux实际模块、PTY、Landlock内核沙箱和Web HTTP首页由现场诊断执行，未通过不会写成成功。

本包没有模型权重、账户密钥、Windows配置，也没有DSH Desktop完整primary-runtime或Python科学/Office依赖。标准Ubuntu已有Python3供安装器使用；DSH Web的默认profile无需额外profile npm install。联网推理、登录、搜索、远程MCP、可选插件/语音模型和Office能力不因应用缓存齐全就自动变成离线可用。
