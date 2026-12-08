#!/auto/busybox sh
# Target-only offline check and application diagnostic correction. Never clone or resize.
set -eu
BB=/auto/busybox
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH LC_ALL=C
. /auto/config.env
mounted_esp=false
mounted_target=false
success=false
tee_pid=''
DST=''
bb() { "$BB" "$@"; }
run() {
    cmd=$1; shift
    case "$cmd" in
        sha256sum|head|dd) "$BB" "$cmd" "$@" ;;
        *) /auto/tools/lib/ld-linux-x86-64.so.2 --library-path /auto/tools/lib "/auto/tools/bin/$cmd" "$@" ;;
    esac
}
stop() { echo "STOP: $*" >&2; exit 1; }
state() {
    printf '{"token":"%s","phase":"%s","rootUUID":"%s","repairID":"%s"}\n' "$TOKEN" "$1" "$TARGET_FS_UUID" "$APP_REPAIR_ID" > "$AUTO_DIR/state.json.application-retry.tmp"
    bb sync
    bb mv -f "$AUTO_DIR/state.json.application-retry.tmp" "$AUTO_DIR/state.json"
    bb sync
}
unmount_target() {
    if [ "$mounted_target" = true ]; then
        bb sync
        /usr/bin/umount /target || return 1
        ! /usr/bin/findmnt -rn -M /target >/dev/null || return 1
        ! /usr/bin/findmnt -rn -S "$DST" >/dev/null || return 1
        mounted_target=false
    fi
}
finish() {
    trap - EXIT INT TERM
    set +e
    clean=true
    unmount_target || clean=false
    if [ "$mounted_esp" = true ]; then
        if [ "$success" != true ]; then
            state FAILED
            echo 'Application repair stopped; original Ubuntu, its EFI and F remain intact.'
        fi
        if [ -n "$tee_pid" ]; then
            exec >/dev/console 2>&1
            wait "$tee_pid" 2>/dev/null || true
        fi
        bb sync
        if bb umount /shared && ! /usr/bin/findmnt -rn -M /shared >/dev/null; then
            mounted_esp=false
        else
            clean=false
        fi
    fi
    bb sync
    if [ "$clean" = true ]; then
        /usr/bin/systemctl reboot --force --force
        bb reboot -f
    else
        echo 'Using normal systemd shutdown because an unmount did not complete.' >/dev/console
        /usr/bin/systemctl --no-block reboot
    fi
    while :; do bb sleep 3600; done
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
case " $(bb cat /proc/cmdline) " in *" triboot.token=$TOKEN "*) ;; *) stop 'Authorization token missing';; esac
[ "$(bb cat /proc/1/comm)" = systemd ] || stop 'Not systemd RAM maintenance'
[ ! -e /sysroot/etc/os-release ] || stop 'Installed root already mounted'
/usr/bin/systemctl is-active --quiet sysroot.mount && stop 'Installed root mount is active'
/usr/sbin/depmod -a "$KERNEL_VERSION"
for module in nvme ext4 vfat; do /usr/sbin/modprobe "$module"; done
/usr/bin/udevadm trigger --subsystem-match=block --action=add
/usr/bin/udevadm settle --timeout=90
pick() {
    found=$(run blkid -c /dev/null -t "PARTUUID=$1" -o device)
    set -- $found
    [ "$#" -eq 1 ] || stop 'Partition is absent or ambiguous'
    bb readlink -f "$1"
}
check_part() {
    part=$1 bytes=$2 offset=$3 expected_disk=$4
    parent=$(run lsblk -dn -o PKNAME "$part")
    case "$parent" in ''|*[!a-zA-Z0-9._-]*) stop 'Invalid disk parent';; esac
    [ "$(run blkid -p -s PTUUID -o value "/dev/$parent")" = "$expected_disk" ] || stop 'Physical disk GUID mismatch'
    [ "$(run blockdev --getsize64 "/dev/$parent")" = 1024209543168 ] || stop 'Disk capacity changed'
    [ "$(run blockdev --getsize64 "$part")" = "$bytes" ] || stop 'Partition capacity changed'
    sectors=$(bb cat "/sys/class/block/${part##*/}/start")
    [ "$((sectors*512))" = "$offset" ] || stop 'Partition offset changed'
    ! /usr/bin/findmnt -rn -S "$part" >/dev/null || stop 'Reviewed partition is already mounted'
}
SRC=$(pick "$SOURCE_PARTUUID")
DST=$(pick "$TARGET_PARTUUID")
ESP=$(pick "$ESP_PARTUUID")
OLDESP=$(pick "$OLD_ESP_PARTUUID")
FPART=$(pick "$F_PARTUUID")
check_part "$SRC" 82778783744 941429358592 "$HYV_DISK_GUID"
check_part "$DST" 161061273600 755774070784 "$HYV_DISK_GUID"
check_part "$ESP" 4089446400 20480 "$YMTC_DISK_GUID"
check_part "$OLDESP" 1127219200 940302139392 "$HYV_DISK_GUID"
check_part "$FPART" 23466082304 916835344384 "$HYV_DISK_GUID"
[ "$(run blkid -p -s UUID -o value "$SRC")" = "$SOURCE_FS_UUID" ] || stop 'Original Ubuntu identity mismatch'
[ "$(run blkid -p -s UUID -o value "$DST")" = "$TARGET_FS_UUID" ] || stop 'Migrated Ubuntu identity mismatch'
[ "$(run blkid -p -s TYPE -o value "$DST")" = ext4 ] || stop 'Target is not ext4'
[ "$(run blkid -p -s UUID -o value "$ESP")" = "$ESP_UUID" ] || stop 'Shared EFI identity mismatch'
bb mkdir -p /shared /target
bb mount -t vfat -o rw,umask=0077 "$ESP" /shared
mounted_esp=true
AUTO_DIR=/shared/EFI/triboot-auto
AP=$AUTO_DIR/app-web-retry
[ "$(bb cat "$AUTO_DIR/APPS_RETRY_ARMED")" = "$TOKEN" ] || stop 'Application retry is not armed'
bb grep -Eq '"phase"[[:space:]]*:[[:space:]]*"APP_REPAIR_REQUESTED"' "$AUTO_DIR/state.json" || stop 'Wrong retry phase'
(cd "$AP" && bb sha256sum -c files.sha256) || stop 'Application repair payload hash mismatch'
(cd /shared && bb sha256sum -c "$AUTO_DIR/protected.sha256") || stop 'Protected EFI file changed'
bb mv "$AUTO_DIR/APPS_RETRY_ARMED" "$AUTO_DIR/APPS_RETRY_RUNNING"
# Restore the exact normal target stub before any installed-system changes.
bb cp "$AP/normal-grub.cfg" /shared/EFI/ubuntu/grub.cfg.application-retry.tmp
bb mv -f /shared/EFI/ubuntu/grub.cfg.application-retry.tmp /shared/EFI/ubuntu/grub.cfg
state APP_REPAIR_RUNNING
bb mkfifo /run/triboot-app-repair-log
bb tee -a "$AUTO_DIR/app-repair.log" </run/triboot-app-repair-log &
tee_pid=$!
exec >/run/triboot-app-repair-log 2>&1
printf '\nOFFLINE APPLICATION CORRECTION - keep power connected\n'
echo 'Only the migrated 150GiB Ubuntu is checked and patched; no cloning or partition resizing.'
set +e
run e2fsck -f -p "$DST"
check=$?
set -e
[ "$check" -eq 0 ] || [ "$check" -eq 1 ] || stop "Initial offline filesystem check failed: $check"
run e2fsck -f -n "$DST"
bb mount -t ext4 -o rw "$DST" /target
mounted_target=true
[ "$(bb cat /target/etc/triboot-auto.enabled)" = "$TOKEN" ] || stop 'Installed authorization marker differs'
[ "$(bb cat /target/var/lib/triboot-auto/firstboot-attempted)" = "$TOKEN" ] || stop 'Prior attempt marker differs'
[ ! -e /target/var/lib/triboot-auto/firstboot-complete ] || stop 'Applications already marked complete'
actual=$(bb sha256sum /target/opt/triboot-auto/firstboot.sh); actual=${actual%% *}
[ "$actual" = "$FIRSTBOOT_SCRIPT_SHA256" ] || stop 'Installed firstboot script changed'
TD=/target/opt/triboot-app-web-retry-20261207
BACKUP=/target/var/backups/triboot-app-web-retry-20261207
[ ! -e "$TD" ] && [ ! -e "$BACKUP" ] || stop 'Prior repair directory exists; inspect instead of retrying'
bb mkdir -m 0700 "$TD" "$BACKUP"
for name in rebuild-apps-archive.py patch.json installer.py manifest.json SHA256SUMS; do bb cp "$AP/$name" "$TD/$name"; done
bb cp /target/boot/grub/grubenv "$BACKUP/grubenv"
bb cp /target/var/lib/triboot-auto/firstboot-attempted "$BACKUP/firstboot-attempted"
echo 'Rebuilding the local application archive with only the reviewed browser-cookie probe and checksum changes.'
bb chroot /target /usr/bin/python3 /opt/triboot-app-web-retry-20261207/rebuild-apps-archive.py --source /opt/triboot-auto/apps.tar --destination /opt/triboot-auto/apps.tar.application-retry.new --patch-directory /opt/triboot-app-web-retry-20261207 --report /opt/triboot-app-web-retry-20261207/archive-build-result.json
actual=$(bb sha256sum /target/opt/triboot-auto/apps.tar.application-retry.new); actual=${actual%% *}
[ "$actual" = "$PATCHED_APPS_SHA256" ] || stop 'Corrected complete archive hash differs'
bb mv /target/opt/triboot-auto/apps.tar "$BACKUP/apps.tar"
bb mv /target/opt/triboot-auto/apps.tar.application-retry.new /target/opt/triboot-auto/apps.tar
bb chroot /target /usr/bin/grub-editenv /boot/grub/grubenv set "next_entry=gnulinux-simple-$TARGET_FS_UUID"
bb rm /target/var/lib/triboot-auto/firstboot-attempted
bb cp "$TD/archive-build-result.json" "$AUTO_DIR/app-repair-archive.json"
bb sync
unmount_target || stop 'Target could not be cleanly unmounted; no offline proof will be issued'
! /usr/bin/findmnt -rn -S "$DST" >/dev/null || stop 'Target remains mounted before final fsck'
echo 'Checking the unmounted target again after the correction.'
set +e
run e2fsck -f -p "$DST"
check=$?
set -e
[ "$check" -eq 0 ] || [ "$check" -eq 1 ] || stop "Final offline repair failed: $check"
run e2fsck -f -n "$DST"
[ "$(run blkid -p -s UUID -o value "$DST")" = "$TARGET_FS_UUID" ] || stop 'Target UUID changed after repair'
(cd /shared && bb sha256sum -c "$AUTO_DIR/protected.sha256") || stop 'Protected EFI changed'
completed=$(bb date -u '+%Y-%m-%dT%H:%M:%SZ')
printf '{"token":"%s","repairID":"%s","completedAt":"%s","targetPARTUUID":"%s","targetFSUUID":"%s","targetBytes":161061273600,"targetWasUnmountedForFinalCheck":true,"finalReadOnlyFsckExit":0,"patchedArchiveSHA256":"%s","onlyInstallerManifestAndChecksumsChanged":true,"landlockCorrectionRetained":true,"originalUbuntuAndFUntouched":true,"applicationRetestRequired":true}\n' "$TOKEN" "$APP_REPAIR_ID" "$completed" "$TARGET_PARTUUID" "$TARGET_FS_UUID" "$PATCHED_APPS_SHA256" > "$AUTO_DIR/app-repair-result.json.tmp"
bb sync
bb mv -f "$AUTO_DIR/app-repair-result.json.tmp" "$AUTO_DIR/app-repair-result.json"
state MIGRATED
bb rm "$AUTO_DIR/APPS_RETRY_RUNNING"
echo 'OFFLINE CORRECTION VERIFIED. Returning to Windows before a fresh normal Ubuntu application test.'
success=true
exit 0
