# Installs network-utility for the current user and adds it to PATH.
$ErrorActionPreference = 'Stop'
$dest = Join-Path $env:LOCALAPPDATA 'network-utility'
New-Item -ItemType Directory -Force $dest | Out-Null
$url = 'https://raw.githubusercontent.com/theYockaman/network-utility/main/windows/network-utility.ps1'
$script = Join-Path $dest 'network-utility.ps1'
if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'network-utility.ps1'))) {
    Copy-Item (Join-Path $PSScriptRoot 'network-utility.ps1') $script -Force
} else {
    Invoke-WebRequest $url -OutFile $script
}
# .cmd shim so `network-utility` works from cmd and PowerShell
Set-Content (Join-Path $dest 'network-utility.cmd') '@powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0network-utility.ps1" %*' -Encoding ASCII
$path = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($path -split ';') -notcontains $dest) {
    [Environment]::SetEnvironmentVariable('Path', "$path;$dest", 'User')
}
Write-Host "Installed to $dest. Open a new terminal and run 'network-utility'."
