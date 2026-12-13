param(
    [switch]$SkipBuild,
    [switch]$PrepareOnly,
    [switch]$ReleasePort,
    [switch]$AskDbUrl,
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

# Stop a DMA server left running on the port (e.g. an old window). Never stops other programs.
function Stop-PreviousServer([int]$ServerPort) {
    $owners = @(Get-NetTCPConnection -LocalPort $ServerPort -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique)
    if ($owners.Count -eq 0) {
        return
    }
    $title = $null
    try {
        $title = (Invoke-RestMethod -Uri "http://127.0.0.1:$ServerPort/openapi.json" -TimeoutSec 3).info.title
    }
    catch {}
    foreach ($owner in $owners) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$owner"
        if ($process.CommandLine -notmatch 'uvicorn' -or "$title" -notlike 'DMA*') {
            throw "Port $ServerPort is used by another program ($($process.Name), PID $owner). Close it or run with -Port 8001."
        }
        Write-Host "Stopping the previous DMA server on port $ServerPort (PID $owner)..."
        Stop-Process -Id $owner -Force
    }
    foreach ($attempt in 1..20) {
        if (-not (Get-NetTCPConnection -LocalPort $ServerPort -State Listen -ErrorAction SilentlyContinue)) {
            return
        }
        Start-Sleep -Milliseconds 250
    }
    throw "Port $ServerPort is still in use."
}

function Get-UvPath {
    $uv = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue
    if (-not $uv) {
        throw 'uv is required to create the Python environment or install backend packages. Install it from https://docs.astral.sh/uv/getting-started/installation/ and reopen your terminal.'
    }
    return $uv.Source
}

if (-not (Test-Path -LiteralPath $python)) {
    $uvPath = Get-UvPath
    Write-Host 'Creating the Python 3.12 environment...'
    & $uvPath venv --python 3.12 $venv
    Assert-CommandSuccess 'Python environment creation'
}

$ErrorActionPreference = 'Continue'
& $python -c 'import fastapi, uvicorn, httpx, dotenv, pypdf, psycopg, psycopg_pool, cryptography' *> $null
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE -ne 0) {
    $uvPath = Get-UvPath
    Write-Host 'Installing backend packages...'
    & $uvPath pip install --python $python -r (Join-Path $backend 'requirements.txt')
    Assert-CommandSuccess 'Backend package installation'
}

# Storage check before the build: Supabase DB URL in .env (asks for it when only old keys exist) or local SQLite.
$checkArgs = @((Join-Path $backend 'scripts\check_db.py'))
if ($AskDbUrl) {
    $checkArgs += '--ask'
}
& $python @checkArgs
if ($LASTEXITCODE -ne 0) {
    throw 'Storage check failed. See the message above.'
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

if ($ReleasePort -or -not $PrepareOnly) {
    Stop-PreviousServer $Port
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
    Write-Host 'Root .env is missing; only DMA_LOCAL_DB=1 lets the server start on local SQLite.'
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
