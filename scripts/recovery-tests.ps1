$ErrorActionPreference='Stop'
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path $csc)) {throw 'Compatible C# compiler missing'}
$out=Join-Path $env:RUNNER_TEMP ('dc-recovery-tests-'+[guid]::NewGuid().ToString('N')+'.exe')
try {
  & $csc /nologo /target:exe /optimize+ /reference:System.Core.dll "/out:$out" "$PSScriptRoot\..\launcher\Recovery.cs" "$PSScriptRoot\..\tests\RecoveryTests.cs"
  if($LASTEXITCODE -ne 0){throw 'Recovery test compilation failed'}
  & $out
  if($LASTEXITCODE -ne 0){throw 'Recovery fixture tests failed'}
} finally {if(Test-Path -LiteralPath $out){Remove-Item -LiteralPath $out -Force}}
