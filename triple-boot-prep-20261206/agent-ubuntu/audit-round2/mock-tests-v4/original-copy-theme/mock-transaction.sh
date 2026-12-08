#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
fail() { echo "STOP: $*" >&2; exit 1; }
TEST_FAIL=copy-theme
assets="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/assets"
config="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/grub.d/06_triboot"
defaults="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d/99-triboot.cfg"
theme="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/themes/triboot"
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
protected_before=$(sha256sum "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/Microsoft/Boot/bootmgfw.efi" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/OC/OpenCore.efi" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/OC/config.plist")
backup="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/var/backups/triboot-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup" /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/themes
cp -a /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub "$backup/default-grub"
cp -a /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/grub.cfg "$backup/grub.cfg"
[ ! -d /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d ] || cp -a /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d "$backup/default-grub.d"
cp -a /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/ubuntu "$backup/EFI-ubuntu"
protected_before=$(sha256sum /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/OC/OpenCore.efi /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/OC/config.plist)
[ ! -e /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d/99-triboot.cfg ] || { echo 'Refusing to overwrite existing 99-triboot.cfg'; exit 1; }
[ ! -e /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/themes/triboot ] || { echo 'Refusing to overwrite existing theme'; exit 1; }
cp -a "$assets" /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/themes/triboot
cat > /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/grub.d/06_triboot <<'GRUBGEN'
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
chmod 0755 /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/grub.d/06_triboot
cat > /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d/99-triboot.cfg <<'GRUBDEFAULT'
GRUB_DEFAULT=0
GRUB_SAVEDEFAULT=false
GRUB_TIMEOUT_STYLE=menu
GRUB_TIMEOUT=8
GRUB_DISABLE_OS_PROBER=true
GRUB_TERMINAL_OUTPUT=gfxterm
GRUB_GFXMODE=1920x1200,1280x800,auto
GRUB_THEME=/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/themes/triboot/theme.txt
GRUB_FONT=/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/themes/triboot/triboot28.pf2
GRUBDEFAULT
stage=$(mktemp -d /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/.triboot-stage.XXXXXX)
restore_on_error() {
    status=$?
    if [ "$status" -ne 0 ]; then
        cp -a "$backup/grub.cfg" /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/grub.cfg
        # These two configuration files were created by this invocation after absence checks.
        [ ! -f /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/grub.d/06_triboot ] || chmod -x /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/grub.d/06_triboot
        [ ! -f /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d/99-triboot.cfg ] || mv /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/etc/default/grub.d/99-triboot.cfg "$backup/99-triboot-failed.cfg"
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
[ "$protected_before" = "$(sha256sum /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/OC/OpenCore.efi /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/efi/EFI/OC/config.plist)" ] || {
    echo 'Protected Windows/OpenCore files changed unexpectedly'; exit 1;
}
mv -- "$stage/grub.cfg" /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/original-copy-theme/boot/grub/grub.cfg
trap - EXIT
printf 'Menu ready: Windows default, macOS via OpenCore, native Ubuntu, 8-second timeout.\nBackup: %s\n' "$backup"
echo 'No grub-install, partition edits, NVRAM edits or restart were performed. Test all three boot choices at the computer.'
