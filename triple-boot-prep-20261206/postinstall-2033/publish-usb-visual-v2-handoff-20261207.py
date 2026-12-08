"""Publish the completed USB v2 evidence and reconcile notes/work time once; no boot writes."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,uuid
BASE=Path(__file__).resolve().parent
OUT=BASE/'boot-final-20261207'
PKG=BASE/'usb-visual-v2-20261207'
SITE=Path('E:/三系统安装介质-20261206/现场验收-20261207')
DEST=SITE/PKG.name
DEP=OUT/'usb-visual-v2-deployment-20261207.json'
VERIFY=OUT/'usb-visual-v2-postflush-20261207-142821-a70b2dd221db4bb1a4437a8d7965a752.json'
RECEIPT=OUT/'usb-visual-v2-publication-20261207.json'
ACTIVITY='usb-visual-v2-20261207'
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def put(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as h:h.write(data);h.flush();os.fsync(h.fileno())
    require(path.read_bytes()==data,'New copy differs: '+str(path))
def replace(path,old,new):
    require(path.read_bytes()==old,'Concurrent note/log change')
    temp=path.with_name(path.name+'.v2-handoff-'+uuid.uuid4().hex+'.tmp');put(temp,new)
    require(temp.resolve().parent==path.resolve().parent,'Unexpected replacement parent')
    require(path.read_bytes()==old,'Concurrent change before replacement');os.replace(temp,path)
    require(path.read_bytes()==new,'Replaced note differs')
def main():
    require(not RECEIPT.exists() and not DEST.exists(),'Publication attempted; inspect before replay')
    deployed=json.loads(DEP.read_text('utf-8'));verified=json.loads(VERIFY.read_text('utf-8'))
    require(verified['status']=='VISUAL_V2_POSTFLUSH_READBACK_PASSED' and deployed['newMenuSHA256']==verified['newMenuSHA256'],'Actual deployment/flush evidence differs')
    rawlog=(BASE/'WORKLOG-20261207.json').read_bytes();work=json.loads(rawlog.decode('utf-8'))
    require(not any(e.get('activityId','').startswith(ACTIVITY) for e in work['entries']),'New work already recorded')
    require(work['entries'][-1]['state']=='open' and work['entries'][-1]['start']=='2026-12-07T13:15:46.530001+08:00','Unexpected open work entry')
    note='''# U盘菜单视觉修正版V2：已写入，待实机验证

2026-12-07 14:28:21已完成同一SanDisk的备份、新主题/菜单写入、卷缓存刷盘和33项定向读回。默认Windows，15秒可见倒计时配置保留。菜单SHA256 cbe8c2de32992e889be703984ae22ea18db02e0a54f85971c5417178b6e3b288。

用户两张照片已证明上一版图形菜单真实出现，也暴露了错位和黑块；用户补充“每个选项都有”。照片未证明15秒、Windows/OpenCore/Ubuntu启动或桌面验收通过。

本版使用同尺寸8像素普通/选中边框，消除选中状态造成的20像素偏移；图标与系统名称合成为448x80抗锯齿RGBA图片，包含全部7个主菜单/子菜单入口。1280x800以上四个主项均有位置。PF2倒计时仍为单色位图，预览中的倒计时用了模拟抗锯齿，不能当作实机效果。主菜单真实文字仍保留供console回退。透明文字路径在标准32bit GOP经源码核对，特殊无保留位bitmask模式尚未实测。

首选2560x1600（Windows当前显示模式），回退1920x1200/1280x800/auto；不能把Windows240Hz或此配置说成UEFI实际模式/刷新率。菜单没有转圈动画，不承诺系统启动动画帧率。各Windows/OpenCore/Linux入口在选中后退出图形终端、清屏，再启动；若启动程序返回则恢复gfxterm。黑块和卡顿是否改善仍待本机启动。

第四项“救援与固件设置”包含Ubuntu安装/修复、Ubuntu安全图形、UEFI固件设置；正常启动使用前三项。打开救援子菜单本身不安装系统。

当前操作已结束，无自动重启。请从一次性启动菜单选择UEFI SanDisk/USB，观察图形、方向键切换、15秒自动Windows；再测试Ubuntu、OpenCore/macOS。发回实际屏幕和结果后继续。

原菜单、失败文字版、上一版图形菜单三代备份及旧主题均保留；EFI二进制、活动BCD、NVRAM、分区和内置GRUB本轮未写。活动BCD只检查存在，没有直接摘要。原948条校验清单只改菜单一行；本次33项定向验证不是再次全读6GB安装介质。

重要：13:12发布的原生候选绑定旧U盘菜单e7671a50...的实机门槛，而且保留旧主题布局。本V2不符合那个版本门槛，旧候选保持未应用，先不要直接运行；取得V2实机结果后需重新绑定和准备原生候选，严禁把V2结果写成旧版验收通过。内置顺序持久性、三系统桌面应用/账户/模型和最终复查均尚未完成。

build-usb-visual-v2-20261207.py、deploy-usb-visual-v2-20261207.py --apply及本次发布均已消费，不重跑。manifest的STAGED_NOT_DEPLOYED是历史构建状态，部署以独立回执为准。两个layout-reconstruction图是Pillow布局重建，非GRUB截图。
'''
    put(PKG/'README-已写入待实机.md',note.encode('utf-8'))
    DEST.mkdir();copied=[]
    for path in sorted(PKG.rglob('*')):
        if path.is_file():
            data=path.read_bytes();relative=path.relative_to(PKG);put(DEST/relative,data);copied.append({'path':relative.as_posix(),'SHA256':sha(data)})
    for path in (DEP,VERIFY):
        data=path.read_bytes();put(DEST/path.name,data);copied.append({'path':path.name,'SHA256':sha(data)})
    block='''## 14:28 当前版本：视觉V2已写入并刷盘读回，等待实机

用户新照片确认上一版图形菜单出现，但有图标/选中框错位、黑块、字体不清晰；补充黑块“每个选项都有”。本轮已修正普通/选中8px边框一致性，7项菜单名称和图标使用抗锯齿RGBA图片，第四项显示“救援与固件设置”（原安装/修复、安全图形与UEFI入口保留）。各系统入口在选中后清理GRUB背景再启动。默认Windows及15秒倒计时保留；动态倒计时本身仍使用单色PF2。首选2560x1600而非证明UEFI已达原生模式或240Hz。

14:28:21实际刷盘并定向读回33项通过，三代备份/旧主题、19个所需模块、USB与内置EFI保护摘要核对通过。菜单SHA256为cbe8c2de32992e889be703984ae22ea18db02e0a54f85971c5417178b6e3b288。当前菜单及原948条清单的菜单一行已更新，不代表写入后全量重读6GB。未写BCD/NVRAM/内置GRUB或分区，没有自动重启。

新版黑块/卡顿是否消失、15秒实际倒计时、Windows/Ubuntu/OpenCore/macOS启动及桌面应用仍待实机。一次性启动选UEFI SanDisk/USB；先不按键自动Windows，再分别测试Ubuntu和macOS。图形预览只为Pillow布局重建，不是实机截图。

[本版详细说明及证据](<E:/三系统安装介质-20261206/现场验收-20261207/usb-visual-v2-20261207/README-已写入待实机.md>)已同步到E盘，原生候选仍未应用。**13:12原生候选绑定旧USB摘要e7671a50...且仍是旧布局，不能直接拿V2结果建立它的验收门槛；应在V2真实验收后重新准备绑定V2的原生版本。** 不虚构USB-PHYSICAL-ACCEPTANCE.json。

本轮build、deploy --apply、publish均已执行，回执doNotReplay；不重放旧部署/监听、迁移/F恢复或旧重启。最新GUI为http://127.0.0.1:59863；宿主中断不等于PC重启，最后实际Windows启动仍为13:45:47.5。没有运行中的相关后台作业。

---

'''
    note_paths=[BASE/'BOOT-FINAL-HANDOFF-20261207.md']
    for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):note_paths.extend((BASE/name,SITE/name))
    note_changes=[]
    notes_backup=OUT/'usb-visual-v2-notes-before';require(not notes_backup.exists(),'Note backup exists');notes_backup.mkdir()
    for i,path in enumerate(note_paths):
        old=path.read_bytes();text=old.decode('utf-8-sig');require('## 14:28 当前版本' not in text,'Notes already updated')
        first,rest=text.split('\n',1)
        if path.name=='BOOT-FINAL-HANDOFF-20261207.md':first='# 最新三系统引导交接：USB视觉V2已部署，等待实机'
        rest=rest.replace('## 12:53 最新状态：图形修正版已实际写入，等待实机测试','## 历史：12:53上一版图形写入（已被顶部V2替代）').replace('## 内置菜单候选包：已准备，尚未应用','## 历史原生候选：未应用，需在V2验收后重做版本绑定')
        put(notes_backup/(str(i)+'-'+path.name),old)
        new=(first+'\n\n'+block+rest.lstrip('\n')).encode('utf-8');replace(path,old,new);note_changes.append(str(path))
    for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):
        require((BASE/name).read_bytes()==(SITE/name).read_bytes(),'On-site note pair differs')
    finished=datetime.now().astimezone().isoformat()
    work['entries'][-1].update(end='2026-12-07T13:52:34+08:00',state='closed')
    work['entries'] += [
      {'activityId':ACTIVITY+'-initial','kind':'active_execution','start':'2026-12-07T13:52:34+08:00','end':'2026-12-07T13:54:56+08:00','state':'closed','detail':'Reconciled new physical photos, actual13:45 Windows boot and sameSanDisk; read actual theme/config, delegated source reviews, asked which boot entries have black blocks.'},
      {'kind':'external_dependency_with_parallel_readonly_review','start':'2026-12-07T13:54:56+08:00','end':'2026-12-07T14:12:11+08:00','state':'closed','countAsActiveWork':False,'detail':'Question tool waiting; user answered everyoption. Parallel source review returned by14:02:43, but wall-clock waiting conservatively excluded from main active-work total.'},
      {'activityId':ACTIVITY+'-analysis','kind':'active_execution','start':'2026-12-07T14:12:11+08:00','end':'2026-12-07T14:14:50+08:00','state':'closed','detail':'Reviewed actual display2560x1600 and PF2/icon metadata; identified equal-border geometry and EFI/Linux clean handoff; obtained source review of transparent/antialiased label path.'},
      {'kind':'host_interruptions_and_unresolved_interval','start':'2026-12-07T14:14:50+08:00','end':'2026-12-07T14:22:30+08:00','state':'closed','countAsActiveWork':False,'detail':'Host restart twice reported. Read-only USB check returned14:18:19 with oldhash; no new USB write yet. Exact interruption boundaries unavailable, so whole interval conservatively excluded; some candidate authoring/reconciliation occurred but not counted continuously.'},
      {'activityId':ACTIVITY+'-build-deploy-handoff','kind':'active_execution','start':'2026-12-07T14:22:30+08:00','end':finished,'state':'closed','detail':'Built33-file visual-v2 package, inspected two labeled layout reconstructions, independently reviewed source syntax/geometry and antialiased RGBA path. New preflight passed then sameSanDisk backup/deploy/flush14:28:21 and targeted readback passed. Preserved oldthemes/three backup generations/19modules/protectedEFI, noBCD/NVRAM/partition/nativeapply/reboot. Published new evidence toE and synchronized five notes; oldnative acceptance gate marked incompatible, not fabricated.'},
      {'kind':'external_dependency','start':finished,'end':None,'state':'open','countAsActiveWork':False,'detail':'Await actual visualv2 UEFI screen,15-second countdown, blackblock/animation feedback andWindows/Ubuntu/OpenCore/macOS boot results. No automaticrestart or running background work. Native root/theme/firmware persistence and real desktop/account/model acceptance remain pending.'}]
    def dt(v):return datetime.fromisoformat(v)
    work['activeSecondsFinalized']=round(sum((dt(e['end'])-dt(e['start'])).total_seconds() for e in work['entries'] if e['kind']=='active_execution' and e.get('end')),1)
    work['currentStatus']='USBvisualv2 deployed and postflush33-file readback passed14:28:21; old physicalGUI seen but newversion/15seconds/allOS boots unverified. Newfont/geometry/cleanhandoff prepared; oldnative candidate incompatible withnewUSBhash and NOTAPPLIED. No restart/background work; physicalacceptance pending.'
    work['visualV2']={'deploymentReceipt':str(DEP),'postflushReport':str(VERIFY),'evidenceDirectory':str(DEST),'newMenuSHA256':deployed['newMenuSHA256'],'filesReadbackVerified':33,'physicalNewVersionVerified':False,'restartRequested':False}
    work['nativeCandidate']['compatibleWithCurrentUSBMenu']=False
    work['nativeCandidate']['requiredNextAction']='Reprepare native candidate/theme bound to actual V2 physical results; never fake oldhash gate.'
    put(OUT/('worklog-before-visual-v2-'+uuid.uuid4().hex+'.json'),rawlog)
    replace(BASE/'WORKLOG-20261207.json',rawlog,(json.dumps(work,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    result={'publishedAt':finished,'status':'VISUAL_V2_EVIDENCE_NOTES_AND_WORKLOG_PUBLISHED','doNotReplay':True,'destination':str(DEST),'filesCopiedAndReadBack':copied,'notesUpdatedAndReadBack':note_changes,'notePairsMatched':2,'activeSecondsFinalized':work['activeSecondsFinalized'],'newMenuSHA256':deployed['newMenuSHA256'],'physicalNewVersionVerified':False,'nativeRepairApplied':False,'restartRequested':False,'wholeAcceptancePassed':False}
    put(RECEIPT,(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({'status':result['status'],'receipt':str(RECEIPT),'filesCopiedAndReadBack':len(copied),'notesUpdated':5,'notePairsMatched':2,'activeSecondsFinalized':work['activeSecondsFinalized'],'physicalNewVersionVerified':False,'restartRequested':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
