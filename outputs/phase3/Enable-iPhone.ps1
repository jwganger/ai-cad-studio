$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $shellRuntime = Join-Path $PSHOME 'pwsh.exe'
    if (-not (Test-Path -LiteralPath $shellRuntime)) { throw 'Run this helper with the installed PowerShell 7 runtime.' }
    Start-Process $shellRuntime -Verb RunAs -WindowStyle Hidden -ArgumentList @('-NoProfile', '-File', ('"' + $PSCommandPath + '"'))
    exit
}
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$listener = Get-NetTCPConnection -LocalPort 8769 -State Listen | Select-Object -First 1
$service = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $listener.OwningProcess)
if (-not $service.CommandLine.Contains((Join-Path $PSScriptRoot 'app.py'))) { throw 'Verified Design Studio server is not running.' }
$runtime = $service.ExecutablePath
if (-not (Test-Path -LiteralPath $runtime)) { throw 'Design Studio runtime is missing.' }
$ruleName = 'Design Studio - paired iPhone home network'
if (-not (Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8769,8770 -LocalAddress <LAN-IP> -RemoteAddress LocalSubnet -Program $runtime -Profile Any | Out-Null
}
# Explicit Windows application blocks override even a scoped allow rule.
# Preserve the block on every other TCP port and leave UDP blocks untouched.
$runtimeNormalized = [IO.Path]::GetFullPath(($runtime -replace '\\+', '\')).ToLowerInvariant()
Get-NetFirewallRule -Enabled True -Direction Inbound -Action Block | ForEach-Object {
    $blockRule = $_
    $application = $blockRule | Get-NetFirewallApplicationFilter
    if (-not $application.Program -or $application.Program -eq 'Any') { return }
    $blockedProgram = [IO.Path]::GetFullPath(($application.Program -replace '\\+', '\')).ToLowerInvariant()
    if ($blockedProgram -ne $runtimeNormalized) { return }
    $ports = $blockRule | Get-NetFirewallPortFilter
    if ($ports.Protocol -eq 'TCP' -and @($ports.LocalPort).Count -eq 1 -and $ports.LocalPort -eq 'Any') {
        $backupPath = Join-Path $projectRoot 'work/phase3-firewall-block-before.json'
        if (-not (Test-Path -LiteralPath $backupPath)) {
            [pscustomobject]@{ Name=$blockRule.Name; Program=$application.Program; LocalPort='Any'; Protocol='TCP' } | ConvertTo-Json | Set-Content -LiteralPath $backupPath
        }
        $blockRule | Set-NetFirewallRule -LocalPort @('1-8768','8771-65535')
    }
}
'Phone network access enabled for Design Studio only.' | Set-Content -LiteralPath (Join-Path $projectRoot 'work/phase3-phone-network-ready.txt')
