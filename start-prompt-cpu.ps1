param([switch]$OpenBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$pythonExe = Join-Path $projectRoot '.venv-cpu\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Run the setup commands in CPU_GUI_README.md first.' }
Set-Location -LiteralPath $projectRoot
$env:PYTHONDONTWRITEBYTECODE = '1'
if ($OpenBrowser) { Start-Process 'http://127.0.0.1:42096' }
& $pythonExe -B -m cpu_gui.server
if ($LASTEXITCODE -ne 0) { throw "CPU Prompt Studio exited with code $LASTEXITCODE. Existing services were not changed." }
