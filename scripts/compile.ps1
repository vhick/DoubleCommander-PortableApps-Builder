param([Parameter(Mandatory)][string]$Root)
$ErrorActionPreference='Stop'
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path $csc)) {throw 'Compatible .NET Framework 4.x C# compiler missing; review runner image.'}
$root=(Resolve-Path $Root).Path
$info=Join-Path $root 'App\AppInfo'
$exe=Join-Path $root 'App\DoubleCommander\doublecmd.exe'
Add-Type -AssemblyName System.Drawing
$icon=[Drawing.Icon]::ExtractAssociatedIcon($exe)
if(!$icon){throw 'Upstream executable icon missing'}
try {
  $f=[IO.File]::Create((Join-Path $info 'appicon.ico')); try {$icon.Save($f)} finally {$f.Dispose()}
  foreach($size in @(16,32,48,128,256)) {
    $b=[Drawing.Bitmap]::new($size,$size); $g=[Drawing.Graphics]::FromImage($b)
    try {$g.DrawIcon($icon,[Drawing.Rectangle]::new(0,0,$size,$size)); $b.Save((Join-Path $info "appicon_$size.png"),[Drawing.Imaging.ImageFormat]::Png)} finally {$g.Dispose();$b.Dispose()}
  }
} finally {$icon.Dispose()}
& $csc /nologo /langversion:5 /target:winexe /platform:anycpu /optimize+ /reference:System.Windows.Forms.dll /reference:System.Core.dll "/win32icon:$info\appicon.ico" "/out:$root\DoubleCommanderPortable.exe" "$PSScriptRoot\..\launcher\Launcher.cs" "$PSScriptRoot\..\launcher\Recovery.cs"
if($LASTEXITCODE -ne 0){throw 'Launcher compilation failed'}
(Get-Item $csc).VersionInfo.FileVersion
