# Generates disabled task definitions. -Install is only for a fresh replacement PC.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Recovered,[switch]$Install)
$ErrorActionPreference='Stop'
$r=(Resolve-Path -LiteralPath $Recovered).Path
if(!(Get-Content -Raw -LiteralPath "$r\RESTORE-RESULT.json"|ConvertFrom-Json).verified){throw 'Run the full restore successfully first.'}
$base="$HOME\Documents\Codex"
$cad="$base\2026-09-15\AI CAD Studio"
$inv="$base\2026-05-10\i-have-designed-an-inventory-system"
$guard="$base\AI-CAD-Studio-Builds"
$runtime="$cad\work\.venv\Scripts\pythonw.exe"
$receipt="$env:LOCALAPPDATA\AICADStudio\ReceiptArchive"
$plan="$r\New PC plan"
$od=$env:OneDriveConsumer
if(!$od){throw 'Sign in to the personal OneDrive account first.'}
$null=New-Item -ItemType Directory -Path $plan -Force
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$utf8=New-Object System.Text.UTF8Encoding($false)
function Save-PlanText([string]$leaf,[string]$value){
 [IO.File]::WriteAllText((Join-Path $plan $leaf),$value,$utf8)
}
$cfg=Get-Content -Raw -Encoding UTF8 -LiteralPath "$r\Inventory\apps\print-edge\edge-hub.config.json"|ConvertFrom-Json
$cfg.sourceArchiveDir="$od\Documents\STL's"
$cfg.approvedLibraryDir='C:\AICADStudio\Approved Print Files'
foreach($p in $cfg.printers){$p.remoteStartEnabled=$false}
Save-PlanText 'edge-hub.config.json' ($cfg|ConvertTo-Json -Depth 20)
$params=Get-Content -Raw -Encoding UTF8 -LiteralPath "$r\ReceiptArchive\settings.json"|ConvertFrom-Json
$params.archive="$od\AI CAD Studio\Order Receipts"
$params.inventory=$inv
$params.spool="$HOME\.printnode\printnode\11\tmp"
$params.node="$r\node\node.exe"
Save-PlanText 'receipt-settings.json' ($params|ConvertTo-Json -Depth 10)
$tasks=@{
 'AI CAD Studio Print Edge'=@('powershell.exe',('-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$inv+'\apps\print-edge\start-local.ps1"'),$inv)
 'AI CAD Studio Label Edge'=@('powershell.exe',('-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$inv+'\scripts\start-label-edge.ps1"'),$inv)
 'AI CAD Studio Receipt Archive'=@("$r\Python\pythonw.exe",'archive.py',$receipt)
 '3D Design System - Daily backup - Phase 1'=@($runtime,('"'+$cad+'\outputs\phase1\backup_job.py"'),"$cad\outputs\phase1")
 'AI CAD Studio - Codex OneDrive Backup'=@($runtime,('-I "'+$cad+'\outputs\tool-studio\onedrive_backup.py"'),$cad)
 'AI CAD Studio - Recovery update'=@($runtime,('-I -B "'+$cad+'\outputs\tool-studio\recovery_pack.py"'),$cad)
 'AI CAD Studio - Recovery drill'=@($runtime,('-I -B "'+$cad+'\outputs\tool-studio\rehearse_recovery.py"'),$cad)
 'AI CAD Studio - Recovery health'=@('powershell.exe',('-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'+$cad+'\outputs\tool-studio\Recovery-Watch.ps1"'),$cad)
}
foreach($name in $tasks.Keys){
 $xml=New-Object System.Xml.XmlDocument
 $xml.Load("$r\Setup\$name.xml")
 $ns=New-Object System.Xml.XmlNamespaceManager($xml.NameTable)
 $ns.AddNamespace('t',$xml.DocumentElement.NamespaceURI)
 foreach($id in $xml.SelectNodes('//t:UserId',$ns)){$id.InnerText=$identity.User.Value}
 $enabled=$xml.SelectSingleNode('//t:Settings/t:Enabled',$ns)
 if(!$enabled){$enabled=$xml.Task.Settings.AppendChild($xml.CreateElement('Enabled',$ns.LookupNamespace('t')))}
 $enabled.InnerText='false'
 $action=$xml.SelectSingleNode('//t:Actions/t:Exec',$ns)
 foreach($i in 0,1,2){
  $leaf=@('Command','Arguments','WorkingDirectory')[$i]
  $n=$action.SelectSingleNode("t:$leaf",$ns)
  if(!$n){$n=$action.AppendChild($xml.CreateElement($leaf,$ns.LookupNamespace('t')))}
  $n.InnerText=$tasks[$name][$i]
 }
 $xml.Save("$plan\$name.xml")
}
Save-PlanText 'Start Studio.cmd' ('@powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "'+$cad+'\outputs\phase3\start.ps1"')
Write-Output "Prepared $($tasks.Count) disabled task definitions in $plan"
if(!$Install){return}
$copies=@(
 @('Studio',$cad),@('Inventory',$inv),@('Studio Tools',$guard),@('Slicer Lab',"$base\AI-CAD-Studio-Slicer-Lab"),
 @('ReceiptArchive',$receipt),@('Approved Print Files','C:\AICADStudio\Approved Print Files')
)
foreach($pair in $copies){if(Test-Path -LiteralPath $pair[1]){throw "Existing project found at $($pair[1]). No installation performed."}}
foreach($name in $tasks.Keys){if(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue){throw "Existing task found. $name"}}
function Copy-RecoveryTree([string]$from,[string]$to){
 if(!(Test-Path -LiteralPath $from) -or (Test-Path -LiteralPath $to)){throw "Expected new destination for $to"}
 & robocopy.exe $from $to /E /XJ /R:1 /W:1 /NFL /NDL /NJH /NJS /NP
 if($LASTEXITCODE -ge 8){throw "Copy failure for $to"}
}
foreach($pair in $copies){Copy-RecoveryTree (Join-Path $r $pair[0]) $pair[1]}
& "$r\Python\python.exe" -I -B "$PSScriptRoot\recover_shop.py" --install-layout $cad
if($LASTEXITCODE){throw 'Check restored Studio layout before continuing'}
Copy-RecoveryTree "$r\Label tools" "$inv\.codex-runtime\label-edge\tools"
Copy-RecoveryTree "$r\pgsql" "$guard\state\recovery\pgsql"
Copy-RecoveryTree "$r\Setup" "$guard\state\recovery\setup"
Copy-Item -LiteralPath "$plan\edge-hub.config.json" -Destination "$inv\apps\print-edge\edge-hub.config.json" -Force
Copy-Item -LiteralPath "$plan\receipt-settings.json" -Destination "$receipt\settings.json" -Force
foreach($p in (Get-ChildItem "$inv\apps" -Directory)){
 $json=Join-Path $p.FullName 'package.json'
 if(Test-Path -LiteralPath $json){
  $pkg=(Get-Content -LiteralPath $json -Raw|ConvertFrom-Json).name
  if($pkg -in 'web','operations-dashboard','label-edge','print-edge' -and !(Test-Path -LiteralPath "$inv\node_modules\$pkg")){
   New-Item -ItemType Junction -Path "$inv\node_modules\$pkg" -Target $p.FullName|Out-Null
  }
 }
}
$legacy='C:\Users\<user>'
$textFiles=@("$cad\AGENTS.md","$inv\AGENTS.md","$cad\STUDIO-FILES.md","$guard\README.md","$guard\Chat instructions\AGENTS.md")
$textFiles+=@(Get-ChildItem "$guard\Chat instructions\skills\ai-cad-studio-*\SKILL.md"|ForEach-Object {$_.FullName})
foreach($textFile in $textFiles){
 $v=[IO.File]::ReadAllText($textFile).Replace($legacy,$HOME).Replace($legacy.Replace('\','/'),$HOME.Replace('\','/'))
 [IO.File]::WriteAllText($textFile,$v,$utf8)
}
$chat="$guard\Chat instructions"
foreach($p in Get-ChildItem "$chat\skills" -Directory -Filter 'ai-cad-studio-*'){
 $to="$HOME\.codex\skills\$($p.Name)"
 if(!(Test-Path -LiteralPath $to)){Copy-RecoveryTree $p.FullName $to}
}
if(!(Test-Path -LiteralPath "$HOME\.codex\AGENTS.md")){Copy-Item -LiteralPath "$chat\AGENTS.md" -Destination "$HOME\.codex\AGENTS.md"}
foreach($name in $tasks.Keys){
 $xml=[IO.File]::ReadAllText("$plan\$name.xml")
 Register-ScheduledTask -TaskName $name -Xml $xml |Out-Null
}
Write-Output 'Installed into new folders only. All services remain disabled. Review account settings, paths and printers before activation.'
