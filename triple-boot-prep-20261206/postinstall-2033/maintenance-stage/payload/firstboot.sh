#!/bin/bash
set -euo pipefail
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
. /opt/triboot-auto/config.env
AUTO_DIR=/boot/efi/EFI/triboot-auto
LOG=/var/log/triboot-auto-firstboot.log
mkdir -p /var/lib/triboot-auto
[[ ! -e /var/lib/triboot-auto/firstboot-attempted ]] || exit 0
rootdev=$(readlink -f "$(findmnt -n -o SOURCE -M /)")
espdev=$(readlink -f "$(findmnt -n -o SOURCE -M /boot/efi)")
[[ $(blkid -c /dev/null -s PARTUUID -o value "$rootdev") == "$TARGET_PARTUUID" && $(blkid -s UUID -o value "$rootdev") == "$TARGET_FS_UUID" && $(blockdev --getsize64 "$rootdev") == 161061273600 ]] || exit 1
[[ $(blkid -c /dev/null -s PARTUUID -o value "$espdev") == "$ESP_PARTUUID" && $(blkid -s UUID -o value "$espdev") == "$ESP_UUID" ]] || exit 1
python3 - "$AUTO_DIR/state.json" "$TOKEN" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]));assert r['token']==sys.argv[2] and r['phase']=='BOOT_REQUESTED'
PY
printf '%s\n' "$TOKEN" > /var/lib/triboot-auto/firstboot-attempted
exec > >(tee -a "$LOG") 2>&1
state() {
    local phase=$1
    python3 - "$AUTO_DIR/state.json" "$TOKEN" "$phase" "$TARGET_FS_UUID" "${apps_ok:-false}" <<'PY'
from pathlib import Path
import json,sys,os
p=Path(sys.argv[1]);r={'token':sys.argv[2],'phase':sys.argv[3],'rootUUID':sys.argv[4],'appsOK':sys.argv[5]=='true'}
q=p.with_suffix('.json.tmp');q.write_text(json.dumps(r,indent=2));os.sync();q.replace(p);os.sync()
PY
}
finished=false
finish() {
    code=$?
    trap - EXIT
    set +e
    if [[ $finished != true ]]; then state FAILED; fi
    cp -f "$LOG" "$AUTO_DIR/firstboot.log"
    sync
    # Firmware default is still Windows. Return there for safe NTFS/F restoration.
    systemctl --no-block reboot
    exit "$code"
}
trap finish EXIT
printf 'Native Ubuntu migration boot verification: %s\n' "$(date -Is)"
[[ $(uname -r) == "$KERNEL_VERSION" ]] || { echo 'Unexpected running kernel'; exit 1; }
[[ $(findmnt -n -o FSTYPE -M /) == ext4 ]]
! grep -qw nomodeset /proc/cmdline || { echo 'Native boot unexpectedly retained nomodeset'; exit 1; }
gpu_ready=false
for attempt in $(seq 1 24); do
    if timeout 10 nvidia-smi --query-gpu=name,driver_version --format=csv,noheader > "$AUTO_DIR/nvidia-native.txt" 2>&1; then gpu_ready=true; break; fi
    sleep 5
done
cat "$AUTO_DIR/nvidia-native.txt"
[[ $gpu_ready == true ]] || { echo 'Expected installed 620 driver not active'; exit 1; }
nvidia-smi --query-gpu=driver_version --format=csv,noheader > "$AUTO_DIR/nvidia-driver-versions.txt"
python3 - "$AUTO_DIR/nvidia-driver-versions.txt" <<'PY'
from pathlib import Path
import re,sys
versions=Path(sys.argv[1]).read_text().splitlines()
assert versions and all(re.fullmatch(r'620\.[0-9.]+', v.strip()) for v in versions), versions
PY
systemctl is-active display-manager.service | tee "$AUTO_DIR/display-manager-native.txt"
(cd /boot/efi && sha256sum -c "$AUTO_DIR/protected.sha256")
mkdir -p /opt/triboot-auto/apps
python3 - /opt/triboot-auto/apps.tar /opt/triboot-auto/apps <<'PY'
from pathlib import Path,PurePosixPath
import tarfile,sys
with tarfile.open(sys.argv[1]) as t:
 for m in t:
  assert not PurePosixPath(m.name).is_absolute() and '..' not in PurePosixPath(m.name).parts
 t.extractall(sys.argv[2],filter='data')
