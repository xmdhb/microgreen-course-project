param(
    [ValidateSet('demo','solve','compare','test','verify-ui','experiments')][string]$Mode = 'demo',
    [string]$Budget = '280',
    [ValidateSet('exact','equal_share','greedy','unconstrained')][string]$Method = 'exact',
    [switch]$Dominance,
    [switch]$NoBudgetPruning,
    [string]$Python = '',
    [ValidatePattern('^[A-Za-z0-9._-]+$')][string]$Environment = '.venv',
    [ValidateRange(1024,65535)][int]$Port = 18502
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:MPLBACKEND = 'Agg'
if ($Environment -in @('.', '..')) { throw 'Environment must be a directory name in this repository.' }
$budgetPython = Join-Path (Join-Path $PSScriptRoot $Environment) 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $budgetPython)) {
    & (Join-Path $PSScriptRoot 'setup.ps1') -Python $Python -Environment $Environment
}
$budgetStamp = Get-Date -Format 'yyyyMMdd_HHmmss_fff'
$budgetOutput = 'results/budget_run_' + $budgetStamp
$budgetPruneFlag = if ($NoBudgetPruning) { '--no-budget-pruning' } else { '--budget-pruning' }
$budgetDominanceFlag = if ($Dominance) { '--dominance-pruning' } else { '--no-dominance-pruning' }
switch ($Mode) {
    'demo' {
        Write-Host ('Open http://127.0.0.1:' + $Port + ' ; press Ctrl+C to stop.')
        & $budgetPython -m streamlit run budget_app.py --server.headless=true --server.address=127.0.0.1 --server.port=$Port --browser.gatherUsageStats=false
    }
    'solve' {
        & $budgetPython -m budgetopt.cli --problem budgetopt/data/central_park_case.json --budget $Budget --method $Method $budgetPruneFlag $budgetDominanceFlag --output ($budgetOutput + '/solution.json')
    }
    'compare' {
        & $budgetPython tools/budget_compare.py --budget $Budget $budgetPruneFlag $budgetDominanceFlag --output ($budgetOutput + '/comparison.json')
    }
    'test' {
        & $budgetPython verify_budget_engineering.py --baseline-root $PSScriptRoot --output-dir ('verification/budget_' + $budgetStamp)
    }
    'verify-ui' {
        & $budgetPython verify_budget_ui.py --output ('verification/budget_ui_' + $budgetStamp + '.json')
    }
    'experiments' {
        & $budgetPython tools/run_budget_experiments.py --output ('experiments/rerun_' + $budgetStamp)
    }
}
if ($LASTEXITCODE -ne 0) { throw ('Budget workflow failed with exit code ' + $LASTEXITCODE) }
if ($Mode -in @('solve','compare')) { Write-Host ('Saved output: ' + (Join-Path $PSScriptRoot $budgetOutput)) }
