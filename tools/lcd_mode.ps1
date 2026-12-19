param(
    [int]$DurationSec = 0,
    [double]$Fps = 15,
    [string]$PythonPath = "",
    [string]$AssetsDir = "",
    [int]$Brightness = 50,
    [string]$StateFile = ""
)

# Elevated companion runner for dsh-pet-lcd.
# 1. Stops the L-Connect watcher + service (they otherwise keep streaming the
#    old desktop GIF and fight our frames).
# 2. Runs the Python LCD streamer.
# 3. Always restarts the L-Connect services afterwards.
# It never writes fan / pump / RGB HID commands.

$ErrorActionPreference = 'Stop'
$pluginRoot = Split-Path -Parent $PSScriptRoot
$dataDir = Join-Path $env:USERPROFILE '.dsh\dsh-pet-lcd'
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
$logPath = Join-Path $dataDir 'lcd_mode.log'
$statusPath = Join-Path $dataDir 'lcd_mode_status.json'

function Write-Log([string]$msg) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss.fff'), $msg
    Write-Host $line
    Add-Content -LiteralPath $logPath -Value $line -Encoding UTF8
}

function Set-Status([string]$state, [string]$detail = "") {
    try {
        $obj = @{ state = $state; detail = $detail; pid = $PID; at = (Get-Date).ToString('o') }
        $obj | ConvertTo-Json -Compress | Set-Content -LiteralPath $statusPath -Encoding UTF8
    } catch { }
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $p = New-Object Security.Principal.WindowsPrincipal($id)
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

$svcWatcher = 'LConnectServiceWatcher'
$svcMain = 'LConnectService'
$stoppedBefore = $false
$startedHere = $false

# Single-instance guard: two concurrent streamers would fight over the LCD and
# make it flicker.  Acquire before touching status/log/service state so a
# rejected second launch leaves the running instance undisturbed.
$instanceCreated = $false
try {
    $instanceMutex = New-Object System.Threading.Mutex($true, 'Local\dsh-pet-lcd-streamer', [ref]$instanceCreated)
} catch {
    Write-Host ("Could not create the single-instance mutex: " + $_.Exception.Message)
    exit 3
}
if (-not $instanceCreated) {
    Write-Host 'Another dsh-pet-lcd streamer is already running. This second launch was ignored.'
    exit 2
}

try {
    Set-Status 'starting'
    if (-not (Test-Admin)) {
        throw 'This script must run elevated (Administrator). Use lcd_on.cmd or run PowerShell as administrator.'
    }
    if (Test-Path -LiteralPath $logPath) {
        # keep the previous run for debugging; start a fresh log this time
        try { Copy-Item -LiteralPath $logPath -Destination (Join-Path $dataDir 'lcd_mode.prev.log') -Force } catch { }
        Clear-Content -LiteralPath $logPath -ErrorAction SilentlyContinue
    }
    Write-Log "=== dsh-pet-lcd launch: DurationSec=$DurationSec Fps=$Fps ==="

    # Resolve Python from the DSH runtime (has Pillow + numpy preinstalled).
    if (-not $PythonPath) {
        $cands = @()
        $rt = Join-Path $env:USERPROFILE '.dsh\dsh-runtimes'
        if (Test-Path $rt) {
            $cands = Get-ChildItem -LiteralPath $rt -Filter python.exe -Recurse -ErrorAction SilentlyContinue |
                     Where-Object { $_.FullName -match '\\dependencies\\python\\python\.exe$' }
        }
        if ($cands.Count -gt 0) { $PythonPath = $cands[0].FullName }
    }
    if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath)) {
        throw 'Could not locate the DSH Python runtime. Pass -PythonPath explicitly.'
    }
    if (-not $AssetsDir) { $AssetsDir = Join-Path $pluginRoot 'assets\states_ccw90' }
    $helper = Join-Path $pluginRoot 'helper\lcd_helper.py'
    if (-not (Test-Path -LiteralPath $helper)) { throw "helper missing: $helper" }
    if (-not (Test-Path -LiteralPath $AssetsDir)) { throw "asset dir missing: $AssetsDir" }
    Write-Log "python: $PythonPath"
    Write-Log "assets: $AssetsDir"

    # Remove a stale stop flag; create a fresh state file if the plugin has not written one yet.
    $stopFlag = Join-Path $dataDir 'stop'
    if (Test-Path -LiteralPath $stopFlag) { Remove-Item -LiteralPath $stopFlag -Force }
    if ($StateFile) { $stateFile = $StateFile } else { $stateFile = Join-Path $dataDir 'state.json' }
    Write-Log "state file: $stateFile"
    if (-not (Test-Path -LiteralPath $stateFile)) {
        '{"state":"idle"}' | Set-Content -LiteralPath $stateFile -Encoding UTF8
    }

    # --- stop L-Connect (same order as tested) ---
    Write-Log "stopping $svcWatcher ..."
    $w = Get-Service -Name $svcWatcher -ErrorAction SilentlyContinue
    if ($w -and $w.Status -ne 'Stopped') {
        Stop-Service -Name $svcWatcher -Force -ErrorAction Stop
    }
    $deadline = (Get-Date).AddSeconds(15)
    do {
        Start-Sleep -Milliseconds 200
        $w = Get-Service -Name $svcWatcher -ErrorAction SilentlyContinue
    } while ($w -and $w.Status -ne 'Stopped' -and (Get-Date) -lt $deadline)
    Write-Log "stopping $svcMain ..."
    $m = Get-Service -Name $svcMain -ErrorAction SilentlyContinue
    if ($m -and $m.Status -ne 'Stopped') {
        Stop-Service -Name $svcMain -Force -ErrorAction Stop
    }
    $deadline = (Get-Date).AddSeconds(15)
    do {
        Start-Sleep -Milliseconds 200
        $m = Get-Service -Name $svcMain -ErrorAction SilentlyContinue
    } while ($m -and $m.Status -ne 'Stopped' -and (Get-Date) -lt $deadline)
    if ($m -and $m.Status -ne 'Stopped') { throw "LConnectService did not stop (status=$($m.Status))" }
    $stoppedBefore = $true
    Write-Log 'L-Connect services stopped; LCD is now ours. Starting streamer in 0.6 s.'
    Start-Sleep -Milliseconds 600

    # --- stream ---
    Set-Status 'streaming'
    $pyArgs = @(
        $helper,
        '--state-file', $stateFile,
        '--assets-dir', $AssetsDir,
        '--fps', ([string]$Fps),
        '--brightness', ([string]$Brightness)
    )
    if ($DurationSec -gt 0) { $pyArgs += @('--max-seconds', ([string]$DurationSec)) }
    Write-Log ("running: " + $PythonPath + " " + ($pyArgs -join ' '))
    & $PythonPath @pyArgs 2>&1 | ForEach-Object { Write-Log ("  py| " + $_) }
    $code = $LASTEXITCODE
    Write-Log "streamer exited with code $code"
}
catch {
    Write-Log ("ERROR: " + $_.Exception.Message)
    try { Set-Status 'error' $_.Exception.Message } catch { }
}
finally {
    if ($stoppedBefore) {
        Write-Log 'restoring L-Connect services ...'
        foreach ($n in @($svcWatcher, $svcMain)) {
            try {
                $s = Get-Service -Name $n -ErrorAction SilentlyContinue
                if ($s -and $s.Status -ne 'Running') {
                    Start-Service -Name $n -ErrorAction Stop
                }
            } catch {
                Write-Log ("restore " + $n + " warning: " + $_.Exception.Message)
            }
            Start-Sleep -Milliseconds 300
        }
        $deadline = (Get-Date).AddSeconds(20)
        do {
            Start-Sleep -Milliseconds 300
            $a = (Get-Service -Name $svcWatcher -ErrorAction SilentlyContinue).Status
            $b = (Get-Service -Name $svcMain -ErrorAction SilentlyContinue).Status
        } while (($a -ne 'Running' -or $b -ne 'Running') -and (Get-Date) -lt $deadline)
        Write-Log ("L-Connect restore result: watcher=$a service=$b")
        Set-Status 'stopped' "watcher=$a service=$b"
    } else {
        Write-Log 'L-Connect services were not stopped by this run; nothing to restore.'
        try {
            $a = (Get-Service -Name $svcWatcher -ErrorAction SilentlyContinue).Status
            $b = (Get-Service -Name $svcMain -ErrorAction SilentlyContinue).Status
            Set-Status 'stopped' "watcher=$a service=$b"
        } catch { }
    }
    try { if ($instanceMutex) { $instanceMutex.ReleaseMutex(); $instanceMutex.Dispose() } } catch { }
}
