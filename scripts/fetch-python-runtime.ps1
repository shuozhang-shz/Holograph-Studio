<#
.SYNOPSIS
    Downloads and prepares a self-contained portable Python 3.12 runtime (python-build-standalone)
    with pinned core CPU dependencies for Holograph Studio on Windows x64.
#>
[CmdletBinding()]
param(
    [string]$TargetDir = "",
    [string]$PythonVersion = "3.12.16",
    [string]$ReleaseTag = "20261201",
    [string]$ReleaseBaseUrl = "https://github.com/astral-sh/python-build-standalone/releases/download",
    [string]$PipIndexUrl = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
if (-not $TargetDir) {
    $TargetDir = Join-Path $RepoRoot "runtime\python"
}
$TargetDir = [System.IO.Path]::GetFullPath($TargetDir)
$ReqFile = Join-Path $ScriptDir "requirements-core.txt"
$PythonExe = Join-Path $TargetDir "python.exe"
$MarkerFile = Join-Path $TargetDir ".holograph-python-ready"

if ((Test-Path $MarkerFile) -and (Test-Path $PythonExe) -and -not $Force) {
    Write-Host "[fetch-python] Already prepared at $TargetDir (use -Force to rebuild)."
    exit 0
}

Write-Host "[fetch-python] Building portable Python $PythonVersion ($ReleaseTag) -> $TargetDir"

$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("holograph_py_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force -Path $TempRoot | Out-Null

try {
    if (Test-Path $TargetDir) {
        Remove-Item -Recurse -Force $TargetDir
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $TargetDir) | Out-Null

    $AssetName = "cpython-$PythonVersion+$ReleaseTag-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
    $AssetUrl = "$ReleaseBaseUrl/$ReleaseTag/$AssetName"
    $ArchivePath = Join-Path $TempRoot $AssetName

    Write-Host "[fetch-python] Downloading $AssetUrl ..."
    Invoke-WebRequest -Uri $AssetUrl -OutFile $ArchivePath -UseBasicParsing

    $ExtractDir = Join-Path $TempRoot "extract"
    New-Item -ItemType Directory -Force -Path $ExtractDir | Out-Null
    Write-Host "[fetch-python] Extracting archive with tar.exe..."
    & tar.exe -xzf $ArchivePath -C $ExtractDir
    if ($LASTEXITCODE -ne 0) {
        throw "tar.exe extraction failed with exit code $LASTEXITCODE"
    }

    $ExtractedPython = Join-Path $ExtractDir "python"
    if (-not (Test-Path $ExtractedPython)) {
        throw "Expected 'python' folder inside archive"
    }
    Move-Item -Path $ExtractedPython -Destination $TargetDir

    if (-not (Test-Path $PythonExe)) {
        throw "python.exe missing at $PythonExe"
    }

    # Install pinned core dependencies in isolated environment
    $SavedNoUserSite = $env:PYTHONNOUSERSITE
    $SavedPyPath = $env:PYTHONPATH
    $SavedPyHome = $env:PYTHONHOME
    $SavedUtf8 = $env:PYTHONUTF8
    try {
        $env:PYTHONNOUSERSITE = "1"
        $env:PYTHONPATH = $null
        $env:PYTHONHOME = $null
        $env:PYTHONUTF8 = "1"

        Write-Host "[fetch-python] Installing core CPU dependencies from $ReqFile ..."
        $PipArgs = @("-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check", "-r", $ReqFile)
        if ($PipIndexUrl) {
            $PipArgs += @("-i", $PipIndexUrl)
        }
        & $PythonExe @PipArgs
        if ($LASTEXITCODE -ne 0) {
            throw "pip install failed with exit code $LASTEXITCODE"
        }

        # Write sitecustomize.py implementing the read-only bundle <-> writable Data Root bridge
        $SitePackages = Join-Path $TargetDir "Lib\site-packages"
        $SiteCustomize = Join-Path $SitePackages "sitecustomize.py"
        @'
"""Holograph Studio bundled Python bootstrap shim.

Ensures read-only bundled app/backend + app/holograph (or workspace backend/ + vendor/holograph/)
are discoverable even when PYTHONPATH is completely empty, and mounts the optional
<data_root>/ml-ext/site-packages overlay without mutating the read-only Python tree.
"""
import os
import sys


def _strip_unc(path):
    if not path:
        return path
    if path.startswith("\\\\?\\UNC\\") or path.startswith("\\\\?\\unc\\"):
        return "\\\\" + path[8:]
    if path.startswith("\\\\?\\"):
        return path[4:]
    if path.startswith("//?/"):
        return path[4:]
    return path


def _add_path(path, front=True):
    clean = _strip_unc(path)
    if clean and os.path.isdir(clean):
        norm = os.path.abspath(clean)
        if norm not in sys.path:
            if front:
                sys.path.insert(0, norm)
            else:
                sys.path.append(norm)


def _bootstrap():
    # 1. Explicit env overrides from Tauri shell
    for var in ("HOLOGRAPH_VENDOR_DIR", "HOLOGRAPH_APP_DIR", "HOLOGRAPH_BACKEND_DIR"):
        _add_path(os.environ.get(var), front=True)

    # 2. Resource dir fallback (when Python lives in <data_root>/runtime/python)
    res_dir = _strip_unc(os.environ.get("HOLOGRAPH_RESOURCE_DIR", ""))
    if res_dir:
        _add_path(os.path.join(res_dir, "app", "holograph"), front=True)
        _add_path(os.path.join(res_dir, "app", "backend"), front=True)

    # 3. Automatic relative discovery from bundled/workspace runtime/python
    py_root = os.path.abspath(_strip_unc(sys.prefix))
    base = os.path.dirname(os.path.dirname(py_root))
    for rel in (
        os.path.join("app", "holograph"),
        os.path.join("app", "backend"),
        os.path.join("vendor", "holograph"),
        "backend",
    ):
        _add_path(os.path.join(base, rel), front=True)

    # 4. Optional on-demand ML/PyTorch/CUDA overlay in user Data Root
    ml_ext = _strip_unc(os.environ.get("HOLOGRAPH_ML_EXT_DIR", ""))
    if not ml_ext and os.environ.get("HOLOGRAPH_DATA_ROOT"):
        ml_ext = os.path.join(_strip_unc(os.environ["HOLOGRAPH_DATA_ROOT"]), "ml-ext")
    if ml_ext:
        ml_site = os.path.join(ml_ext, "site-packages")
        if os.path.isdir(ml_site):
            _add_path(ml_site, front=False)
            if os.name == "nt" and hasattr(os, "add_dll_directory"):
                torch_lib = os.path.join(ml_site, "torch", "lib")
                if os.path.isdir(torch_lib):
                    try:
                        os.add_dll_directory(torch_lib)
                    except OSError:
                        pass


_bootstrap()
'@ | Set-Content -Path $SiteCustomize -Encoding UTF8

        # Prune large test suites while preserving all LICENSE/NOTICE/METADATA files
        Write-Host "[fetch-python] Pruning test suites and sample data..."
        $PrunePatterns = @(
            "Lib\site-packages\numpy\tests",
            "Lib\site-packages\numpy\*\tests",
            "Lib\site-packages\scipy\*\tests",
            "Lib\site-packages\matplotlib\tests",
            "Lib\site-packages\matplotlib\mpl-data\sample_data",
            "Lib\site-packages\fontTools\*\tests",
            "Lib\test",
            "Lib\idlelib",
            "Lib\tkinter",
            "Lib\turtledemo",
            "tcl"
        )
        foreach ($pat in $PrunePatterns) {
            Get-ChildItem -Path (Join-Path $TargetDir $pat) -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        }

        # Verify critical imports & pinned versions (no -OO so FastAPI/Pydantic docstrings stay intact)
        Write-Host "[fetch-python] Pre-compiling bytecode and running import check..."
        & $PythonExe -m compileall -q (Join-Path $TargetDir "Lib\site-packages")
        & $PythonExe -c "import numpy, scipy, PIL, cv2, matplotlib, pymupdf, fontTools, pypandoc, fastapi, uvicorn, pydantic; print('Imports OK:', numpy.__version__, pymupdf.__version__, pypandoc.get_pandoc_path())"
        if ($LASTEXITCODE -ne 0) {
            throw "Bundled Python import verification failed"
        }
    } finally {
        $env:PYTHONNOUSERSITE = $SavedNoUserSite
        $env:PYTHONPATH = $SavedPyPath
        $env:PYTHONHOME = $SavedPyHome
        $env:PYTHONUTF8 = $SavedUtf8
    }

    $SizeBytes = (Get-ChildItem -Recurse -File $TargetDir | Measure-Object -Property Length -Sum).Sum
    $SizeMB = [Math]::Round($SizeBytes / 1MB, 1)
    @{
        pythonVersion = $PythonVersion
        releaseTag = $ReleaseTag
        platform = "windows-x64"
        builtAt = (Get-Date).ToString("o")
        sizeMB = $SizeMB
    } | ConvertTo-Json | Set-Content -Path $MarkerFile -Encoding UTF8

    Write-Host "[fetch-python] SUCCESS: Portable Python ready at $TargetDir ($SizeMB MB uncompressed)."
} finally {
    Remove-Item -Recurse -Force $TempRoot -ErrorAction SilentlyContinue
}
