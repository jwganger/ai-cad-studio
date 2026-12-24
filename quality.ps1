param([string]$Python='python')
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONPATH=(@('outputs/phase1','outputs/phase3','outputs/phase5','outputs/tool-studio')|ForEach-Object {Join-Path $PSScriptRoot $_}) -join ';'
$env:PYTHONUTF8='1'
$env:DESIGN_DISABLE_DAILY='1'
$env:OPENAI_API_KEY=''
function Invoke-QualityPython {
    & $Python @args
    if ($LASTEXITCODE) {throw "Check failed ($LASTEXITCODE)"}
}
$core=@('outputs/phase3/evidence_units.py','outputs/phase3/diagnostics.py','outputs/tool-studio/fit_review.py','outputs/tool-studio/print_review.py')
Invoke-QualityPython -m pip check
Invoke-QualityPython tests/release_check.py
Invoke-QualityPython -m ruff format --check @core tests verify.py
Invoke-QualityPython -m ruff check @core tests verify.py
Invoke-QualityPython -m mypy @core tests/evaluate.py
Invoke-QualityPython -m coverage run -m unittest discover -s tests
Invoke-QualityPython -m coverage report
Invoke-QualityPython -m coverage xml
Invoke-QualityPython tests/evaluate.py
Invoke-QualityPython tests/benchmark.py
