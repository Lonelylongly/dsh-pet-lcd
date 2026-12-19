@echo off
rem Emergency recovery: restore L-Connect services (UAC prompt)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','%~dp0restore_lconnect.ps1'"
