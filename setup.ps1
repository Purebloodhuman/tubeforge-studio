param(
    [switch]$ForceCuda,
    [switch]$CpuOnly,
    [switch]$SkipFrontend
)

# Avoid PowerShell 5.1 terminating on harmless stderr output from native tools (pip, py, npm, winget)
$ErrorActionPreference = "Continue"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  TubeForge Studio — Smart Windows Setup" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

function Refresh-SessionPath {
    $machine = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [System.Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
}

function Probe-PythonExe {
    param(
        [string]$Exe,
        [string[]]$ExtraArgs = @()
    )
    $cmd = Get-Command $Exe -ErrorAction SilentlyContinue
    if (-not $cmd) { return $null }

    try {
        $probeCode = "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}|{sys.executable}')"
        if ($ExtraArgs.Count -gt 0) {
            $raw = & $Exe $ExtraArgs -c $probeCode 2>$null
        } else {
            $raw = & $Exe -c $probeCode 2>$null
        }
        if ($LASTEXITCODE -ne 0 -or -not $raw) { return $null }
        $lines = @($raw)
        $line = $lines[0].ToString().Trim()
        if ($line -match "^(\d+)\.(\d+)\.(\d+)\|(.+)$") {
            $major = [int]$Matches[1]
            $minor = [int]$Matches[2]
            $fullVer = "$($Matches[1]).$($Matches[2]).$($Matches[3])"
            $resolvedExe = $Matches[4].Trim()
            if ($major -eq 3 -and $minor -ge 11 -and $minor -le 13 -and (Test-Path $resolvedExe)) {
                return @{
                    Exe = $resolvedExe
                    Version = $fullVer
                }
            }
        }
    } catch {}
    return $null
}

function Find-CompatiblePython {
    # Prefer Python 3.13, 3.12, 3.11 (guaranteed prebuilt wheels for faster-whisper / ctranslate2 / onnxruntime / CUDA)
    $probes = @(
        @{ Exe = "py"; Args = @("-3.13") },
        @{ Exe = "py"; Args = @("-3.12") },
        @{ Exe = "py"; Args = @("-3.11") },
        @{ Exe = "python"; Args = @() },
        @{ Exe = "python3"; Args = @() }
    )
    foreach ($p in $probes) {
        $res = Probe-PythonExe -Exe $p.Exe -ExtraArgs $p.Args
        if ($res) { return $res }
    }
    return $null
}

# 1. Check Python 3.11 - 3.13
Write-Host "[1/5] Checking Python 3.11 - 3.13..." -ForegroundColor Yellow
$pyInfo = Find-CompatiblePython
if (-not $pyInfo) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "      Compatible Python (3.11-3.13) not found. Installing Python 3.13 via winget..." -ForegroundColor Cyan
        & winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements
        Refresh-SessionPath
        $pyInfo = Find-CompatiblePython
    }
}
if (-not $pyInfo) {
    Write-Host "[ERROR] Python 3.11, 3.12, or 3.13 (64-bit) is required for prebuilt Whisper/CUDA wheels." -ForegroundColor Red
    Write-Host "        Install Python 3.13 from https://www.python.org/downloads/ (check 'Add Python to PATH') and re-run start.bat." -ForegroundColor Red
    exit 1
}
$pyExe = $pyInfo.Exe
Write-Host "      Found: Python $($pyInfo.Version) ($pyExe)" -ForegroundColor Green

# 2. Check FFmpeg (bundled tools\ffmpeg\bin OR system PATH)
Write-Host "[2/5] Checking FFmpeg..." -ForegroundColor Yellow
$bundledFfmpeg = Join-Path $ProjectRoot "tools\ffmpeg\bin\ffmpeg.exe"
$ffmpegCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (Test-Path $bundledFfmpeg) {
    Write-Host "      Found bundled FFmpeg: $bundledFfmpeg" -ForegroundColor Green
} elseif ($ffmpegCmd) {
    Write-Host "      Found system FFmpeg: $($ffmpegCmd.Source)" -ForegroundColor Green
} else {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "      FFmpeg not found. Installing FFmpeg via winget..." -ForegroundColor Cyan
        & winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
        Refresh-SessionPath
        $ffmpegCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
    }
    if ($ffmpegCmd) {
        Write-Host "      Installed FFmpeg: $($ffmpegCmd.Source)" -ForegroundColor Green
    } else {
        Write-Host "[WARNING] FFmpeg was not detected automatically. Video merging and audio extraction require FFmpeg on PATH (or in tools\ffmpeg\bin)." -ForegroundColor DarkYellow
    }
}

