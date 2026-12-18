param(
    [string]$PythonExe = "",
    [string]$PythonVersion = "3.12.10",
    [string]$OutputRoot = ""
)

$ErrorActionPreference = "Stop"

function Assert-PathInside {
    param(
        [Parameter(Mandatory = $true)][string]$Child,
        [Parameter(Mandatory = $true)][string]$Parent,
        [Parameter(Mandatory = $true)][string]$Label
    )
    $childFull = [System.IO.Path]::GetFullPath($Child).TrimEnd("\")
    $parentFull = [System.IO.Path]::GetFullPath($Parent).TrimEnd("\")
    if (-not $childFull.StartsWith($parentFull + "\", [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "$Label path escaped the intended parent: $childFull"
    }
}

$launcherDir = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$skillDir = (Resolve-Path -LiteralPath (Join-Path $launcherDir "..")).Path
$workspaceDir = (Resolve-Path -LiteralPath (Join-Path $skillDir "..")).Path

if (-not $OutputRoot) {
    $OutputRoot = Join-Path $workspaceDir "dist"
}
$OutputRoot = [System.IO.Path]::GetFullPath($OutputRoot)
New-Item -ItemType Directory -Path $OutputRoot -Force | Out-Null

if (-not $PythonExe) {
    $candidates = @()
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand -and $pythonCommand.Source) {
        $candidates += $pythonCommand.Source
    }
    $pyCommand = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCommand -and $pyCommand.Source) {
        $candidates += $pyCommand.Source
    }
    $PythonExe = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $PythonExe -or -not (Test-Path -LiteralPath $PythonExe)) {
    throw "Python 3.11+ is required only on the build machine. Pass -PythonExe <path>."
}

$pythonVersionText = & $PythonExe -c "import sys; print('%d.%d' % sys.version_info[:2])"
if ($LASTEXITCODE -ne 0 -or $pythonVersionText -notmatch "^3\.(\d+)$" -or [int]$Matches[1] -lt 11) {
    throw "Build machine Python must be 3.11 or newer."
}

$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $csc)) {
    throw "Windows .NET Framework 4 C# compiler was not found at $csc"
}

$cacheDir = Join-Path $OutputRoot "cache"
New-Item -ItemType Directory -Path $cacheDir -Force | Out-Null
$embedName = "python-$PythonVersion-embed-amd64.zip"
$embedZip = Join-Path $cacheDir $embedName
if (-not (Test-Path -LiteralPath $embedZip)) {
    $embedUrl = "https://www.python.org/ftp/python/$PythonVersion/$embedName"
    Write-Host "Downloading $embedUrl"
    Invoke-WebRequest -Uri $embedUrl -OutFile $embedZip -UseBasicParsing
}

