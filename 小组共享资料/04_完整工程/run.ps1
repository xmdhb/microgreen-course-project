param(
    [ValidateSet('minimal','all','ui','verify-ui')][string]$Mode = 'minimal',
    [string]$Python = '',
    [ValidatePattern('^[A-Za-z0-9._-]+$')][string]$Environment = '.venv',
    [int]$Port = 18501
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:MPLBACKEND = 'Agg'
if ($Environment -in @('.', '..')) { throw 'Environment must be a directory name in this stage.' }
$mgPython = Join-Path (Join-Path $PSScriptRoot $Environment) 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $mgPython)) { & (Join-Path $PSScriptRoot 'setup.ps1') -Python $Python -Environment $Environment }
$mgStamp = Get-Date -Format 'yyyyMMdd_HHmmss'
if ($Mode -eq 'ui') {
    Push-Location -LiteralPath (Join-Path $PSScriptRoot 'MicroGreen')
    try { & $mgPython -m streamlit run framework/main.py --server.headless=true --server.address=127.0.0.1 --server.port=$Port --browser.gatherUsageStats=false }
    finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw 'Streamlit exited with an error.' }
} elseif ($Mode -eq 'verify-ui') {
    & $mgPython tools/run_capture.py --log-dir ('logs/ui_' + $mgStamp) -- $mgPython tools/verify_ui.py --output ('results/ui_' + $mgStamp)
    if ($LASTEXITCODE -ne 0) { throw 'UI input/output verification failed.' }
} else {
    $mgFigures = if ($Mode -eq 'minimal') { '8' } else { '3,5,6,7,8,9,10,11,14' }
    & $mgPython run_suite.py --figures $mgFigures --output ('results/run_' + $mgStamp)
    if ($LASTEXITCODE -ne 0) { throw 'One or more experiments failed. See suite.json and logs.' }
    & $mgPython tools/run_capture.py --log-dir ('logs/baseline_' + $mgStamp) -- $mgPython baseline.py --config configs/fig08_outdoor.json --output ('results/baseline_' + $mgStamp + '.json')
    if ($LASTEXITCODE -ne 0) { throw 'Baseline JSON adapter failed.' }
}
