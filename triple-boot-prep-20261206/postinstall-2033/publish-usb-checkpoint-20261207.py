"""Finish the USB checkpoint notes; do not redeploy, change boot state or reboot."""
from pathlib import Path
from datetime import datetime
import json, hashlib, uuid
BASE=Path(__file__).resolve().parent
EVID=BASE/'boot-final-20261207'
ON_SITE=Path('E:/三系统安装介质-20261206/现场验收-20261207')
def sha(data): return hashlib.sha256(data).hexdigest()
report={'startedAt':datetime.now().astimezone().isoformat(),'USBMenuRewritten':False,'bootStateChanged':False,'rebootRequested':False,'guides':[]}
for name in ('三系统引导设置-20261207.md','实际进度与现场验收-20261207.md'):
    source=BASE/name
    current=source.read_bytes()
    text=current.decode('utf-8-sig')
    if name.startswith('实际'):
        text=text.replace('正常重启，在三系统菜单选择“macOS（OpenCore）”，再选择已有macOS系统并登录。', '从固件一次性启动菜单选择 UEFI USB/SanDisk，再在三系统菜单选择“macOS（OpenCore）”，选择已有 macOS 系统并登录。')
    else:
        marker='Ubuntu 维护提示：本 U 盘启动项使用当前已核实的 7.0.0-44-generic 完整路径；以后移除该内核版本前，需先同步更新并验证 U 盘启动项。'
        if marker not in text: text+='\n\n'+marker+'\n'
    updated=text.encode('utf-8')
    if updated!=current: source.write_bytes(updated)
    destination=ON_SITE/name
    observed=destination.read_bytes()
    if observed!=updated: destination.write_bytes(updated)
    if source.read_bytes()!=destination.read_bytes(): raise RuntimeError('On-site guide readback mismatch')
    if 'No Media、0字节、0分区' in text or '统一菜单优先顺序已恢复，正常默认Windows' in text: raise RuntimeError('Obsolete current status remains')
    report['guides'].append({'source':str(source),'onSiteCopy':str(destination),'SHA256':sha(updated),'readbackMatched':True})
worklog=BASE/'WORKLOG-20261207.json'
raw=worklog.read_bytes()
work=json.loads(raw.decode('utf-8-sig'))
active=[entry for entry in work['entries'] if entry.get('kind')=='active_execution' and entry.get('state')=='open']
if len(active)!=1 or active[0]['start']!='2026-12-07T12:15:23+08:00': raise RuntimeError('Worklog phase differs; do not infer an interval')
clock=datetime.now().astimezone().isoformat()
active[0].update(end=clock,state='closed')
work['entries'].append({'kind':'external_dependency','start':clock,'end':None,'state':'open','countAsActiveWork':False,'detail':'USB menu deployed, volume cache flushed, targeted readback and independent loader/native-path review passed. Await on-site one-time UEFI USB selection and actual screen/default-Windows/Ubuntu/macOS results. No automatic restart scheduled; waiting is not active work.'})
work['activeSecondsFinalized']=round(sum((datetime.fromisoformat(entry['end'])-datetime.fromisoformat(entry['start'])).total_seconds() for entry in work['entries'] if entry.get('kind')=='active_execution' and entry.get('state')=='closed'),1)
work['currentStatus']='USB15-second menu deployed and postwrite verified; physical UEFI boot, actual countdown, three system entries and native desktop/app acceptance remain. Internal firmware-priority regression unresolved. Await on-site observation; no reboot pending.'
if worklog.read_bytes()!=raw: raise RuntimeError('Worklog changed before update')
worklog.write_text(json.dumps(work,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
report['activeSecondsFinalized']=work['activeSecondsFinalized']
report['waitingSince']=clock
report['wholeAcceptancePassed']=False
report['physicalUSBUEFIBootVerified']=False
report['finishedAt']=datetime.now().astimezone().isoformat()
out=EVID/('usb-checkpoint-published-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
with out.open('x',encoding='utf-8') as handle: json.dump(report,handle,ensure_ascii=False,indent=2);handle.write('\n')
print(json.dumps({'receipt':str(out),'guidesSyncedAndReadbackMatched':True,'worklogWaitingSince':clock,'activeSecondsFinalized':work['activeSecondsFinalized'],'physicalBootVerified':False},ensure_ascii=False,indent=2))
