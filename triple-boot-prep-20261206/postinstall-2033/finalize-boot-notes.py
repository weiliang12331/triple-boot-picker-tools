"""Publish factual final boot-order notes with prior guide copies retained."""
from pathlib import Path
from datetime import datetime
import json,hashlib
root=Path(__file__).resolve().parent
out=root/'boot-final-20261207'
receipt=out/'final-notes-published.json'
assert not receipt.exists(), 'Read existing notes publishing receipt instead of replaying'
restore=json.loads((out/'firmware-priority-restored.json').read_text('utf-8-sig'))
menu=json.loads((out/'menu-persistence-verification.json').read_text('utf-8-sig'))
win=json.loads((out/'final-windows-readback.json').read_text('utf-8-sig'))
assert restore['firmwarePriorityReadbackVerified'] and menu['persistentMenuDropinsMatch'] and win['noBootsequence']
assert win['restartRequestedByCurrentCorrection'] is False
new_text='''# 三系统引导配置与待验收项

北京时间2026-12-07 11:22:56已恢复固件优先顺序；11:24:08读回复核通过。此次未安排重启。

开机路径为：固件 → 共享EFI上的Ubuntu shim/GRUB → 三系统菜单。

| 菜单选择 | 配置指向 | 已核实范围 |
|---|---|---|
| 1. Windows 11（默认） | 共享EFI的Windows Boot Manager | 入口与保护摘要一致；当前已回到Windows |
| 2. macOS（OpenCore） | 共享EFI的OpenCore，再选现有macOS | 入口/文件/配置完整；当前macOS桌面仍待实际验证 |
| Ubuntu | 新的150 GiB Ubuntu和现有内核 | 用户已反馈从Ubuntu返回；此前真实原生安装/应用诊断通过 |

正常菜单显示8秒；不操作进入Windows。失败启动的recordfail分支可能显示30秒。当前没有BootNext或GRUB next_entry强制选择Ubuntu。

固件保留三个入口：统一菜单优先，其后为原生Windows和OpenCore回退。这里的“默认Windows”是GRUB菜单内选择，固件首项必须是承载统一菜单的ubuntu；把Windows Boot Manager重新放首项会绕过菜单。

本轮已从Linux分区只读核对实际生成菜单和持久配置：99-triboot.cfg与06_triboot中的Windows/macOS稳定标识、8秒显示、主题/字体、共享ESP身份均匹配。主配置中的hidden/0由该drop-in覆盖。不存在额外custom.cfg覆盖；Windows、OC和配置文件摘要保持原保护基线。

F盘仍为约100 GiB、NTFS健康/非脏卷，旧Ubuntu及旧ESP已按条件移除，150 GiB新Ubuntu和所有恢复备份保留。此次没有改分区、EFI文件、全局插件或profile。

## 现场启动验收

待远程连接修复告一段落或现场方便时，正常重启一次：

1. 看是否出现Windows/macOS/Ubuntu菜单；先不操作，确认倒计时后进入Windows。
2. 再选择Ubuntu，登录原有xf账户，核对桌面与应用窗口。
3. 再选择macOS（OpenCore），选已有macOS，核对实际桌面、显示/Metal、输入与联网。

如果菜单没出现，先记录实际固件首项/屏幕，不重跑迁移、分区恢复、旧apply-triboot-order脚本或已成功的boot修复脚本。

菜单外观、macOS当前启动和应用GUI/账户不能由文件校验代替。本文件证明配置及读回情况，整体验收尚未完成。没有用户密码或模型凭据需要发给聊天。

[实际进度与桌面采集说明](实际进度与现场验收-20261207.md)及同目录native-desktop-evidence-20261207.sh可用于原生系统采集。采集结果位于当前用户主目录。

协调会话正在处理历史交接、80/95轮和远程连接，本轮没有并发改全局插件或profile。08:18:57至11:19:25离线/等待约3小时，未记为连续工作。后续实际执行与等待继续分开记录。
'''
status_name='三系统引导设置-20261207.md'
assert not (root/status_name).exists()
(root/status_name).write_text(new_text,encoding='utf-8',newline='\n')
paths=[('workspace',root/'实际进度与现场验收-20261207.md'),('E-delivery',Path('E:/三系统安装介质-20261206/现场验收-20261207/实际进度与现场验收-20261207.md'))]
records=[]
for label,path in paths:
    before=path.read_bytes()
    assert hashlib.sha256(before).hexdigest()=='b19bc5307b6b90fd1738c8ed045b856703ed7da43740efde9199f8e415fe101b'
    (out/(label+'-guide-before-boot-update.md')).write_bytes(before)
    text=before.decode('utf-8')
    text=text.replace('正常显示8秒、默认Windows；下一次启动指定Ubuntu','正常显示8秒、默认Windows；11:22已恢复统一菜单固件优先，无一次性强制Ubuntu')
    text=text.replace('已禁用；此次最终进入Ubuntu前没有运行中的迁移作业','已禁用；当前回到Windows后无运行中的迁移作业')
    insertion='\n**11:24更新：用户已反馈从Ubuntu返回，当前Windows启动时间11:00:08。统一菜单优先顺序已恢复，正常默认Windows，无计划重启。此次修正后的实际菜单及当前macOS桌面仍待现场验收。详见[三系统引导设置](三系统引导设置-20261207.md)。**\n'
    text=text.replace('记录时区：北京时间。此文件记录已完成的迁移及仍待完成的三系统验收，不是全部交付证明。','记录时区：北京时间。此文件记录已完成的迁移及仍待完成的三系统验收，不是全部交付证明。\n'+insertion)
    assert text!=before.decode('utf-8')
    path.write_text(text,encoding='utf-8',newline='\n')
    records.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
