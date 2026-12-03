# Quick start for DSA Assistant (single file).
#
#   .\start-local.ps1                      - start (free port is chosen automatically)
#   .\start-local.ps1 -Stop                - stop, keep database volume
#   .\start-local.ps1 -Stop -RemoveVolumes - stop and delete the database
#   .\start-local.ps1 -Public              - publish via Cloudflare Tunnel
#   .\start-local.ps1 -Public -Stop        - stop the public stack, keep its database
#
# From cmd: powershell.exe -NoProfile -ExecutionPolicy Bypass -File start-local.ps1
[CmdletBinding()]
param(
    [ValidateRange(0, 65535)]
    [int]$Port = 0,
    [switch]$Public,
    [switch]$NoBrowser,
    [switch]$Stop,
    [switch]$RemoveVolumes,
    [string]$ProjectName = 'dsa-assistant-local'
)

$ErrorActionPreference = 'Stop'
$composeFile = Join-Path $PSScriptRoot 'public\deploy\compose.frontend.yml'
$envFile = Join-Path $PSScriptRoot '.env.quickstart'

function Invoke-PublicStack {
    param([string]$Name)

    $prodEnv = Join-Path $PSScriptRoot '.env.production'
    $prodCompose = Join-Path $PSScriptRoot 'docker-compose.prod.yml'
    $tunnelCompose = Join-Path $PSScriptRoot 'deploy\compose.tunnel.yml'
    if (-not (Test-Path -LiteralPath $prodEnv -PathType Leaf)) {
        throw "Missing $prodEnv. Create it as documented in README.md, with SITE_DOMAIN=dsaassistant.ru, ACME_EMAIL, POSTGRES_PASSWORD, JWT_SECRET, and CLOUDFLARE_TUNNEL_TOKEN."
    }

    $composeArgs = @('-p', $Name, '--env-file', $prodEnv, '-f', $prodCompose, '-f', $tunnelCompose)
    if ($Stop) {
        $downArgs = @('down')
        if ($RemoveVolumes) {
            $downArgs += '-v'
        }
        & docker compose @composeArgs @downArgs
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to stop public project $Name."
        }
        Write-Host "DSA Assistant public stack stopped (project $Name)."
        return
    }

    $previousSecureCookie = $env:AUTH_COOKIE_SECURE
    try {
        $env:AUTH_COOKIE_SECURE = 'true'
        # Inspect Compose's resolved settings without printing secrets to the console.
        $resolved = & docker compose @composeArgs config --format json
        if ($LASTEXITCODE -ne 0) {
            throw 'Invalid public configuration. Check .env.production and the Compose output above.'
        }
        $config = ($resolved -join "`n") | ConvertFrom-Json
        if ($config.services.edge.environment.SITE_DOMAIN -ne 'dsaassistant.ru') {
            throw 'Set SITE_DOMAIN=dsaassistant.ru in .env.production for this launcher.'
        }
        if ($config.services.db.environment.POSTGRES_PASSWORD -eq 'change-me-strong-password' -or
            $config.services.app.environment.JWT_SECRET -eq 'change-me-48-bytes-random-secret') {
            throw 'Replace the example POSTGRES_PASSWORD and JWT_SECRET before publishing.'
        }

        Write-Host "Starting DSA Assistant and Cloudflare Tunnel (project $Name)..."
        & docker compose @composeArgs up --build --wait --wait-timeout 900
        if ($LASTEXITCODE -ne 0) {
            throw 'Public startup failed. Check the build output and container logs in Docker Desktop.'
        }
    } finally {
        $env:AUTH_COOKIE_SECURE = $previousSecureCookie
    }

    $url = 'https://dsaassistant.ru/'
    $ready = $false
    for ($attempt = 0; $attempt -lt 10; $attempt++) {
        if ($attempt -gt 0) {
            Start-Sleep -Seconds 2
        }
        try {
            $result = Invoke-RestMethod -Uri ($url + 'ready') -TimeoutSec 5 -MaximumRedirection 0
            if ($result.status -eq 'ok' -and $result.checks.database -eq 'ok') {
                $ready = $true
                break
            }
        } catch {
            # Cloudflare can take a few seconds to register a new connector.
        }
    }
    if (-not $ready) {
        throw 'Containers started, but https://dsaassistant.ru/ready did not return application readiness. Check the cloudflared logs and the Published application route (HTTP -> web:80).'
    }

    Write-Host "Public readiness check passed: $url"
    if (-not $NoBrowser) {
        Start-Process $url
    }
}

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

if ($Public -and $PSBoundParameters.ContainsKey('Port')) {
    throw '-Port is only available for local startup. Cloudflare Tunnel uses no published ports.'
}
if ($Public -and $PSBoundParameters.ContainsKey('ProjectName')) {
    throw '-ProjectName is only available for local startup. Public mode uses dsa-assistant-site.'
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

if ($Public) {
    Invoke-PublicStack -Name 'dsa-assistant-site'
    return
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
Write-Host "Stop: powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-local.ps1 -Stop"
if (-not $NoBrowser) {
    Start-Process $url
}
