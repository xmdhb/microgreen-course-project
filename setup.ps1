param([string]$Python = '', [ValidatePattern('^[A-Za-z0-9._-]+$')][string]$Environment = '.venv')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
if ($Environment -in @('.', '..')) { throw 'Environment must be a directory name in this stage.' }
$mgVenvRoot = Join-Path $PSScriptRoot $Environment
$mgVenvPython = Join-Path $mgVenvRoot 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $mgVenvPython)) {
    $mgCandidates = @()
    if ($Python) { $mgCandidates += $Python }
    if ($env:MICROGREEN_PYTHON) { $mgCandidates += $env:MICROGREEN_PYTHON }
    $mgExistingConfig = Join-Path $PSScriptRoot '.venv\pyvenv.cfg'
    if (Test-Path -LiteralPath $mgExistingConfig) {
        $mgExecutableLine = Get-Content -LiteralPath $mgExistingConfig -Encoding UTF8 | Where-Object { $_ -match '^executable\s*=' } | Select-Object -First 1
        if ($mgExecutableLine) { $mgCandidates += (($mgExecutableLine -split '=',2)[1].Trim()) }
    }
    $mgEnvironmentRecord = Join-Path $PSScriptRoot 'environment.json'
    if (Test-Path -LiteralPath $mgEnvironmentRecord) {
        $mgSavedEnvironment = Get-Content -LiteralPath $mgEnvironmentRecord -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($mgSavedEnvironment.base_executable) { $mgCandidates += $mgSavedEnvironment.base_executable }
    }
    $mgSystemPython = Get-Command python -ErrorAction SilentlyContinue
    if ($mgSystemPython -and $mgSystemPython.Source -notmatch 'Microsoft\\WindowsApps\\python.exe$') { $mgCandidates += $mgSystemPython.Source }
    $mgRuntimes = Get-ChildItem -LiteralPath 'C:\Program Files\WindowsApps' -Directory -Filter 'OpenAI.CodexPrimaryRuntime.*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending
    foreach ($mgRuntime in $mgRuntimes) { $mgCandidates += (Join-Path $mgRuntime.FullName 'dependencies\python\python.exe') }
    $mgBasePython = $mgCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $mgBasePython) { throw 'Python 3.12 is required. Run setup.ps1 -Python <full path to python.exe>.' }
    & $mgBasePython -m venv $mgVenvRoot
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
& $mgVenvPython -c "import sys; assert sys.version_info[:2] == (3,12), 'This lock was validated on Python 3.12'"
if ($LASTEXITCODE -ne 0) { throw 'A working Python 3.12 environment is required.' }
& $mgVenvPython tools/run_capture.py --log-dir ('logs/setup_' + $Environment + '_' + (Get-Date -Format 'yyyyMMdd_HHmmss')) -- $mgVenvPython -m pip install -r requirements-lock-windows-py312.txt --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Inspect logs/setup_*.' }
& $mgVenvPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency consistency check failed.' }
& $mgVenvPython tools/apply_compat.py
if ($LASTEXITCODE -ne 0) { throw 'Compatibility patch failed.' }
Write-Host 'MicroGreen baseline setup completed.'
