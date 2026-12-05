<#
.SYNOPSIS
    Stages zero-install runtime resources (Python 3.12 + TinyTeX + Holograph core + Backend)
    and builds the Holograph Studio Windows x64 NSIS (.exe) installer via Tauri 2.

.PARAMETER IncludePresetData
    (Alias: -FullOffline) Downloads/embeds holograph-data-v1.tar.gz (201.6 MiB, CC BY-NC-SA 4.0)
    into resources/preload/ for a personal fully-offline installer. Default is Strategy A
    (first-run SHA-256 verified download + mirror + offline drop-in import).
#>
[CmdletBinding()]
param(
    [Alias("FullOffline", "full-offline")]
    [switch]$IncludePresetData,
    [string]$PresetDataFile = "",
    [string]$PresetDataMirrorUrl = "https://github.com/Feynman724/holograph/releases/download/data-v1",
    [string]$CtanMirror = "",
    [string]$PipIndexUrl = "",
    [switch]$SkipRuntimeFetch,
    [switch]$SkipFrontendBuild,
    [switch]$StageOnly,
    [switch]$NoBundle
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$RuntimeDir = Join-Path $RepoRoot "runtime"
$TinyTexSrc = Join-Path $RuntimeDir "tinytex"
$PythonSrc = Join-Path $RuntimeDir "python"
$ResourcesDir = Join-Path $RepoRoot "src-tauri\resources"
$FrontendDir = Join-Path $RepoRoot "frontend"
$TauriDir = Join-Path $RepoRoot "src-tauri"

$ExpectedPresetSha256 = "b63a42d38b47e676635211ed063228839708fc8b8c8b85ef3c1d7dbfba052aac"

function Copy-CleanTree {
    param(
        [string]$Source,
        [string]$Dest,
        [string[]]$ExcludeDirs = @(),
        [string[]]$ExcludeFiles = @()
    )
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $RoboArgs = @($Source, $Dest, "/E", "/NFL", "/NDL", "/NJH", "/NJS", "/NC", "/NS", "/NP")
    if ($ExcludeDirs.Count -gt 0) {
        $RoboArgs += "/XD"
        $RoboArgs += $ExcludeDirs
    }
    if ($ExcludeFiles.Count -gt 0) {
        $RoboArgs += "/XF"
        $RoboArgs += $ExcludeFiles
    }
    & robocopy.exe @RoboArgs | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed ($Source -> $Dest) with exit code $LASTEXITCODE"
    }
}

Write-Host "=== Holograph Studio Windows Release Builder ==="
Write-Host "RepoRoot: $RepoRoot"
Write-Host "Mode: $(if ($IncludePresetData) { 'Full Offline (+201.6 MiB CC BY-NC-SA 4.0 preset pack)' } else { 'Strategy A (Standard Base Installer)' })"

# 1. Prepare portable TinyTeX and Python runtimes
if (-not $SkipRuntimeFetch) {
    $TexArgs = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $ScriptDir "fetch-tinytex.ps1"), "-TargetDir", $TinyTexSrc)
    if ($CtanMirror) { $TexArgs += @("-CtanMirror", $CtanMirror) }
    & powershell.exe @TexArgs
    if ($LASTEXITCODE -ne 0) { throw "fetch-tinytex.ps1 failed" }

    $PyArgs = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", (Join-Path $ScriptDir "fetch-python-runtime.ps1"), "-TargetDir", $PythonSrc)
    if ($PipIndexUrl) { $PyArgs += @("-PipIndexUrl", $PipIndexUrl) }
    & powershell.exe @PyArgs
    if ($LASTEXITCODE -ne 0) { throw "fetch-python-runtime.ps1 failed" }
}

if (-not (Test-Path (Join-Path $TinyTexSrc "bin\windows\xelatex.exe"))) {
    throw "Bundled TinyTeX missing at $TinyTexSrc. Run scripts/fetch-tinytex.ps1 first."
}
if (-not (Test-Path (Join-Path $PythonSrc "python.exe"))) {
    throw "Bundled Python missing at $PythonSrc. Run scripts/fetch-python-runtime.ps1 first."
}

# 2. Stage src-tauri/resources/
Write-Host "[build-release] Staging $ResourcesDir ..."
if (Test-Path $ResourcesDir) {
    Remove-Item -Recurse -Force $ResourcesDir
}
New-Item -ItemType Directory -Force -Path $ResourcesDir | Out-Null
"Staged runtime resources for Holograph Studio." | Set-Content -Path (Join-Path $ResourcesDir "README.txt") -Encoding UTF8

