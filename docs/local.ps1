param([int]$ApiPort = 8000, [int]$WebPort = 3000)
$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repository
$python = Join-Path $repository '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Create .venv and install apps/api/requirements.txt first.' }
if (-not (Test-Path -LiteralPath 'apps/web/node_modules')) { throw 'Run npm ci in apps/web first.' }
New-Item -ItemType Directory -Force -Path data | Out-Null
$tokenPath = Join-Path $repository 'data/local-access-token.txt'
if (-not (Test-Path -LiteralPath $tokenPath)) {
    $bytes = [byte[]]::new(32)
    [Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    [IO.File]::WriteAllText($tokenPath, [Convert]::ToHexString($bytes).ToLowerInvariant())
}
$token = [IO.File]::ReadAllText($tokenPath)
$env:ACCESS_TOKENS = ConvertTo-Json -Compress -Depth 4 @{ $token = @{ tenant = 'demo-reconcile'; actor = 'Demo reviewer'; role = 'admin' } }
$env:DEMO_TENANT = 'demo-reconcile'
$env:API_INTERNAL_URL = "http://127.0.0.1:$ApiPort"
if (Test-Path -LiteralPath 'data/tessdata/eng.traineddata') { $env:TESSDATA_PREFIX = (Resolve-Path data/tessdata).Path }
& $python -m fixtures.seed --tenant demo-reconcile
if ($LASTEXITCODE -ne 0) { throw 'Demo database initialization failed.' }
$api = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','apps.api.main:app','--host','127.0.0.1','--port',"$ApiPort") -WindowStyle Hidden -PassThru -RedirectStandardOutput 'data/api.out.log' -RedirectStandardError 'data/api.err.log'
$worker = Start-Process -FilePath $python -ArgumentList @('-m','apps.worker.main') -WindowStyle Hidden -PassThru -RedirectStandardOutput 'data/worker.out.log' -RedirectStandardError 'data/worker.err.log'
$node = (Get-Command node).Source
$web = Start-Process -FilePath $node -WorkingDirectory (Join-Path $repository 'apps/web') -ArgumentList @('node_modules/next/dist/bin/next','dev','--hostname','127.0.0.1','--port',"$WebPort") -WindowStyle Hidden -PassThru -RedirectStandardOutput 'data/web.out.log' -RedirectStandardError 'data/web.err.log'
@{api=$api.Id;worker=$worker.Id;web=$web.Id} | ConvertTo-Json -Compress | Set-Content -LiteralPath 'data/local-processes.json'
Write-Output "Workspace http://127.0.0.1:$WebPort"
Write-Output "Access token file $tokenPath"

