@echo off
rem Show the current dsh-pet-lcd status and the last lines of its log
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$d=Join-Path $env:USERPROFILE '.dsh\dsh-pet-lcd'; if(Test-Path (Join-Path $d 'lcd_mode_status.json')){Get-Content (Join-Path $d 'lcd_mode_status.json')}; if(Test-Path (Join-Path $d 'lcd_mode.log')){Get-Content (Join-Path $d 'lcd_mode.log') -Tail 15}; Get-Service LConnectService,LConnectServiceWatcher -ErrorAction SilentlyContinue | Format-Table Status,Name -AutoSize"
pause
