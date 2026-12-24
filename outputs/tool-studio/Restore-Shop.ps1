[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference='Stop'
$dest=[IO.Path]::GetFullPath($Destination)
if($dest.Length -gt 75 -or $dest -notmatch '^[A-Za-z]:\\' -or (Test-Path -LiteralPath $dest)){throw 'Pick a new short local path such as C:\CCRestore. Existing folders are never overwritten.'}
if($env:OneDrive -and $dest.StartsWith($env:OneDrive,[StringComparison]::OrdinalIgnoreCase)){throw 'Choose a local destination outside OneDrive.'}
$set=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'Recovery.json') -Raw -Encoding UTF8|ConvertFrom-Json
function Confirm-RecoveryFile([string]$Path,[string]$Hash){
 if((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Hash){throw "Checksum failure for $Path"}
}
$runtime=$set.packages.Python
if($runtime.file -notmatch '^Python-[0-9a-f]{16}\.zip$'){throw 'Unexpected filename'}
$zip=Join-Path $PSScriptRoot ('Packages\'+$runtime.file)
Confirm-RecoveryFile $zip $runtime.sha256
foreach($file in 'recover_shop.py','restore_onedrive.py'){Confirm-RecoveryFile (Join-Path $PSScriptRoot $file) $set.scripts.$file}
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory($zip,$dest)
$python=Join-Path $dest 'Python\python.exe'
$arguments=@('-I','-B','-u',(Join-Path $PSScriptRoot 'recover_shop.py'),$dest)

& $python @arguments
if($LASTEXITCODE){throw 'Recovery incomplete. Preserve the log and use a new folder on retry.'}