PY
kit=/opt/triboot-auto/apps/Ubuntu三件套离线安装包-20261206/三件套离线安装包
[[ -s $kit/installer.py && -s $kit/manifest.json ]]
chmod 0755 /opt/triboot-auto /opt/triboot-auto/apps
chmod -R a+rX /opt/triboot-auto/apps
mapfile -t users < <(getent passwd | awk -F: '$3>=1000 && $3<60000 && $6 ~ /^\/home\// && $7 !~ /(nologin|false)$/ {print $1}')
[[ ${#users[@]} == 1 ]] || { echo 'No unambiguous existing desktop account'; exit 1; }
desktop_user=${users[0]}
desktop_home=$(getent passwd "$desktop_user" | cut -d: -f6)
[[ -d $desktop_home && ! -L $desktop_home ]]
# Supply only missing ordinary application libraries, preserving installed NVIDIA/kernel packages.
mapfile -t needed < <(python3 - "$kit/system-dependencies.json" <<'PY'
import json,sys,subprocess
r=json.load(open(sys.argv[1]));names=sorted(set(r['node_packages']+r['magpie_packages']))
for n in names:
 p=subprocess.run(['dpkg-query','-W','-f=${db:Status-Status}',n],capture_output=True,text=True)
 if p.returncode or p.stdout.strip()!='installed':print(n)
PY
)
if [[ ${#needed[@]} -gt 0 ]]; then
    echo 'Installing missing application libraries from configured Ubuntu repositories.'
    timeout 600 apt-get update
    apt-get -s --no-upgrade --no-remove --no-install-recommends install "${needed[@]}" > /var/log/triboot-auto-apt-plan.log
    if grep -Eq '^Remv |^Inst ((lib)?nvidia-|linux-image-|linux-modules-)' /var/log/triboot-auto-apt-plan.log; then
        echo 'APT plan would remove packages or alter the protected NVIDIA/kernel installation.'
        exit 1
    fi
    timeout 1200 apt-get -y --no-upgrade --no-remove --no-install-recommends install "${needed[@]}"
fi
set +e
runuser -u "$desktop_user" -- env HOME="$desktop_home" USER="$desktop_user" LOGNAME="$desktop_user" PATH=/usr/local/bin:/usr/bin:/bin python3 "$kit/installer.py" --install --offline
install_status=$?
runuser -u "$desktop_user" -- env HOME="$desktop_home" USER="$desktop_user" LOGNAME="$desktop_user" PATH=/usr/local/bin:/usr/bin:/bin python3 "$kit/installer.py" --diagnose --web-smoke
diagnose_status=$?
set -e
apps_ok=false
[[ $install_status == 0 && $diagnose_status == 0 ]] && apps_ok=true
python3 - "$AUTO_DIR/native-boot-verification.json" "$TOKEN" "$TARGET_FS_UUID" "$TARGET_PARTUUID" "$ESP_PARTUUID" "$install_status" "$diagnose_status" <<'PY'
from pathlib import Path
import json,sys,subprocess,datetime,hashlib
r={'verifiedAt':datetime.datetime.now().astimezone().isoformat(),'token':sys.argv[2],'rootUUID':sys.argv[3],'rootPARTUUID':sys.argv[4],'espPARTUUID':sys.argv[5],'rootBootedNatively':True,'kernel':subprocess.check_output(['uname','-r'],text=True).strip(),'driverNativeCheckPassed':True,'desktopManagerActive':True,'applicationInstallExit':int(sys.argv[6]),'applicationDiagnoseExit':int(sys.argv[7]),'GUIResolutionVisuallyConfirmed':False,'userLoginOrModelAccountConfigured':False,'kernelCommandLine':Path('/proc/cmdline').read_text().strip()}
r['driverVersions']=Path(sys.argv[1]).with_name('nvidia-driver-versions.txt').read_text().splitlines()
Path(sys.argv[1]).write_text(json.dumps(r,indent=2))
PY
[[ $apps_ok == true && $install_status == 0 && $diagnose_status == 0 ]] || { echo 'Application verification failed; original Ubuntu partitions will be retained.'; exit 1; }
grub-editenv /boot/grub/grubenv set "next_entry=gnulinux-simple-$TARGET_FS_UUID"
state UBUNTU_BOOT_VERIFIED
printf 'done\n' > /var/lib/triboot-auto/firstboot-complete
finished=true
exit 0
