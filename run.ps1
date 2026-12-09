param(
    [switch]$SkipBuild,
    [switch]$PrepareOnly,
    [ValidateRange(1, 65535)][int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venv = Join-Path $root '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$packageCache = Join-Path $root '.uv-cache-server'
if (-not (Test-Path -LiteralPath (Join-Path $packageCache 'wheels-v7'))) {
    $packageCache = Join-Path $root '.uv-cache'
}
$env:UV_CACHE_DIR = $packageCache

function Assert-CommandSuccess([string]$Step) {
    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed (exit code: $LASTEXITCODE)"
    }
}

$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) {
    throw 'uv is required. Install it from https://docs.astral.sh/uv/getting-started/installation/'
}

if (-not (Test-Path -LiteralPath $python)) {
    Write-Host 'Creating the Python 3.12 environment...'
    & $uv.Source venv --python 3.12 $venv
    Assert-CommandSuccess 'Python environment creation'
}

$ErrorActionPreference = 'Continue'
& $python -c 'import fastapi, uvicorn, httpx, dotenv, pypdf' *> $null
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing backend packages...'
    & $uv.Source pip install --python $python -r (Join-Path $backend 'requirements.txt')
    Assert-CommandSuccess 'Backend package installation'
}

if (-not $SkipBuild) {
    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npm) {
        throw 'Node.js and npm are required.'
    }
    Push-Location $frontend
    try {
        if (-not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules'))) {
            Write-Host 'Installing frontend packages...'
            & $npm.Source ci
            Assert-CommandSuccess 'Frontend package installation'
        }
        Write-Host 'Building the frontend...'
        & $npm.Source run build
        Assert-CommandSuccess 'Frontend build'
    }
    finally {
        Pop-Location
    }
}
elseif (-not (Test-Path -LiteralPath (Join-Path $frontend 'dist\index.html'))) {
    throw 'Frontend build is missing. Run again without -SkipBuild.'
}

if ($PrepareOnly) {
    return
}

$envFile = Join-Path $root '.env'
$serverArgs = @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$Port")
if (Test-Path -LiteralPath $envFile) {
    $serverArgs += @('--env-file', $envFile)
}
else {
    Write-Host 'Root .env is missing; local SQLite and saved AI results will be used.'
}

Write-Host "Open http://localhost:$Port (stop with Ctrl+C)"
Push-Location $backend
try {
    & $python @serverArgs
    Assert-CommandSuccess 'FastAPI server'
}
finally {
    Pop-Location
}
