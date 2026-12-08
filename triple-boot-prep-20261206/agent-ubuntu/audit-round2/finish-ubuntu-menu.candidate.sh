#!/usr/bin/env bash
# Candidate reviewed in Windows only. Use in the installed Ubuntu after a desktop boot.
# --check reads only; --apply changes backed-up GRUB files on the verified ext4 root.
# --rollback BACKUP restores this invocation's menu only, after hash/identity checks.
set -euo pipefail
export LC_ALL=C
ROOT_PARTUUID=d3029082-0e07-4125-ad27-d8df9e35579a
ESP_PARTUUID=41da0cd0-3d14-4b4a-b951-ad0241214134
ESP_UUID=48D3-39D7
mode=${1:---check}
case "$mode" in
    --check|--apply) [[ $# -le 1 ]] || exit 2 ;;
    --rollback) [[ $# -eq 2 ]] || { echo 'Usage: --rollback /var/backups/triboot-round2-*'; exit 2; } ;;
    *) echo 'Usage: sudo bash finish-ubuntu-menu.candidate.sh [--check|--apply|--rollback BACKUP]'; exit 2 ;;
esac
fail() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
for cmd in uname findmnt blkid readlink blockdev lsblk mountpoint grub-mkconfig grub-script-check grub-mkrelpath sha256sum grep tail dirname cat mkdir cp mv rm rmdir chmod chown mktemp date find stat; do
    command -v "$cmd" >/dev/null || fail "Missing required command: $cmd"
done
[[ $EUID -eq 0 ]] || fail 'Use sudo, including --check, for uncached block-device identification.'
[[ $(uname -m) == x86_64 && -d /sys/firmware/efi ]] || fail 'Requires x86_64 Ubuntu booted via UEFI.'
[[ -r /etc/os-release ]] || fail 'Cannot identify the installed OS.'
# shellcheck disable=SC1091
. /etc/os-release
[[ ${ID:-} == ubuntu && ${VERSION_ID:-} == 26.04 ]] || fail 'Requires installed Ubuntu 26.04.'
rootdev=$(readlink -f -- "$(findmnt -n -o SOURCE -M /)")
[[ -b $rootdev && $(findmnt -n -o FSTYPE -M /) == ext4 ]] || fail 'Root is not a block-backed installed ext4 filesystem.'
[[ $(blkid -c /dev/null -s PARTUUID -o value "$rootdev") == "$ROOT_PARTUUID" ]] || fail 'Wrong root PARTUUID; never run in Live/chroot/another installation.'
mountpoint -q /boot/efi || fail '/boot/efi is not a mountpoint.'
espdev=$(readlink -f -- "$(findmnt -n -o SOURCE -M /boot/efi)")
[[ -b $espdev && $(blkid -c /dev/null -s PARTUUID -o value "$espdev") == "$ESP_PARTUUID" ]] || fail 'Wrong shared ESP PARTUUID.'
[[ $(blkid -p -s UUID -o value "$espdev") == "$ESP_UUID" && $(blkid -p -s TYPE -o value "$espdev") == vfat ]] || fail 'Shared ESP filesystem/UUID changed.'
[[ $(lsblk -dn -o PARTTYPE "$espdev") == c12a7328-f81f-11d2-ba4b-00a0c93ec93b ]] || fail 'Shared ESP GPT type changed.'
check_tuple() {
    local part=$1 bytes=$2 offset=$3 disk_guid=$4 model=$5 parent disk start actual_model
    parent=$(lsblk -dn -o PKNAME "$part")
    [[ $parent =~ ^[a-zA-Z0-9._-]+$ ]] || fail "Ambiguous physical parent: $part"
    disk="/dev/$parent"
    read -r start < "/sys/class/block/${part##*/}/start"
    read -r actual_model < <(lsblk -dn -o MODEL "$disk")
    [[ $(blockdev --getsize64 "$part") == "$bytes" && $((start * 512)) == "$offset" && $(blockdev --getsize64 "$disk") == 1024209543168 ]] || fail "Size/offset tuple differs: $part"
    [[ $(blkid -p -s PTUUID -o value "$disk") == "$disk_guid" && $actual_model == "$model" ]] || fail "Physical disk identity differs: $part"
}
check_tuple "$rootdev" 161061273600 755774070784 075b9fae-1072-4916-ac78-a7bc3d57e005 'HYV1TBX3(HXY)'
check_tuple "$espdev" 4089446400 20480 76cc1c41-b6e8-4d22-8dc2-7672c4a1bef9 'YMTC PC450-1TB-B'
for id in "$ROOT_PARTUUID" "$ESP_PARTUUID"; do
    mapfile -t matches < <(blkid -c /dev/null -t PARTUUID="$id" -o device)
    [[ ${#matches[@]} -eq 1 ]] || fail "Missing/duplicate PARTUUID: $id"
done
mapfile -t matches < <(blkid -c /dev/null -t UUID="$ESP_UUID" -o device)
[[ ${#matches[@]} -eq 1 ]] || fail 'Shared ESP filesystem UUID is ambiguous for GRUB search.'
for path in /etc /etc/grub.d /etc/default /boot/grub /var/backups; do
    [[ -d $path && ! -L $path ]] || fail "Missing directory or unsupported symlink: $path"
    [[ $(readlink -f -- "$(findmnt -n -o SOURCE -T "$path")") == "$rootdev" ]] || fail "Directory is outside verified root: $path"
done
for path in /etc/default/grub /boot/grub/grub.cfg; do
    [[ -s $path && ! -L $path ]] || fail "Missing or symlinked system file: $path"
done
for path in /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /boot/efi/EFI/OC/OpenCore.efi /boot/efi/EFI/OC/config.plist /boot/efi/EFI/ubuntu/grubx64.efi; do
    [[ -s $path && ! -L $path ]] || fail "Required shared-ESP file absent: $path"
done
protected_before=$(sha256sum /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /boot/efi/EFI/OC/OpenCore.efi /boot/efi/EFI/OC/config.plist /boot/efi/EFI/ubuntu/grubx64.efi)
config=/etc/grub.d/06_triboot
defaults=/etc/default/grub.d/99-triboot.cfg
theme=/boot/grub/themes/triboot
if [[ $mode == --rollback ]]; then
    backup=$(readlink -e -- "$2")
    [[ $backup == /var/backups/triboot-round2-* && -d $backup && ! -L $2 ]] || fail 'Not a canonical round-2 backup directory.'
    [[ $(stat -c %u "$backup") == 0 && $(stat -c %a "$backup") == 700 ]] || fail 'Backup must be root-owned and mode 0700.'
    [[ $(cat "$backup/marker") == TRIBOOT-ROUND2-V1 && $(cat "$backup/state") == applied ]] || fail 'Backup is not an applied round-2 transaction.'
    (cd / && sha256sum -c "$backup/applied.sha256") || fail 'Managed files changed since apply; preserve and review them manually.'
    grub-script-check "$backup/grub.cfg"
    restore=''
    rollback_cleanup() {
        local status=$?
        trap - EXIT INT TERM
        set +e
        [[ -z $restore || ! -f $restore ]] || rm -f -- "$restore"
        if [[ $status -ne 0 ]]; then
            printf 'STOP: restore did not finish; inspect managed files and retained backup before reboot: %s\n' "$backup" >&2
        fi
        exit "$status"
    }
    trap rollback_cleanup EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    restore=$(mktemp /boot/grub/.triboot-restore.XXXXXX)
    cp -a -- "$backup/grub.cfg" "$restore"
    mv -f -- "$restore" /boot/grub/grub.cfg
    # Undo uses the exact managed files whose current hashes were checked above.
    rm -f -- "$config" "$defaults"
    rm -rf -- "$theme"
    printf 'rolled-back\n' > "$backup/state"
    trap - EXIT INT TERM
    printf 'Previous grub.cfg restored; managed files removed. Backup kept: %s\n' "$backup"
    echo 'Run --check before applying again. No shared-ESP/NVRAM change was made.'
    exit 0
fi
scriptdir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
assets="$scriptdir/boot-theme"
[[ -d $assets && -s $scriptdir/boot-theme.sha256 ]] || fail 'Put the reviewed boot-theme directory and boot-theme.sha256 beside this script.'
[[ -z $(find "$assets" -type l -print -quit) ]] || fail 'Theme contains symlinks.'
for file in theme.txt background.png triboot28.pf2 triboot36.pf2 icons/windows.png icons/macos.png icons/ubuntu.png select_c.png select_n.png select_s.png select_e.png select_w.png select_ne.png select_nw.png select_se.png select_sw.png; do
    [[ -s $assets/$file ]] || fail "Missing theme resource: $file"
done
(cd "$assets" && sha256sum -c "$scriptdir/boot-theme.sha256") || fail 'Theme differs from round-2 reviewed resources.'
for path in /etc/grub.d/06_windows_macos "$config" "$defaults" "$theme"; do
    [[ ! -e $path && ! -L $path ]] || fail "Existing custom file/theme; do not overwrite: $path"
done
for path in /etc/default/grub.d /boot/grub/themes; do
    [[ ! -L $path && ( ! -e $path || -d $path ) ]] || fail "Unsupported directory: $path"
done
echo "PASS: installed root $rootdev; shared ESP $espdev; loaders and reviewed theme match."
[[ $mode == --apply ]] || { echo 'Read-only check complete. --apply changes GRUB files on the installed ext4 root.'; exit 0; }
# All variables and cleanup handlers exist BEFORE the first write, including mkdir/mktemp.
backup=''; stage=''; touched=false; cfg_replaced=false; config_owned=false; defaults_owned=false; theme_owned=false
rollback_on_exit() {
    local status=$? recovery_failed=0
    trap - EXIT INT TERM
    set +e
    if [[ $status -ne 0 && $touched == true ]]; then
        if [[ $cfg_replaced == true ]]; then
            cp -a -- "$backup/grub.cfg" "$stage/restore.cfg" && mv -f -- "$stage/restore.cfg" /boot/grub/grub.cfg || recovery_failed=1
        fi
        if [[ $config_owned == true ]]; then rm -f -- "$config" || recovery_failed=1; fi
        if [[ $defaults_owned == true ]]; then rm -f -- "$defaults" || recovery_failed=1; fi
        if [[ $theme_owned == true ]]; then rm -rf -- "$theme" || recovery_failed=1; fi
        printf 'Apply failed; previous menu kept/restored. Backup: %s\n' "$backup" >&2
        [[ $recovery_failed -eq 0 ]] || { echo 'STOP: automatic rollback incomplete; use the retained backup before reboot.' >&2; status=1; }
    fi
    if [[ -n $stage && -d $stage ]]; then rmdir -- "$stage" 2>/dev/null || true; fi
    exit "$status"
}
trap rollback_on_exit EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
umask 077
backup=$(mktemp -d "/var/backups/triboot-round2-$(date +%Y%m%d-%H%M%S).XXXXXX")
cp -a -- /etc/default/grub "$backup/default-grub"
cp -a -- /boot/grub/grub.cfg "$backup/grub.cfg"
printf 'TRIBOOT-ROUND2-V1\n' > "$backup/marker"
printf 'preparing\n' > "$backup/state"
stage=$(mktemp -d /boot/grub/.triboot-stage.XXXXXX)
mkdir -p -- /etc/default/grub.d /boot/grub/themes
# These exact destinations were absent before this invocation. Preserve all pre-existing configuration.
touched=true
theme_owned=true
cp -a -- "$assets" "$theme"
# A read-only NTFS source is allowed; normalize copied ownership/modes on ext4.
chown -R root:root -- "$theme"
find "$theme" -type d -exec chmod 0755 {} +
find "$theme" -type f -exec chmod 0644 {} +
config_owned=true
( set -o noclobber; cat > "$config" <<'GRUBGEN'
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
)
chmod 0755 "$config"
defaults_owned=true
( set -o noclobber; cat > "$defaults" <<'GRUBDEFAULT'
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
)
grub-mkconfig -o "$stage/grub.cfg"
grub-script-check "$stage/grub.cfg"
mapfile -t entries < <(grep '^menuentry ' "$stage/grub.cfg")
[[ ${#entries[@]} -ge 3 && ${entries[0]} == *triboot-windows* && ${entries[1]} == *triboot-macos* && ${entries[2]} == *Ubuntu* && ${entries[2]} == *'--class ubuntu'* ]] || fail 'Generated top-level menu order/native Ubuntu entry is unexpected.'
rootfsuuid=$(blkid -p -s UUID -o value "$rootdev")
grep -Fq -- "root=UUID=$rootfsuuid" "$stage/grub.cfg" || fail 'Native Ubuntu entry does not reference the actual installed root UUID.'
grep -Eq 'set default="?triboot-windows"?' "$stage/grub.cfg" || fail 'Stable Windows default ID absent from generated menu.'
[[ $protected_before == "$(sha256sum /boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /boot/efi/EFI/OC/OpenCore.efi /boot/efi/EFI/OC/config.plist /boot/efi/EFI/ubuntu/grubx64.efi)" ]] || fail 'Protected shared-ESP files changed unexpectedly.'
# Same-filesystem rename publishes the validated menu. Set flag first to cover termination at rename.
cfg_replaced=true
mv -f -- "$stage/grub.cfg" /boot/grub/grub.cfg
(cd / && sha256sum etc/grub.d/06_triboot etc/default/grub.d/99-triboot.cfg boot/grub/grub.cfg && find boot/grub/themes/triboot -type f -exec sha256sum {} +) > "$backup/applied.sha256"
printf 'applied\n' > "$backup/state"
printf 'Menu ready: Windows default ID, macOS via OpenCore, native Ubuntu; 8 seconds. Backup: %s\n' "$backup"
printf 'To restore after checking the same target: sudo bash %q --rollback %q\n' "${BASH_SOURCE[0]}" "$backup"
echo 'No grub-install, partition edits, shared-ESP writes, NVRAM changes or reboot were performed.'
