#!/usr/bin/env bash
# Candidate for the Ubuntu USB Live desktop. Reads only; never mounts or changes devices.
# Invoke: sudo bash live-preflight-readonly.candidate.sh
set -euo pipefail
export LC_ALL=C
ROOT_PARTUUID=d3029082-0e07-4125-ad27-d8df9e35579a
ESP_PARTUUID=41da0cd0-3d14-4b4a-b951-ad0241214134
USB_PARTUUID=530ffed3-2e7b-4792-af0b-d793b147776c
fail() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
for cmd in uname findmnt mountpoint blkid readlink lsblk blockdev sfdisk lscpu lspci dmesg grep tail; do
    command -v "$cmd" >/dev/null || fail "Missing required read-only command: $cmd"
done
[[ $EUID -eq 0 ]] || fail 'Use sudo bash to obtain uncached block-device identities.'
[[ $(uname -m) == x86_64 && -d /sys/firmware/efi ]] || fail 'This kit requires an x86_64 UEFI Live session.'
[[ $(findmnt -n -o FSTYPE -M /) == overlay ]] || fail 'Run only in the Ubuntu Live desktop, before installation.'
mountpoint -q /cdrom || fail '/cdrom is not the mounted Ubuntu Live medium.'
usbsrc=$(readlink -f -- "$(findmnt -n -o SOURCE -M /cdrom)")
[[ -b $usbsrc && $(blkid -c /dev/null -s PARTUUID -o value "$usbsrc") == "$USB_PARTUUID" ]] || fail 'Live medium is not the reviewed USB partition.'
[[ -s /cdrom/.disk/info ]] || fail 'Live medium .disk/info is absent.'
IFS= read -r info < /cdrom/.disk/info
[[ $info == 'Ubuntu 26.04.1 LTS "Resolute Raccoon" - Release amd64 (20260826)' ]] || fail 'Live medium release differs from the audited snapshot.'
for id in "$ROOT_PARTUUID" "$ESP_PARTUUID"; do
    mapfile -t devices < <(blkid -c /dev/null -t PARTUUID="$id" -o device)
    [[ ${#devices[@]} -eq 1 ]] || fail "PARTUUID missing or duplicated: $id"
done
root_part=$(readlink -f -- "/dev/disk/by-partuuid/$ROOT_PARTUUID")
esp_part=$(readlink -f -- "/dev/disk/by-partuuid/$ESP_PARTUUID")
[[ -b $root_part && -b $esp_part ]] || fail 'Expected root or ESP is not a block device.'
check_tuple() {
    local part=$1 bytes=$2 offset=$3 disk_guid=$4 model=$5 parent disk start actual_model
    parent=$(lsblk -dn -o PKNAME "$part")
    [[ $parent =~ ^[a-zA-Z0-9._-]+$ ]] || fail "Ambiguous physical parent: $part"
    disk="/dev/$parent"
    read -r start < "/sys/class/block/${part##*/}/start"
    read -r actual_model < <(lsblk -dn -o MODEL "$disk")
    [[ $(blockdev --getsize64 "$part") == "$bytes" && $((start * 512)) == "$offset" && $(blockdev --getsize64 "$disk") == 1024209543168 ]] || fail "Size/offset differs: $part"
    [[ $(blkid -p -s PTUUID -o value "$disk") == "$disk_guid" && $actual_model == "$model" ]] || fail "Wrong physical disk: $part"
}
check_tuple "$root_part" 161061273600 755774070784 075b9fae-1072-4916-ac78-a7bc3d57e005 'HYV1TBX3(HXY)'
check_tuple "$esp_part" 4089446400 20480 76cc1c41-b6e8-4d22-8dc2-7672c4a1bef9 'YMTC PC450-1TB-B'
root_fstype=$(blkid -p -s TYPE -o value "$root_part")
[[ $root_fstype == ntfs ]] || fail "Root candidate is now $root_fstype; review existing contents instead of installing."
[[ $(blkid -p -s TYPE -o value "$esp_part") == vfat && $(blkid -p -s UUID -o value "$esp_part") == 48D3-39D7 ]] || fail 'Shared ESP filesystem/UUID differs.'
[[ $(lsblk -dn -o PARTTYPE "$esp_part") == c12a7328-f81f-11d2-ba4b-00a0c93ec93b ]] || fail 'Shared ESP GPT type differs.'
mapfile -t devices < <(blkid -c /dev/null -t UUID=48D3-39D7 -o device)
[[ ${#devices[@]} -eq 1 ]] || fail 'Shared ESP filesystem UUID is duplicated/missing.'
# Refuse an already-mounted candidate. This script never unmounts it automatically.
[[ -z $(lsblk -dn -o MOUNTPOINTS "$root_part") ]] || fail 'Root candidate is mounted; inspect why before entering the installer.'
[[ -z $(lsblk -dn -o MOUNTPOINTS "$esp_part") ]] || fail 'Shared ESP is mounted; inspect why before entering the installer.'
printf 'ROOT candidate: %s; PARTUUID=%s; 161061273600 bytes; offset 755774070784; NTFS, not Ubuntu yet.\n' "$root_part" "$ROOT_PARTUUID"
printf 'Shared ESP: %s; PARTUUID=%s; 4089446400 bytes; FAT UUID=48D3-39D7; NEVER FORMAT.\n' "$esp_part" "$ESP_PARTUUID"
printf '\nPhysical disks and partitions (read only):\n'
lsblk -b -e 7 -o NAME,PATH,MODEL,SERIAL,TRAN,TYPE,SIZE,FSTYPE,LABEL,PARTUUID,UUID,MOUNTPOINTS
printf '\nBoth physical GPT maps (read only):\n'
root_parent=$(lsblk -dn -o PKNAME "$root_part")
esp_parent=$(lsblk -dn -o PKNAME "$esp_part")
sfdisk --json "/dev/$root_parent"
sfdisk --json "/dev/$esp_parent"
printf '\nCPU / kernel / driver bindings:\n'
lscpu
uname -r
lspci -nnk
printf '\nNetwork and radio state:\n'
if command -v nmcli >/dev/null; then nmcli device status || true; else echo 'nmcli unavailable'; fi
if command -v rfkill >/dev/null; then rfkill list || true; else echo 'rfkill unavailable'; fi
printf '\nRecent device messages (manually assess errors):\n'
dmesg --color=never | grep -Ei 'nvme|iwlwifi|firmware|nouveau|nvidia|xe |i915|vmd|I/O error' | tail -n 100 || true
printf '\nPASS: identity checks only. No mount, filesystem, partition, GRUB or NVRAM operation was performed.\n'
printf '%s\n' 'Before manual installation: review driver operation and the final installer summary; format only the verified 150GiB root, never the ESP.'
