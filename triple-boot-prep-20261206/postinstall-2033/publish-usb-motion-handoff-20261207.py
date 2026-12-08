"""Publish actual motion-deployment evidence after successful flush/readback, once."""
from pathlib import Path
from datetime import datetime
import argparse,hashlib,json,os,uuid
BASE=Path(__file__).resolve().parent
M=BASE/'usb-motion-ui-20261207';B=BASE/'boot-final-20261207'
SITE=Path('E:/三系统安装介质-20261206/现场验收-20261207');DEST=SITE/M.name
RECEIPT=B/'usb-motion-publication-20261207.json'
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def load(p):return json.loads(p.read_text('utf-8-sig'))
def put(p,data):
 p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
 require(p.read_bytes()==data,'Publication copy differs: '+str(p))
def replace(p,old,new):
 require(p.read_bytes()==old,'Concurrent note/log update')
 temp=p.with_name(p.name+'.motion-handoff-'+uuid.uuid4().hex+'.tmp');put(temp,new)
 require(p.resolve().parent==temp.resolve().parent,'Unexpected note parent')
 require(p.read_bytes()==old,'Concurrent update before replace');os.replace(temp,p)
 require(p.read_bytes()==new,'Updated note readback differs')
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--postflush',required=True);args=parser.parse_args()
 verification=Path(args.postflush);require(verification.resolve().parent==B.resolve(),'Unexpected postflush report path')
 require(not RECEIPT.exists() and not DEST.exists(),'Publication attempted; inspect, do not replay')
 dep=load(B/'usb-motion-deployment-20261207.json');v=load(verification);summary=load(M/'validation-summary.json')
 require(dep['status']=='MOTION_WRITTEN_READBACK_PASSED_NOT_BOOT_VERIFIED' and v['status']=='MOTION_POSTFLUSH_READBACK_PASSED_NOT_BOOT_VERIFIED','Motion deployment/readback not complete')
 require(v['newMenuSHA256']==dep['newMenuSHA256'] and v['releaseFiles']==summary['releaseFiles'],'Release evidence binding differs')
 published=datetime.now().astimezone().isoformat();menu=dep['newMenuSHA256']
 note=f'''# U盘逐次按键动效版：已写入，待实机验证

写入开始 {dep['startedAt']}；刷盘后验证 {v['observedAt']}；发布 {published}。
菜单SHA256 `{menu}`。独立动效程序SHA256 `{summary['releaseFiles'][0]['SHA256']}`。

方向键每次移动采用约200毫秒缓出动画，连续按键从当前位置重新定向；救援子菜单进入/返回有淡入与位移。默认Windows，15秒可见倒计时，方向键操作后取消自动倒计时。回车后需要约3秒读取所选项再交给原系统入口。

第四项“救援与固件设置”包含Ubuntu安装/修复、安全图形、UEFI设置；打开子菜单本身不安装。Esc从救援返回主页，主页Esc回清晰文字备用菜单。资源/环境文件异常也回退，不分派旧选择。

通过范围：同一生产EFI二进制的6项隔离运行、8项缓动计算断言、真实framebuffer中间帧测量，以及原USB shim/GRUB的13项选择/返回/失败回退测试。六个系统入口在集成测试中使用串口记录端点，未启动真实系统。旧报告里曾有模块合并条件的语法提示，已修正并以无语法错误的新报告作为发布门槛；旧报告保留，不用于通过结论。

新程序、资产、1024字节选择文件和菜单四文件已写入并刷盘读回，20个所需模块、32个V2主题与17个旧主题、全部旧备份、原USB启动器和内置受保护EFI摘要已核对。原948条介质清单仅更新菜单一行，这次未重读全部6GB原安装内容。活动BCD只检查存在，无直接哈希。

真实完整配置的Esc观察还发现旧静态主题右侧文字/图标过淡，因此本版Esc/错误回退使用不带主题的清晰文字菜单，原六项入口完整保留；旧图形主题仅保留作历史备份。正常启动的原生动效界面未使用该GRUB透明文字路径。

原USB启动器保持原样，新增程序位于EFI/TribootMotion；V2菜单和校验清单双份备份位于triboot-backup-motion-20261207和工作区boot-final目录。更早三代备份仍保留。本次没有写内置GRUB、BCD、NVRAM或分区，没有自动重启。

现在可从固件一次性启动菜单选UEFI SanDisk/USB实测：先连续上下移动并反向切换，再进/退救援子菜单；另一次不按键观察15秒自动Windows，再分别测试Ubuntu和macOS。普通Windows Boot Manager会绕过USB。

实机动效流畅度、黑块、实际15秒、Windows/Ubuntu/OpenCore/macOS启动与桌面尚未验收。模拟器帧不证明本机FPS或240Hz。Windows最近实际观察启动时间15:37:24.5，不能据此推断已通过当前USB。

旧原生候选仍绑定更早USB摘要，未应用，不能直接套用本版结果。USB实机通过后重新准备绑定动效版的原生候选，再继续固件顺序保持、三系统桌面/应用/账户/模型调用及最终复查。不存在实机通过文件，禁止虚构。

当前发布/部署均doNotReplay。choice.env在真实使用后会变化，不能因其摘要变化重放部署。整体请求尚未完成。
'''
 put(M/'README-已写入待实机.md',note.encode())
 selected=set()
 for folder in ('stage','src'):
  selected.update(p for p in (M/folder).rglob('*') if p.is_file())
 selected.update(p for p in M.glob('*.json') if p.is_file())
 selected.add(M/'README-已写入待实机.md')
 selected.update(p for p in (M/'tests').glob('*') if p.is_file() and p.suffix in ('.py','.c','.json'))
 # Include every cited evidence plus real screenshots/logs, but never hundreds of MB of tool/runtime/image files.
 for test in summary['tests'].values():
  for rel in test['evidence']:
   p=M/rel;require(p.resolve().is_relative_to(M.resolve()),'Evidence outside package');selected.add(p)
   if p.name=='report.json':selected.update(q for q in p.parent.iterdir() if q.is_file() and q.suffix in ('.png','.log','.json','.cfg'))
 motion=M/'test-results/20261207-152905-motion-05a3cc4f'
 selected.update(p for p in motion.iterdir() if p.is_file() and p.suffix in ('.png','.json'))
 DEST.mkdir();copied=[]
 for p in sorted(selected):
  relative=p.relative_to(M);data=p.read_bytes();put(DEST/relative,data);copied.append({'path':relative.as_posix(),'bytes':len(data),'SHA256':sha(data)})
 for p in (B/'usb-motion-deployment-20261207.json',verification,BASE/'deploy-usb-motion-ui-20261207.py',BASE/'finalize-motion-release-20261207.py'):
  data=p.read_bytes();put(DEST/p.name,data);copied.append({'path':p.name,'bytes':len(data),'SHA256':sha(data)})
 block=f'''## 当前版本：逐次按键动效版已写入并刷盘读回，待实机

{v['observedAt']} 已完成同一SanDisk动效版四文件刷盘后验证；菜单SHA256 `{menu}`。每次方向键切换约200毫秒缓动，连续按键中途改向，救援菜单进退也有过渡；默认Windows、15秒倒计时，操作方向键后取消自动倒计时。回车后约3秒交接给原系统入口。主页Esc回清晰文字备用菜单。

6项独立EFI运行、8项缓动断言、真实framebuffer中间帧和13项原USB GRUB返回/分派/错误回退已通过。集成测试只记录所选端点，没有实际启动系统，不能替代本机动画/黑块/三系统验收。

四文件、20模块、32个V2主题、17个旧主题与四代备份已定向核对。原USB启动器和内置受保护EFI保持摘要；活动BCD只检查存在。原948条校验清单只更新菜单一行，没有重新全读6GB。没有改分区、NVRAM或内置GRUB，没有自动重启。

现在从一次性固件菜单选UEFI SanDisk/USB：检查连续按键、反向切换和救援子菜单过渡；另一次不按键观察15秒默认Windows，再测试Ubuntu和macOS。黑块是否消失、实机FPS及桌面/应用/账户/模型请求仍待验收。最近Windows启动实际观察为15:37:24.5，未证明经过动效版。

[本版说明和真实模拟证据](<E:/三系统安装介质-20261206/现场验收-20261207/usb-motion-ui-20261207/README-已写入待实机.md>)已同步。旧原生候选仍未应用，需根据本版实际通过结果重做版本绑定；不得伪造USB-PHYSICAL-ACCEPTANCE。旧部署、迁移/F恢复及重启脚本均不重放。最新GUI为http://127.0.0.1:50326。

---

'''
 paths=[BASE/'BOOT-FINAL-HANDOFF-20261207.md']
 for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):paths.extend((BASE/name,SITE/name))
 backup=B/'usb-motion-notes-before';require(not backup.exists(),'Note backup exists');backup.mkdir()
 for i,p in enumerate(paths):
  old=p.read_bytes();text=old.decode('utf-8-sig');first,rest=text.split('\n',1)
  if p.name=='BOOT-FINAL-HANDOFF-20261207.md':first='# 最新三系统引导交接：USB逐次按键动效版已部署，待实机'
  require('## 当前版本：逐次按键动效版' not in text,'Notes already updated')
  rest=rest.replace('## 14:28 当前版本：视觉V2已写入并刷盘读回，等待实机','## 历史：14:28静态视觉V2（已被顶部动效版替代）')
  put(backup/(str(i)+'-'+p.name),old);replace(p,old,(first+'\n\n'+block+rest.lstrip('\n')).encode())
 for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):require((BASE/name).read_bytes()==(SITE/name).read_bytes(),'Paired notes differ')
 raw=(BASE/'WORKLOG-20261207.json').read_bytes();w=json.loads(raw.decode('utf-8'))
 require(w['entries'][-1].get('activityId')=='usb-native-motion-ui-20261207' and w['entries'][-1]['end'] is None,'Unexpected worklog state')
 w['entries'][-1].update(kind='implementation_and_tool_wait_mixed',end='2026-12-07T15:35:24.870273+08:00',state='closed',countAsActiveWork=False,detail='Implemented/compiled native picker, portable Zig/QEMU runtime repairs, real animation/countdown/direct error tests. Mixed download/tool waiting and implementation cannot be accurately separated from this record, so entire mixed interval conservatively excluded from active total; no continuous labor claimed.')
 w['entries'] += [{'kind':'continuation_and_reboot_gap','start':'2026-12-07T15:35:24.870273+08:00','end':'2026-12-07T15:42:12+08:00','state':'closed','countAsActiveWork':False,'detail':'Automatic continuation gap and observed new Windows boot15:37:24.5; no task-issued restart. No USB physical acceptance inferred.'},{'kind':'active_execution','activityId':'usb-native-motion-ui-integration-deploy-20261207','start':'2026-12-07T15:42:12+08:00','end':published,'state':'closed','detail':'Collected on-disk direct EFI evidence; instrumented sameUSB GRUB, found/fixed module-preload parser errors, reran13 clean exactrelease integration cases, bound release, guarded sameUSB backup/deploy/flush/readback, synchronizedfive notes and E evidence.'},{'kind':'external_dependency','start':published,'end':None,'state':'open','countAsActiveWork':False,'detail':'Await actual UEFI SanDisk motion/key/menu/countdown andWindows/Ubuntu/OpenCore boot observations. No restart or ongoing jobs. Remaining native/firmware/desktop/account/model and final verification are not complete.'}]
 w['activeSecondsFinalized']=round(sum((datetime.fromisoformat(e['end'])-datetime.fromisoformat(e['start'])).total_seconds() for e in w['entries'] if e['kind']=='active_execution' and e.get('end') and e.get('countAsActiveWork') is not False),1)
 w['currentBackgroundJob']=None;w['currentStatus']='Native motion USB deployed and targeted flush/readback passed; exactrelease EFI plus13 originalGRUB integration tests passed. Physical animation/blackblocks/15seconds/allOS boots not yet verified. Native candidate incompatible and unapplied; no restart. Whole request remains pending.'
 w['motionUI']={'deploymentReceipt':str(B/'usb-motion-deployment-20261207.json'),'postflushReport':str(verification),'evidenceDirectory':str(DEST),'newMenuSHA256':menu,'releaseFilesVerified':4,'GRUBIntegrationCases':13,'physicalNewVersionVerified':False,'restartRequested':False}
 w['nativeCandidate']['compatibleWithCurrentUSBMenu']=False;w['nativeCandidate']['requiredNextAction']='Reprepare native root/theme/motion candidate bound to real currentUSB physical results; never fake oldhash gate.'
 put(B/('worklog-before-motion-'+uuid.uuid4().hex+'.json'),raw);replace(BASE/'WORKLOG-20261207.json',raw,(json.dumps(w,ensure_ascii=False,indent=2)+'\n').encode())
 record={'publishedAt':published,'status':'MOTION_EVIDENCE_NOTES_AND_WORKLOG_PUBLISHED','doNotReplay':True,'destination':str(DEST),'copiedFiles':copied,'notesUpdated':[str(p) for p in paths],'notePairsMatched':2,'activeSecondsFinalized':w['activeSecondsFinalized'],'physicalNewVersionVerified':False,'wholeAcceptancePassed':False,'restartRequested':False}
 put(RECEIPT,(json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode());print(json.dumps({'status':record['status'],'receipt':str(RECEIPT),'filesCopiedAndReadBack':len(copied),'notesUpdated':5,'physicalNewVersionVerified':False},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
