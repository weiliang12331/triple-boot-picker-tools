#!/bin/bash
# Runs only inside the verified migrated target, never inside the source installation.
set -euo pipefail
export LC_ALL=C
. /opt/triboot-auto/config.env
[[ $(id -u) == 0 && -s /etc/os-release ]] || exit 1
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 26.04 ]] || exit 1
rootdev=$(readlink -f "/dev/disk/by-uuid/$TARGET_FS_UUID")
[[ $(blkid -c /dev/null -s PARTUUID -o value "$rootdev") == "$TARGET_PARTUUID" ]] || { echo 'Target identity mismatch'; exit 1; }
[[ $(blockdev --getsize64 "$rootdev") == 161061273600 ]] || exit 1
[[ $(blkid -s UUID -o value "/dev/disk/by-partuuid/$ESP_PARTUUID") == "$ESP_UUID" ]] || exit 1
[[ -s /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi && -s /boot/efi/EFI/OC/OpenCore.efi ]] || exit 1
backup=/var/backups/triboot-auto-before
[[ ! -e $backup ]] || exit 1
mkdir -m 0700 "$backup"
cp -a /etc/fstab /etc/default/grub /boot/grub/grub.cfg "$backup/"
python3 - "$SOURCE_FS_UUID" "$TARGET_FS_UUID" "$OLD_ESP_UUID" "$ESP_UUID" <<'PY'
from pathlib import Path
import sys
old,new,oldesp,newesp=sys.argv[1:]
p=Path('/etc/fstab');s=p.read_text();assert s.count(old)==1 and s.count(oldesp)==1
s=s.replace(old,new).replace(oldesp,newesp)
p.write_text(s)
assert old not in s and oldesp not in s
PY
for path in /etc/grub.d/06_triboot /etc/default/grub.d/99-triboot.cfg /boot/grub/themes/triboot; do [[ ! -e $path && ! -L $path ]] || exit 1; done
mkdir -p /etc/default/grub.d /boot/grub/themes /etc/dracut.conf.d /etc/systemd/system/multi-user.target.wants
(cd /opt/triboot-auto/boot-theme && sha256sum -c ../boot-theme.sha256)
cp -a /opt/triboot-auto/boot-theme /boot/grub/themes/triboot
chown -R root:root /boot/grub/themes/triboot
find /boot/grub/themes/triboot -type d -exec chmod 0755 {} +
find /boot/grub/themes/triboot -type f -exec chmod 0644 {} +
cat > /etc/grub.d/06_triboot <<'GRUBGEN'
#!/bin/sh
exec tail -n +3 "$0"
menuentry '1. Windows 11（默认）' --class windows --id triboot-windows {
    insmod part_gpt
    insmod fat
    insmod chain
    search --no-floppy --fs-uuid --set=esp 48D3-39D7
    chainloader ($esp)/EFI/Microsoft/Boot/bootmgfw.efi
}
menuentry '2. macOS（OpenCore）' --class macos --id triboot-macos {
    insmod part_gpt
    insmod fat
    insmod chain
    search --no-floppy --fs-uuid --set=esp 48D3-39D7
    chainloader ($esp)/EFI/OC/OpenCore.efi
}
GRUBGEN
chmod 0755 /etc/grub.d/06_triboot
cat > /etc/default/grub.d/99-triboot.cfg <<'GRUBDEFAULT'
GRUB_DEFAULT=triboot-windows
GRUB_SAVEDEFAULT=false
GRUB_TIMEOUT_STYLE=menu
GRUB_TIMEOUT=8
GRUB_DISABLE_OS_PROBER=true
GRUB_DISABLE_LINUX_UUID=false
GRUB_TERMINAL_OUTPUT=gfxterm
GRUB_GFXMODE=1920x1200,1280x800,auto
GRUB_THEME=/boot/grub/themes/triboot/theme.txt
GRUB_FONT=/boot/grub/themes/triboot/triboot28.pf2
GRUBDEFAULT
cat > /etc/dracut.conf.d/99-triboot-nvidia.conf <<'DRACUT'
# Keep the already installed NVIDIA open driver available at native graphics startup.
add_drivers+=" nvidia nvidia_drm nvidia_modeset nvidia_uvm "
hostonly_cmdline="no"
DRACUT
dpkg-query -W -f='${db:Status-Status}\n' nvidia-driver-620-open | grep -qx installed
depmod -a "$KERNEL_VERSION"
modprobe --set-version "$KERNEL_VERSION" --show-depends nvidia > "$backup/nvidia-module-dependencies.txt"
# Do not embed the maintenance kernel command line or its dedicated initrd target.
dracut --force --no-hostonly --no-hostonly-cmdline --fstab "/boot/initrd.img-$KERNEL_VERSION" "$KERNEL_VERSION"
[[ -s /boot/vmlinuz-$KERNEL_VERSION && -s /boot/initrd.img-$KERNEL_VERSION ]]
grub-mkconfig -o /boot/grub/grub.cfg.auto
grub-script-check /boot/grub/grub.cfg.auto
python3 - "$TARGET_FS_UUID" <<'PY'
from pathlib import Path
import sys
s=Path('/boot/grub/grub.cfg.auto').read_text();entries=[x for x in s.splitlines() if x.startswith('menuentry ')]
assert len(entries)>=3 and 'triboot-windows' in entries[0] and 'triboot-macos' in entries[1] and 'Ubuntu' in entries[2]
assert 'root=UUID='+sys.argv[1] in s
assert 'set default="triboot-windows"' in s or 'set default=triboot-windows' in s
native=[x for x in s.splitlines() if x.lstrip().startswith('linux') and 'recovery' not in x and ' ro ' in x and 'recovery nomodeset' not in x]
assert native and any('nomodeset' not in x and sys.argv[1] in x for x in native)
PY
mv -f /boot/grub/grub.cfg.auto /boot/grub/grub.cfg
grub-editenv /boot/grub/grubenv set "next_entry=gnulinux-simple-$TARGET_FS_UUID"
# A real boot must pass before Windows is allowed to remove the old Ubuntu partitions.
chmod 0755 /opt/triboot-auto/firstboot.sh
install -m 0644 /opt/triboot-auto/triboot-firstboot.service /etc/systemd/system/triboot-firstboot.service
install -m 0644 /opt/triboot-auto/triboot-firstboot-failed.service /etc/systemd/system/triboot-firstboot-failed.service
mkdir -p /etc/systemd/system/graphical.target.wants
ln -s ../triboot-firstboot.service /etc/systemd/system/graphical.target.wants/triboot-firstboot.service
printf '%s\n' "$TOKEN" > /etc/triboot-auto.enabled
python3 - "$TARGET_FS_UUID" "$TARGET_PARTUUID" "$ESP_PARTUUID" <<'PY'
from pathlib import Path
import sys,json,hashlib
files=['/etc/fstab','/etc/default/grub.d/99-triboot.cfg','/etc/grub.d/06_triboot','/boot/grub/grub.cfg','/boot/initrd.img-7.0.0-44-generic','/etc/systemd/system/triboot-firstboot.service']
r={'targetFSUUID':sys.argv[1],'targetPARTUUID':sys.argv[2],'sharedESPPARTUUID':sys.argv[3],'kernel':'7.0.0-44-generic','nvidiaDriverPreserved':'620-open','nativeBootTested':False,'files':[]}
for name in files:
 p=Path(name)
 with p.open('rb') as f:value=hashlib.file_digest(f,'sha256').hexdigest()
 r['files'].append({'path':name,'bytes':p.stat().st_size,'sha256':value})
Path('/boot/efi/EFI/triboot-auto/target-configuration.json').write_text(json.dumps(r,indent=2))
PY
sync
