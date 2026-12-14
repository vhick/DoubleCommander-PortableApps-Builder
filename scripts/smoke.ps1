$ErrorActionPreference='Stop'
$id='DoubleCommanderPortable.vl'
$root=(Resolve-Path "work/stage/$id").Path
$test=Join-Path (Resolve-Path work).Path 'runtime test'
Copy-Item -LiteralPath $root -Destination $test -Recurse
function Snapshot($p) {
  if(!(Test-Path -LiteralPath $p)){return 'ABSENT'}
  return (@(Get-ChildItem -LiteralPath $p -Force -Recurse | Sort-Object FullName | ForEach-Object { if($_.PSIsContainer){'D '+$_.FullName.Substring($p.Length)}else{'F '+$_.FullName.Substring($p.Length)+' '+(Get-FileHash -LiteralPath $_.FullName).Hash} }) -join "`n")
}
$hostPaths=@((Join-Path $env:APPDATA 'doublecmd'),(Join-Path $env:LOCALAPPDATA 'doublecmd'),(Join-Path $env:PROGRAMDATA 'doublecmd'))
$before=@{}; foreach($p in $hostPaths){$before[$p]=Snapshot $p}
function Invoke-Smoke($folder) {
  $beforeApp=Snapshot (Join-Path $folder 'App')
  $launcher=Start-Process -FilePath (Join-Path $folder 'DoubleCommanderPortable.exe') -ArgumentList '--no-splash' -PassThru
  $child=$null
  try {
    for($i=0;$i -lt 45;$i++) {
      Start-Sleep -Seconds 1
      if($launcher.HasExited){throw "Launcher exited early: $($launcher.ExitCode)"}
      $child=Get-Process doublecmd -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq (Join-Path $folder 'App\DoubleCommander\doublecmd.exe')} | Select-Object -First 1
      if($child -and $child.MainWindowHandle -ne 0){break}
    }
    if(!$child -or $child.MainWindowHandle -eq 0){throw 'No Double Commander window found'}
    Start-Sleep -Seconds 3
    if(!$child.CloseMainWindow()){throw 'Could not request normal shutdown'}
    if(!$launcher.WaitForExit(30000)){throw 'Normal shutdown timed out'}
    if($launcher.ExitCode -ne 0){throw "Application exit code $($launcher.ExitCode)"}
    $cfg=Join-Path $folder 'Data\settings\doublecmd.xml'
    if(!(Test-Path $cfg)){throw 'Portable profile did not create doublecmd.xml'}
    [xml]$doc=Get-Content -LiteralPath $cfg -Raw
    if(!$doc.DocumentElement){throw 'Invalid profile XML'}
    if((Snapshot (Join-Path $folder 'App')) -cne $beforeApp){throw 'Application modified replaceable App payload; audit needed'}
  } finally {
    # Only terminate test-owned processes if needed. Never touch host user applications.
    if($child -and !$child.HasExited){$child.Kill();$child.WaitForExit()}
    if(!$launcher.HasExited){$launcher.Kill();$launcher.WaitForExit()}
  }
}
Invoke-Smoke $test
$sentinel=Join-Path $test 'Data\settings\test-preserve\empty\nested'
New-Item -ItemType Directory -Path $sentinel -Force | Out-Null
Set-Content -LiteralPath (Join-Path $test 'Data\settings\test-preserve\sentinel.txt') -Value 'preserve'
$relocated=Join-Path (Resolve-Path work).Path 'relocated test'
Move-Item -LiteralPath $test -Destination $relocated
Invoke-Smoke $relocated
if(!(Test-Path (Join-Path $relocated 'Data\settings\test-preserve\empty\nested')) -or (Get-Content (Join-Path $relocated 'Data\settings\test-preserve\sentinel.txt')) -ne 'preserve'){throw 'Data persistence check failed'}
foreach($p in $hostPaths){if((Snapshot $p) -cne $before[$p]){throw "Host profile changed: $p"}}
$record=Join-Path $root 'Other\Source\build.json'
$r=Get-Content -LiteralPath $record -Raw | ConvertFrom-Json -AsHashtable
$r.runtime_smoke='passed'; $r.runtime_checks=@('launch','normal exit','profile XML','App payload unchanged','same-volume relocation','sentinel and nested empty directory','known host profile paths unchanged')
$r | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $record -Encoding utf8
