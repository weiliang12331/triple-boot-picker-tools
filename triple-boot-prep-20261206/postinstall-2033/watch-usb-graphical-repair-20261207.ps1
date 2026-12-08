param([int]$WatchSeconds = 600)
$ErrorActionPreference='Stop'
$tbBase='D:\Administrator\MyDocuments\deepseek-harness\default-workspace\triple-boot-prep-20261206\postinstall-2033'
$tbPython='D:\Hermes\runtime\python-3.14.9+20261021-win32-x64\python.exe'
$tbRunId=[guid]::NewGuid().ToString('N')
$tbSourceId='DSH-USB-Graphical-Connect-'+$tbRunId
$tbStatePath=Join-Path $tbBase ('boot-final-20261207\usb-connection-watch-'+$tbRunId+'.json')
$tbDeadline=(Get-Date).AddSeconds($WatchSeconds)
$tbState=[ordered]@{startedAt=(Get-Date).ToString('o');deadline=$tbDeadline.ToString('o');status='STARTING';processId=$PID;sourceId=$tbSourceId;USBWritten=$false;restartRequested=$false;physicalBootVerified=$false;statePath=$tbStatePath}
$tbWatchMutex=New-Object Threading.Mutex($false,'Global\DSH-Triboot-USB-Graphical-Connect-Watch-20261207')
$tbWatchLocked=$false
$tbMigrationMutex=$null
$tbMigrationLocked=$false
$tbRegistered=$false
function Save-WatchState {
 $tbState|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $tbStatePath -Encoding UTF8
}
try{
 try{$tbWatchLocked=$tbWatchMutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$tbWatchLocked=$true}
 if(-not $tbWatchLocked){throw 'An existing USB connection watcher is active; do not start another'}
 if((Test-Path -LiteralPath (Join-Path $tbBase 'boot-final-20261207\usb-graphical-repair-deployment-20261207.json')) -or (Test-Path -LiteralPath (Join-Path $tbBase 'boot-final-20261207\usb-graphical-repair-backup-20261207'))){throw 'Repair artifacts already exist; inspect them instead of replaying deployment'}
 Register-WmiEvent -Query 'SELECT * FROM Win32_VolumeChangeEvent WHERE EventType = 2' -SourceIdentifier $tbSourceId|Out-Null
 $tbRegistered=$true
 $tbState['status']='WAITING_FOR_MATCHING_SANDISK'
 Save-WatchState
 Write-Output ($tbState|ConvertTo-Json -Compress)
 while((Get-Date) -lt $tbDeadline){
  $tbParts=@(Get-Partition|Where-Object{$_.Guid -and $_.Guid.Trim('{}') -eq '530ffed3-2e7b-4792-af0b-d793b147776c'})
  if($tbParts.Count -gt 1){throw 'Multiple matching USB partition GUIDs; manual inspection required'}
  if($tbParts.Count -eq 1){
   $tbPart=$tbParts[0]
   $tbDisk=Get-Disk -Number $tbPart.DiskNumber
   if($tbDisk.BusType -ne 'USB' -or $tbDisk.SerialNumber.Trim() -ne '01014653488660cbf4f4' -or $tbDisk.Size -ne 61530439680 -or $tbDisk.IsBoot -or $tbDisk.IsSystem -or $tbPart.Offset -ne 1048576 -or $tbPart.Size -ne 61529325568){throw 'Inserted USB identity or geometry differs; write prohibited'}
   if($tbPart.DriveLetter -ne 'G'){throw 'Matching SanDisk has a different drive letter; stop without changing mount assignments'}
   $tbVol=Get-Volume -DriveLetter G
   if($tbVol.FileSystem -ne 'FAT32'){throw 'Matching USB filesystem differs; write prohibited'}
   $tbState['status']='MATCHED_PREPARING_GUARDED_DEPLOYMENT'
   $tbState['USBMatchedAt']=(Get-Date).ToString('o')
   Save-WatchState
   $tbMigrationMutex=New-Object Threading.Mutex($false,'Global\DSH-Triboot-AutoMigration-20261206')
   try{$tbMigrationLocked=$tbMigrationMutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$tbMigrationLocked=$true}
   if(-not $tbMigrationLocked){throw 'Another triple-boot operation is active; no deployment attempted'}
   & $tbPython -u (Join-Path $tbBase 'deploy-usb-graphical-repair-20261207.py')
   if($LASTEXITCODE -ne 0){throw "Graphical deployment exited $LASTEXITCODE; inspect its receipt and never replay automatically"}
   $tbState['USBWritten']=$true
   $tbState['status']='WRITTEN_FLUSHING_AND_VERIFYING'
   Save-WatchState
   Write-VolumeCache -DriveLetter G
   & $tbPython -u (Join-Path $tbBase 'verify-usb-graphical-repair-20261207.py')
   if($LASTEXITCODE -ne 0){throw "Graphical postflush verification exited $LASTEXITCODE; inspect current files"}
   $tbState['status']='GRAPHICAL_REPAIR_POSTFLUSH_READBACK_PASSED'
   $tbState['finishedAt']=(Get-Date).ToString('o')
   Save-WatchState
   Write-Output ($tbState|ConvertTo-Json -Compress)
   exit 0
  }
  $tbEvent=Wait-Event -SourceIdentifier $tbSourceId -Timeout 30
  if($null -ne $tbEvent){Remove-Event -EventIdentifier $tbEvent.EventIdentifier -ErrorAction SilentlyContinue}
 }
 $tbState['status']='TIMED_OUT_WITHOUT_MATCHING_SANDISK'
 $tbState['finishedAt']=(Get-Date).ToString('o')
 Save-WatchState
 Write-Output ($tbState|ConvertTo-Json -Compress)
}catch{
 $tbState['status']='STOPPED_REQUIRING_INSPECTION'
 $tbState['error']=$_.Exception.Message
 $tbState['finishedAt']=(Get-Date).ToString('o')
 Save-WatchState
 Write-Error ($tbState|ConvertTo-Json -Compress) -ErrorAction Continue
 exit 1
}finally{
 if($tbRegistered){Unregister-Event -SourceIdentifier $tbSourceId -ErrorAction SilentlyContinue;Get-Event -SourceIdentifier $tbSourceId -ErrorAction SilentlyContinue|Remove-Event -ErrorAction SilentlyContinue}
 if($tbMigrationLocked){$tbMigrationMutex.ReleaseMutex()}
 if($null -ne $tbMigrationMutex){$tbMigrationMutex.Dispose()}
 if($tbWatchLocked){$tbWatchMutex.ReleaseMutex()}
 $tbWatchMutex.Dispose()
}
