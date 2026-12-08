"""Static checks plus extracted GRUB transaction mock tests. Never run real installer/apply.
All mocked absolute paths are rewritten beneath this script's mock-tests directory.
"""
from pathlib import Path
import subprocess,json,hashlib,struct,difflib,os
from datetime import datetime
OUT=Path(__file__).resolve().parent
BASE=OUT.parent
ORIGINAL=BASE.parent/'finish-ubuntu-menu.sh'
CAND=OUT/'finish-ubuntu-menu.candidate.sh'
LIVE=OUT/'live-preflight-readonly.candidate.sh'
BASH=Path(r'D:\Hermes\runtime\git-2.56.1+1-win32-x64\usr\bin\bash.exe')
# Git Bash uses posix cygdrive /d paths for Windows directories.
def posix(p):
    p=p.resolve();return '/'+p.drive[0].lower()+p.as_posix()[2:]
def run(args):
    env=dict(os.environ);env['PATH']=str(BASH.parent)+os.pathsep+env['PATH']
    p=subprocess.run([str(BASH),'--noprofile','--norc',*args],capture_output=True,env=env)
    return {'exit':p.returncode,'stdout':p.stdout.decode('utf-8','replace'),'stderr':p.stderr.decode('utf-8','replace')}
result={'timestamp':datetime.now().astimezone().isoformat(),'scope':'bash -n on scripts; only extracted transaction code run with fake paths and mocked GRUB/device tools','bash':str(BASH),'syntax':{},'mock_tests':[]}
for p in [ORIGINAL,BASE/'live-preflight-readonly.sh',CAND,LIVE]:result['syntax'][str(p)]=run(['-n',posix(p)])
# Current theme hash manifest and font coverage. This is metadata, not another backup.
theme=Path('H:/EFI/ubuntu/theme')
manifest=[]
for p in sorted(theme.rglob('*')):
    if p.is_file():manifest.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(theme).as_posix())
(OUT/'boot-theme.sha256').write_text('\n'.join(manifest)+'\n',encoding='utf-8')
result['font_coverage']={}
for p in theme.glob('*.pf2'):
    b=p.read_bytes();off=0;points=set()
    while off+8<=len(b):
        tag=b[off:off+4];n=struct.unpack_from('>I',b,off+4)[0]
        if off+8+n>len(b):break
        if tag==b'CHIX':points={struct.unpack_from('>I',b,i)[0] for i in range(off+8,off+8+n,9)}
        off+=8+n
    labels=['1. Windows 11（默认）','2. macOS（OpenCore）','Ubuntu','%d 秒后自动启动 Windows']
    result['font_coverage'][p.name]={'characters':len(points),'missing_from_current_labels':{s:''.join(sorted(set(s)-{chr(c) for c in points})) for s in labels}}
for src,dst in [(ORIGINAL,CAND),(BASE/'live-preflight-readonly.sh',LIVE)]:
    diff=''.join(difflib.unified_diff(src.read_text('utf-8').splitlines(True),dst.read_text('utf-8').splitlines(True),fromfile=str(src),tofile=str(dst)))
    (OUT/(dst.stem+'.diff')).write_text(diff,encoding='utf-8')

