[CmdletBinding()]
param(
    [switch]$BuildExe
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$DistDir = Join-Path $Root 'dist'
$PortableDir = Join-Path $DistDir 'GestureFlow-AI-Portable'
$ZipPath = Join-Path $DistDir 'GestureFlow-AI-Portable.zip'

if (-not (Test-Path -LiteralPath $DistDir)) {
    New-Item -ItemType Directory -Path $DistDir -Force | Out-Null
}

if (Test-Path -LiteralPath $PortableDir) {
    Remove-Item -LiteralPath $PortableDir -Recurse -Force
}
New-Item -ItemType Directory -Path $PortableDir -Force | Out-Null

$TopFiles = @(
    'README.md',
    'GUIDE.md',
    'EXHIBITION_PROJECT.md',
    'GestureFlow_AI_Complete_Exhibition_Project.pdf',
    'requirements.txt',
    'SECURITY.md',
    'Run_GestureFlow_AI.bat',
    'Run_Desktop_Bridge.bat',
    'Install_GestureFlow_AI.bat',
    'Install_GestureFlow_AI_macOS.command',
    'requirements-macos.txt'
)
foreach ($file in $TopFiles) {
    $src = Join-Path $Root $file
    if (Test-Path -LiteralPath $src) {
        Copy-Item -LiteralPath $src -Destination (Join-Path $PortableDir $file) -Force
    }
}

$DirsToCopy = @('gestureflow_ai', 'web', 'models', 'LICENSES')
foreach ($dir in $DirsToCopy) {
    $srcDir = Join-Path $Root $dir
    $dstDir = Join-Path $PortableDir $dir
    Copy-Item -LiteralPath $srcDir -Destination $dstDir -Recurse -Force
}

$ScriptsTarget = Join-Path $PortableDir 'scripts'
New-Item -ItemType Directory -Path $ScriptsTarget -Force | Out-Null
foreach ($scriptFile in @('build_dist.ps1', 'build_macos_app.sh', 'GestureFlowAI.spec')) {
    $srcScript = Join-Path $PSScriptRoot $scriptFile
    if (Test-Path -LiteralPath $srcScript) {
        Copy-Item -LiteralPath $srcScript -Destination (Join-Path $ScriptsTarget $scriptFile) -Force
    }
}

Get-ChildItem -Path $PortableDir -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $PortableDir -Recurse -File -Filter '*.pyc' | Remove-Item -Force -ErrorAction SilentlyContinue

if (Test-Path -LiteralPath $ZipPath) {
    Remove-Item -LiteralPath $ZipPath -Force
}
Compress-Archive -Path (Join-Path $PortableDir '*') -DestinationPath $ZipPath -CompressionLevel Optimal

Write-Host "Portable distribution folder created: $PortableDir"
Write-Host "Portable distribution ZIP created:    $ZipPath"

if ($BuildExe) {
    $spec = Join-Path $PSScriptRoot 'GestureFlowAI.spec'
    $pyInstaller = Get-Command pyinstaller -ErrorAction SilentlyContinue
    if (-not $pyInstaller) {
        python -m PyInstaller --version *> $null
        if ($LASTEXITCODE -ne 0) {
            throw 'PyInstaller is not installed. Install it with: python -m pip install pyinstaller'
        }
        python -m PyInstaller --noconfirm --clean --distpath $DistDir --workpath (Join-Path $Root 'build') $spec
    } else {
        pyinstaller --noconfirm --clean --distpath $DistDir --workpath (Join-Path $Root 'build') $spec
    }
    Write-Host "Standalone Windows executable folder created under: $(Join-Path $DistDir 'GestureFlowAI')"
}
