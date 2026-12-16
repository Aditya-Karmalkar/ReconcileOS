$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory -Force -Path data | Out-Null

function Get-DemoSecret([string]$Path) {
    $Path = [IO.Path]::GetFullPath($Path)
    if (-not (Test-Path -LiteralPath $Path)) {
        $bytes = [byte[]]::new(32)
        [Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
        [IO.File]::WriteAllText($Path,[Convert]::ToHexString($bytes).ToLowerInvariant())
    }
    return [IO.File]::ReadAllText($Path)
}

$token = Get-DemoSecret 'data/compose-access-token.txt'
$password = Get-DemoSecret 'data/compose-db-password.txt'
$env:POSTGRES_PASSWORD = $password
$env:DATABASE_URL = "postgresql+psycopg://reconcile:$password@db:5432/reconcile"
$env:ACCESS_TOKENS = ConvertTo-Json -Compress -Depth 4 @{ $token = @{ tenant = 'demo-reconcile'; actor = 'Demo reviewer'; role = 'admin' } }
$env:DEMO_TENANT = 'demo-reconcile'
$env:DEMO_SESSION_SECRET = Get-DemoSecret 'data/compose-demo-session-secret.txt'
$env:SEED_DEMO = '1'
docker compose up --build -d --wait
if ($LASTEXITCODE -ne 0) { throw 'Compose failed. Inspect docker compose logs.' }
Write-Output 'Workspace http://127.0.0.1:3000'
Write-Output 'Choose Launch demo for guest access. Admin credentials are in data/compose-access-token.txt.'

