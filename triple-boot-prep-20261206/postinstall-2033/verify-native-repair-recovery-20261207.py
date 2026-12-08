"""Exercise the actual recovery handler with disk-full/interruption fault injection."""
from pathlib import Path
from datetime import datetime
import ast,contextlib,copy,errno,hashlib,io,json,os,runpy,sys,uuid
BASE=Path(__file__).resolve().parent
PKG=BASE/'native-graphical-root-repair-20261207'
SOURCE=PKG/'apply-native-root-fix.py'
raw=SOURCE.read_bytes();tree=ast.parse(raw.decode('utf-8-sig'))
helpers=runpy.run_path(str(SOURCE),run_name='native_recovery_test_helpers')
sha=helpers['sha'];require=helpers['require']
function=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='apply')
handlers=[node for node in ast.walk(function) if isinstance(node,ast.ExceptHandler) and node.name=='error' and isinstance(node.type,ast.Name) and node.type.id=='BaseException']
require(len(handlers)==1,'Expected actual BaseException recovery handler not found')
FIXTURE=(PKG/('recovery-fixture-'+uuid.uuid4().hex)).resolve()
require(FIXTURE.parent==PKG.resolve(),'Unexpected recovery fixture location')
FIXTURE.mkdir()
results=[]
original_cwd=Path.cwd()
try:
    for label,kind,external_change in (('disk-full-receipt',RuntimeError,False),('keyboard-interrupt',KeyboardInterrupt,False),('concurrent-file-change',RuntimeError,True)):
        case=FIXTURE/label;case.mkdir();backup=case/'backup';backup.mkdir();os.chdir(case)
        originals={'file06':b'original Windows/macOS GRUB sources\n','file99':b'original graphical timeout source\n','generated':b'original generated menu\n'}
        changed=[]
        for number,(name,old) in enumerate(originals.items()):
            new=('candidate-'+name+'\n').encode()
            (backup/name).write_bytes(old)
            Path(name).write_bytes(old if name=='generated' else new)
            changed.append((name,sha(new),sha(old)))
        if external_change:Path('file99').write_bytes(b'concurrent independent edit - preserve this\n')
        record={'status':'SIMULATED_NATIVE_REPAIR_FAILURE'}
        save_calls=[]
        def failing_receipt():
            save_calls.append(True)
            raise OSError(errno.ENOSPC,'Injected receipt storage full')
        def confined_atomic(path,data,expected):
            target=Path(path).resolve()
            require(target.parent==case.resolve(),'Test attempted a write outside its fixture')
            require(sha(target.read_bytes())==expected,'File changed before replacement')
            target.write_bytes(data)
        handler=copy.deepcopy(handlers[0])
        module=ast.Module(body=[ast.Try(body=[ast.Raise(exc=ast.Call(func=ast.Name(id='InjectedFailure',ctx=ast.Load()),args=[ast.Constant(value='injected original failure')],keywords=[]),cause=None)],handlers=[handler],orelse=[],finalbody=[])],type_ignores=[])
        ast.fix_missing_locations(module)
        environment={'InjectedFailure':kind,'record':record,'save':failing_receipt,'changed':changed,'backup':backup,
                     'Path':Path,'sha':sha,'name':helpers['name'],'atomic_file':confined_atomic,'require':require,
                     'now':helpers['now'],'json':json,'sys':sys}
        captured=io.StringIO();observed=None
        try:
            with contextlib.redirect_stderr(captured):exec(compile(module,str(SOURCE)+'::isolated-recovery-handler','exec'),environment)
        except BaseException as error:observed=error
        require(isinstance(observed,kind) and str(observed)=='injected original failure','Recovery replaced or swallowed the original exception')
        require(Path('file06').read_bytes()==originals['file06'] and Path('generated').read_bytes()==originals['generated'],'Own files were not restored despite failed receipt writes')
        require(len(save_calls)==2 and len(record.get('recoveryReceiptErrors',[]))==2,'Receipt failures were not handled independently of rollback')
        if external_change:
            require(Path('file99').read_bytes()==b'concurrent independent edit - preserve this\n','Rollback overwrote an unknown concurrent edit')
            require(sum(not item['restored'] for item in record['rollback'])==1,'Concurrent change was not reported')
        else:require(Path('file99').read_bytes()==originals['file99'] and all(item['restored'] for item in record['rollback']),'Rollback did not restore all owned files')
        require('FAILED_WITH_ROLLBACK_REPORT' in captured.getvalue(),'Recovery report fallback did not reach stderr')
        results.append({'case':label,'passed':True,'originalExceptionPreserved':True,'failedReceiptWrites':len(save_calls),'rollbackReport':record['rollback']})
    marker_dir=FIXTURE/'marker-fsync-failure';marker_dir.mkdir();marker=marker_dir/'commit.json'
    original_fsync=os.fsync
    def fail_fsync(fd):raise OSError(errno.ENOSPC,'Injected marker sync failure')
    marker_failed=False
    try:
        os.fsync=fail_fsync
        try:helpers['publish_commit_marker'](marker,b'{"committed":true}\n')
        except OSError as error:marker_failed=error.errno==errno.ENOSPC
    finally:os.fsync=original_fsync
    require(marker_failed and not marker.exists() and not list(marker_dir.glob('.triboot-marker-*')),'A failed marker write left a false applied marker or uncleared temporary')
    results.append({'case':'marker-fsync-failure','passed':True,'falseCommitMarkerAbsent':True,'temporaryCleaned':True})
finally:os.chdir(original_cwd)
report={'observedAt':datetime.now().astimezone().isoformat(),'sourceSHA256':sha(raw),'status':'ISOLATED_RECOVERY_FAULT_INJECTION_PASSED',
        'cases':results,'fixtureDirectory':str(FIXTURE),'nativeApplyExecuted':False,'nativeFilesTouched':False,
        'scope':'Actual source recovery-handler AST and marker helper exercised against confined workspace fixtures. Atomic file metadata/rename and native grub tools were not executed on Linux; this is not native or physical boot acceptance.'}
out=BASE/'boot-final-20261207'/('native-recovery-fault-injection-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex+'.json')
with out.open('x',encoding='utf-8') as handle:json.dump(report,handle,ensure_ascii=False,indent=2);handle.write('\n')
print(json.dumps({'report':str(out),'status':report['status'],'casesPassed':len(results),'nativeApplyExecuted':False,'nativeFilesTouched':False},ensure_ascii=False,indent=2))
