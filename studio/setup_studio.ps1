$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
python -c "import sys; assert sys.version_info >= (3,12)"
if ($LASTEXITCODE) { throw "Install Python 3.12 or newer on PATH." }
if (!(Test-Path '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE) { throw "Virtual environment creation failed." }
}
& .\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE) { throw "Studio dependency installation failed." }
