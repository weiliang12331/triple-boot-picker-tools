#!/auto/busybox sh
# RAM-only migration. The original Ubuntu source is never mounted or modified.
set -eu
BB=/auto/busybox
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH LC_ALL=C
. /auto/config.env
mounted_esp=false
mounted_target=false
success=false
tee_pid=''
bb() { "$BB" "$@"; }
run() {
    cmd=$1; shift
    case "$cmd" in
        sha256sum|head|dd) "$BB" "$cmd" "$@" ;;
        *) /auto/tools/lib/ld-linux-x86-64.so.2 --library-path /auto/tools/lib "/auto/tools/bin/$cmd" "$@" ;;
    esac
}
state() {
    phase=$1
    printf '{"token":"%s","phase":"%s","rootUUID":"%s","targetPARTUUID":"%s","sourcePARTUUID":"%s"}\n' "$TOKEN" "$phase" "$TARGET_FS_UUID" "$TARGET_PARTUUID" "$SOURCE_PARTUUID" > "$AUTO_DIR/state.json.tmp"
    bb sync
    bb mv -f "$AUTO_DIR/state.json.tmp" "$AUTO_DIR/state.json"
    bb sync
}
stop() { echo "STOP: $*" >&2; exit 1; }
unmount_target() {
    if [ "$mounted_target" = true ]; then
        for attempt in 1 2 3; do
            /usr/bin/umount /target/boot/efi 2>/dev/null || true
            for p in run sys proc dev; do /usr/bin/umount -R "/target/$p" 2>/dev/null || true; done
            bb sync
            /usr/bin/umount -R /target 2>/dev/null || true
            if ! /usr/bin/findmnt -rn -M /target >/dev/null; then
                mounted_target=false
                return 0
            fi
            echo "Target unmount retry $attempt" >&2
            bb sleep 2
        done
        return 1
    fi
}
finish() {
    code=$?
    trap - EXIT INT TERM
    set +e
    cleanup_ok=true
    if ! unmount_target; then
        cleanup_ok=false
        echo 'Target mounts remain busy; a forced reboot is forbidden.' >&2
    fi
    if [ "$mounted_esp" = true ]; then
        if [ "$success" != true ]; then
            state FAILED
            echo 'Migration stopped. Original Ubuntu and its EFI remain intact. Returning to Windows.'
        fi
        if [ -n "$tee_pid" ]; then
            exec > /dev/console 2>&1
            wait "$tee_pid" 2>/dev/null || true
        fi
        bb sync
        if bb umount /shared && ! /usr/bin/findmnt -rn -M /shared >/dev/null; then
            mounted_esp=false
        else
            cleanup_ok=false
            echo 'Shared EFI remains mounted; a forced reboot is forbidden.' >&2
        fi
    fi
    bb sync
    # If cleanup failed, let systemd perform its normal shutdown/unmount transaction.
    if [ "$cleanup_ok" != true ]; then
        /usr/bin/systemctl --no-block reboot
        while :; do bb sleep 3600; done
    fi
    # BootNext was one-shot; ordinary firmware default remains Windows.
    /usr/bin/systemctl reboot --force --force
    bb reboot -f
    while :; do bb sleep 3600; done
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
case " $(bb cat /proc/cmdline) " in *" triboot.token=$TOKEN "*) ;; *) stop 'Missing exact authorization token';; esac
[ "$(bb cat /proc/1/comm)" = systemd ] || stop 'Not in the expected systemd initrd'
[ ! -e /sysroot/etc/os-release ] || stop 'An installed root has already been mounted'
/usr/bin/systemctl is-active --quiet sysroot.mount && stop 'sysroot.mount is active'
/usr/sbin/depmod -a "$KERNEL_VERSION"
/usr/sbin/modprobe nvme
/usr/sbin/modprobe ext4
/usr/sbin/modprobe vfat
/usr/bin/udevadm trigger --subsystem-match=block --action=add
/usr/bin/udevadm settle --timeout=90
pick() {
    id=$1
    values=$(run blkid -c /dev/null -t "PARTUUID=$id" -o device)
    set -- $values
    [ "$#" -eq 1 ] || stop "PARTUUID is absent or ambiguous: $id"
    bb readlink -f "$1"
}
SRC=$(pick "$SOURCE_PARTUUID")
DST=$(pick "$TARGET_PARTUUID")
ESP=$(pick "$ESP_PARTUUID")
OLDESP=$(pick "$OLD_ESP_PARTUUID")
FPART=$(pick "$F_PARTUUID")
for part in "$SRC" "$DST" "$ESP" "$OLDESP" "$FPART"; do
    if /usr/bin/findmnt -rn -S "$part" >/dev/null; then stop "Partition already mounted: $part"; fi
