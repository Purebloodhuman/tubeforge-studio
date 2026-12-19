param(
    [switch]$ForceCuda,
    [switch]$CpuOnly,
    [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"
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

function Find-Python {
    $candidates = @("py", "python")
    foreach ($cmd in $candidates) {
        $found = Get-Command $cmd -ErrorAction SilentlyContinue
        if ($found) {
            try {
                if ($cmd -eq "py") {
                    $ver = & py -3 --version 2>&1
                    if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.(1[1-9]|[2-9][0-9])") {
                        return @("py", "-3")
                    }
                } else {
                    $ver = & python --version 2>&1
                    if ($LASTEXITCODE -eq 0 -and $ver -match "Python 3\.(1[1-9]|[2-9][0-9])") {
                        return @("python")
                    }
                }
            } catch {}
        }
    }
    return $null
}

# 1. Check Python 3.11+
Write-Host "[1/5] Checking Python 3.11+..." -ForegroundColor Yellow
$pyCmd = Find-Python
if (-not $pyCmd) {
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host "      Python 3.11+ not found. Installing Python 3.13 via winget..." -ForegroundColor Cyan
        & winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements
        Refresh-SessionPath
        $pyCmd = Find-Python
    }
}
if (-not $pyCmd) {
    Write-Host "[ERROR] Python 3.11+ is required. Install from https://www.python.org/downloads/ (check 'Add Python to PATH') and re-run setup.ps1." -ForegroundColor Red
    exit 1
}
$pyExe = $pyCmd[0]
$pyArgs = if ($pyCmd.Length -gt 1) { $pyCmd[1..($pyCmd.Length - 1)] } else { @() }
$pyVerText = (& $pyExe @pyArgs --version 2>&1)
Write-Host "      Found: $pyVerText" -ForegroundColor Green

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
$venvPython = Join-Path $ProjectRoot "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    & $pyExe @pyArgs -m venv (Join-Path $ProjectRoot "backend\.venv")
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
            $smiOut = (& nvidia-smi --query-gpu=name --format=csv,noheader 2>$null | Select-Object -First 1)
            if ($LASTEXITCODE -eq 0 -and $smiOut -and $smiOut.Trim().Length -gt 0) {
                $hasNvidiaGpu = $true
                $gpuName = $smiOut.Trim()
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