Copy-CleanTree -Source $TinyTexSrc -Dest (Join-Path $ResourcesDir "runtime\tinytex")
Copy-CleanTree -Source $PythonSrc -Dest (Join-Path $ResourcesDir "runtime\python")
Copy-CleanTree -Source (Join-Path $RepoRoot "vendor\holograph") `
    -Dest (Join-Path $ResourcesDir "app\holograph") `
    -ExcludeDirs @(".git", ".github", "__pycache__", "data", "runs", "third_party", "tmp", "docs", "*.egg-info") `
    -ExcludeFiles @("*.pyc", "*.pyo")
Copy-CleanTree -Source (Join-Path $RepoRoot "backend") `
    -Dest (Join-Path $ResourcesDir "app\backend") `
    -ExcludeDirs @(".venv", "__pycache__", ".pytest_cache", "tests", "tmp", "*.egg-info") `
    -ExcludeFiles @("*.pyc", "*.pyo")
Copy-Item -Path (Join-Path $ScriptDir "THIRD_PARTY_LICENSES.md") -Destination (Join-Path $ResourcesDir "THIRD_PARTY_LICENSES.md") -Force
foreach ($LicFile in @("LICENSE", "DATA_LICENSE.md", "NOTICE.md")) {
    $SrcLic = Join-Path $RepoRoot "vendor\holograph\$LicFile"
    if (Test-Path $SrcLic) {
        Copy-Item -Path $SrcLic -Destination (Join-Path $ResourcesDir $LicFile) -Force
    }
}

# 3. Optional Full Offline Preset Data Preload (-IncludePresetData / --full-offline)
if ($IncludePresetData) {
    $PreloadDir = Join-Path $ResourcesDir "preload"
    New-Item -ItemType Directory -Force -Path $PreloadDir | Out-Null
    $TargetTar = Join-Path $PreloadDir "holograph-data-v1.tar.gz"

    if ($PresetDataFile -and (Test-Path $PresetDataFile)) {
        Write-Host "[build-release] Copying local preset data archive: $PresetDataFile"
        Copy-Item -Path $PresetDataFile -Destination $TargetTar -Force
    } else {
        $CacheTar = Join-Path $RuntimeDir "cache\holograph-data-v1.tar.gz"
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $CacheTar) | Out-Null
        if (-not (Test-Path $CacheTar)) {
            $Url = "$PresetDataMirrorUrl/holograph-data-v1.tar.gz"
            Write-Host "[build-release] Downloading preset pack ($Url)..."
            Invoke-WebRequest -Uri $Url -OutFile $CacheTar -UseBasicParsing
        }
        Copy-Item -Path $CacheTar -Destination $TargetTar -Force
    }

    $ActualSha = (Get-FileHash -Path $TargetTar -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($ActualSha -ne $ExpectedPresetSha256) {
        Remove-Item -Force $TargetTar -ErrorAction SilentlyContinue
        throw "Preset pack SHA-256 mismatch! Expected $ExpectedPresetSha256, got $ActualSha"
    }
    "$ExpectedPresetSha256  holograph-data-v1.tar.gz" | Set-Content -Path (Join-Path $PreloadDir "SHA256SUMS") -Encoding Ascii
    Write-Host "[build-release] Verified preset pack SHA-256 OK -> $TargetTar"
}

if ($StageOnly) {
    Write-Host "[build-release] Staging complete (-StageOnly). Skipping frontend & Tauri build."
    exit 0
}

# 4. Build Frontend (using npm.cmd for PowerShell 5.1 ExecutionPolicy safety)
if (-not $SkipFrontendBuild) {
    Write-Host "[build-release] Building frontend in $FrontendDir ..."
    Push-Location $FrontendDir
    try {
        if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
            & npm.cmd ci
            if ($LASTEXITCODE -ne 0) { throw "npm.cmd ci failed" }
        }
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "npm.cmd run build failed" }
    } finally {
        Pop-Location
    }
}

# 5. Ensure Cargo is on PATH & build Tauri 2 Windows NSIS installer
$CargoBin = Join-Path $env:USERPROFILE ".cargo\bin"
if (Test-Path $CargoBin) {
    $env:PATH = "$CargoBin;$env:PATH"
}
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw "cargo not found in PATH. Install Rustup first."
}

Write-Host "[build-release] Running Tauri 2 build..."
Push-Location $RepoRoot
try {
    $TauriArgs = @("tauri", "build", "--bundles", "nsis")
    if ($NoBundle) {
        $TauriArgs = @("tauri", "build", "--no-bundle")
    }
    # Prefer cargo-tauri if installed, otherwise npx @tauri-apps/cli@2 (prebuilt native binary)
    if (Get-Command cargo-tauri -ErrorAction SilentlyContinue) {
        & cargo @TauriArgs
    } else {
        $NpxArgs = @("--yes", "@tauri-apps/cli@2", "build")
        if ($NoBundle) {
            $NpxArgs += "--no-bundle"
        } else {
            $NpxArgs += @("--bundles", "nsis")
        }
        & npx.cmd @NpxArgs
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Tauri build failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

Write-Host "[build-release] Build artifacts:"
Get-ChildItem -Path (Join-Path $TauriDir "target\release\bundle\nsis") -Filter "*.exe" -ErrorAction SilentlyContinue | Select-Object FullName, @{N="MB";E={[Math]::Round($_.Length/1MB,1)}} | Format-Table -AutoSize
