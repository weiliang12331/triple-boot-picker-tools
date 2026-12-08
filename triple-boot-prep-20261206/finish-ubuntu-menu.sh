#!/usr/bin/env bash
# Run only in the installed Ubuntu, after its first successful desktop boot.
# --check is read-only. --apply writes backed-up GRUB settings, not partitions/NVRAM.
set -euo pipefail
export LC_ALL=C
ROOT_PARTUUID=d3029082-0e07-4125-ad27-d8df9e35579a
ESP_PARTUUID=41da0cd0-3d14-4b4a-b951-ad0241214134
ESP_UUID=48D3-39D7
mode=${1:---check}
case "$mode" in --check|--apply) ;; *) echo 'Usage: sudo bash finish-ubuntu-menu.sh [--check|--apply]'; exit 2;; esac
for cmd in findmnt blkid readlink grub-mkconfig grub-script-check grub-mkrelpath sha256sum; do
    command -v "$cmd" >/dev/null || { echo "Missing required command: $cmd"; exit 1; }
done
[ "$(uname -m)" = x86_64 ] || { echo 'This kit targets x86_64 only'; exit 1; }
rootdev=$(readlink -f "$(findmnt -n -o SOURCE /)")
rootuuid=$(blkid -s PARTUUID -o value "$rootdev" || true)
rootfstype=$(findmnt -n -o FSTYPE /)
[ "${rootuuid,,}" = "$ROOT_PARTUUID" ] && [ "$rootfstype" = ext4 ] || {
    echo "STOP: / must be the installed ext4 root PARTUUID=$ROOT_PARTUUID. Actual: $rootdev $rootuuid $rootfstype"
    echo 'Do not run this in the USB live session or on another root partition.'; exit 1;
}
mountpoint -q /boot/efi || { echo 'STOP: /boot/efi must be mounted'; exit 1; }
espdev=$(readlink -f "$(findmnt -n -o SOURCE -M /boot/efi)")
espuuid=$(blkid -s PARTUUID -o value "$espdev" || true)
espfsuuid=$(blkid -s UUID -o value "$espdev" || true)
[ "${espuuid,,}" = "$ESP_PARTUUID" ] && [ "${espfsuuid^^}" = "$ESP_UUID" ] || {
    echo "STOP: wrong shared EFI partition: $espdev $espuuid $espfsuuid"; exit 1;
}
[ -s /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi ] || { echo 'STOP: Windows loader absent'; exit 1; }
[ -s /boot/efi/EFI/OC/OpenCore.efi ] || { echo 'STOP: OpenCore absent'; exit 1; }
[ -s /boot/efi/EFI/ubuntu/grubx64.efi ] || { echo 'STOP: Ubuntu EFI loader absent'; exit 1; }
scriptdir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
assets="$scriptdir/boot-theme"
for file in theme.txt background.png triboot28.pf2 triboot36.pf2 icons/windows.png icons/macos.png icons/ubuntu.png; do
    [ -s "$assets/$file" ] || { echo "STOP: missing kit theme file $file"; exit 1; }
done
if [ -e /etc/grub.d/06_windows_macos ] || [ -e /etc/grub.d/06_triboot ]; then
    echo 'STOP: older custom GRUB script already exists; preserve it and review before applying this kit.'; exit 1
fi
printf 'Verified installed Ubuntu root %s; shared ESP %s; Windows/OpenCore/Ubuntu loaders exist.\n' "$rootdev" "$espdev"
if [ "$mode" = --check ]; then
    echo 'Read-only preflight passed. To apply the backed-up menu settings use --apply.'; exit 0
fi
[ "$EUID" -eq 0 ] || { echo 'Run --apply through sudo'; exit 1; }
backup="/var/backups/triboot-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup" /etc/default/grub.d /boot/grub/themes
cp -a /etc/default/grub "$backup/default-grub"
cp -a /boot/grub/grub.cfg "$backup/grub.cfg"
[ ! -d /etc/default/grub.d ] || cp -a /etc/default/grub.d "$backup/default-grub.d"
cp -a /boot/efi/EFI/ubuntu "$backup/EFI-ubuntu"
protected_before=$(sha256sum /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /boot/efi/EFI/OC/OpenCore.efi /boot/efi/EFI/OC/config.plist)
[ ! -e /etc/default/grub.d/99-triboot.cfg ] || { echo 'Refusing to overwrite existing 99-triboot.cfg'; exit 1; }
[ ! -e /boot/grub/themes/triboot ] || { echo 'Refusing to overwrite existing theme'; exit 1; }
cp -a "$assets" /boot/grub/themes/triboot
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
GRUB_DEFAULT=0
GRUB_SAVEDEFAULT=false
GRUB_TIMEOUT_STYLE=menu
GRUB_TIMEOUT=8
GRUB_DISABLE_OS_PROBER=true
GRUB_TERMINAL_OUTPUT=gfxterm
GRUB_GFXMODE=1920x1200,1280x800,auto
GRUB_THEME=/boot/grub/themes/triboot/theme.txt
GRUB_FONT=/boot/grub/themes/triboot/triboot28.pf2
GRUBDEFAULT
stage=$(mktemp -d /boot/grub/.triboot-stage.XXXXXX)
restore_on_error() {
    status=$?
    if [ "$status" -ne 0 ]; then
        cp -a "$backup/grub.cfg" /boot/grub/grub.cfg
        # These two configuration files were created by this invocation after absence checks.
        [ ! -f /etc/grub.d/06_triboot ] || chmod -x /etc/grub.d/06_triboot
        [ ! -f /etc/default/grub.d/99-triboot.cfg ] || mv /etc/default/grub.d/99-triboot.cfg "$backup/99-triboot-failed.cfg"
        echo "Menu generation failed. Previous grub.cfg restored; backup: $backup"
    fi
}
trap restore_on_error EXIT
grub-mkconfig -o "$stage/grub.cfg"
grub-script-check "$stage/grub.cfg"
mapfile -t entries < <(grep '^menuentry ' "$stage/grub.cfg")
[ "${#entries[@]}" -ge 3 ] || { echo 'Missing native Ubuntu menu entry'; exit 1; }
[[ ${entries[0]} == *triboot-windows* ]] && [[ ${entries[1]} == *triboot-macos* ]] || {
    echo 'Unexpected menu ordering; previous menu kept'; exit 1;
}
[[ ${entries[2]} == *Ubuntu* ]] || { echo 'Third primary menu entry is not Ubuntu'; exit 1; }
[ "$protected_before" = "$(sha256sum /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /boot/efi/EFI/OC/OpenCore.efi /boot/efi/EFI/OC/config.plist)" ] || {
    echo 'Protected Windows/OpenCore files changed unexpectedly'; exit 1;
}
mv -- "$stage/grub.cfg" /boot/grub/grub.cfg
trap - EXIT
printf 'Menu ready: Windows default, macOS via OpenCore, native Ubuntu, 8-second timeout.\nBackup: %s\n' "$backup"
echo 'No grub-install, partition edits, NVRAM edits or restart were performed. Test all three boot choices at the computer.'
