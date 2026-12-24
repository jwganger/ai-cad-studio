$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '../..')
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = 'outputs/tool-studio;outputs/phase3;outputs/phase5;outputs/phase1'
    & work/.venv/Scripts/python.exe -m unittest test_tools test_accessory test_demo test_reliability test_protections test_holder_design test_manual_cad -v
    if ($LASTEXITCODE -ne 0) { throw 'Workflow regression tests failed' }
    & 'C:/Program Files/nodejs/node.exe' outputs/tool-studio/test-corners.cjs
    if ($LASTEXITCODE -ne 0) { throw 'Selection checks failed' }
    & 'C:/Program Files/nodejs/node.exe' outputs/tool-studio/test-viewer-math.cjs
    if ($LASTEXITCODE -ne 0) { throw 'Movement and mating checks failed' }
} finally { $env:PYTHONPATH = $previousPythonPath; Pop-Location }
