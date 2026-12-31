$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
. "$PSScriptRoot\bootstrap.ps1" -Action Functions
$exe = Resolve-PilotPython
$mutex = [System.Threading.Mutex]::new($false, "Local\FgoMuMu0AutoGrindStart")
if (-not $mutex.WaitOne(0)) { Write-Output "Starting"; exit }
try {
    if (Test-Path grind.pid) {
        $active = Get-Process -Id ([int](Get-Content grind.pid)) -ErrorAction SilentlyContinue
        if ($active -and $active.ProcessName -in @('python','pythonw')) {
            Write-Output "Already running"
            return
        }
    }
    foreach ($file in @($exe, "auto_grind.py", "settings.py", "portable_vision.py", "portable_map.py")) {
        if (-not (Test-Path -LiteralPath $file)) { throw "Missing file: $file" }
    }
    & $exe -c 'import cv2, rapidocr_onnxruntime, PIL, settings; settings.load()'
    if ($LASTEXITCODE) { throw 'Missing dependencies or invalid settings. See bootstrap.ps1.' }
    if (Test-Path STOP) { Remove-Item -LiteralPath .\STOP }
    & $exe -c 'import sys; from probe import reconnect,adb; reconnect(); print(adb(sys.argv[1]).decode().strip())' get-state
    if ($LASTEXITCODE) { throw 'Cannot reach the device. Check PILOT_ADB and PILOT_SERIAL.' }
    if (Test-Path STOP) { throw "Stopped during startup" }
    $windowless = Join-Path (Split-Path -Parent $exe) 'pythonw.exe'
    if (Test-Path -LiteralPath $windowless) { $exe = $windowless }
    $p = Start-Process -FilePath $exe -ArgumentList "auto_grind.py" -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardError "$PSScriptRoot\errors.txt" -PassThru
    if ($p.WaitForExit(1600)) { throw "Script exited on startup. Check errors.txt and grind.log" }
    $p.Id | Set-Content grind.pid -Encoding Ascii
    $p.Id
} finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
