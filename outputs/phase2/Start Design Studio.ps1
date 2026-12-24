$ErrorActionPreference = 'Stop'
$designRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$phase3Launcher = Join-Path $designRoot 'outputs/phase3/start.ps1'
if (Test-Path -LiteralPath $phase3Launcher) {
    & $phase3Launcher
    Start-Process 'http://127.0.0.1:8767/phone'
    exit
}
$designPython = Join-Path $designRoot 'work/.venv/Scripts/pythonw.exe'
$designServer = Join-Path $PSScriptRoot 'server.py'
$designUrl = 'http://127.0.0.1:8767'
try { $null = Invoke-WebRequest "$designUrl/api/projects" -TimeoutSec 2 -UseBasicParsing }
catch {
    Start-Process -FilePath $designPython -ArgumentList @('"' + $designServer + '"') -WorkingDirectory $designRoot -WindowStyle Hidden
    $designReady = $false
    for ($designAttempt=0; $designAttempt -lt 20; $designAttempt++) {
        Start-Sleep -Milliseconds 500
        try { $null = Invoke-WebRequest "$designUrl/api/projects" -TimeoutSec 2 -UseBasicParsing; $designReady=$true; break } catch {}
    }
    if (-not $designReady) { throw 'Design Studio could not start. Existing saved work is unchanged.' }
}
Start-Process $designUrl
