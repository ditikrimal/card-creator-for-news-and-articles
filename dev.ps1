<#
.SYNOPSIS
  Starts the API and the studio frontend together.

.DESCRIPTION
  First run does the setup too: virtualenv, dependencies, static font
  instances, brand logos and demo media. Afterwards it just launches both
  servers.

.EXAMPLE
  .\dev.ps1
  .\dev.ps1 -Setup      # force the setup steps to run again
#>
[CmdletBinding()]
param(
    [switch]$Setup,
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv/Scripts/python.exe'

function Write-Step($message) {
    Write-Host "`n==> $message" -ForegroundColor Cyan
}

function Invoke-Script($name) {
    & $python (Join-Path $backend "scripts/$name")
    if ($LASTEXITCODE -ne 0) { throw "$name failed" }
}

if ($Setup -or -not (Test-Path $python)) {
    Write-Step 'Creating the Python environment'
    python -m venv (Join-Path $backend '.venv')
    & $python -m pip install --upgrade pip --quiet
    & $python -m pip install -r (Join-Path $backend 'requirements-dev.txt') --quiet
}

$fontsBuilt = Get-ChildItem (Join-Path $backend 'assets/fonts') -Filter '*.ttf' -ErrorAction SilentlyContinue
if ($Setup -or -not $fontsBuilt) {
    Write-Step 'Building static font instances'
    Invoke-Script 'build_fonts.py'
}

$brandsBuilt = Get-ChildItem (Join-Path $backend 'assets/brands') -Filter '*.png' -ErrorAction SilentlyContinue
if (-not $brandsBuilt) {
    Write-Step 'Preparing brand logos'
    Invoke-Script 'build_brands.py'
}

if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Step 'Installing frontend dependencies'
    Push-Location $frontend
    try { npm install } finally { Pop-Location }
}

# Catches the failures a health check cannot: Devanagari not shaping, a missing
# masthead, a template that no longer renders.
Write-Step 'Verifying the rendering stack'
Invoke-Script 'verify_runtime.py'

Write-Step "Starting the API on http://127.0.0.1:$ApiPort"
$api = Start-Process -PassThru -NoNewWindow -FilePath $python `
    -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--reload', '--port', $ApiPort) `
    -WorkingDirectory $backend

Write-Step "Starting the studio on http://localhost:$WebPort"
Write-Host 'Press Ctrl+C to stop both.' -ForegroundColor DarkGray
try {
    Push-Location $frontend
    $env:NTS_API = "http://127.0.0.1:$ApiPort"
    npm run dev -- --port $WebPort
}
finally {
    Pop-Location
    if ($api -and -not $api.HasExited) {
        Write-Step 'Stopping the API'
        Stop-Process -Id $api.Id -Force -ErrorAction SilentlyContinue
    }
}
