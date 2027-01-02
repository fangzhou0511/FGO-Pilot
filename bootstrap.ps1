param(
    [ValidateSet('Install', 'Data', 'Check', 'Console', 'Web', 'Functions')]
    [string] $Action = 'Install',
    [switch] $SkipData
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'

function Resolve-PilotPython {
    if ($env:PILOT_PYTHON) {
        if (-not (Test-Path -LiteralPath $env:PILOT_PYTHON -PathType Leaf)) {
            throw 'PILOT_PYTHON must be the full path to python.exe'
        }
        return (Resolve-Path -LiteralPath $env:PILOT_PYTHON).Path
    }
    $virtual = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $virtual) { return $virtual }
    $cmd = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notmatch '\\WindowsApps\\') {
        $resolved = & $cmd.Source -c 'import sys;print(sys.executable)'
        if ($LASTEXITCODE -eq 0 -and $resolved) { return $resolved }
    }
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($launcher) {
        $resolved = & $launcher.Source -3 -c 'import sys;print(sys.executable)'
        if ($LASTEXITCODE -eq 0 -and $resolved) { return $resolved }
    }
    $pyenv = Join-Path $HOME '.pyenv\pyenv-win\versions'
    if (Test-Path -LiteralPath $pyenv) {
        $install = Get-ChildItem -LiteralPath $pyenv -Directory |
            Where-Object { $_.Name -match '^3\.\d+\.\d+$' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'python.exe')) } |
            Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
        if ($install) { return (Join-Path $install.FullName 'python.exe') }
    }
    throw 'Python 3.10+ required. Set PILOT_PYTHON to the full path to python.exe.'
}

function Invoke-PilotPython {
    param([string[]] $Arguments)
    & $script:PilotPython @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python failed ($LASTEXITCODE): $($Arguments[0])" }
}

if ($Action -eq 'Functions') { return }
Set-Location -LiteralPath $PSScriptRoot
$script:PilotPython = Resolve-PilotPython
Invoke-PilotPython -Arguments @('-c', 'import sys;sys.exit(0 if sys.version_info >= (3,10) else 1)')
if ($Action -eq 'Install') {
    if (-not $env:PILOT_PYTHON -and -not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        Invoke-PilotPython -Arguments @('-m','venv','.venv')
        $script:PilotPython = Resolve-PilotPython
    }
    Write-Host "Installing into $script:PilotPython"
    Invoke-PilotPython -Arguments @('-m','pip','install','-r','requirements.txt')
}
if ($Action -eq 'Data' -or ($Action -eq 'Install' -and -not $SkipData)) {
    try { Invoke-PilotPython -Arguments @('mystic_codes.py') }
    catch { Write-Warning "Optional master skill references unavailable. Retry mystic_codes.py later." }
    if (-not (Test-Path -LiteralPath 'routine_data.json')) { Invoke-PilotPython -Arguments @('routine_planner.py','--build') }
    if (-not (Test-Path -LiteralPath 'units.json')) { Invoke-PilotPython -Arguments @('build_units.py') }
    $newSpots = -not (Test-Path -LiteralPath 'quest_spots.json')
    if ($newSpots) { Invoke-PilotPython -Arguments @('build_spots.py') }
    # The builder checks the local index and fetches only missing phases.
    Invoke-PilotPython -Arguments @('build_bosses.py')
}
if ($Action -eq 'Console') {
    $pythonw = Join-Path (Split-Path $script:PilotPython) 'pythonw.exe'
    if (-not (Test-Path -LiteralPath $pythonw)) { throw 'pythonw.exe missing' }
    Start-Process -FilePath $pythonw -ArgumentList 'desktop.py' -WorkingDirectory $PSScriptRoot
}
if ($Action -eq 'Web') {
    Invoke-PilotPython -Arguments @('server.py')
}
if ($Action -eq 'Check') {
    Invoke-PilotPython -Arguments @('-m','unittest','test_desktop')
    Invoke-PilotPython -Arguments @('-m','unittest','test_public','test_map','test_portable','test_roster','test_training','test_skills','test_babylonia','test_babylonia_choices','test_solomon','test_synergy','test_support_levels','test_support_follow','test_borrowed_catalog','test_borrowed_skills','test_borrowed_portable','test_emulator_profiles','test_routine','test_routine_planner','test_routine_rewards','test_routes','test_batch','test_store_ap')
    Invoke-PilotPython -Arguments @('test_session.py')
    if ((Test-Path -LiteralPath 'samples\frame522.png') -and (Test-Path -LiteralPath 'test_grind.py')) {
        foreach ($file in @('test_ops.py','test_party.py','test_party_more.py','test_tactics_more.py','test_spots.py','test_panel.py','test_grind.py')) {
            if (Test-Path -LiteralPath $file) {
                Write-Host "Checking $file"
                Invoke-PilotPython -Arguments @($file,'--ocr')
            }
        }
    } else {
        Write-Host 'Private screenshot checks skipped.'
    }
    Write-Host 'Offline checks passed.'
}
