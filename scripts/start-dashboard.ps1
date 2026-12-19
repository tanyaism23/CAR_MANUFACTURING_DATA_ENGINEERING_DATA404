param(
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$LocalPort = 8501
$url = "http://localhost:$LocalPort"
$health = "$url/_stcore/health"
$logs = Join-Path $root '.build'
$stdout = Join-Path $logs 'dashboard-tunnel.log'
$stderr = Join-Path $logs 'dashboard-tunnel-error.log'

New-Item -ItemType Directory -Path $logs -Force | Out-Null

function Test-Dashboard {
    try {
        return (Invoke-WebRequest -Uri $health -TimeoutSec 3 -UseBasicParsing).Content.Trim() -eq 'ok'
    } catch {
        return $false
    }
}

if (-not (Test-Dashboard)) {
    $listener = Get-NetTCPConnection -LocalPort $LocalPort -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        throw "Port $LocalPort is already occupied, but it is not the AutoPulse360 dashboard. Stop that listener or choose another local port."
    }

    $tunnelScript = Join-Path $PSScriptRoot 'dashboard.ps1'
    $powershell = (Get-Process -Id $PID).Path
    $quotedScript = '"' + $tunnelScript + '"'
    $processArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $quotedScript)
    $tunnel = Start-Process -FilePath $powershell -ArgumentList $processArgs -WorkingDirectory $root `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr

    $deadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 1
        if (Test-Dashboard) { break }
        if ($tunnel.HasExited) {
            $detail = if (Test-Path $stderr) { Get-Content $stderr -Raw } else { '' }
            throw "SSM tunnel exited before the dashboard became healthy. Check AWS sign-in and SSM plugin. $detail"
        }
    }
    if (-not (Test-Dashboard)) {
        throw "Dashboard health check timed out. See $stdout and $stderr."
    }
}

if (-not $NoBrowser) { Start-Process $url }
Write-Host "AutoPulse360 dashboard is healthy at $url"
Write-Host 'Keep this PowerShell session open for the duration of the demo. Close it to end the SSM tunnel.'
