# Compile the WinForms front-end (C# 5, built-in .NET Framework compiler only).
# Output: tools\DSH-Pet-LCD.exe
$ErrorActionPreference = 'Stop'
$tools = $PSScriptRoot
$src = Join-Path $tools 'gui\Program.cs'
$manifest = Join-Path $tools 'app.manifest'
$ico = Join-Path $tools 'app.ico'
$out = Join-Path $tools 'DSH-Pet-LCD.exe'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) { throw "csc.exe not found: $csc" }
if (-not (Test-Path -LiteralPath $ico)) { throw "app.ico not found: $ico" }
$args = @(
    '/nologo', '/target:winexe', '/optimize+',
    ('/out:' + $out),
    ('/win32icon:' + $ico),
    ('/win32manifest:' + $manifest),
    '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll',
    $src
)
& $csc @args
if ($LASTEXITCODE -ne 0) { throw "csc failed with exit code $LASTEXITCODE" }
Write-Host "built $out ($((Get-Item -LiteralPath $out).Length) bytes)"
