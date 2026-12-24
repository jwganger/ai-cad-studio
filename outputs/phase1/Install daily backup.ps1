$phase1Workspace = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$phase1Python = Join-Path $phase1Workspace 'work\.venv\Scripts\pythonw.exe'
$phase1Script = Join-Path $PSScriptRoot 'backup_job.py'
$phase1Identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$phase1Action = New-ScheduledTaskAction -Execute $phase1Python -Argument ('"' + $phase1Script + '"') -WorkingDirectory $PSScriptRoot
$phase1Triggers = @((New-ScheduledTaskTrigger -Daily -At '10:00'), (New-ScheduledTaskTrigger -AtLogOn -User $phase1Identity))
$phase1Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$phase1Principal = New-ScheduledTaskPrincipal -UserId $phase1Identity -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName '3D Design System - Daily backup - Phase 1' -Action $phase1Action -Trigger $phase1Triggers -Settings $phase1Settings -Principal $phase1Principal -Description 'Verified daily design snapshots; cloud upload only after owner connection. No modeling, printing or restore.' -ErrorAction Stop