done
check_part() {
    part=$1 bytes=$2 offset=$3 disk_guid=$4
    parent=$(run lsblk -dn -o PKNAME "$part")
    case "$parent" in ''|*[!a-zA-Z0-9._-]*) stop 'Ambiguous physical parent';; esac
    disk=/dev/$parent
    [ "$(run blkid -p -s PTUUID -o value "$disk")" = "$disk_guid" ] || stop "Physical GUID mismatch: $part"
    [ "$(run blockdev --getsize64 "$disk")" = 1024209543168 ] || stop 'Physical disk capacity mismatch'
    [ "$(run blockdev --getsize64 "$part")" = "$bytes" ] || stop "Partition size mismatch: $part"
    sectors=$(bb cat "/sys/class/block/${part##*/}/start")
    [ "$((sectors*512))" = "$offset" ] || stop "Partition offset mismatch: $part"
}
check_part "$SRC" 82778783744 941429358592 "$HYV_DISK_GUID"
check_part "$DST" 161061273600 755774070784 "$HYV_DISK_GUID"
check_part "$FPART" 23466082304 916835344384 "$HYV_DISK_GUID"
check_part "$OLDESP" 1127219200 940302139392 "$HYV_DISK_GUID"
check_part "$ESP" 4089446400 20480 "$YMTC_DISK_GUID"
[ "$(run blkid -p -s UUID -o value "$SRC")" = "$SOURCE_FS_UUID" ] || stop 'Source filesystem UUID mismatch'
[ "$(run blkid -p -s TYPE -o value "$SRC")" = ext4 ] || stop 'Source is not ext4'
[ "$(run blkid -p -s TYPE -o value "$DST")" = ntfs ] || stop 'Target is not the reviewed empty NTFS partition; refusing an automatic retry'
[ "$(run blkid -p -s UUID -o value "$ESP")" = "$ESP_UUID" ] || stop 'Shared ESP filesystem mismatch'
bb mkdir -p /shared /target
bb mount -t vfat -o rw,umask=0077 "$ESP" /shared
mounted_esp=true
AUTO_DIR=/shared/EFI/triboot-auto
[ -s "$AUTO_DIR/ARMED" ] || stop 'Automatic job is not armed'
[ "$(bb cat "$AUTO_DIR/ARMED")" = "$TOKEN" ] || stop 'Armed marker mismatch'
bb grep -Eq '"phase"[[:space:]]*:[[:space:]]*"START_REQUESTED"' "$AUTO_DIR/state.json" || stop 'Windows has not requested this exact automatic run'
(cd "$AUTO_DIR" && bb sha256sum -c payload.sha256) || stop 'Staged payload verification failed'
for name in Microsoft/Boot/bootmgfw.efi OC/OpenCore.efi OC/config.plist; do
    [ -s "/shared/EFI/$name" ] || stop "Protected loader missing: $name"
