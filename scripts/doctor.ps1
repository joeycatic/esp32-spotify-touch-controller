param(
    [string]$IdfPath = $env:IDF_PATH,
    [string]$IdfToolsPath = $env:IDF_TOOLS_PATH
)

$repoRoot = Split-Path $PSScriptRoot -Parent
if (!$IdfPath) { $IdfPath = Join-Path $repoRoot '.tools/esp-idf' }
if (!$IdfToolsPath) { $IdfToolsPath = Join-Path $repoRoot '.tools/idf-tools' }
$required = 'v5.5.5'
$script:missing = 0

function Show-Fix([string]$Problem, [string]$Command) {
    Write-Output "FIX $Problem"
    Write-Output "    $Command"
    $script:missing++
}

function Test-Tool([string]$Name, [string]$Fix) {
    $command = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { Write-Output "OK  $Name ($($command.Source))" }
    else { Show-Fix "$Name is missing" $Fix }
}

$python = Get-Command python, python3 -CommandType Application -ErrorAction SilentlyContinue |
    Where-Object Source -NotLike '*\Microsoft\WindowsApps\*' | Select-Object -First 1
if ($python) {
    & $python.Source -B -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'
    if ($LASTEXITCODE -ne 0) { $python = $null }
}
if ($python) { Write-Output "OK  $(& $python.Source -B --version)" }
else { Show-Fix 'Python 3.10 or newer is required' "winget install --id Python.Python.3.12 --exact`n    Reopen PowerShell after installation." }

Test-Tool curl 'winget install --id cURL.cURL --exact'
Test-Tool tar 'Enable Windows System32 on PATH to use the included tar.exe.'
Test-Tool git 'winget install --id Git.Git --exact'
Test-Tool g++ "winget install --id MSYS2.MSYS2 --exact`n    In MSYS2 UCRT64, run pacman -S --needed mingw-w64-ucrt-x86_64-gcc`n    Add C:\msys64\ucrt64\bin to PATH."

$version = $null
if ((Test-Path -LiteralPath (Join-Path $IdfPath 'tools/idf.py')) -and
    (Get-Command git -CommandType Application -ErrorAction SilentlyContinue)) {
    $version = & git -C $IdfPath describe --tags --exact-match 2>$null
}
if ($version -eq $required) {
    Write-Output "OK  ESP-IDF $version ($IdfPath)"
    $candidates = @(Get-ChildItem (Join-Path $IdfToolsPath 'python_env') -Directory -Filter 'idf5.5_py*_env' -ErrorAction SilentlyContinue)
    $idfPython = if ($candidates.Count -eq 1) { Join-Path $candidates[0].FullName 'Scripts/python.exe' }
    $ready = $false
    if ($idfPython -and (Test-Path -LiteralPath $idfPython)) {
        & $idfPython -B -c 'import rich' 2>$null
        $ready = $LASTEXITCODE -eq 0
    }
    if ($ready) { Write-Output "OK  ESP-IDF Python environment ($idfPython)" }
    else {
        $fresh = Join-Path $repoRoot '.tools/idf-tools-fresh'
        $installer = Join-Path $IdfPath 'install.ps1'
        $build = Join-Path $PSScriptRoot 'build-idf.ps1'
        Show-Fix "ESP-IDF needs one working Python environment under $IdfToolsPath" @"
Use Python 3.12 on PATH, then run:
    `$env:IDF_TOOLS_PATH = '$fresh'
    & '$installer' esp32s3
    & '$build' -IdfPath '$IdfPath' -IdfToolsPath '$fresh'
"@
    }
} else {
    $target = $IdfPath
    if (Test-Path -LiteralPath $IdfPath) { $target = Join-Path $repoRoot ".tools/esp-idf-$required" }
    $installer = Join-Path $target 'install.ps1'
    $build = Join-Path $PSScriptRoot 'build-idf.ps1'
    Show-Fix "Expected ESP-IDF $required at $IdfPath" @"
git clone --recursive --branch $required https://github.com/espressif/esp-idf.git '$target'
    `$env:IDF_TOOLS_PATH = '$IdfToolsPath'
    & '$installer' esp32s3
    & '$build' -IdfPath '$target' -IdfToolsPath '$IdfToolsPath'
"@
}

exit [int]($script:missing -gt 0)
