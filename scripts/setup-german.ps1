# setup-german.ps1 — installs German and sets it as the Windows display language
# Required once for the Hexe (Witch) voice commands (ARC builds the speech
# grammar under the Windows display language, so it must be German).
#
# Run this as Administrator, then SIGN OUT AND BACK IN.

$ErrorActionPreference = 'Continue'

# --- ensure we are elevated (relaunch if not) --------------------------------
$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($id)
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host 'Requesting administrator rights...'
    Start-Process PowerShell -Verb RunAs -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"')
    exit
}

Write-Host ''
Write-Host '=== Hexe: German language setup ===' -ForegroundColor Cyan
Write-Host ''

# --- 1) install the full German language (display + typing + speech) ---------
Write-Host '[1/2] Installing German language (this downloads the language pack)...'
try {
    Install-Language de-DE -ErrorAction Stop
    Write-Host '      German language installed.' -ForegroundColor Green
} catch {
    Write-Host '      Install-Language is unavailable on this Windows version.' -ForegroundColor Yellow
    Write-Host '      Fallback — use Settings instead:' -ForegroundColor Yellow
    Write-Host '        Settings -> Time & Language -> Language & region'
    Write-Host '        -> Add a language -> Deutsch -> Next -> Install'
    Write-Host '        -> then set "Windows display language" = Deutsch.'
}

# --- 2) set German as the display language -----------------------------------
Write-Host '[2/2] Setting German as the display language...'
try {
    Set-WinUILanguageOverride -Language de-DE -ErrorAction Stop
    Write-Host '      Display language set to German.' -ForegroundColor Green
} catch {
    Write-Host '      Could not set the display language automatically.' -ForegroundColor Yellow
    Write-Host '      Set it in: Settings -> Time & Language -> Language & region'
    Write-Host '      -> "Windows display language" = Deutsch.'
}

Write-Host ''
Write-Host 'DONE. Now SIGN OUT AND BACK IN, then open the project in ARC.' -ForegroundColor Green
Write-Host 'After re-logon the German voice phrases will load (no "grammar language mismatch" error).'
Write-Host ''
Read-Host 'Press Enter to close'