done
(cd /shared && bb sha256sum -c "$AUTO_DIR/protected.sha256") || stop 'Protected EFI baseline differs'
bb mv "$AUTO_DIR/ARMED" "$AUTO_DIR/RUNNING"
state MIGRATING
bb mkfifo /run/triboot-log
bb tee -a "$AUTO_DIR/migration.log" < /run/triboot-log &
tee_pid=$!
exec > /run/triboot-log 2>&1
printf '\nAUTOMATIC UBUNTU MIGRATION - do not power off\n'
echo "Source $SRC -> reviewed 150GiB target $DST"
echo 'Checking source without writing it.'
set +e
run e2fsck -f -n "$SRC"
check=$?
set -e
[ "$check" -eq 0 ] || stop "Read-only source check failed: $check"
actual=$(run sha256sum "$SRC"); actual=${actual%% *}
[ "$actual" = "$SOURCE_RAW_SHA256" ] || stop 'Source differs from the fully verified backup'
echo 'Copying the complete installed Ubuntu. The source remains untouched.'
run dd "if=$SRC" "of=$DST" bs=16M iflag=fullblock conv=fsync
actual=$(run head -c 82778783744 "$DST" | run sha256sum); actual=${actual%% *}
[ "$actual" = "$SOURCE_RAW_SHA256" ] || stop 'Cloned target byte hash mismatch'
echo 'Complete clone byte hash matches. Assigning an independent filesystem UUID.'
run tune2fs -U "$TARGET_FS_UUID" "$DST"
set +e
run e2fsck -f -p "$DST"
check=$?
set -e
[ "$check" -eq 0 ] || [ "$check" -eq 1 ] || stop "Target filesystem check failed: $check"
run resize2fs "$DST"
set +e
run e2fsck -f -n "$DST"
check=$?
set -e
[ "$check" -eq 0 ] || stop "Expanded target check is not clean: $check"
parent=$(run lsblk -dn -o PKNAME "$DST")
partnum=$(bb cat "/sys/class/block/${DST##*/}/partition")
[ "$partnum" = 2 ] || stop 'Reviewed destination partition number changed'
run sfdisk --part-type "/dev/$parent" "$partnum" 0fc63daf-8483-4772-8e79-3d69d8477de4
/usr/bin/udevadm trigger --subsystem-match=block --action=change
/usr/bin/udevadm settle --timeout=60
[ "$(run blkid -p -s UUID -o value "$DST")" = "$TARGET_FS_UUID" ] || stop 'Independent target UUID was not retained'
echo 'Configuring the migrated system and rebuilding its native boot files.'
bb mount -t ext4 -o rw "$DST" /target
mounted_target=true
bb mkdir -p /target/opt/triboot-auto /target/boot/efi /target/run /target/dev /target/proc /target/sys
bb cp -a /auto/config.env /target/opt/triboot-auto/config.env
bb cp -a "$AUTO_DIR/payload/." /target/opt/triboot-auto/
bb cp -a "$AUTO_DIR/apps.tar" /target/opt/triboot-auto/apps.tar
/usr/bin/mount --bind /shared /target/boot/efi
/usr/bin/mount --rbind /dev /target/dev
/usr/bin/mount --make-rslave /target/dev
/usr/bin/mount -t proc proc /target/proc
/usr/bin/mount --rbind /sys /target/sys
/usr/bin/mount --make-rslave /target/sys
/usr/bin/mount -t tmpfs tmpfs /target/run
bb chroot /target /bin/bash /opt/triboot-auto/finalize-target.sh
bb sync
# Copy only the reviewed Ubuntu loader family. Microsoft/OpenCore are protected.
for name in shimx64.efi grubx64.efi mmx64.efi BOOTX64.CSV; do
    bb cp "/auto/payload/installed-efi/$name" "/shared/EFI/ubuntu/$name.new"
    bb mv -f "/shared/EFI/ubuntu/$name.new" "/shared/EFI/ubuntu/$name"
done
printf 'search.fs_uuid %s root\nset prefix=($root)/boot/grub\nconfigfile $prefix/grub.cfg\n' "$TARGET_FS_UUID" > /shared/EFI/ubuntu/grub.cfg.new
bb mv -f /shared/EFI/ubuntu/grub.cfg.new /shared/EFI/ubuntu/grub.cfg
(cd /shared && bb sha256sum -c "$AUTO_DIR/protected.sha256") || stop 'Protected Windows/OpenCore file changed'
# The original EFI and Ubuntu source partitions still exist for rollback.
bb umount /target/boot/efi
unmount_target
set +e
run e2fsck -f -n "$DST"
check=$?
set -e
[ "$check" -eq 0 ] || stop "Post-configuration target is not clean: $check"
state MIGRATED
bb rm -f "$AUTO_DIR/RUNNING"
echo 'MIGRATION VERIFIED. Returning to Windows for the automatic native boot test.'
success=true
exit 0
