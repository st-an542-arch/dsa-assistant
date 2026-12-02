# Quick start for DSA Assistant (single file).
#
#   .\start-local.ps1                      - start (free port is chosen automatically)
#   .\start-local.ps1 -Stop                - stop, keep database volume
#   .\start-local.ps1 -Stop -RemoveVolumes - stop and delete the database
#
# From cmd: start.cmd  (or start.cmd -Stop)
[CmdletBinding()]
param(
    [ValidateRange(0, 65535)]
    [int]$Port = 0,
    [switch]$NoBrowser,
    [switch]$Stop,
    [switch]$RemoveVolumes,
    [string]$ProjectName = 'dsa-assistant-local'
)

$ErrorActionPreference = 'Stop'
$composeFile = Join-Path $PSScriptRoot 'public\deploy\compose.frontend.yml'
$envFile = Join-Path $PSScriptRoot '.env.quickstart'

function Test-PortFree {
    param([int]$Value)
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Value)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($null -ne $listener) {
            $listener.Stop()
        }
    }
}

if (-not (Get-Command docker -CommandType Application -ErrorAction SilentlyContinue)) {
    throw 'Docker CLI not found. Install and open Docker Desktop first.'
}

docker compose version | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw 'Docker Compose v2 or later is required. Update Docker Desktop.'
}

$engine = docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0 -or $engine -ne 'linux') {
    throw 'Open Docker Desktop, wait until the engine starts, and select Linux containers.'
}

if ($Stop) {
    $previousJwt = $env:JWT_SECRET
    try {
        if (-not (Test-Path -LiteralPath $envFile)) {
            # Only service names are needed for down; the placeholder is not saved.
            $env:JWT_SECRET = 'stop-only'
        }
        $downArgs = @('-p', $ProjectName, '-f', $composeFile)
        if (Test-Path -LiteralPath $envFile) {
            $downArgs = @('-p', $ProjectName, '--env-file', $envFile, '-f', $composeFile)
        }
        $downArgs += 'down'
        if ($RemoveVolumes) {
            $downArgs += '-v'
        }
        & docker compose @downArgs
        if ($LASTEXITCODE -ne 0) {
            throw 'Failed to stop containers. Check Docker Desktop.'
        }
    } finally {
        $env:JWT_SECRET = $previousJwt
    }
    Write-Host "DSA Assistant stopped (project $ProjectName)."
    return
}

if ($Port -eq 0) {
    $Port = 8000
    while ($Port -le 8099 -and -not (Test-PortFree $Port)) {
        $Port += 1
    }
    if ($Port -gt 8099) {
        throw 'No free port found in range 8000-8099.'
    }
} elseif (-not (Test-PortFree $Port)) {
    throw "Port $Port is already in use. Run without -Port or specify another one."
}

if (-not (Test-Path -LiteralPath $envFile)) {
    $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $bytes = New-Object byte[] 48
        $random.GetBytes($bytes)
        $secret = [Convert]::ToBase64String($bytes)
        Set-Content -LiteralPath $envFile -Value "JWT_SECRET=$secret" -Encoding Ascii
    } finally {
        $random.Dispose()
    }
}

$previousPort = $env:WEB_PORT
$previousSecureCookie = $env:AUTH_COOKIE_SECURE
$previousJwt = $env:JWT_SECRET
try {
    $env:WEB_PORT = "$Port"
    $env:AUTH_COOKIE_SECURE = 'false'
    # Do not use a JWT secret exported for another deployment.
    $env:JWT_SECRET = $null
    Write-Host "Starting DSA Assistant on port $Port (project $ProjectName)..."
    docker compose -p $ProjectName --env-file $envFile -f $composeFile up --build --wait --wait-timeout 180
    if ($LASTEXITCODE -ne 0) {
        throw 'Startup failed. Check the build output or container logs in Docker Desktop.'
    }
} finally {
    $env:WEB_PORT = $previousPort
    $env:AUTH_COOKIE_SECURE = $previousSecureCookie
    $env:JWT_SECRET = $previousJwt
}

$url = "http://127.0.0.1:$Port/"
Write-Host "DSA Assistant is ready: $url"
Write-Host "Stop: .\start-local.ps1 -Stop   (or start.cmd -Stop)"
if (-not $NoBrowser) {
    Start-Process $url
}
