#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
fail() { echo "STOP: $*" >&2; exit 1; }
TEST_FAIL=publish-and-restore
assets="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/assets"
config="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/etc/grub.d/06_triboot"
defaults="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/etc/default/grub.d/99-triboot.cfg"
theme="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/themes/triboot"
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
protected_before=$(sha256sum "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/Microsoft/Boot/bootmgfw.efi" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/OC/OpenCore.efi" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/OC/config.plist" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/ubuntu/grubx64.efi")
# All variables and cleanup handlers exist BEFORE the first write, including mkdir/mktemp.
backup=''; stage=''; touched=false; cfg_replaced=false; config_owned=false; defaults_owned=false; theme_owned=false
rollback_on_exit() {
    local status=$? recovery_failed=0
    trap - EXIT INT TERM
    set +e
    if [[ $status -ne 0 && $touched == true ]]; then
        if [[ $cfg_replaced == true ]]; then
            cp -a -- "$backup/grub.cfg" "$stage/restore.cfg" && mv -f -- "$stage/restore.cfg" /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/grub.cfg || recovery_failed=1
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
backup=$(mktemp -d "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/var/backups/triboot-round2-$(date +%Y%m%d-%H%M%S).XXXXXX")
cp -a -- /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/etc/default/grub "$backup/default-grub"
cp -a -- /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/grub.cfg "$backup/grub.cfg"
printf 'TRIBOOT-ROUND2-V1\n' > "$backup/marker"
printf 'preparing\n' > "$backup/state"
stage=$(mktemp -d /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/.triboot-stage.XXXXXX)
mkdir -p -- /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/etc/default/grub.d /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/themes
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
GRUB_THEME=/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/themes/triboot/theme.txt
GRUB_FONT=/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/themes/triboot/triboot28.pf2
GRUBDEFAULT
)
grub-mkconfig -o "$stage/grub.cfg"
grub-script-check "$stage/grub.cfg"
mapfile -t entries < <(grep '^menuentry ' "$stage/grub.cfg")
[[ ${#entries[@]} -ge 3 && ${entries[0]} == *triboot-windows* && ${entries[1]} == *triboot-macos* && ${entries[2]} == *Ubuntu* && ${entries[2]} == *'--class ubuntu'* ]] || fail 'Generated top-level menu order/native Ubuntu entry is unexpected.'
rootfsuuid=$(blkid -p -s UUID -o value "$rootdev")
grep -Fq -- "root=UUID=$rootfsuuid" "$stage/grub.cfg" || fail 'Native Ubuntu entry does not reference the actual installed root UUID.'
grep -Eq 'set default="?triboot-windows"?' "$stage/grub.cfg" || fail 'Stable Windows default ID absent from generated menu.'
[[ $protected_before == "$(sha256sum /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/Microsoft/Boot/bootmgfw.efi /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/OC/OpenCore.efi /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/OC/config.plist /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/efi/EFI/ubuntu/grubx64.efi)" ]] || fail 'Protected shared-ESP files changed unexpectedly.'
# Same-filesystem rename publishes the validated menu. Set flag first to cover termination at rename.
cfg_replaced=true
mv -f -- "$stage/grub.cfg" /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore/boot/grub/grub.cfg
(cd "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-publish-and-restore" && sha256sum etc/grub.d/06_triboot etc/default/grub.d/99-triboot.cfg boot/grub/grub.cfg && find boot/grub/themes/triboot -type f -exec sha256sum {} +) > "$backup/applied.sha256"
printf 'applied\n' > "$backup/state"
printf 'Menu ready: Windows default ID, macOS via OpenCore, native Ubuntu; 8 seconds. Backup: %s\n' "$backup"
printf 'To restore after checking the same target: sudo bash %q --rollback %q\n' "${BASH_SOURCE[0]}" "$backup"
echo 'No grub-install, partition edits, shared-ESP writes, NVRAM changes or reboot were performed.'
