#!/bin/bash
# Collect native evidence from the existing logged-in desktop account.
# This script reads system state and writes only a new report in the user's home.
set -u
umask 077
if [[ $(id -u) == 0 ]]; then
    printf '请用已登录桌面的普通账户运行，不要使用 sudo。\n' >&2
    exit 2
fi
system=$(uname -s)
if [[ $system != Linux && $system != Darwin ]]; then
    printf '仅支持在 Ubuntu 或 macOS 原生系统内运行。\n' >&2
    exit 2
fi
stamp=$(TZ=Asia/Shanghai date '+%Y%m%d-%H%M%S')
out="$HOME/三系统现场验收-${system}-${stamp}-$$"
mkdir "$out" || exit 1
log="$out/系统实测.txt"
clock() { TZ=Asia/Shanghai date '+%Y-%m-%dT%H:%M:%S%z'; }
section() {
    local label=$1
    shift
    printf '\n===== %s | %s =====\n' "$label" "$(clock)" >> "$log"
    "$@" >> "$log" 2>&1
    local status=$?
    printf '\ncommandExit=%s; endedAt=%s\n' "$status" "$(clock)" >> "$log"
    printf '%s：退出码 %s\n' "$label" "$status"
    return 0
}
{
    printf 'startedAt=%s\ntimezone=Asia/Shanghai\nsystem=%s\nuser=%s\n' "$(clock)" "$system" "$(id -un)"
    printf '本文件是实际命令输出。显示效果、窗口可见、账户登录、模型请求与稳定性仍需逐项确认；采集结束不等于三系统交付。\n'
} > "$log"
section 'Native kernel' uname -a
if [[ $system == Linux ]]; then
    section 'Distribution' lsb_release -a
    section 'Root mount' findmnt --mountpoint / -o TARGET,SOURCE,FSTYPE,UUID,PARTUUID
    section 'Shared EFI mount' findmnt --mountpoint /boot/efi -o TARGET,SOURCE,FSTYPE,UUID,PARTUUID
    section 'Partition identities' lsblk -o NAME,TYPE,FSTYPE,UUID,PARTUUID,SIZE,MOUNTPOINTS
    section 'NVIDIA driver and GPU' nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
    section 'Display manager' systemctl is-active display-manager.service
    printf '\nXDG_SESSION_TYPE=%s\nDISPLAY=%s\nWAYLAND_DISPLAY=%s\nXDG_SESSION_ID=%s\n' "${XDG_SESSION_TYPE:-}" "${DISPLAY:-}" "${WAYLAND_DISPLAY:-}" "${XDG_SESSION_ID:-}" >> "$log"
    if [[ -n ${XDG_SESSION_ID:-} ]]; then
        section 'Actual login session' loginctl show-session "$XDG_SESSION_ID" -p Active -p State -p Type -p Class -p Name -p Desktop
    fi
    section 'GNOME display modes' gdbus call --session --dest org.gnome.Mutter.DisplayConfig --object-path /org/gnome/Mutter/DisplayConfig --method org.gnome.Mutter.DisplayConfig.GetCurrentState
    section 'GTK theme' gsettings get org.gnome.desktop.interface gtk-theme
    section 'Icon theme' gsettings get org.gnome.desktop.interface icon-theme
    section 'Cursor theme' gsettings get org.gnome.desktop.interface cursor-theme
    section 'Shell extensions' gnome-extensions list --enabled
    section 'Network device states' nmcli -f DEVICE,TYPE,STATE device
    section 'Installed kit and GUI launcher presence' python3 - "$HOME/.local/share/ubuntu-ai-kit/current.json" <<'PY'
import json, sys
from pathlib import Path
pointer=Path(sys.argv[1])
report=json.loads(pointer.read_text())
release=Path(report['release'])
print(json.dumps({'release':str(release),'launchers':{name:(release/'bin'/name).is_file() for name in ['magpie','codex','dsh-web']}},indent=2))
PY
    printf '\n下一步：在应用菜单分别打开 Magpie、Codex CLI、DSH Web，确认窗口可见；账户和模型由本人登录。\n' >> "$log"
    if [[ -z ${DISPLAY:-} && -z ${WAYLAND_DISPLAY:-} ]]; then
        printf '\nWARNING: 本次没有图形会话环境，不能当作已登录桌面的验收。\n' >> "$log"
    fi
else
    section 'macOS build' sw_vers
    section 'Mac model identity' sysctl hw.model
    section 'Current display GPU and Metal report' system_profiler SPDisplaysDataType
    section 'Loaded kernel extensions' kmutil showloaded --list-only
    section 'SIP state' csrutil status
    section 'Current boot arguments' sysctl kern.bootargs
    section 'Physical partition layout' diskutil list
    section 'APFS system volumes' diskutil apfs list
    section 'Network hardware ports' networksetup -listallhardwareports
    section 'Current network availability' scutil --nwi
    printf '\n需人工核对：桌面稳定、分辨率、键盘/触控板、联网；NullMoth 四 kext 和 Metal 应以以上实际输出为准。\n' >> "$log"
fi
{
    printf '\nfinishedAt=%s\n' "$(clock)"
    printf 'GUIResolutionVisuallyConfirmed=NOT_CONFIRMED_BY_COLLECTOR\n'
    printf 'ApplicationWindowsVisuallyConfirmed=NOT_CONFIRMED_BY_COLLECTOR\n'
    printf 'AccountAndModelRequestConfirmed=NOT_CONFIRMED_BY_COLLECTOR\n'
    printf 'WholeThreeSystemDeliveryComplete=NOT_CONFIRMED_BY_COLLECTOR\n'
} >> "$log"
printf '\n采集结果：%s\n请保留报告，并告知桌面、窗口、分辨率和联网的实际情况。\n' "$log"
