$phase1Root = $PSScriptRoot
$phase1Workspace = Split-Path (Split-Path $phase1Root -Parent) -Parent
$phase1Python = Join-Path $phase1Workspace 'work\.venv\Scripts\pythonw.exe'
Start-Process -FilePath $phase1Python -ArgumentList @((Join-Path $phase1Root 'desktop.py')) -WorkingDirectory $phase1Root -WindowStyle Hidden
