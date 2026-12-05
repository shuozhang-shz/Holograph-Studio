<#
.SYNOPSIS
    Starts Holograph Studio in local development mode on Windows (PowerShell 5.1 safe).
    Starts Vite dev server (localhost:5173) and launches Tauri 2 desktop shell, which
    automatically spawns the Python sidecar using backend/.venv and runtime/tinytex.
#>
[CmdletBinding()]
param(
    [switch]$FrontendOnly,
    [switch]$RustCheckOnly
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$CargoBin = Join-Path $env:USERPROFILE ".cargo\bin"
if (Test-Path $CargoBin) {
    $env:PATH = "$CargoBin;$env:PATH"
}

if ($RustCheckOnly) {
    Push-Location (Join-Path $RepoRoot "src-tauri")
    try {
        & cargo check
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & cargo test --lib
        exit $LASTEXITCODE
    } finally {
        Pop-Location
    }
}

if ($FrontendOnly) {
    Push-Location (Join-Path $RepoRoot "frontend")
    try {
        & npm.cmd run dev
        exit $LASTEXITCODE
    } finally {
        Pop-Location
    }
}

Write-Host "[dev] Starting Vite dev server on http://localhost:5173 ..."
$ViteProc = Start-Process -FilePath "cmd.exe" `
    -ArgumentList "/c", "npm.cmd run dev" `
    -WorkingDirectory (Join-Path $RepoRoot "frontend") `
    -PassThru -NoNewWindow

try {
    # Wait briefly for Vite to listen
    $Ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $r = Invoke-WebRequest -Uri "http://localhost:5173" -UseBasicParsing -TimeoutSec 2
            if ($r.StatusCode -eq 200) {
                $Ready = $true
                break
            }
        } catch {}
    }
    if (-not $Ready) {
        throw "Vite dev server did not become ready on http://localhost:5173"
    }

    Write-Host "[dev] Launching Tauri 2 desktop shell (src-tauri)..."
    Push-Location (Join-Path $RepoRoot "src-tauri")
    try {
        & cargo run
        exit $LASTEXITCODE
    } finally {
        Pop-Location
    }
} finally {
    if ($ViteProc -and -not $ViteProc.HasExited) {
        & taskkill.exe /PID $ViteProc.Id /T /F 2>$null | Out-Null
    }
}
