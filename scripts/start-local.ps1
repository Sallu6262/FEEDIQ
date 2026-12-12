param(
    [ValidateRange(1, 65535)][int]$ApiPort = 8001,
    [ValidateRange(1, 65535)][int]$SitePort = 5174
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$bundle = '86a9ebd197edb68af6c18f5969d6412aeffda2248cc581330d2ce9b575d07fae'
$origin = "http://127.0.0.1:$ApiPort"
$site = "http://127.0.0.1:$SitePort"

function Get-LocalHealth($url) {
    try { Invoke-RestMethod -Uri "$url/health" -TimeoutSec 2 } catch { $null }
}

function Wait-ForModel($url, $process) {
    for ($i = 0; $i -lt 30; $i++) {
        $health = Get-LocalHealth $url
        if ($health.ready -and $health.model_version -eq $bundle) { return }
        if ($process.HasExited) { throw "Startup failed for $url (exit $($process.ExitCode))." }
        Start-Sleep -Seconds 1
    }
    throw "Timed out waiting for the demo model at $url."
}

Push-Location -LiteralPath $root
try {
    $cluster = 'artifacts/postgres-test/cluster'
    & pg_ctl status -D $cluster *> $null
    if ($LASTEXITCODE -ne 0) {
        & pg_ctl start -w -D $cluster -l 'artifacts/postgres-test/postgres.log' -o '-h 127.0.0.1 -p 55489'
        if ($LASTEXITCODE -ne 0) { throw 'Could not start the prepared local PostgreSQL cluster.' }
    }
    $health = Get-LocalHealth $origin
    if ($health -and $health.model_version -ne $bundle) { throw "Another model is using $origin." }
    if (-not $health.ready) {
        $settings = @{
            FEEDIQ_MODEL_DIR = "artifacts/candidates/$bundle"
            FEEDIQ_RANKING_DIR = 'artifacts/experiments'
            FEEDIQ_MEDIA_DIR = 'media'
            FEEDIQ_DATABASE_URL = 'postgresql://feediq_test@127.0.0.1:55489/feediq_demo'
            PGPASSWORD = [IO.File]::ReadAllText((Resolve-Path 'artifacts/postgres-test/test-password')).Trim()
        }
        $previous = @{}
        try {
            foreach ($key in $settings.Keys) {
                $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
                [Environment]::SetEnvironmentVariable($key, $settings[$key], 'Process')
            }
            $api = Start-Process -PassThru -WindowStyle Hidden -FilePath '.venv/Scripts/python.exe' -ArgumentList @(
                '-m', 'uvicorn', 'feediq.api:app', '--host', '127.0.0.1', '--port', $ApiPort, '--no-access-log'
            )
        } finally {
            foreach ($key in $previous.Keys) { [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process') }
        }
        Wait-ForModel $origin $api
    }
    $proxy = Get-LocalHealth "$site/api"
    if ($proxy -and $proxy.model_version -ne $bundle) { throw "Another model is using $site." }
    if (-not $proxy.ready) {
        $previousOrigin = $env:FEEDIQ_API_ORIGIN
        try {
            $env:FEEDIQ_API_ORIGIN = $origin
            $web = Start-Process -PassThru -WindowStyle Hidden -FilePath (Get-Command node.exe).Source -WorkingDirectory 'frontend' -ArgumentList @(
                'node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', $SitePort, '--strictPort'
            )
        } finally { $env:FEEDIQ_API_ORIGIN = $previousOrigin }
        Wait-ForModel "$site/api" $web
    }
    $null = Invoke-RestMethod -Uri "$site/api/session-options" -TimeoutSec 5
    Write-Output "FeedIQ is ready at $site"
} finally { Pop-Location }
