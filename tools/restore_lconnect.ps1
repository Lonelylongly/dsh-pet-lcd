$ErrorActionPreference = 'Continue'
foreach ($n in @('LConnectServiceWatcher', 'LConnectService')) {
    try {
        $s = Get-Service -Name $n -ErrorAction Stop
        if ($s.Status -ne 'Running') { Start-Service -Name $n -ErrorAction Stop }
    } catch { Write-Host ("restore " + $n + ": " + $_.Exception.Message) }
    Start-Sleep -Milliseconds 500
}
Get-Service LConnectServiceWatcher,LConnectService | Format-Table Status,Name -AutoSize
