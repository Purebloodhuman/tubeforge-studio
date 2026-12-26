param(
    [switch]$IncludeFfmpeg,
    [switch]$SkipFrontendBuild,
    [switch]$SkipInstaller,
    [string]$Version = "v0.4.2"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $ProjectRoot

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  TubeForge Studio — Portable Windows Release Builder" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Build frontend production bundle
if (-not $SkipFrontendBuild) {
    Write-Host "[1/4] Building frontend production bundle..." -ForegroundColor Yellow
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
} else {
    Write-Host "[1/4] Skipping frontend build (-SkipFrontendBuild)..." -ForegroundColor Yellow
}

$distIndex = Join-Path $ProjectRoot "frontend\dist\index.html"
if (-not (Test-Path $distIndex)) {
    Write-Host "[ERROR] frontend\dist\index.html not found. Run without -SkipFrontendBuild." -ForegroundColor Red
    exit 1
}

# 2. Stage portable folder
Write-Host "[2/4] Staging portable release files..." -ForegroundColor Yellow
$outDir = Join-Path $ProjectRoot "dist"
$stageRoot = Join-Path $outDir "staging_tubeforge"
$appStage = Join-Path $stageRoot "TubeForge-Studio"

if (Test-Path $stageRoot) { Remove-Item -Recurse -Force $stageRoot }
New-Item -ItemType Directory -Force -Path $appStage | Out-Null

# Top-level launchers & docs
foreach ($file in @("start.bat", "setup.ps1", "update_ytdlp.bat", "README.md", "LICENSE", ".gitignore")) {
    $src = Join-Path $ProjectRoot $file
    if (Test-Path $src) {
        Copy-Item $src -Destination (Join-Path $appStage $file)
    }
}

# Copy brand assets (icon for shortcuts & installer)
$assetsSrc = Join-Path $ProjectRoot "assets"
if (Test-Path $assetsSrc) {
    Copy-Item $assetsSrc -Destination (Join-Path $appStage "assets") -Recurse -Force
}

# Copy backend source without .venv, temp, caches, or tests
$backendDst = Join-Path $appStage "backend"
New-Item -ItemType Directory -Force -Path $backendDst | Out-Null
$excludeDirs = @(".venv", "venv", "temp", "__pycache__", ".pytest_cache", "tests")

Get-ChildItem -Path (Join-Path $ProjectRoot "backend") -Force | ForEach-Object {
    if ($_.PSIsContainer) {
        if ($excludeDirs -notcontains $_.Name) {
            Copy-Item $_.FullName -Destination (Join-Path $backendDst $_.Name) -Recurse -Force
        }
    } else {
        Copy-Item $_.FullName -Destination (Join-Path $backendDst $_.Name) -Force
    }
}

# Clean any nested __pycache__ inside copied backend subdirs
Get-ChildItem -Path $backendDst -Directory -Recurse -Filter "__pycache__" | Remove-Item -Recurse -Force

# Copy pre-built frontend/dist only (end users do NOT need Node.js)
$feDistDst = Join-Path $appStage "frontend\dist"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $feDistDst) | Out-Null
Copy-Item (Join-Path $ProjectRoot "frontend\dist") -Destination $feDistDst -Recurse -Force

# 3. Optionally bundle local FFmpeg + ffprobe for zero-FFmpeg-setup distribution
Write-Host "[3/4] Checking FFmpeg bundling..." -ForegroundColor Yellow
if ($IncludeFfmpeg) {
    $ffmpegCmd = Get-Command ffmpeg -ErrorAction SilentlyContinue
    $ffprobeCmd = Get-Command ffprobe -ErrorAction SilentlyContinue
    if (-not $ffmpegCmd -or -not $ffprobeCmd) {
        Write-Host "[ERROR] -IncludeFfmpeg was requested, but ffmpeg/ffprobe were not found on PATH." -ForegroundColor Red
        exit 1
    }
    $ffmpegDst = Join-Path $appStage "tools\ffmpeg\bin"
    New-Item -ItemType Directory -Force -Path $ffmpegDst | Out-Null
    Copy-Item $ffmpegCmd.Source -Destination (Join-Path $ffmpegDst "ffmpeg.exe")
    Copy-Item $ffprobeCmd.Source -Destination (Join-Path $ffmpegDst "ffprobe.exe")
    Write-Host "      Bundled ffmpeg.exe + ffprobe.exe into tools\ffmpeg\bin." -ForegroundColor Green
} else {
    Write-Host "      FFmpeg not bundled (setup.ps1 will auto-detect or install via winget; pass -IncludeFfmpeg to embed)." -ForegroundColor Gray
}

# 4. Create ZIP archive & optional Windows Installer (.exe)
Write-Host "[4/5] Creating portable ZIP archive..." -ForegroundColor Yellow
$suffix = if ($IncludeFfmpeg) { "-with-ffmpeg" } else { "" }
$zipPath = Join-Path $outDir "TubeForge-Studio-$Version-Windows$suffix.zip"
if (Test-Path $zipPath) { Remove-Item -Force $zipPath }

Compress-Archive -Path $appStage -DestinationPath $zipPath -CompressionLevel Optimal
$sizeMb = [Math]::Round((Get-Item $zipPath).Length / 1MB, 2)

# 5. Build Inno Setup Windows Installer (.exe) if ISCC.exe is available
$exePath = $null
if (-not $SkipInstaller) {
    Write-Host "[5/5] Building Windows Installer (.exe) with Inno Setup..." -ForegroundColor Yellow
    $isccCandidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    )
    $isccExe = $isccCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    if (-not $isccExe) {
        $cmdIscc = Get-Command iscc -ErrorAction SilentlyContinue
        if ($cmdIscc) { $isccExe = $cmdIscc.Source }
    }

    $issScript = Join-Path $ProjectRoot "installer\TubeForgeStudio.iss"
    if ($isccExe -and (Test-Path $issScript)) {
        $verNumeric = $Version.TrimStart("v", "V")
        $exeBase = "TubeForge-Studio-Setup-$Version-Windows$suffix"
        & $isccExe "/DAppVersion=$verNumeric" "/DStageDir=$appStage" "/DOutputDir=$outDir" "/DOutputName=$exeBase" $issScript
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] Inno Setup compilation failed." -ForegroundColor Red
            Remove-Item -Recurse -Force $stageRoot
            exit 1
        }
        $exePath = Join-Path $outDir "$exeBase.exe"
    } else {
        Write-Host "      Inno Setup 6 not found; skipping .exe installer (install via: winget install JRSoftware.InnoSetup)." -ForegroundColor Gray
    }
}

Remove-Item -Recurse -Force $stageRoot

Write-Host ""
Write-Host "Portable ZIP ready: $zipPath ($sizeMb MB)" -ForegroundColor Green
if ($exePath -and (Test-Path $exePath)) {
    $exeMb = [Math]::Round((Get-Item $exePath).Length / 1MB, 2)
    Write-Host "Windows Installer ready: $exePath ($exeMb MB)" -ForegroundColor Green
}
Write-Host "Upload both artifacts to GitHub Releases!" -ForegroundColor Cyan
Write-Host ""
