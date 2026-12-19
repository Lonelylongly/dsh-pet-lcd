@echo off
rem Gracefully stop dsh-pet-lcd (the elevated wrapper then restores L-Connect services)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$d=Join-Path $env:USERPROFILE '.dsh\dsh-pet-lcd'; New-Item -ItemType Directory -Force -Path $d | Out-Null; New-Item -ItemType File -Force -Path (Join-Path $d 'stop') | Out-Null; Write-Host 'dsh-pet-lcd stop requested.'"
timeout /t 2 >nul
