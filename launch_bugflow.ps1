param(
    [switch]$BackendOnly,
    [switch]$FrontendOnly
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $root '.venv\Scripts\python.exe'
$scriptPath = $PSCommandPath

function Test-PortListening([int]$Port) {
    return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1)
}

if ($BackendOnly) {
    Set-Location $backend
    Write-Host 'Applying BugFlow database migrations...' -ForegroundColor Cyan
    & $python manage.py migrate --noinput
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Database migration failed. Read the error above; the server was not started.' -ForegroundColor Red
        Read-Host 'Press Enter to close this window'
        exit 1
    }
    Write-Host 'Starting Django API at http://127.0.0.1:8000/' -ForegroundColor Green
    & $python manage.py runserver 127.0.0.1:8000
    exit $LASTEXITCODE
}

if ($FrontendOnly) {
    Set-Location $frontend
    npm run dev -- --host 127.0.0.1 --port 5182
    exit $LASTEXITCODE
}

if (-not (Test-Path $python)) {
    Write-Host "Python environment not found: $python" -ForegroundColor Red
    Write-Host 'Expected the existing .venv folder in the BugFlow project root.'
    exit 1
}

if (-not (Test-PortListening 8000)) {
    if (-not $env:BUGFLOW_DB_PASSWORD) {
        $secure = Read-Host 'Enter your existing PostgreSQL password' -AsSecureString
        $env:BUGFLOW_DB_PASSWORD = [System.Net.NetworkCredential]::new('', $secure).Password
    }
    Write-Host 'Opening Django backend window; migrations will run before the API starts.' -ForegroundColor Cyan
    $backendArgs = @('-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$scriptPath`"", '-BackendOnly')
    Start-Process powershell.exe -WorkingDirectory $backend -ArgumentList $backendArgs

    $backendReady = $false
    for ($i = 0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 1
        if (Test-PortListening 8000) { $backendReady = $true; break }
    }
    if (-not $backendReady) {
        Write-Host 'Django did not start on port 8000. Check the backend window before starting the frontend.' -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host 'Django is already listening on port 8000; leaving the running backend untouched.' -ForegroundColor Yellow
}

if (-not (Test-PortListening 5182)) {
    Write-Host 'Opening React frontend window...' -ForegroundColor Cyan
    $frontendArgs = @('-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$scriptPath`"", '-FrontendOnly')
    Start-Process powershell.exe -WorkingDirectory $frontend -ArgumentList $frontendArgs
} else {
    Write-Host 'React is already listening on port 5182; leaving the running frontend untouched.' -ForegroundColor Yellow
}

Write-Host 'BugFlow startup complete: http://127.0.0.1:5182/' -ForegroundColor Green
