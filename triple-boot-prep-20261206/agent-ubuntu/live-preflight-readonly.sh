#!/usr/bin/env bash
# Run only from the Ubuntu live desktop. Reads devices and reports identity; no mounts/writes.
set -euo pipefail
ROOT_PARTUUID=d3029082-0e07-4125-ad27-d8df9e35579a
ESP_PARTUUID=41da0cd0-3d14-4b4a-b951-ad0241214134
if [[ ! -d /sys/firmware/efi ]]; then
  printf '%s\n' 'STOP: this live session is not booted in UEFI mode.' >&2
  exit 1
fi
root_link="/dev/disk/by-partuuid/$ROOT_PARTUUID"
esp_link="/dev/disk/by-partuuid/$ESP_PARTUUID"
if [[ ! -b "$root_link" || ! -b "$esp_link" ]]; then
  printf '%s\n' 'STOP: expected root or ESP PARTUUID is missing.' >&2
  exit 1
fi
root_part=$(readlink -f -- "$root_link")
esp_part=$(readlink -f -- "$esp_link")
root_parent=$(lsblk -dn -o PKNAME -- "$root_part" | xargs)
root_disk="/dev/$root_parent"
root_bytes=$(sudo blockdev --getsize64 "$root_part")
disk_bytes=$(sudo blockdev --getsize64 "$root_disk")
IFS= read -r root_start < "/sys/class/block/${root_part##*/}/start"
root_offset=$((root_start * 512))
root_model=$(lsblk -dn -o MODEL -- "$root_disk" | xargs)
root_fstype=$(sudo blkid -p -s TYPE -o value "$root_part")
esp_fstype=$(sudo blkid -p -s TYPE -o value "$esp_part")
esp_parttype=$(lsblk -dn -o PARTTYPE -- "$esp_part" | xargs)
if [[ "$root_bytes" != 161061273600 || "$root_offset" != 755774070784 || "$disk_bytes" != 1024209543168 || "$root_model" != 'HYV1TBX3(HXY)' ]]; then
  printf '%s\n' 'STOP: root identity tuple differs from the Windows audit.' >&2
  exit 1
fi
if [[ "$esp_fstype" != vfat || "${esp_parttype,,}" != c12a7328-f81f-11d2-ba4b-00a0c93ec93b ]]; then
  printf '%s\n' 'STOP: shared ESP no longer has the expected GPT type and FAT filesystem.' >&2
  exit 1
fi
if [[ "$root_fstype" != ntfs ]]; then
  printf 'STOP: root candidate now has filesystem %s; re-evaluate existing contents before installation.\n' "$root_fstype" >&2
  exit 1
fi
printf 'ROOT candidate (not yet Ubuntu): %s; PARTUUID=%s; bytes=%s; offset=%s; model=%s; filesystem=%s\n' "$root_part" "$ROOT_PARTUUID" "$root_bytes" "$root_offset" "$root_model" "$root_fstype"
printf 'Shared ESP: %s; PARTUUID=%s; filesystem=%s; NEVER FORMAT\n' "$esp_part" "$ESP_PARTUUID" "$esp_fstype"
printf '\nAll physical disks and partitions:\n'
lsblk -b -e 7 -o NAME,PATH,MODEL,SERIAL,TRAN,TYPE,SIZE,FSTYPE,LABEL,PARTUUID,UUID,MOUNTPOINTS
printf '\nRoot disk GPT (read only):\n'
sudo sfdisk --json "$root_disk"
printf '\nCPU / kernel:\n'
lscpu
uname -r
printf '\nGraphics / NVMe / Wi-Fi driver bindings:\n'
lspci -nnk
printf '\nNetwork and radio state:\n'
nmcli device status || true
rfkill list || true
printf '\nRecent NVMe / Intel wireless / graphics messages:\n'
sudo dmesg --color=never | grep -Ei 'nvme|iwlwifi|firmware|nouveau|nvidia|xe |i915|vmd' | tail -n 100 || true
printf '\nPASS: identity matches the pre-install snapshot. This script made no partition, filesystem, bootloader or NVRAM changes.\n'
printf '%s\n' 'Installation still requires manual final-summary review and the shared-ESP custom-menu recovery plan.'
