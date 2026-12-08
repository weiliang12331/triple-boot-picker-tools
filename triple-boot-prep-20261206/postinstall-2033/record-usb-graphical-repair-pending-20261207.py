"""Record the physical failures and prepared repair without writing an absent USB."""
from pathlib import Path
from datetime import datetime
import json,hashlib,uuid
BASE=Path(__file__).resolve().parent
OUT=BASE/'boot-final-20261207'
PKG=BASE/'usb-graphical-repair-20261207'
SITE=Path('E:/三系统安装介质-20261206/现场验收-20261207')
marker='12:34 实机失败与图形修正版状态'
report={'observedAt':datetime.now().astimezone().isoformat(),'status':'PHYSICAL_FAILURE_CONFIRMED_REPAIR_STAGED_WAITING_FOR_USB',
        'currentWindowsBoot':'2026-12-07T12:31:32.5000000+08:00','currentGUI':'http://127.0.0.1:52154',
        'physicalFailures':['Windows EFI Boot Manager: BCD 0xc000000f','OpenCore: EFI/OC cannot be opened, root FS Not Found','Text console menu violates previously requested mac-style graphical menu'],
        'originalThemeAssetsRecoveredAndVerified':17,'repairPackage':str(PKG),'repairUSBWritten':False,
        'lastUSBDetection':'2026-12-07T12:43:15.8419597+08:00','SanDiskPresentAtLastDetection':False,
        'independentReadOnlyReviewAgent':'414c206e-c1b4-4172-9632-6c6ac2608cb1','reviewFinished':True,
        'rootContextFixStaged':True,'graphicalOutput':'gfxterm','default':'Windows 11','timeoutSeconds':15,
        'physicalRepairBootVerified':False,'wholeAcceptancePassed':False,'rebootRequested':False,
        'rawBCDHashUnavailable':'Windows holds its live BCD file open. Get-FileHash returned in-use; no ACL, dismount or repair action attempted. USB repair script now checks BCD presence and does not access or modify its raw data.',
        'sources':['https://raw.githubusercontent.com/rhboot/grub2/grub-2.12/grub-core/loader/efi/chainloader.c','https://raw.githubusercontent.com/rhboot/grub2/master/grub-core/loader/efi/chainloader.c','https://raw.githubusercontent.com/acidanthera/OpenCorePkg/master/Application/OpenCore/OpenCore.c','https://raw.githubusercontent.com/acidanthera/OpenCorePkg/master/Library/OcStorageLib/OcStorageLib.c'],
        'scope':'Source mechanism supports minimal root-context repair. Exact USB binary-to-source identity is not established; physical repair boot remains required.'}
manifest=json.loads((PKG/'manifest.json').read_text('utf-8-sig'))
report['repairMenuSHA256']=next(file['SHA256'] for file in manifest['files'] if file['path']=='boot/grub/grub.cfg')
requirement='''## 12:34 实机失败与图形修正版状态

用户照片已确认：U 盘 Windows 入口报 BCD `0xc000000f`，macOS/OpenCore 报 `EFI/OC` / root FS `Not Found`；文字菜单也不符合此前要求的 mac 风格图形界面。旧的“写入读回通过”只证明文件写入，不能视为启动通过。

图形修正版已在工作区准备好：恢复原来的 17 个主题素材，`gfxterm` 图形输出、系统图标、圆角面板、15 秒中文倒计时、默认 Windows。两个 EFI 入口改为先 `search --set=root 48D3-39D7`，再 `chainloader /EFI/...`，修正当前根卷上下文；原安装及安全图形入口保留在救援子菜单。源码机制及独立静态审阅支持该最小修正，但修正后的实际启动尚未验证。

**12:43:15 实读仍未检测到 SanDisk；图形修正版尚未写入 U 盘。** 需把同一个 SanDisk 接回后核对序列号/卷 GUID/几何，备份失败版本，再执行新的图形修复部署。当前没有新重启请求，也没有改内置 BCD、EFI 二进制、分区或 NVRAM。已有 Windows/OpenCore 保护摘要仍匹配。

'''
for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):
    source=BASE/name;destination=SITE/name
    current=source.read_bytes();copy=destination.read_bytes()
    if copy!=current:raise RuntimeError('Guide copies differ before failure-status update: '+name)
    text=current.decode('utf-8-sig')
    if marker in text:raise RuntimeError('Failure checkpoint already published; inspect instead of replaying')
    first,rest=text.split('\n',1)
    updated=(first+'\n\n'+requirement+rest.lstrip('\n')).encode('utf-8')
    source.write_bytes(updated);destination.write_bytes(updated)
    if source.read_bytes()!=destination.read_bytes():raise RuntimeError('Failure guide readback mismatch')