$tempRoot = [System.IO.Path]::GetTempPath().TrimEnd("\")
$buildRoot = Join-Path $tempRoot ("guanshitai-build-" + [guid]::NewGuid().ToString("N"))
$stageDir = Join-Path $buildRoot "观势台-Windows"
$runtimeDir = Join-Path $stageDir "runtime"
$appDir = Join-Path $stageDir "app"
$sitePackages = Join-Path $runtimeDir "Lib\site-packages"
$icoPath = Join-Path $buildRoot "fox-badge.ico"
$tempZip = Join-Path $buildRoot "观势台-Windows.zip"
$finalDir = Join-Path $OutputRoot "观势台-Windows"
$finalZip = Join-Path $OutputRoot "观势台-Windows.zip"
$finalHash = Join-Path $OutputRoot "观势台-Windows.sha256.txt"

try {
    New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
    New-Item -ItemType Directory -Path $appDir -Force | Out-Null
    New-Item -ItemType Directory -Path $sitePackages -Force | Out-Null

    Write-Host "Expanding embedded Python $PythonVersion"
    Expand-Archive -LiteralPath $embedZip -DestinationPath $runtimeDir -Force

    $majorMinor = ($PythonVersion -split "\.")[0..1] -join ""
    $pthPath = Join-Path $runtimeDir ("python" + $majorMinor + "._pth")
    if (-not (Test-Path -LiteralPath $pthPath)) {
        throw "Embedded Python ._pth file is missing: $pthPath"
    }
    $pthLines = New-Object System.Collections.Generic.List[string]
    foreach ($line in [System.IO.File]::ReadAllLines($pthPath)) {
        if ($line -ne "#import site" -and $line -ne "import site") {
            $pthLines.Add($line)
        }
    }
    foreach ($requiredPath in @("..\app", "..\app\scripts", "Lib\site-packages")) {
        if (-not $pthLines.Contains($requiredPath)) {
            $pthLines.Add($requiredPath)
        }
    }
    $pthLines.Add("import site")
    [System.IO.File]::WriteAllLines($pthPath, $pthLines, [System.Text.Encoding]::ASCII)

    Write-Host "Installing portable Python dependencies"
    & $PythonExe -m pip install `
        --disable-pip-version-check `
        --no-compile `
        --only-binary=:all: `
        --target $sitePackages `
        -r (Join-Path $skillDir "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        throw "Could not install portable Python dependencies."
    }

    Write-Host "Copying 观势台 app files"
    robocopy $skillDir $appDir /E `
        /XD .state out .impeccable launcher tests __pycache__ .git `
        /XF .gitignore `
        /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -gt 7) {
        throw "robocopy failed with exit code $LASTEXITCODE"
    }

    Copy-Item -LiteralPath (Join-Path $launcherDir "使用说明.txt") -Destination (Join-Path $stageDir "使用说明.txt") -Force

    $pngBytes = [System.IO.File]::ReadAllBytes((Join-Path $launcherDir "fox-badge.png"))
    $stream = [System.IO.File]::Create($icoPath)
    try {
        $writer = New-Object System.IO.BinaryWriter($stream)
        try {
            $writer.Write([UInt16]0)
            $writer.Write([UInt16]1)
            $writer.Write([UInt16]1)
            $writer.Write([Byte]0)
            $writer.Write([Byte]0)
            $writer.Write([Byte]0)
            $writer.Write([Byte]0)
            $writer.Write([UInt16]1)
            $writer.Write([UInt16]32)
            $writer.Write([UInt32]$pngBytes.Length)
            $writer.Write([UInt32]22)
            $writer.Write($pngBytes)
        } finally {
            $writer.Dispose()
        }
    } finally {
        $stream.Dispose()
    }

    Write-Host "Compiling 观势台.exe"
    & $csc `
        /nologo `
        /target:winexe `
        /optimize+ `
        "/out:$stageDir\观势台.exe" `
        "/win32icon:$icoPath" `
        "/win32manifest:$launcherDir\app.manifest" `
        /r:System.dll `
        /r:System.Core.dll `
        /r:System.Drawing.dll `
        /r:System.Windows.Forms.dll `
        /r:System.Web.Extensions.dll `
        "/resource:$launcherDir\fox-badge.png,fox-badge.png" `
        (Join-Path $launcherDir "GuanshitaiLauncher.cs")
    if ($LASTEXITCODE -ne 0) {
        throw "C# launcher compilation failed."
    }

    Write-Host "Checking portable runtime"
    $runtimeProbe = & (Join-Path $runtimeDir "python.exe") -c "import DrissionPage, openpyxl; print('portable-runtime-ok')"
    if ($LASTEXITCODE -ne 0 -or $runtimeProbe -notcontains "portable-runtime-ok") {
        throw "Portable runtime could not import DrissionPage and openpyxl."
    }
    $flowHelp = & (Join-Path $runtimeDir "python.exe") (Join-Path $appDir "scripts\run_douyin_flow.py") --help
    if ($LASTEXITCODE -ne 0 -or ($flowHelp -join "`n") -notmatch "--serve-after-complete") {
        throw "Portable runtime could not load run_douyin_flow.py."
    }

    Write-Host "Packing 观势台-Windows.zip"
    Compress-Archive -LiteralPath $stageDir -DestinationPath $tempZip -CompressionLevel Optimal

    if (Test-Path -LiteralPath $finalDir) {
        Assert-PathInside -Child $finalDir -Parent $OutputRoot -Label "Existing output"
        Remove-Item -LiteralPath $finalDir -Recurse -Force
    }
    Copy-Item -LiteralPath $stageDir -Destination $finalDir -Recurse -Force
    Copy-Item -LiteralPath $tempZip -Destination $finalZip -Force
    $hash = (Get-FileHash -LiteralPath $finalZip -Algorithm SHA256).Hash
    [System.IO.File]::WriteAllText(
        $finalHash,
        $hash + "  观势台-Windows.zip" + [Environment]::NewLine,
        (New-Object System.Text.UTF8Encoding($false))
    )

    Write-Host ""
    Write-Host "Desktop package ready:"
    Write-Host "  Folder: $finalDir"
    Write-Host "  Zip:    $finalZip"
    Write-Host "  SHA256: $hash"
} finally {
    if (Test-Path -LiteralPath $buildRoot) {
        Assert-PathInside -Child $buildRoot -Parent $tempRoot -Label "Temporary build"
        Remove-Item -LiteralPath $buildRoot -Recurse -Force
    }
}
