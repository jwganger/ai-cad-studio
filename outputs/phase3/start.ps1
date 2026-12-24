$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$runtime = Join-Path $projectRoot 'work/.venv/Scripts/pythonw.exe'
if (-not (Get-NetTCPConnection -LocalPort 8768 -State Listen -ErrorAction SilentlyContinue)) {
    Start-Process -FilePath $runtime -ArgumentList ('"'+(Join-Path $PSScriptRoot 'credentials.py')+'"') -WindowStyle Hidden -RedirectStandardError (Join-Path $projectRoot 'work/phase3-setup-error.log')
}
$bridgeConfig = Join-Path $projectRoot 'work/cloud-private/bridge.dpapi'
$bridgeScript = Join-Path $PSScriptRoot 'cloud_bridge.py'
if (Test-Path -LiteralPath $bridgeConfig) {
    $bridgeProcess = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'pythonw.exe' -and $_.CommandLine -and $_.CommandLine.Contains($bridgeScript) }
    if (-not $bridgeProcess) {
        Start-Process -FilePath $runtime -ArgumentList ('"'+$bridgeScript+'"') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $projectRoot 'work/cloud-bridge.log') -RedirectStandardError (Join-Path $projectRoot 'work/cloud-bridge-error.log')
    }
}
$existing = Get-NetTCPConnection -LocalPort 8767 -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    $service = Get-CimInstance Win32_Process -Filter ('ProcessId = '+$existing.OwningProcess)
    if (-not $service.CommandLine.Contains((Join-Path $PSScriptRoot 'app.py'))) { throw 'Port 8767 belongs to another server; do not terminate it blindly.' }
} else {
    Start-Process -FilePath $runtime -ArgumentList ('"'+(Join-Path $PSScriptRoot 'app.py')+'"') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $projectRoot 'work/phase3-server.log') -RedirectStandardError (Join-Path $projectRoot 'work/phase3-server-error.log')
}
