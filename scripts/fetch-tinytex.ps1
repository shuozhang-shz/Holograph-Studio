<#
.SYNOPSIS
    Downloads and builds an isolated, minimal TinyTeX (XeLaTeX + STIX2 + Fandol + TikZ/math packages)
    for Holograph Studio on Windows x64.

.DESCRIPTION
    Starts from TinyTeX-0 (minimal TeX Live infra + tlmgr), installs only the audited packages
    listed in scripts/tinytex-packages.txt with docfiles/srcfiles disabled, hardens texmf.cnf
    (shell_escape = f), prunes backups/docs, and executes an isolated smoke test covering
    p6/texmath.py formulas, p8/figure.py TikZ/circuitikz/chemfig/pgfplots/tikz-cd, and
    p9/papers.py FandolHei font lookup.
#>
[CmdletBinding()]
param(
    [string]$TargetDir = "",
    [string]$TinyTexVersion = "v2026.12.04",
    [string]$ReleaseBaseUrl = "https://github.com/rstudio/tinytex-releases/releases/download",
    [string]$CtanMirror = "https://mirror.ctan.org/systems/texlive/tlnet",
    [switch]$Force,
    [switch]$SkipSmokeTest
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
if (-not $TargetDir) {
    $TargetDir = Join-Path $RepoRoot "runtime\tinytex"
}
$TargetDir = [System.IO.Path]::GetFullPath($TargetDir)
$PackageFile = Join-Path $ScriptDir "tinytex-packages.txt"

if (-not (Test-Path $PackageFile)) {
    throw "Package manifest not found: $PackageFile"
}

$TexBin = Join-Path $TargetDir "bin\windows"
$XelatexExe = Join-Path $TexBin "xelatex.exe"
$KpsewhichExe = Join-Path $TexBin "kpsewhich.exe"
$MarkerFile = Join-Path $TargetDir ".holograph-tinytex-ready"

if ((Test-Path $MarkerFile) -and (Test-Path $XelatexExe) -and -not $Force) {
    Write-Host "[fetch-tinytex] Already prepared at $TargetDir (use -Force to rebuild)."
    exit 0
}

Write-Host "[fetch-tinytex] Building isolated minimal TinyTeX ($TinyTexVersion) -> $TargetDir"

$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("holograph_tinytex_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force -Path $TempRoot | Out-Null

try {
    if (Test-Path $TargetDir) {
        Write-Host "[fetch-tinytex] Cleaning previous target directory: $TargetDir"
        Remove-Item -Recurse -Force $TargetDir
    }
    $ParentDir = Split-Path -Parent $TargetDir
    New-Item -ItemType Directory -Force -Path $ParentDir | Out-Null

    # 1. Download TinyTeX-0 self-extracting Windows base archive
    $AssetName = "TinyTeX-0-windows-$TinyTexVersion.exe"
    $AssetUrl = "$ReleaseBaseUrl/$TinyTexVersion/$AssetName"
    $InstallerExe = Join-Path $TempRoot $AssetName
    Write-Host "[fetch-tinytex] Downloading $AssetUrl ..."
    Invoke-WebRequest -Uri $AssetUrl -OutFile $InstallerExe -UseBasicParsing

    # 2. Extract TinyTeX-0 silently into temp staging
    $ExtractDir = Join-Path $TempRoot "extract"
    New-Item -ItemType Directory -Force -Path $ExtractDir | Out-Null
    Write-Host "[fetch-tinytex] Extracting $AssetName ..."
    $proc = Start-Process -FilePath $InstallerExe -ArgumentList "-y", "-o`"$ExtractDir`"" -WorkingDirectory $ExtractDir -Wait -PassThru -NoNewWindow
    if ($proc.ExitCode -ne 0) {
        throw "TinyTeX-0 extractor exited with code $($proc.ExitCode)"
    }

    $ExtractedTinyTex = Join-Path $ExtractDir "TinyTeX"
    if (-not (Test-Path $ExtractedTinyTex)) {
        # Fallback: find folder containing bin\windows\tlmgr.bat
        $Found = Get-ChildItem -Path $ExtractDir -Recurse -Filter "tlmgr.bat" -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $Found) {
            throw "Failed to locate extracted TinyTeX tree in $ExtractDir"
        }
        $ExtractedTinyTex = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $Found.FullName))
    }

    Move-Item -Path $ExtractedTinyTex -Destination $TargetDir

    $TlmgrBat = Join-Path $TexBin "tlmgr.bat"
    if (-not (Test-Path $TlmgrBat)) {
        throw "tlmgr.bat not found at $TlmgrBat"
    }

    # 3. Configure completely isolated TeX environment for tlmgr & fmtutil
    $IsoCache = Join-Path $TempRoot "texcache"
    $TexmfVar = Join-Path $IsoCache "texmf-var"
    $TexmfCfg = Join-Path $IsoCache "texmf-config"
    $TexmfHome = Join-Path $IsoCache "texmf-home"
    $XdgCache = Join-Path $IsoCache "xdg"
    New-Item -ItemType Directory -Force -Path $TexmfVar, $TexmfCfg, $TexmfHome, $XdgCache | Out-Null

    $SavedEnv = @{}
    $StripVars = @(
        "TEXMF", "TEXMFMAIN", "TEXMFDIST", "TEXMFROOT", "TEXMFLOCAL", "TEXMFHOME",
        "TEXMFVAR", "TEXMFCONFIG", "TEXMFSYSVAR", "TEXMFSYSCONFIG", "TEXMFCNF",
        "TEXINPUTS", "BIBINPUTS", "BSTINPUTS", "OSFONTDIR", "FONTCONFIG_FILE",
        "FONTCONFIG_PATH", "XDG_CACHE_HOME", "PATH"
    )
    foreach ($v in $StripVars) {
        $SavedEnv[$v] = [Environment]::GetEnvironmentVariable($v, "Process")
        [Environment]::SetEnvironmentVariable($v, $null, "Process")
    }

    try {
        $WinSysPath = "$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\Wbem;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
        $env:PATH = "$TexBin;$WinSysPath"
        $env:TEXMFROOT = $TargetDir
        $env:TEXMFDIST = Join-Path $TargetDir "texmf-dist"
        $env:TEXMFSYSVAR = Join-Path $TargetDir "texmf-var"
        $env:TEXMFSYSCONFIG = Join-Path $TargetDir "texmf-config"
        $env:TEXMFCNF = "$(Join-Path $TargetDir 'texmf-config');$(Join-Path $TargetDir 'texmf-dist\web2c')"
        $env:TEXMFVAR = $TexmfVar
        $env:TEXMFCONFIG = $TexmfCfg
        $env:TEXMFHOME = $TexmfHome
        $env:XDG_CACHE_HOME = $XdgCache

        # Configure tlmgr options
        Write-Host "[fetch-tinytex] Configuring tlmgr (no docfiles, no srcfiles, no autobackup)..."
        if ($CtanMirror) {
            & $TlmgrBat option repository $CtanMirror
            if ($LASTEXITCODE -ne 0) { throw "tlmgr option repository failed" }
        }
        & $TlmgrBat option docfiles 0
        & $TlmgrBat option srcfiles 0
        & $TlmgrBat option autobackup 0
        & $TlmgrBat option sys_bin $TexBin 2>$null

        # Read packages from manifest
        $Packages = Get-Content -Path $PackageFile | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith("#") }
        Write-Host "[fetch-tinytex] Installing $($Packages.Count) TeX Live packages..."

        # Install in batches of 25 for clearer progress and resilient retries
        $BatchSize = 25
        for ($i = 0; $i -lt $Packages.Count; $i += $BatchSize) {
            $End = [Math]::Min($i + $BatchSize - 1, $Packages.Count - 1)
            $Batch = $Packages[$i..$End]
            Write-Host "[fetch-tinytex] Batch $([int]($i / $BatchSize) + 1): $($Batch -join ' ')"
            $Attempt = 0
            $Success = $false
            while (-not $Success -and $Attempt -lt 3) {
                $Attempt++
                & $TlmgrBat install @Batch
                if ($LASTEXITCODE -eq 0) {
                    $Success = $true
                } else {
                    Write-Warning "[fetch-tinytex] Batch attempt $Attempt failed (exit $LASTEXITCODE); retrying..."
                    Start-Sleep -Seconds (3 * $Attempt)
                }
            }
            if (-not $Success) {
                # Fall back to installing individually so we report exact failing package
                foreach ($pkg in $Batch) {
                    & $TlmgrBat install $pkg
                    if ($LASTEXITCODE -ne 0) {
                        throw "Failed to install TeX package '$pkg'"
                    }
                }
            }
        }

        # 4. Harden texmf.cnf (disable shell_escape for untrusted user .tex/.md inputs)
        $Web2cCfgDir = Join-Path $TargetDir "texmf-config\web2c"
        New-Item -ItemType Directory -Force -Path $Web2cCfgDir | Out-Null
        $HardenedCnf = Join-Path $Web2cCfgDir "texmf.cnf"
        @"
% Holograph Studio hardened TeX Live configuration
shell_escape = f
openout_any = p
openin_any = p
"@ | Set-Content -Path $HardenedCnf -Encoding Ascii

        # 5. Rebuild filename database & xelatex format
        Write-Host "[fetch-tinytex] Rebuilding ls-R and xelatex format..."
        $Mktexlsr = Join-Path $TexBin "mktexlsr.exe"
        if (Test-Path $Mktexlsr) { & $Mktexlsr }
        $Fmtutil = Join-Path $TexBin "fmtutil-sys.exe"
        if (Test-Path $Fmtutil) {
            & $Fmtutil --byfmt xelatex
            if ($LASTEXITCODE -ne 0) { throw "fmtutil-sys --byfmt xelatex failed" }
        }

        # 6. Prune unneeded docs, sources, backups, build-only tlpkg, and non-XeTeX formats
        Write-Host "[fetch-tinytex] Pruning docs, sources, backups, and non-XeTeX formats..."
        foreach ($Rel in @("tlpkg\backups", "texmf-dist\doc", "texmf-dist\source", "texmf-dist\fonts\afm", "texmf-dist\fonts\source")) {
            $P = Join-Path $TargetDir $Rel
            if (Test-Path $P) { Remove-Item -Recurse -Force $P -ErrorAction SilentlyContinue }
        }
        $Web2cVar = Join-Path $TargetDir "texmf-var\web2c"
        if (Test-Path $Web2cVar) {
            Get-ChildItem -Path $Web2cVar -Directory | Where-Object { $_.Name -ne "xetex" } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        }
        if (Test-Path $Mktexlsr) { & $Mktexlsr }
        # Remove build-only tlmgr/Perl/Ghostscript (~110 MB) once ls-R and xelatex.fmt are finalized
        $TlpkgDir = Join-Path $TargetDir "tlpkg"
        if (Test-Path $TlpkgDir) { Remove-Item -Recurse -Force $TlpkgDir -ErrorAction SilentlyContinue }

        # 7. Isolated Smoke Test (fonts + p6/texmath + p8/figure)
        if (-not $SkipSmokeTest) {
            Write-Host "[fetch-tinytex] Running isolated smoke tests..."

            $RequiredFonts = @(
                "STIXTwoMath-Regular.otf",
                "STIXTwoText-Regular.otf",
                "STIXTwoText-Bold.otf",
                "STIXTwoText-Italic.otf",
                "FandolSong-Regular.otf",
                "FandolHei-Regular.otf"
            )
            foreach ($Font in $RequiredFonts) {
                $Resolved = (& $KpsewhichExe $Font).Trim()
                if (-not $Resolved -or -not ($Resolved.Replace("/", "\").ToLower().StartsWith($TargetDir.ToLower()))) {
                    throw "Font smoke test failed for $Font (resolved: '$Resolved')"
                }
                Write-Host "  [OK] $Font -> $Resolved"
            }

            $SmokeDir = Join-Path $TempRoot "smoke"
            New-Item -ItemType Directory -Force -Path $SmokeDir | Out-Null

            # Test 1: p6/texmath.py exact preamble + CJK + mhchem + siunitx + physics
            $MathTex = Join-Path $SmokeDir "math_smoke.tex"
            @'
\documentclass[10pt]{article}
\usepackage{amsmath}
\usepackage{mathtools}
\usepackage{xcolor}
\usepackage[version=4]{mhchem}
\usepackage{siunitx}
\usepackage{physics}
\usepackage{unicode-math}
\setmathfont{STIXTwoMath-Regular.otf}
\setmainfont{STIXTwoText-Regular.otf}[BoldFont=STIXTwoText-Bold.otf,ItalicFont=STIXTwoText-Italic.otf]
\setmathrm{STIXTwoText-Regular.otf}
\usepackage{xeCJK}
\setCJKmainfont{FandolSong-Regular.otf}
\begin{document}
$\frac{a+b}{\sqrt{x^2+1}} + \begin{pmatrix}1 & 2 \\ 3 & 4\end{pmatrix}$
$\ce{2H2 + O2 -> 2H2O}, \quad \SI{9.81}{m/s^2}, \quad \pdv{u}{t} = \alpha \laplacian u, \quad \text{牛顿第二定律 } F=ma$
\end{document}
'@ | Set-Content -Path $MathTex -Encoding UTF8

            Push-Location $SmokeDir
            try {
                & $XelatexExe -interaction=nonstopmode -halt-on-error "math_smoke.tex" | Out-Null
                if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $SmokeDir "math_smoke.pdf"))) {
                    $Log = Get-Content (Join-Path $SmokeDir "math_smoke.log") -Tail 40 -ErrorAction SilentlyContinue
                    throw "Math smoke test failed:`n$($Log -join "`n")"
                }
                Write-Host "  [OK] p6/texmath XeLaTeX compilation passed"

                # Test 2: p8/figure.py exact standalone + tikz + pgfplots + circuitikz + chemfig + tikz-cd
                $FigTex = Join-Path $SmokeDir "fig_smoke.tex"
                @'
\documentclass[border=2pt]{standalone}
\usepackage{amsmath}
\usepackage{mathtools}
\usepackage{xcolor}
\usepackage[version=4]{mhchem}
\usepackage{siunitx}
\usepackage{unicode-math}
\setmathfont{STIXTwoMath-Regular.otf}
\setmainfont{STIXTwoText-Regular.otf}[BoldFont=STIXTwoText-Bold.otf,ItalicFont=STIXTwoText-Italic.otf]
\setmathrm{STIXTwoText-Regular.otf}
\usepackage{xeCJK}
\setCJKmainfont{FandolSong-Regular.otf}
\usepackage{tikz}
\usepackage{pgfplots}
\pgfplotsset{compat=1.18}
\usepackage{circuitikz}
\usepackage{chemfig}
\setchemfig{double bond sep=4.5pt}
\usepackage{tikz-cd}
\usetikzlibrary{arrows.meta,calc,angles,quotes,decorations.pathreplacing,positioning,shapes}
\begin{document}
\begin{tikzpicture}
  \draw[->, >=Stealth] (0,0) -- (2,0) node[right] {$x$};
  \draw (0,0) to[R=$R$] (0,2);
\end{tikzpicture}
\end{document}
'@ | Set-Content -Path $FigTex -Encoding UTF8

                & $XelatexExe -interaction=nonstopmode -halt-on-error "fig_smoke.tex" | Out-Null
                if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $SmokeDir "fig_smoke.pdf"))) {
                    $Log = Get-Content (Join-Path $SmokeDir "fig_smoke.log") -Tail 40 -ErrorAction SilentlyContinue
                    throw "Figure smoke test failed:`n$($Log -join "`n")"
                }
                Write-Host "  [OK] p8/figure XeLaTeX compilation passed"
            } finally {
                Pop-Location
            }
        }

        $SizeBytes = (Get-ChildItem -Recurse -File $TargetDir | Measure-Object -Property Length -Sum).Sum
        $SizeMB = [Math]::Round($SizeBytes / 1MB, 1)
        @{
            version = $TinyTexVersion
            platform = "windows-x64"
            builtAt = (Get-Date).ToString("o")
            sizeMB = $SizeMB
            packagesCount = $Packages.Count
        } | ConvertTo-Json | Set-Content -Path $MarkerFile -Encoding UTF8

        Write-Host "[fetch-tinytex] SUCCESS: Isolated TinyTeX ready at $TargetDir ($SizeMB MB uncompressed)."
    } finally {
        foreach ($v in $StripVars) {
            [Environment]::SetEnvironmentVariable($v, $SavedEnv[$v], "Process")
        }
    }
} finally {
    Remove-Item -Recurse -Force $TempRoot -ErrorAction SilentlyContinue
}
