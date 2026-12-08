$ErrorActionPreference = 'Stop'
$OutDir = $PSScriptRoot
function SafeId([string]$id) { if (-not $id) { return $null }; return ($id -replace '\\[^\\]*$','') }
$all = @(Get-PnpDevice -PresentOnly)
$selected = @($all | Where-Object { $_.InstanceId -match '^(PCI|ACPI|USB|HID|HDAUDIO|INTELAUDIO)\\' })
$records = foreach ($d in $selected) {
  $props = @{}
  Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_HardwareIds','DEVPKEY_Device_CompatibleIds','DEVPKEY_Device_LocationPaths','DEVPKEY_Device_Parent','DEVPKEY_Device_BusReportedDeviceDesc','DEVPKEY_Device_Service','DEVPKEY_Device_Address','DEVPKEY_Device_BusNumber' -ErrorAction SilentlyContinue | ForEach-Object { $props[$_.KeyName]=$_.Data }
  [ordered]@{
    Name=$d.FriendlyName; Class=$d.Class; Status=$d.Status; InstanceHardware=SafeId $d.InstanceId
    HardwareIds=$props['DEVPKEY_Device_HardwareIds']; CompatibleIds=$props['DEVPKEY_Device_CompatibleIds']
    LocationPaths=$props['DEVPKEY_Device_LocationPaths']; ParentHardware=SafeId $props['DEVPKEY_Device_Parent']
    BusDescription=$props['DEVPKEY_Device_BusReportedDeviceDesc']; Service=$props['DEVPKEY_Device_Service']
    Address=$props['DEVPKEY_Device_Address']; BusNumber=$props['DEVPKEY_Device_BusNumber']
  }
}
$inv=[ordered]@{
  CollectedAt=(Get-Date).ToString('o'); Scope='Read-only Windows CIM/PnP; instance tails, serial numbers, MAC addresses, credentials omitted'
  Computer=Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,TotalPhysicalMemory
  BaseBoard=Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product,Version
  BIOS=Get-CimInstance Win32_BIOS | Select-Object Manufacturer,SMBIOSBIOSVersion,ReleaseDate
  CPU=Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,ProcessorId,MaxClockSpeed
  Memory=@(Get-CimInstance Win32_PhysicalMemory | Select-Object Manufacturer,PartNumber,Capacity,Speed,ConfiguredClockSpeed,DeviceLocator)
  Disks=@(Get-CimInstance Win32_DiskDrive | Select-Object Model,InterfaceType,Size,FirmwareRevision)
  Battery=@(Get-CimInstance Win32_Battery | Select-Object Name,Status,BatteryStatus,DesignVoltage,EstimatedChargeRemaining)
  Devices=@($records)
}
$inv | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $OutDir 'hardware-current-sanitized.json') -Encoding utf8
$fw = bcdedit.exe /enum firmware
$fw | Set-Content -LiteralPath (Join-Path $OutDir 'firmware-readonly.txt') -Encoding utf8
$acpiRoot='HKLM:\HARDWARE\ACPI'
$acpiList=@()
if (Test-Path $acpiRoot) {
  foreach ($key in (Get-ChildItem -LiteralPath $acpiRoot -Recurse -ErrorAction SilentlyContinue)) {
    foreach ($valueName in $key.GetValueNames()) {
      $v=$key.GetValue($valueName)
      if ($v -is [byte[]] -and $v.Length -ge 36) {
        $sig=[System.Text.Encoding]::ASCII.GetString($v,0,4)
        if ($sig -match '^[A-Z0-9]{4}$' -and $sig -notin @('MSDM','SLIC')) {
          $name=('{0}-{1:D2}.aml' -f $sig,$acpiList.Count)
          $dest=Join-Path $OutDir $name
          [System.IO.File]::WriteAllBytes($dest,$v)
          $acpiList += [ordered]@{Source=$key.Name;Value=$valueName;Signature=$sig;Length=$v.Length;File=$name}
        }
      }
    }
  }
}
$acpiList | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $OutDir 'acpi-registry-readonly.json') -Encoding utf8
[ordered]@{DeviceCount=$records.Count;AcpiTables=$acpiList.Count;Output=$OutDir;BcdReadExit=$LASTEXITCODE} | ConvertTo-Json
