#!/bin/bash
# Read-only inspection of this machine after a HUMAN has booted macOS.
# No sudo, mounting, nvram writes, kext loading, KC rebuild, reboot or sleep.
# Prints a deliberately filtered report to stdout. Redirect it to a chosen data
# directory if desired. No SSIDs, MAC addresses or hardware serials are requested.
set -u
export LC_ALL=C
section() { printf '\n--- %s ---\n' "$1"; }
run() { "$@" 2>&1 || printf '[read command failed: %s]\n' "$*"; }
privacy_filter() {
  /usr/bin/perl -ne 'next if /Serial Number|SerialNumber|IOPlatformSerial|Hardware UUID|IOPlatformUUID|Provisioning UDID|BD_ADDR|Device Address|Ethernet Address|MAC Address|Bluetooth Address|SSID|BSSID|MLB|"ROM"|SystemSerialNumber/i; print;'
}
if [ "$(/usr/bin/uname -s)" != Darwin ]; then
  printf 'Run this script only in the macOS session being tested.\n' >&2
  exit 2
fi
section 'OS and CPU (S01)'
run /usr/bin/sw_vers
run /usr/bin/uname -r
run /usr/sbin/sysctl machdep.cpu.brand_string hw.physicalcpu hw.logicalcpu hw.memsize
section 'SIP and relevant effective boot args (S02)'
run /usr/bin/csrutil status
args=$(/usr/sbin/nvram boot-args 2>/dev/null || true)
printf '%s\n' "$args" | /usr/bin/tr '\t ' '\n\n' | /usr/bin/grep -E '^(-v|debug=|keepsyms=|-vi2c|ctrsmt=|nvfb=|nvaccel=|nvfbheads=|gfxrst=|nvrmacpibl=|nvfbhidpi=|nmxaudio=|itlwm_he=|-btleadv|-itlwmlidwake)' || true
section 'Actual loaded kext identifiers and versions (S03)'
loaded=$(/usr/bin/kmutil showloaded --list-only 2>&1)
rc=$?
if [ "$rc" -ne 0 ]; then
  printf 'kmutil returned %s; trying read-only kextstat.\n' "$rc"
  loaded=$(/usr/sbin/kextstat -l 2>&1 || true)
fi
printf '%s\n' "$loaded" | /usr/bin/grep -Ei 'NullMoth|NVRM|NVAccel|NMXAudio|Lilu|AMFIPass|VirtualSMC|SMCProcessor|SMCBattery|SMCLight|SMCSuper|CpuTopology|RestrictEvents|AppleALC|Voodoo|I2C|RTL812|IntelBluetooth|IntelBTPatcher|BlueTool|BTLEAdv|itlwm|USBToolBox' | privacy_filter || true
section 'Display identity, framebuffer and reported Metal capability (S04)'
run /usr/sbin/system_profiler SPDisplaysDataType -detailLevel mini | privacy_filter
printf 'A Metal capability line is NOT a completed render/compute test.\n'
section 'I2C3 controller and touchpad binding (S05)'
for cls in VoodooI2CPCIController VoodooI2CPCILakeController VoodooI2CHIDDevice VoodooI2CHIDEventDriver VoodooI2CPrecisionTouchpadHIDEventDriver; do
  printf '\nclass=%s\n' "$cls"
  /usr/sbin/ioreg -r -c "$cls" -l -w0 2>/dev/null | /usr/bin/grep -E 'class |IOClass|IONameMatched|IOProviderClass|CFBundleIdentifier|IOInterruptSpecifiers|IOInterruptControllers|I2CClkRate|I2CSda|I2CScl|HIDDefaultBehavior|HIDPointerAccelerationType' | privacy_filter || true
done
section 'Keyboard and battery (S06)'
/usr/sbin/ioreg -r -c ApplePS2Keyboard -l -w0 2>/dev/null | /usr/bin/grep -E 'class |IOClass|CFBundleIdentifier' || true
/usr/sbin/ioreg -r -c AppleSmartBattery -l -w0 2>/dev/null | /usr/bin/grep -E 'BatteryInstalled|IsCharging|ExternalConnected|CurrentCapacity|MaxCapacity|Voltage|Amperage|Temperature|CycleCount' | privacy_filter || true
run /usr/bin/pmset -g custom
section 'Audio and camera enumeration (S07)'
run /usr/sbin/system_profiler SPAudioDataType SPCameraDataType -detailLevel mini | privacy_filter
printf 'Enumeration does not test speakers, mic capture, headset detection or camera frames.\n'
section 'USB controller and mapped port properties (S08)'
/usr/sbin/ioreg -p IOService -l -w0 2>/dev/null | /usr/bin/grep -E '(class AppleUSBXHCI|class AppleUSB20XHCI|class AppleUSB30XHCI|class USBToolBox|class AppleUSBHostPort|"UsbConnector"|"port-count"|"ports"|"USBPortType"|"idVendor" = (32903|1266)|"idProduct" = (51|46986))' | privacy_filter || true
printf 'Expected internal devices: BT 8087:0033 at Windows HS14; camera 04F2:B78A at HS08. Mac port labels need correlation.\n'
section 'Network interfaces without addresses, SSIDs or credentials (S09)'
run /usr/sbin/networksetup -listallhardwareports | /usr/bin/grep -Ev 'Ethernet Address|MAC Address' | privacy_filter
for iface in $(/sbin/ifconfig -l); do
  case "$iface" in
    en[0-9]*|awdl[0-9]*|llw[0-9]*)
      printf '\ninterface=%s\n' "$iface"
      /sbin/ifconfig "$iface" 2>/dev/null | /usr/bin/grep -E 'flags=|status:|media:' | privacy_filter || true
      addr=$(/usr/sbin/ipconfig getifaddr "$iface" 2>/dev/null || true)
      if [ -n "$addr" ]; then printf 'IPv4_assigned=yes\n'; else printf 'IPv4_assigned=no\n'; fi
      ;;
  esac
done
section 'ForbiddenItlwm/AWDL build guard only, not AirDrop success (S10)'
/usr/sbin/ioreg -p IOService -l -w0 2>/dev/null | /usr/bin/grep -E '"ItlwmAWDL(InterfaceBuild|BuildCheck)"|"ITLAWDLCoex(Added|Channel|CountryLearned)"|"BTLEAdv(Active|Version)"' | privacy_filter || true
section 'Read-only reachability of Apple hosts (S11)'
# Sends HTTPS requests; does not change network configuration or download installers.
for host in swscan.apple.com swcdn.apple.com osrecovery.apple.com; do
  if [ -x /usr/bin/curl ]; then
    /usr/bin/curl --head --max-time 12 --silent --show-error --output /dev/null --write-out "$host HTTP=%{http_code} TLS_verify=%{ssl_verify_result}\n" "https://$host/" || true
  fi
done
printf 'HTTP 403/404 at a host root can prove TLS reachability, not installer entitlement or payload availability.\n'
section 'Storage controller binding without drive serials (S12)'
/usr/sbin/ioreg -r -c IONVMeController -l -w0 2>/dev/null | /usr/bin/grep -E 'class |IOClass|CFBundleIdentifier|IONameMatched|IOPCIPrimaryMatch' | privacy_filter || true
printf '\nManual acceptance still required: input/gestures; wired and Wi-Fi transfers; two-way AirDrop with a peer; speakers/mic/headphones; real camera frames; each USB socket both USB2/USB3 and Type-C orientations; controlled sleep/wake and display tests. This script never performs those actions.\n'