candidate=CAND.read_text('utf-8');body=candidate[candidate.index('# All variables and cleanup handlers'):]
original=ORIGINAL.read_text('utf-8');oldbody=original[original.index('backup="/var/backups/'):]
# Temp fixtures have only fake loaders and text resources. No actual theme binary copy.
for kind,test in [('original','copy-theme'),('candidate','copy-theme'),('candidate','chmod-config'),('candidate','stage-mktemp'),('candidate','grub-mkconfig'),('candidate','grub-script-check'),('candidate','publish'),('candidate','publish-and-restore'),('candidate','success')]:
    name=kind+'-'+test
    root=OUT/'mock-tests-v4'/name
    assert not root.exists(),f'Refuse existing fixture: {root}'
    for d in ['var/backups','etc/grub.d','etc/default/grub.d','boot/grub/themes','boot/efi/EFI/Microsoft/Boot','boot/efi/EFI/OC','boot/efi/EFI/ubuntu','assets/icons']:(root/d).mkdir(parents=True,exist_ok=True)
    (root/'etc/default/grub').write_text('BASE DEFAULT\n')
    (root/'boot/grub/grub.cfg').write_text('ORIGINAL MENU\n')
    for f in ['boot/efi/EFI/Microsoft/Boot/bootmgfw.efi','boot/efi/EFI/OC/OpenCore.efi','boot/efi/EFI/OC/config.plist','boot/efi/EFI/ubuntu/grubx64.efi']:(root/f).write_text('PROTECTED '+f)
    (root/'assets/theme.txt').write_text('FAKE THEME\n')
    rootp=posix(root)
    prefix='''#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
fail() { echo "STOP: $*" >&2; exit 1; }
TEST_FAIL=__FAIL__
assets="__ROOT__/assets"
config="__ROOT__/etc/grub.d/06_triboot"
defaults="__ROOT__/etc/default/grub.d/99-triboot.cfg"
theme="__ROOT__/boot/grub/themes/triboot"
rootdev=/dev/FAKE_ROOT
rootfsuuid=FAKE-ROOT-UUID
cp() {
    if [[ $TEST_FAIL == copy-theme && $* == *"$assets"* ]]; then
        command mkdir -p "$theme"; echo PARTIAL > "$theme/partial"; return 55
    fi
    command cp "$@"
}
chmod() {
    if [[ $TEST_FAIL == chmod-config && ${2:-} == "$config" ]]; then return 56; fi
    command chmod "$@"
}
mktemp() {
    if [[ $TEST_FAIL == stage-mktemp && $* == *triboot-stage* ]]; then return 57; fi
    command mktemp "$@"
}
chown() { :; } # NTFS/Git-Bash cannot emulate Linux root ownership; Linux-only check is not asserted.
blkid() { echo FAKE-ROOT-UUID; }
grub-mkconfig() {
    if [[ $TEST_FAIL == grub-mkconfig ]]; then return 58; fi
    cat > "$2" <<'CONFIG'
set default="triboot-windows"
menuentry '1. Windows' --id triboot-windows {
}
menuentry '2. macOS' --id triboot-macos {
}
menuentry 'Ubuntu' --class ubuntu {
 linux /vmlinuz root=UUID=FAKE-ROOT-UUID
}
CONFIG
}
grub-script-check() { [[ $TEST_FAIL != grub-script-check ]]; }
publish_attempted=false
mv() {
    if [[ $* == *triboot-stage* && $* == *grub.cfg* ]]; then
        if [[ $TEST_FAIL == publish-and-restore ]]; then return 59; fi
        if [[ $TEST_FAIL == publish && $publish_attempted == false ]]; then publish_attempted=true; return 59; fi
    fi
    command mv "$@"
}
protected_before=$(sha256sum __PROTECTED__)
'''.replace('__ROOT__',rootp).replace('__FAIL__',test)
    protected=['boot/efi/EFI/Microsoft/Boot/bootmgfw.efi','boot/efi/EFI/OC/OpenCore.efi','boot/efi/EFI/OC/config.plist']
    if kind=='candidate':protected+=['boot/efi/EFI/ubuntu/grubx64.efi']
    prefix=prefix.replace('__PROTECTED__',' '.join('"'+rootp+'/'+x+'"' for x in protected))
    b=body if kind=='candidate' else oldbody
    for path in ['/var/backups','/boot/grub','/boot/efi','/etc/default','/etc/grub.d']:b=b.replace(path,rootp+path)
    b=b.replace('(cd / &&','(cd "'+rootp+'" &&')
    script=root/'mock-transaction.sh';script.write_text(prefix+b,encoding='utf-8',newline='\n')
    outcome=run([posix(script)])
    unchanged=(root/'boot/grub/grub.cfg').read_text()=='ORIGINAL MENU\n'
    leftovers=[x for x in ['etc/grub.d/06_triboot','etc/default/grub.d/99-triboot.cfg','boot/grub/themes/triboot'] if (root/x).exists()]
    expected=(outcome['exit']==0 and len(leftovers)==3 and not unchanged) if test=='success' else (outcome['exit']!=0 and unchanged and not leftovers)
    if kind=='original':expected=outcome['exit']!=0 and unchanged and 'boot/grub/themes/triboot' in leftovers
    row={'name':name,**outcome,'previous_menu_unchanged':unchanged,'managed_leftovers':leftovers,'expected_behavior_observed':expected}
    if kind=='candidate' and test=='success':
        # Run the actual rollback block, rewritten to the same fake root, after success.
        backup=next((root/'var/backups').iterdir())
        undo=candidate[candidate.index('if [[ $mode == --rollback ]]; then'):candidate.index('scriptdir=$(cd')]
        undo=undo.replace('if [[ $mode == --rollback ]]; then','if true; then')
        undo=undo.replace('$(stat -c %u "$backup") == 0','$(stat -c %u "$backup") == "$(id -u)"')
        # Windows ACL emulation reports mode 755 even when chmod 700; skip ONLY this ownership-mode fixture check.
        undo=undo.replace(' && $(stat -c %a "$backup") == 700','')
        for path in ['/var/backups','/boot/grub','/boot/efi','/etc/default','/etc/grub.d']:undo=undo.replace(path,rootp+path)
        undo=undo.replace('(cd / &&','(cd "'+rootp+'" &&')
        undo_script=root/'mock-rollback.sh';undo_script.write_text(prefix+'set -- --rollback "'+posix(backup)+'"\n'+undo,encoding='utf-8')
        rollback=run([posix(undo_script)])
        row['rollback']={**rollback,'previous_menu_restored':(root/'boot/grub/grub.cfg').read_text()=='ORIGINAL MENU\n',
                          'managed_files_removed':not any((root/x).exists() for x in ['etc/grub.d/06_triboot','etc/default/grub.d/99-triboot.cfg','boot/grub/themes/triboot'])}
        row['expected_behavior_observed']=row['expected_behavior_observed'] and rollback['exit']==0 and row['rollback']['previous_menu_restored'] and row['rollback']['managed_files_removed']
    result['mock_tests'].append(row)
result['all_expected']=all(x['expected_behavior_observed'] for x in result['mock_tests']) and all(x['exit']==0 for x in result['syntax'].values())
(OUT/'syntax-and-mock-tests.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
raise SystemExit(0 if result['all_expected'] else 1)
