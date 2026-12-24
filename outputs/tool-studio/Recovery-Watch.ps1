$ErrorActionPreference='Stop'
$guard=Join-Path $HOME 'Documents\Codex\AI-CAD-Studio-Builds'
$state=Join-Path $guard 'state\recovery'
$issues=@()
function Test-RecoveryAge([string]$rel,[double]$hours,[string]$field){
 $file=Join-Path $guard $rel
 if(!(Test-Path -LiteralPath $file)){return $false}
 if((Get-Item -LiteralPath $file).LastWriteTime -lt (Get-Date).AddHours(-$hours)){return $false}
 $info=Get-Content -LiteralPath $file -Raw -Encoding UTF8|ConvertFrom-Json
 if($info.errors.Count){return $false}
 if($field -and $info.$field -ne $true){return $false}
 return $true
}
try{
 if(!(Get-Process OneDrive -ErrorAction SilentlyContinue)){$issues+='OneDrive is not running.'}
 if(!(Test-RecoveryAge 'state\recovery\status.json' 3 '')){$issues+='Inventory recovery snapshot failed or is overdue.'}
 if(!(Test-RecoveryAge 'state\onedrive\status.json' 1 'local_verified')){
   $s=Get-Content -Raw "$guard\state\onedrive\status.json"|ConvertFrom-Json
   if($s.finished -or (Get-Item "$guard\state\onedrive\status.json").LastWriteTime -lt (Get-Date).AddHours(-1)){$issues+='Project backup failed or is overdue.'}
 }
 if(!(Test-RecoveryAge 'state\recovery\rehearsal.json' 216 'verified')){$issues+='Offline recovery test failed or is overdue.'}
 $py=Join-Path $PSScriptRoot '..\..\work\.venv\Scripts\python.exe'
 $pending=& $py -I -B (Join-Path $PSScriptRoot 'recovery_pack.py') --pending
 if($LASTEXITCODE -ne 0 -or [int]$pending -gt 0){$issues+='OneDrive has missing files or uploads overdue by two hours.'}
}catch{$issues+='Recovery status could not be checked.'}
if($issues.Count){
 $message=($issues -join [Environment]::NewLine)
 $file=Join-Path $state 'warning.txt'
 $notify=!(Test-Path -LiteralPath $file) -or (Get-Item -LiteralPath $file).LastWriteTime -lt (Get-Date).AddHours(-6)
 if($notify){
  Set-Content -LiteralPath $file -Value $message
  (New-Object -ComObject WScript.Shell).Popup($message,120,'AI CAD Studio recovery needs attention',48)|Out-Null
 }
 exit 1
}
Set-Content -LiteralPath (Join-Path $state 'watch-ok.txt') -Value (Get-Date -Format o)
