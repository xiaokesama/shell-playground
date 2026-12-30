# ==============================================================================
# Windows PowerShell Launcher for Shell Playground (WSL2)
# ==============================================================================
param(
    [int]$Port = 8765,
    [string]$WslUser = ""
)

$ErrorActionPreference = "Stop"

$WinDir = $PSScriptRoot
if (-not $WinDir) {
    $WinDir = Split-Path -Parent $MyInvocation.MyCommand.Path
}

# Convert C:\path\to\shell-playground -> /mnt/c/path/to/shell-playground
$Drive = $WinDir.Substring(0, 1).ToLower()
$Rest = $WinDir.Substring(2).Replace('\', '/')
$WslDir = "/mnt/$Drive$Rest"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Shell Playground — Interactive Linux Shell Learning App" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  URL : http://localhost:$Port" -ForegroundColor Green
Write-Host "  Dir : $WslDir"
Write-Host "  Press Ctrl+C to stop the server." -ForegroundColor Yellow
Write-Host ""

$WslArgs = @()
if ($WslUser) {
    $WslArgs += @("-u", $WslUser)
}
$WslArgs += @("--", "bash", "-lc", "cd '$WslDir' && PORT=$Port bash ./start.sh")

& wsl @WslArgs
