@echo off
rem Launch dsh-pet-lcd in LCD mode (UAC prompt -> stops L-Connect services -> streams -> restores on exit)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'powershell.exe' -Verb RunAs -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','%~dp0lcd_mode.ps1'"
