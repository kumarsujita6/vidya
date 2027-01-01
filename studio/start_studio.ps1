param([ValidateRange(1024,65535)][int]$Port=8765, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw 'Install Python 3.12 and run powershell -NoProfile -ExecutionPolicy Bypass -File .\setup_studio.ps1 in studio first.'
}
& $python -c "import fastapi, uvicorn, jinja2, python_multipart, pdfplumber, pypdfium2, reportlab, PIL, pydantic, jwt, oauthlib"
if ($LASTEXITCODE) {throw 'Python dependencies missing. Run setup_studio.ps1 in studio.'}
$env:PYTHONUTF8 = '1'
$argsList = @('-X', 'utf8', 'launch.py', "$Port")
if ($NoBrowser) { $argsList += '--no-browser' }
& $python @argsList
exit $LASTEXITCODE
