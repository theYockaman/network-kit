<#
.SYNOPSIS
  network-utility for Windows (PowerShell 5.1+ / 7+).
.EXAMPLE
  .\network-utility.ps1 install static-ip -Interface Ethernet -Address 192.168.1.50/24 -Gateway 192.168.1.1 -Nameservers 1.1.1.1,8.8.8.8
.EXAMPLE
  .\network-utility.ps1 install tailscale -Up -AuthKey tskey-... -Hostname myhost
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)][string]$Command = '',
    [Parameter(Position = 1)][string]$Sub = '',
    [string]$Interface = 'Ethernet',
    [string]$Address,
    [string]$Gateway,
    [string[]]$Nameservers = @('8.8.8.8'),
    [switch]$Dhcp,
    [switch]$Up,
    [string]$AuthKey,
    [string]$Hostname,
    [switch]$DryRun,
    [switch]$Yes
)

$ErrorActionPreference = 'Stop'

function Show-Help {
    @'
Usage: network-utility.ps1 [COMMAND] [OPTIONS]

Network Utility (Windows) - Manage network configurations and services

COMMANDS:
    (no command)              Launch interactive menu
    help                      Show this help message
    install static-ip         Configure a static IPv4 address
    install tailscale         Install Tailscale via winget
    install nordvpn           Install NordVPN via winget
    install pxe               Not supported on Windows (use the Ubuntu version)

static-ip options: -Interface NAME -Address ADDR/CIDR -Gateway IP -Nameservers a,b -Dhcp -DryRun -Yes
tailscale options: -Up -AuthKey KEY -Hostname NAME -DryRun
'@
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal $id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Invoke-Step([string]$Text, [scriptblock]$Action) {
    Write-Host "+ $Text"
    if (-not $DryRun) { & $Action }
}

function Assert-Admin {
    if (-not $DryRun -and -not (Test-Admin)) { throw 'This action requires an elevated (Administrator) PowerShell.' }
}

function Install-WithWinget([string]$Id) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        if ($DryRun) { Write-Host '+ (winget not found; it is required)'; return }
        throw 'winget is required (install "App Installer" from the Microsoft Store).'
    }
    Invoke-Step "winget install --id $Id -e --accept-package-agreements --accept-source-agreements" {
        winget install --id $Id -e --accept-package-agreements --accept-source-agreements
    }
}

function Install-StaticIp {
    Assert-Admin
    if ($Dhcp) {
        Invoke-Step "Set-NetIPInterface -InterfaceAlias $Interface -Dhcp Enabled" {
            Remove-NetRoute -InterfaceAlias $Interface -DestinationPrefix '0.0.0.0/0' -Confirm:$false -ErrorAction SilentlyContinue
            Set-NetIPInterface -InterfaceAlias $Interface -Dhcp Enabled
            Set-DnsClientServerAddress -InterfaceAlias $Interface -ResetServerAddresses
        }
        return
    }
    if (-not $Address -or -not $Gateway) { throw '-Address (e.g. 192.168.1.50/24) and -Gateway are required (or use -Dhcp).' }
    if ($Address -notmatch '^(\d{1,3}(\.\d{1,3}){3})/(\d{1,2})$') { throw '-Address must look like 192.168.1.50/24' }
    $ip = $Matches[1]; $prefix = [int]$Matches[3]
    if ($prefix -lt 1 -or $prefix -gt 32) { throw 'Prefix length must be 1-32.' }
    if (-not $DryRun -and -not (Get-NetAdapter -Name $Interface -ErrorAction SilentlyContinue)) {
        throw "Interface '$Interface' not found. Available: $((Get-NetAdapter).Name -join ', ')"
    }
    if (-not $Yes -and -not $DryRun) {
        if ((Read-Host "Set $Interface to $ip/$prefix via $Gateway? [y/N]") -notmatch '^[yY]') { Write-Host 'Aborted.'; return }
    }
    Invoke-Step "Set static IP $ip/$prefix gw $Gateway dns $($Nameservers -join ',') on $Interface" {
        Set-NetIPInterface -InterfaceAlias $Interface -Dhcp Disabled
        Get-NetIPAddress -InterfaceAlias $Interface -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
        Remove-NetRoute -InterfaceAlias $Interface -DestinationPrefix '0.0.0.0/0' -Confirm:$false -ErrorAction SilentlyContinue
        New-NetIPAddress -InterfaceAlias $Interface -IPAddress $ip -PrefixLength $prefix -DefaultGateway $Gateway | Out-Null
        Set-DnsClientServerAddress -InterfaceAlias $Interface -ServerAddresses $Nameservers
    }
}

function Install-Tailscale {
    Write-Host 'Starting Tailscale setup'
    if (Get-Command tailscale -ErrorAction SilentlyContinue) { Write-Host 'Tailscale already installed.' }
    else { Install-WithWinget 'Tailscale.Tailscale' }
    if ($Up) {
        $tsArgs = @('up')
        if ($AuthKey) { $tsArgs += @('--authkey', $AuthKey) }
        if ($Hostname) { $tsArgs += @('--hostname', $Hostname) }
        $shown = 'tailscale up'
        if ($Hostname) { $shown += " --hostname $Hostname" }
        if ($AuthKey) { $shown += ' --authkey ****' }
        Invoke-Step $shown { & tailscale @tsArgs }
    }
}

function Install-NordVpn {
    Install-WithWinget 'NordSecurity.NordVPN'
    Write-Host 'Open the NordVPN app to log in.'
}

function Show-Menu {
    while ($true) {
        Write-Host ''
        Write-Host 'Network Utility (Windows)'
        Write-Host '  1) Static IP   2) Tailscale   3) NordVPN   4) Exit'
        switch (Read-Host 'Choose') {
            '1' {
                $script:Interface = Read-Host 'Interface alias [Ethernet]'
                if (-not $script:Interface) { $script:Interface = 'Ethernet' }
                $script:Address = Read-Host 'Address/CIDR'
                $script:Gateway = Read-Host 'Gateway'
                try { Install-StaticIp } catch { Write-Warning $_.Exception.Message }
            }
            '2' { try { Install-Tailscale } catch { Write-Warning $_.Exception.Message } }
            '3' { try { Install-NordVpn } catch { Write-Warning $_.Exception.Message } }
            '4' { return }
            default { Write-Host 'Invalid choice' }
        }
    }
}

function Fail([string]$Message) {
    [Console]::Error.WriteLine($Message)
    Show-Help
    exit 1
}

switch ($Command.ToLower()) {
    '' { Show-Menu }
    'help' { Show-Help }
    'install' {
        switch ($Sub.ToLower()) {
            'static-ip' { Install-StaticIp }
            'tailscale' { Install-Tailscale }
            'nordvpn' { Install-NordVpn }
            'pxe' { throw 'PXE server setup is only supported on Ubuntu/Debian.' }
            '' { Fail "'install' requires a subcommand" }
            default { Fail "Unknown install subcommand: $Sub" }
        }
    }
    { $_ -in 'exit', 'quit' } { }
    default { Fail "Unknown command: $Command" }
}
