[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)][int]$ApiPort = 8000,
    [ValidateRange(1024, 65535)][int]$WebPort = 3210,
    [switch]$Smoke
)

$ErrorActionPreference = 'Stop'
if ($ApiPort -eq $WebPort) { throw 'API and web need different ports.' }
$repoRoot = Split-Path -Parent $PSScriptRoot
$apiDir = Join-Path $repoRoot 'apps/api'
$webDir = Join-Path $repoRoot 'apps/web'
$pythonExe = Join-Path $apiDir '.venv/Scripts/python.exe'
$nextCli = Join-Path $webDir 'node_modules/next/dist/bin/next'
$nodeExe = (Get-Command node.exe -CommandType Application).Source
if (-not (Test-Path -LiteralPath $pythonExe) -or -not (Test-Path -LiteralPath $nextCli)) {
    throw 'Install the locked API and web dependencies first. See docs/legacy/runbook.md.'
}

foreach ($port in @($ApiPort, $WebPort)) {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $port)
    try { $listener.Start() }
    catch { throw "Loopback port $port is unavailable. Select a different port." }
    finally { $listener.Stop() }
}

$apiOrigin = "http://127.0.0.1:$ApiPort"
$webOrigin = "http://127.0.0.1:$WebPort"
$launchLogs = Join-Path $apiDir "data/preview-launch/$(Get-Date -Format yyyyMMdd-HHmmss)-$PID"
New-Item -Path $launchLogs -ItemType Directory -Force | Out-Null
$savedApiBase = $env:NEXT_PUBLIC_API_BASE
$apiProcess = $null
$webProcess = $null

function Wait-RecapsPreview {
    param([System.Diagnostics.Process]$Process, [string]$Uri, [string]$Name)
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    while ($timer.Elapsed.TotalSeconds -lt 120) {
        $Process.Refresh()
        if ($Process.HasExited) {
            throw "$Name exited with code $($Process.ExitCode). See $launchLogs."
        }
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $Uri -TimeoutSec 4
            if ($response.StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    throw "$Name readiness timed out. See $launchLogs."
}

try {
    $apiProcess = Start-Process -FilePath $pythonExe -WorkingDirectory $apiDir -ArgumentList @(
        '-B', 'local_preview.py', '--api-port', $ApiPort, '--web-port', $WebPort
    ) -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $launchLogs 'api.out') `
        -RedirectStandardError (Join-Path $launchLogs 'api.err')
    Wait-RecapsPreview -Process $apiProcess -Uri "$apiOrigin/healthz" -Name 'API'
    if (-not (Invoke-RestMethod "$apiOrigin/api/v1/auth/options" -TimeoutSec 4).preview) {
        throw 'API did not report preview mode.'
    }

    $env:NEXT_PUBLIC_API_BASE = $apiOrigin
    Push-Location $webDir
    try {
        & $nodeExe scripts/whisper-runtime.mjs
        if ($LASTEXITCODE -ne 0) { throw 'Whisper asset preparation failed.' }
    } finally {
        Pop-Location
    }
    $webProcess = Start-Process -FilePath $nodeExe -WorkingDirectory $webDir -ArgumentList @(
        'node_modules/next/dist/bin/next', 'dev', '--hostname', '127.0.0.1', '--port', $WebPort
    ) -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $launchLogs 'web.out') `
        -RedirectStandardError (Join-Path $launchLogs 'web.err')
    Wait-RecapsPreview -Process $webProcess -Uri "$webOrigin/" -Name 'Web'
    Write-Output "Recaps preview ready at $webOrigin"
    if (-not $Smoke) {
        Write-Output 'Press Ctrl+C to stop the preview.'
        while (-not $apiProcess.HasExited -and -not $webProcess.HasExited) {
            Start-Sleep -Milliseconds 500
        }
        throw "A preview service exited. See $launchLogs."
    }
} finally {
    $env:NEXT_PUBLIC_API_BASE = $savedApiBase
    foreach ($process in @($webProcess, $apiProcess)) {
        if ($null -ne $process -and -not $process.HasExited) {
            # Next.js runs child processes. Clean up only the tree we started.
            & taskkill.exe /PID $process.Id /T /F 2>$null | Out-Null
        }
    }
}
