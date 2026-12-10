# Install KazmaX as a Windows service (WinSW), running as a dedicated virtual service account.
# Run in an elevated PowerShell from this folder, after installing KazmaX into
# %ProgramFiles%\KazmaX\.venv and running the migrate step once:
#   & "$env:ProgramFiles\KazmaX\.venv\Scripts\python.exe" -m kazmax.config.deployment migrate
param(
    [string]$WinSW = (Join-Path $PSScriptRoot 'kazmax-service.exe')
)
$ErrorActionPreference = 'Stop'

if (-not (Test-Path $WinSW)) {
    throw "Put WinSW-x64.exe here as kazmax-service.exe first."
}

$data = Join-Path $env:ProgramData 'KazmaX'
foreach ($dir in @($data, (Join-Path $data 'data'), (Join-Path $data 'secrets'))) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}

& $WinSW install
if ($LASTEXITCODE -ne 0) { throw "WinSW install failed ($LASTEXITCODE)." }

# Run as the per-service virtual account, which has no password and no rights beyond its own.
& sc.exe config KazmaX obj= 'NT SERVICE\KazmaX'
if ($LASTEXITCODE -ne 0) { throw "Setting the service account failed ($LASTEXITCODE)." }

# Only the service account and administrators may read the data and the secrets.
& icacls.exe $data /inheritance:r /grant:r 'NT SERVICE\KazmaX:(OI)(CI)M' 'BUILTIN\Administrators:(OI)(CI)F'
if ($LASTEXITCODE -ne 0) { throw "Setting folder permissions failed ($LASTEXITCODE)." }

Write-Output 'Installed. Start it with: Start-Service KazmaX'
