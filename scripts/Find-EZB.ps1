# Find-EZB.ps1
#
# Listens for the EZ-B's UDP discovery broadcast (port 4242) and prints the
# robot's current IP address.  The robot broadcasts this every few seconds, so
# it works even when the IP has changed and even if you cannot log in to the
# router.
#
# Run this BEFORE opening ARC: ARC also listens on UDP 4242, and only one
# program can own the port at a time.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\Find-EZB.ps1
#   powershell -ExecutionPolicy Bypass -File .\Find-EZB.ps1 -Seconds 120
#
# The result is also written to robot-ip.txt next to this script.

param(
    [int]$Seconds = 60
)

$ErrorActionPreference = 'Stop'
$port = 4242
$outFile = Join-Path $PSScriptRoot 'robot-ip.txt'

Write-Host ''
Write-Host 'EZ-B discovery listener' -ForegroundColor Cyan
Write-Host "Listening on UDP $port for $Seconds seconds ..."
Write-Host 'Power-cycle the robot or wait a few seconds.  Press Ctrl+C to stop.'
Write-Host ''

$socket = New-Object System.Net.Sockets.Socket(
    [System.Net.Sockets.AddressFamily]::InterNetwork,
    [System.Net.Sockets.SocketType]::Dgram,
    [System.Net.Sockets.ProtocolType]::Udp)

# Allow sharing the port with another listener if possible.
try {
    $socket.SetSocketOption(
        [System.Net.Sockets.SocketOptionLevel]::Socket,
        [System.Net.Sockets.SocketOptionName]::ReuseAddress,
        $true)
} catch { }

try {
    $socket.Bind((New-Object System.Net.IPEndPoint([System.Net.IPAddress]::Any, $port)))
} catch {
    Write-Host "Could not listen on UDP $port." -ForegroundColor Red
    Write-Host 'Close ARC (and the EZ-B Emulator) and run this again.' -ForegroundColor Yellow
    exit 1
}

$socket.ReceiveTimeout = 1000
$buffer = New-Object byte[] 4096
$seen = @{}
$deadline = (Get-Date).AddSeconds($Seconds)
$found = $false

while ((Get-Date) -lt $deadline) {
    try {
        $remote = New-Object System.Net.IPEndPoint([System.Net.IPAddress]::Any, 0)
        $count = $socket.ReceiveFrom($buffer, [ref]$remote)
    } catch [System.Net.Sockets.SocketException] {
        continue
    }

    if ($count -le 0) { continue }

    $text = [System.Text.Encoding]::ASCII.GetString($buffer, 0, $count)
    $parts = $text -split '\|\|'
    if ($parts.Count -lt 4) { continue }

    $type = $parts[0]
    $name = $parts[1]
    $ip   = $parts[2]
    $tcp  = $parts[3]

    # The robot advertises itself and its camera.  We only need the robot entry.
    if ($type -eq 'Camera') { continue }
    if ($ip -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { continue }

    $key = "$ip`:$tcp"
    if ($seen.ContainsKey($key)) { continue }
    $seen[$key] = $true
    $found = $true

    Write-Host 'EZ-B found' -ForegroundColor Green
    Write-Host "  Type : $type"
    Write-Host "  Name : $name"
    Write-Host "  IP   : $ip"
    Write-Host "  Port : $tcp"
    Write-Host "  Use  : $ip`:$tcp" -ForegroundColor Yellow
    Write-Host ''

    $line = "$ip`:$tcp"
    Set-Content -Path $outFile -Value $line -Encoding ASCII
}

$socket.Close()

if ($found) {
    Write-Host "Saved to $outFile" -ForegroundColor Cyan
    Write-Host 'Put the address above in Connection row 0 (and use the IP for the camera: EZB://IP).'
} else {
    Write-Host 'No EZ-B broadcast was seen.' -ForegroundColor Yellow
    Write-Host 'Check that:'
    Write-Host '  - the robot is powered on;'
    Write-Host '  - the PC is on the same network as the robot (or joined to its Wi-Fi);'
    Write-Host '  - ARC and the EZ-B Emulator are closed;'
    Write-Host '  - Windows Firewall is not blocking UDP 4242 (allow PowerShell/ARC on private networks).'
}
