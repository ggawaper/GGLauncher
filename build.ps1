$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& .\.venv\Scripts\python.exe build.py
if ($LASTEXITCODE) { throw 'Launcher build failed' }
