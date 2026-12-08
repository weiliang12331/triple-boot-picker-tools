"""Publish completed graphical USB write; never replay deployment or reboot."""
from pathlib import Path
from datetime import datetime
import json,hashlib,uuid
BASE=Path(__file__).resolve().parent
OUT=BASE/'boot-final-20261207'
SITE=Path('E:/三系统安装介质-20261206/现场验收-20261207')
receipt=json.loads((OUT/'usb-graphical-repair-deployment-20261207.json').read_text('utf-8-sig'))
postname='usb-graphical-postflush-20261207-125239-fd0b407e74374432a9cfe58c0cc34079.json'
post=json.loads((OUT/postname).read_text('utf-8-sig'))
if receipt['status']!='GRAPHICAL_REPAIR_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED' or post['status']!='GRAPHICAL_REPAIR_POSTFLUSH_READBACK_PASSED':raise RuntimeError('Actual graphical write or postflush readback did not pass')
latest='''## 12:53 最新状态：图形修正版已实际写入，等待实机测试

同一 SanDisk 于12:52:38重新接入，身份、序列号、卷 GUID 和几何核对一致。已备份失败文字版，再写入原 mac 风格图形主题17项及新菜单，共18个文件；12:52:39刷盘后独立读回复核通过。菜单 SHA256为 e7671a50d1939b44ddad226d24d0dcfd3a150c88e524771c4cb62b4b0a65ee82。默认 Windows、15秒中文图形倒计时；Windows/macOS入口先将当前根卷设为内置EFI 48D3-39D7，再加载对应EFI程序。原安装、安全图形和UEFI设置保留在Rescue and UEFI tools子菜单。

原介质备份和失败文字版备份均保留。USB启动器、内置Windows/OpenCore程序及OC配置摘要保持一致；原948项清单仅菜单校验项发生预期变化。G:于12:53:35仍Healthy/OK/非脏卷。本轮不改BCD、NVRAM或分区，也未安排新重启。活动BCD由Windows占用，未直接哈希，不把“文件仍存在”说成BCD摘要验证。

**实际图形菜单、15秒屏幕倒计时及修正后的Windows/macOS/Ubuntu启动仍待现场验收。** 从固件一次性启动菜单选UEFI SanDisk / USB，先不按菜单键，观察倒计时并确认自动进入Windows，再分别测试另两项。不能把写入读回当作实机启动通过。

证据为工作区boot-final-20261207内usb-graphical-repair-deployment-20261207.json和usb-graphical-postflush-20261207-125239-fd0b407e74374432a9cfe58c0cc34079.json。监听作业pwsh-6ae88a13eadf47ac已经结束0，输出已收取；禁止再次运行监听或两个旧部署脚本。此前12:34报错和12:43未接盘状态均为历史，本段为当前状态。

'''
for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):
    source=BASE/name;destination=SITE/name;before=source.read_bytes()
    if before!=destination.read_bytes():raise RuntimeError('Guide copies diverged before final USB note')
    text=before.decode('utf-8-sig');first,rest=text.split('\n',1)
    if name.startswith('三系统'):
        body=text.split('## U 盘菜单入口',1)[1]
        body='## U 盘菜单入口'+body
        body=body.replace('| 4. Try or Install Ubuntu |','| 救援子菜单：Try or Install Ubuntu |').replace('| 5. 安全图形/救援 |','| 救援子菜单：安全图形 |')
    else:
        body='2026-12-07 08:06:49'+text.split('2026-12-07 08:06:49',1)[1]
    updated=(first+'\n\n'+latest+body).encode('utf-8')
    source.write_bytes(updated);destination.write_bytes(updated)
    if source.read_bytes()!=destination.read_bytes():raise RuntimeError('Published USB guide readback mismatch')
