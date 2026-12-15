$ErrorActionPreference='Stop'
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path $csc)) {throw 'Compatible C# compiler missing'}
$testDir=Join-Path $env:RUNNER_TEMP ('dc-csharp-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testDir -ErrorAction Stop | Out-Null
$out=Join-Path $testDir 'RecoveryTests.exe'
$launcherCheck=Join-Path $testDir 'LauncherCompileCheck.exe'
try {
  Write-Host ('C# compiler: '+$csc+' ('+(Get-Item $csc).VersionInfo.FileVersion+')')
  # Use the production compiler and language version, before downloading any payload.
  & $csc /nologo /langversion:5 /target:exe /optimize+ /reference:System.Core.dll "/out:$out" "$PSScriptRoot\..\launcher\Recovery.cs" "$PSScriptRoot\..\tests\RecoveryTests.cs"
  if($LASTEXITCODE -ne 0){throw 'Recovery test compilation failed'}
  & $csc /nologo /langversion:5 /target:winexe /platform:anycpu /optimize+ /reference:System.Windows.Forms.dll /reference:System.Core.dll "/out:$launcherCheck" "$PSScriptRoot\..\launcher\Launcher.cs" "$PSScriptRoot\..\launcher\Recovery.cs"
  if($LASTEXITCODE -ne 0){throw 'Complete launcher preflight compilation failed'}
  Write-Host 'Complete launcher source compilation passed (icon-free preflight).'
  & $out
  if($LASTEXITCODE -ne 0){throw 'Recovery fixture tests failed'}
} finally {if(Test-Path -LiteralPath $testDir){Remove-Item -LiteralPath $testDir -Recurse -Force}}
