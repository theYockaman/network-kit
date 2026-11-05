<#
.SYNOPSIS
  Deploys the Pi-hole + Caddy stack on Windows. Requires Docker Desktop and Tailscale.
.EXAMPLE
  .\install-tailscale-stack.ps1 -Dir "$HOME\tailscale-stack" -Password "s3cret"
#>
param(
  [string]$Dir = "$HOME\tailscale-stack",
  [string]$Password = ""
)
$ErrorActionPreference = "Stop"
$src = Join-Path (Split-Path $PSScriptRoot -Parent) "stacks\tailscale-stack"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw "Install Docker Desktop first (winget install Docker.DockerDesktop)" }
if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) { throw "Install Tailscale first (winget install Tailscale.Tailscale)" }
$tsIp = (tailscale ip -4 | Select-Object -First 1)
if (-not $tsIp) { throw "Tailscale is not connected" }

New-Item -ItemType Directory -Force $Dir | Out-Null
Copy-Item "$src\*" $Dir -Recurse -Force -Exclude ".env"
Copy-Item "$src\.env.example", "$src\.gitignore" $Dir -Force

$envFile = Join-Path $Dir ".env"
if (-not (Test-Path $envFile)) {
  if (-not $Password) { $Password = -join ((48..57 + 65..90 + 97..122) | Get-Random -Count 20 | ForEach-Object { [char]$_ }) }
  Write-Host "Pi-hole password: $Password"
  (Get-Content "$Dir\.env.example") `
    -replace '^PIHOLE_PASSWORD=.*', "PIHOLE_PASSWORD=$Password" `
    -replace '^TAILSCALE_IP=.*', "TAILSCALE_IP=$tsIp" | Set-Content $envFile
}
Push-Location $Dir
try { docker compose up -d } finally { Pop-Location }
Write-Host "Export the CA: docker cp caddy:/data/caddy/pki/authorities/local/root.crt $Dir\caddy-root.crt"
Write-Host "Trust it:      Import-Certificate -FilePath $Dir\caddy-root.crt -CertStoreLocation Cert:\CurrentUser\Root"