handoff=BASE/'BOOT-FINAL-HANDOFF-20261207.md';text=handoff.read_text('utf-8-sig')
history='## 最新已完成操作'+text.split('## 最新已完成操作',1)[1]
extra='''最新已消费写入：deploy-usb-graphical-repair-20261207.py已经执行成功，新回执doNotReplay=true。不得再运行该脚本、旧deploy-usb-triboot-menu-20261207.py、watch-usb-graphical-repair-20261207.ps1或旧待接盘脚本。作业pwsh-6ae88a13eadf47ac结束0且已收输出，事件监听/互斥量已随finally释放。新原主题仍为17资产完全相同，包manifest的STAGED_NOT_DEPLOYED是不可变的历史构建状态，实际部署以新回执为准。Windows当前实际启动12:31:32.5，GUI http://127.0.0.1:52154，尚无修正版测试后的新启动或用户反馈。

USB新菜单主界面：Windows 11、macOS、Ubuntu、Rescue and UEFI tools。1280x800模式可能需要滚动显示第四项，视觉效果尚未实测。原安装内容及双套备份保留，不能再次格式化或初始化。照片已证明旧版两个EFI入口实际失败，不能用旧版静态审查结论覆盖。新版本只做配置/root上下文修正，没有替换EFI二进制。原USB948项全量实读是12:04写入前基线，12:52是18项新资产/菜单及双套备份/保护摘要的定向刷盘后验证，范围需区分。

内置持久配置快照再次检查仍含set=esp而root未切到共享ESP（06_triboot），GRUB_TIMEOUT仍8；已发现同类问题但没有写内置ext4、生成新内置配置或更改BootOrder。尚未创建或执行新的原生修复脚本；须USB实际验收后再处理，不能重放restore-unified-boot-priority或迁移。read-current-uefi-boot-20261207.py也仅准备未执行。迁移与F恢复08:06:49 DONE不得重跑。

'''
handoff.write_text('# 最新三系统引导交接：图形U盘已写入，等待实机测试\n\n'+latest+extra+history,encoding='utf-8')
workpath=BASE/'WORKLOG-20261207.json';raw=workpath.read_bytes();work=json.loads(raw.decode('utf-8-sig'))
active=[entry for entry in work['entries'] if entry.get('state')=='open']
if len(active)!=1 or active[0]['start']!='2026-12-07T12:50:22+08:00':raise RuntimeError('Worklog state differs; inspect before updating')
active[0].update(end='2026-12-07T12:51:30+08:00',state='closed')
clock=datetime.now().astimezone().isoformat()
work['entries'].append({'kind':'active_execution','start':'2026-12-07T12:51:30+08:00','end':clock,'state':'closed','detail':'Read native persistent menu snapshots and confirmed same root-context issue without writing internal disk. SanDisk reinserted12:52:38; existing watcher automatically backed up and deployed graphical/root-context repair, flushed and independently verified12:52:39, exit0 and all output collected. Actual receipt, postflush report, current G menu and healthy/non-dirty USB read back. Published current guides and handoff. No new reboot, native repair or boot-order mutation.'})
work['entries'].append({'kind':'external_dependency','start':clock,'end':None,'state':'open','countAsActiveWork':False,'detail':'Graphical USB repair has been written and postflush verified; await actual on-site UEFI USB graphical menu/countdown/Windows/macOS/Ubuntu test. No automatic restart scheduled. Waiting is excluded.'})
work['activeSecondsFinalized']=round(sum((datetime.fromisoformat(entry['end'])-datetime.fromisoformat(entry['start'])).total_seconds() for entry in work['entries'] if entry.get('kind')=='active_execution' and entry.get('state')=='closed'),1)
work['currentBackgroundJob'].update(lastObservedStatus='GRAPHICAL_REPAIR_POSTFLUSH_READBACK_PASSED',repairUSBWrittenAtLastObservation=True,jobCompleted=True,exitCode=0,outputCollected=True,finishedAt='2026-12-07T12:52:39.5537030+08:00')
work['currentStatus']='Graphical/root-context USB repair actually deployed12:52:38 and postflush readback verified12:52:39; watcher completed0 and collected. Physical repair boot remains unverified. Native root-context/firmware order and native desktop/app acceptance remain pending.'
if workpath.read_bytes()!=raw:raise RuntimeError('Worklog changed concurrently')
workpath.write_text(json.dumps(work,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
out=OUT/('usb-graphical-result-published-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
with out.open('x',encoding='utf-8') as handle:json.dump({'publishedAt':clock,'actualRepairWritten':True,'guidesSyncedReadbackMatched':True,'watcherOutputCollected':True,'physicalBootVerified':False,'wholeAcceptancePassed':False,'activeSecondsFinalized':work['activeSecondsFinalized']},handle,ensure_ascii=False,indent=2);handle.write('\n')
print(json.dumps({'publicationReceipt':str(out),'actualRepairWritten':True,'postflushReadbackPassed':True,'physicalBootVerified':False},ensure_ascii=False,indent=2))
