#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
fail() { echo "STOP: $*" >&2; exit 1; }
TEST_FAIL=success
assets="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/assets"
config="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/etc/grub.d/06_triboot"
defaults="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/etc/default/grub.d/99-triboot.cfg"
theme="/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/boot/grub/themes/triboot"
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
protected_before=$(sha256sum "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/boot/efi/EFI/Microsoft/Boot/bootmgfw.efi" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/boot/efi/EFI/OC/OpenCore.efi" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/boot/efi/EFI/OC/config.plist" "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/boot/efi/EFI/ubuntu/grubx64.efi")
set -- --rollback "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/var/backups/triboot-round2-20261206-183649.37tb8y"
if true; then
    backup=$(readlink -e -- "$2")
    [[ $backup == /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/var/backups/triboot-round2-* && -d $backup && ! -L $2 ]] || fail 'Not a canonical round-2 backup directory.'
    [[ $(stat -c %u "$backup") == "$(id -u)" ]] || fail 'Backup must be root-owned and mode 0700.'
    [[ $(cat "$backup/marker") == TRIBOOT-ROUND2-V1 && $(cat "$backup/state") == applied ]] || fail 'Backup is not an applied round-2 transaction.'
    (cd "/d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success" && sha256sum -c "$backup/applied.sha256") || fail 'Managed files changed since apply; preserve and review them manually.'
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
    restore=$(mktemp /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/boot/grub/.triboot-restore.XXXXXX)
    cp -a -- "$backup/grub.cfg" "$restore"
    mv -f -- "$restore" /d/Administrator/MyDocuments/deepseek-harness/default-workspace/triple-boot-prep-20261206/agent-ubuntu/audit-round2/mock-tests-v4/candidate-success/boot/grub/grub.cfg
    # Undo uses the exact managed files whose current hashes were checked above.
    rm -f -- "$config" "$defaults"
    rm -rf -- "$theme"
    printf 'rolled-back\n' > "$backup/state"
    trap - EXIT INT TERM
    printf 'Previous grub.cfg restored; managed files removed. Backup kept: %s\n' "$backup"
    echo 'Run --check before applying again. No shared-ESP/NVRAM change was made.'
    exit 0
fi
