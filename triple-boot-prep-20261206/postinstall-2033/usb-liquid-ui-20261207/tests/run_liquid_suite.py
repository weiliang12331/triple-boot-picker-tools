"""Run final isolated functional cases against an immutable staged release.
Performance is measured separately, with no concurrent emulator workloads.
"""
from pathlib import Path
from datetime import datetime
import concurrent.futures,hashlib,json,subprocess,sys,uuid
L=Path(__file__).resolve().parents[1]
def hashes():return {p.relative_to(L/'stage').as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (L/'stage').rglob('*') if p.is_file()}
def main():
 run=L/'suite-results'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]);run.mkdir(parents=True)
 original=hashes();cases=[(c,'2560x1600') for c in ('windows','macos','ubuntu','install','safe','firmware','timeout','escape','missing-assets','malformed-assets','missing-env','write-failure','stale-choice-reset','motion')]+[('escape',r) for r in ('1920x1080','1280x800')]
 def one(item):
  case,resolution=item;log=run/(case+'-'+resolution+'.log')
  if hashes()!=original:raise RuntimeError('Stage changed before '+case)
  cmd=[sys.executable,str(L/'tests/verify_liquid.py'),'--case',case,'--resolution',resolution]
  with log.open('xb') as f:result=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
  lines=log.read_text('utf-8',errors='replace').splitlines();records=[]
  for line in lines:
   try:
    record=json.loads(line)
    if isinstance(record,dict):records.append(record)
   except ValueError:pass
  complete=next((r for r in reversed(records) if 'report' in r),{})
  row={'case':case,'resolution':resolution,'exitCode':result.returncode,'status':complete.get('status'),'report':complete.get('report'),'stdoutLog':str(log)}
  if hashes()!=original:raise RuntimeError('Stage changed during '+case)
  print(json.dumps(row),flush=True);return row
 records=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
  futures={pool.submit(one,item):item for item in cases}
  for f in concurrent.futures.as_completed(futures):
   try:records.append(f.result())
   except BaseException as error:records.append({'case':futures[f][0],'resolution':futures[f][1],'error':repr(error),'status':'FAILED'})
 passed=len(records)==len(cases) and all(r.get('exitCode')==0 and r.get('status')=='LIQUID_UEFI_CASE_PASSED' for r in records) and hashes()==original
 summary={'finishedAt':datetime.now().astimezone().isoformat(),'status':'LIQUID_FUNCTIONAL_SUITE_PASSED' if passed else 'LIQUID_FUNCTIONAL_SUITE_FAILED','stageSHA256':original,'cases':records,'physicalUEFITest':False,'actualOSBootTested':False,'performanceMeasuredSeparately':True}
 out=run/'summary.json';out.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':summary['status'],'cases':len(records),'summary':str(out)}),flush=True)
 return 0 if passed else 1
if __name__=='__main__':sys.exit(main())