dest=paths[1][1].parent/status_name
assert not dest.exists()
dest.write_bytes((root/status_name).read_bytes())
assert dest.read_bytes()==(root/status_name).read_bytes()
records.append({'path':str(dest),'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()})
(root/'BOOT-FINAL-HANDOFF-20261207.md').write_text('''# Latest unified boot checkpoint

Latest direct user authorization: returned from Ubuntu, finish three-system boot; remote connection to this session unavailable. Coordination session is modifying history/80-95/global plugin/profile; DO NOT concurrently modify those settings. Current Windows11:00:08.5, current DSH GUI http://127.0.0.1:65496 (earlier55883 is obsolete).

Migration and F restore completed08:06:49 and remain intact. NO migration/repair/partition action was replayed. Current taskDisabled, F partition107374181888/NTFS107374178304 healthy/notdirty; all final GPT geometries and protected loader/config digests rechecked11:21. User report is evidence of visiting Ubuntu; no new collector report was found in xf home, so GUI/model success is not invented.

Actual new operation11:22:56: restore-unified-boot-priority.ps1 set firmware displayorder to verified sharedESP Ubuntu shim entry31771732-f16e-11f1-ae9d-806e6f6e6963, Windowsbootmgr, existingOC0cc6bcc6-ec8a-11f1-bfc9-ba4c005534ff. Before state had WindowsFirst and bypassed existing GRUB. Exported BCD and saved before/intent/after/receipt under boot-final-20261207. Do NOT re-execute one-time helper. No BootNext/bootsequence, EFI-file/partition/plugin/profile mutation or restart. Windows/OC/config hashes unchanged. Independent readback11:24:08 and separate reviewer confirmed final order.

Actual generated GRUB + persistent99-triboot.cfg +06_triboot read-only checked11:24:03: normal menu8seconds/default stableidtriboot-windows, next_entry empty/recordfail absent, no custom.cfg override. Windows and macOS stanzas use shared FATUUID48D3-39D7 and exact Microsoft/OC loader paths; Ubuntu uses newbd9d6bb5...ext4. Failurebranch may show30sec. DefaultWindows INSIDE menu requires FIRMWARE ubuntu/shim first. Do not misread /etc/default/grub hidden0 without dropins. Never run obsolete H apply-triboot-order.sh or repeat repair/clone/F-restore.

Evidence: boot-final-20261207/current-boot-inspection.json, firmware-priority-restored.json, menu-persistence-verification.json, final-windows-readback.json. BCD-before-unified-order.bak is BCD store backup; firmware before/after text separately retained. Source snapshots/preserved old guides present. Updated E:/三系统安装介质-20261206/现场验收-20261207 guides include三系统引导设置-20261207.md.

Remaining actual acceptance: physically observe unified menu from normal reboot, no-input countdown toWindows, Ubuntu GUI/apps, macOSviaOpenCore currentdesktop/Metal/network. Configuration and readback are complete, but no physical boot after this priority change was scheduled or verified. Avoid interrupting the ongoing coordination remote-connection repair without timing confirmation. If choosing reboot later, announce60sec and save receipt; reconcile actualOS/boot/pendingops before scheduling. No further configuration mutation is presently justified without a concrete new failure.

Currentgoal goal-17438f48-95f6-4dc3-881b-0f892af8b053 resumed revision2. Worklog: active07:53:48-08:18:57.25=1509.3s;08:18:57.25-11:19:25 explicitly excluded; active resumed11:19:25. Close actualactive record before waiting. Planned8h07:53:48-15:53:48 is not continuous work evidence. Goal overall notcomplete until real acceptance; don't force repeated preflights as busywork.
''',encoding='utf-8',newline='\n')
receipt.write_text(json.dumps({'publishedAt':datetime.now().astimezone().isoformat(),'records':records,'nativeBootAfterPriorityChangeVerified':False,'restartRequested':False},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'published':True,'records':records,'restartRequested':False},ensure_ascii=True,indent=2))