# 3. Create Python virtual environment
Write-Host "[3/5] Preparing Python virtual environment (backend\.venv)..." -ForegroundColor Yellow
$venvDir = Join-Path $ProjectRoot "backend\.venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    & $pyExe -m venv $venvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPython)) {
        Write-Host "[ERROR] Failed to create virtual environment at $venvDir." -ForegroundColor Red
        exit 1
    }
}
& $venvPython -m pip install --upgrade pip --quiet
Write-Host "      Installing core dependencies (FastAPI, yt-dlp, faster-whisper, OpenCC, jieba)..." -ForegroundColor Cyan
& $venvPython -m pip install -r (Join-Path $ProjectRoot "backend\requirements-base.txt")
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Failed to install core Python dependencies." -ForegroundColor Red
    exit 1
}

# 4. Smart NVIDIA GPU / CUDA detection
Write-Host "[4/5] Detecting GPU acceleration..." -ForegroundColor Yellow
$hasNvidiaGpu = $false
$gpuName = $null
if (-not $CpuOnly) {
    $nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($nvidiaSmi) {
        try {
            $rawSmi = & nvidia-smi "--query-gpu=name" "--format=csv,noheader" 2>$null
            $smiExit = $LASTEXITCODE
            $smiLines = @($rawSmi)
            if ($smiExit -eq 0 -and $smiLines.Count -gt 0 -and $smiLines[0] -and $smiLines[0].ToString().Trim().Length -gt 0) {
                $hasNvidiaGpu = $true
                $gpuName = $smiLines[0].ToString().Trim()
            }
        } catch {}
    }
}

if ($ForceCuda -or $hasNvidiaGpu) {
    if ($gpuName) {
        Write-Host "      NVIDIA GPU detected: $gpuName" -ForegroundColor Green
    } else {
        Write-Host "      Installing CUDA runtime libraries (-ForceCuda)..." -ForegroundColor Green
    }
    Write-Host "      Installing CUDA 12 DLLs (~1.2 GB download on first run)..." -ForegroundColor Cyan
    & $venvPython -m pip install -r (Join-Path $ProjectRoot "backend\requirements-cuda.txt")
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[WARNING] CUDA DLL installation failed; TubeForge Studio will automatically fall back to CPU (int8) mode." -ForegroundColor DarkYellow
    } else {
        Write-Host "      CUDA GPU acceleration ready." -ForegroundColor Green
    }
} else {
    Write-Host "      No NVIDIA GPU detected — skipping 1.2 GB CUDA download (CPU int8 mode enabled)." -ForegroundColor Green
}

# 5. Check pre-built frontend bundle (only requires Node.js if frontend\dist is missing)
Write-Host "[5/5] Checking frontend bundle..." -ForegroundColor Yellow
$distIndex = Join-Path $ProjectRoot "frontend\dist\index.html"
if (Test-Path $distIndex) {
    Write-Host "      Pre-built frontend found (Node.js not required)." -ForegroundColor Green
} elseif (-not $SkipFrontend) {
    $npm = Get-Command npm -ErrorAction SilentlyContinue
    if (-not $npm) {
        Write-Host "[ERROR] frontend\dist is missing and Node.js (npm) is not installed." -ForegroundColor Red
        Write-Host "        Either download the pre-built GitHub Release ZIP, or install Node.js 20+ from https://nodejs.org/ and re-run setup.ps1." -ForegroundColor Red
        exit 1
    }
    Write-Host "      Building frontend from source (npm install && npm run build)..." -ForegroundColor Cyan
    Push-Location (Join-Path $ProjectRoot "frontend")
    try {
        if (-not (Test-Path "node_modules")) {
            & npm install
            if ($LASTEXITCODE -ne 0) { exit 1 }
        }
        & npm run build
        if ($LASTEXITCODE -ne 0) { exit 1 }
    } finally {
        Pop-Location
    }
    Write-Host "      Frontend bundle built successfully." -ForegroundColor Green
}

Write-Host ""
Write-Host "Setup complete! Double-click start.bat to launch TubeForge Studio." -ForegroundColor Green
Write-Host ""
exit 0