handoff=BASE/'BOOT-FINAL-HANDOFF-20261207.md'
text=handoff.read_text('utf-8-sig')
if marker in text:raise RuntimeError('Failure handoff already updated')
first,rest=text.split('\n',1)
extra='''最新下一步（覆盖下方旧历史）：旧文字版USB已经实机失败，不能再交付或宣称可用。新包usb-graphical-repair-20261207/manifest.json为STAGED_NOT_DEPLOYED，菜单SHA256=e7671a50d1939b44ddad226d24d0dcfd3a150c88e524771c4cb62b4b0a65ee82，17主题资产与原包完全相同。新的deploy-usb-graphical-repair-20261207.py已编译检查、尚未执行，固定回执usb-graphical-repair-deployment-20261207.json尚未产生；12:43条件命令因USB缺席未进入部署分支。再次续接须先检查这个新回执/备份目录及运行作业，确定未完成后才能执行新脚本，禁止旧deploy-usb-triboot-menu-20261207.py。当前GUI为52154。read-current-uefi-boot-20261207.py仅已创建、未运行，也非当前USB修复必需。Windows正在占用BCD原文件，直接哈希失败属in-use，不是权限/损坏证据，不做强制解锁/ACL/BCD重建。

独立审查已结束：GRUB源码使用当前root构造EFI设备句柄，旧set=esp而root=USB可解释两故障；精确USB二进制未比对源码，不声称已证运行机制。新cfg的prefix/theme固定USB、两个chainloader前root固定内置ESP，主题倒计时hook正确。1280x800下四个菜单项可能滚动，实际图形/倒计时/启动均须实机。照片已保存于新包windows-usb-BCD-0xc000000f.jpg和opencore-usb-root-FS-not-found.jpg。用户已允许修复及USB写入；重插后无需再询问写盘权限，不自动再重启。

'''
handoff.write_text(first+'\n\n'+requirement+extra+rest.lstrip('\n'),encoding='utf-8')
workpath=BASE/'WORKLOG-20261207.json';raw=workpath.read_bytes();work=json.loads(raw.decode('utf-8-sig'))
opened=[entry for entry in work['entries'] if entry.get('state')=='open']
if len(opened)!=1 or opened[0]['kind']!='external_dependency' or opened[0]['start']!='2026-12-07T12:23:47.139280+08:00':raise RuntimeError('Worklog phase differs; inspect before inferring intervals')
opened[0].update(end='2026-12-07T12:31:57+08:00',state='closed')
clock=datetime.now().astimezone().isoformat()
work['entries'].append({'kind':'active_execution','start':'2026-12-07T12:31:57+08:00','end':clock,'state':'closed','detail':'Reconciled actual manual reboot12:31:32 and absent USB; user photos confirmed failed Windows/OpenCore and missing requested GUI. Recovered and verified original17-asset theme, corrected root context in new package, obtained independent source/static review, built guarded new deployment script and corrected live-BCD in-use preflight. Conditional deployment did not start because USB absent. Preserved failure photos, updated guides/handoff. No USB, BCD/NVRAM, partition or reboot writes.'})
work['entries'].append({'kind':'external_dependency','start':clock,'end':None,'state':'open','countAsActiveWork':False,'detail':'Graphical/root-context repair staged and reviewed; same SanDisk not detected. Await reconnect for already-authorized guarded backup/write/readback, then actual physical boot. Not counted as active work.'})
work['activeSecondsFinalized']=round(sum((datetime.fromisoformat(entry['end'])-datetime.fromisoformat(entry['start'])).total_seconds() for entry in work['entries'] if entry.get('kind')=='active_execution' and entry.get('state')=='closed'),1)
work['currentStatus']='USB physical Windows/OpenCore boot failed; graphical/root-context repair staged and reviewed but not deployed because SanDisk absent. Await reconnect. No new restart. Whole acceptance false.'
if workpath.read_bytes()!=raw:raise RuntimeError('Worklog changed concurrently')
workpath.write_text(json.dumps(work,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
report['waitingSince']=clock;report['activeSecondsFinalized']=work['activeSecondsFinalized']
path=OUT/('usb-physical-failure-and-staged-repair-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
with path.open('x',encoding='utf-8') as handle:json.dump(report,handle,ensure_ascii=False,indent=2);handle.write('\n')
print(json.dumps({'checkpoint':str(path),'status':report['status'],'repairUSBWritten':False,'waitingFor':'same SanDisk reconnect','activeSecondsFinalized':work['activeSecondsFinalized']},ensure_ascii=False,indent=2))
