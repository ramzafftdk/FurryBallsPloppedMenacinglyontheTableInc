# Builds the Windows program and its installer.
#   dist\ComputerBasics\ComputerBasics.exe          the program and the files it needs
#   installer\ComputerBasics-Setup-<version>.exe    the installer to hand out
#
# Run it on Windows from the SeniorComputerBasics folder, after:
#   python -m pip install -e . pyinstaller        (Python 3.12 or newer)
#   and installing Inno Setup 6 (https://jrsoftware.org/isinfo.php)
param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

$version = & $Python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['project']['version'])"
Write-Host "Building Computer Basics $version"

& $Python -m PyInstaller --noconfirm --clean --windowed `
    --name ComputerBasics `
    --icon "$root\src\computer_basics\content\icon.ico" `
    --paths "$root\src" `
    --add-data "$root\src\computer_basics\content;computer_basics\content" `
    --collect-submodules computer_basics `
    --distpath "$root\dist" --workpath "$root\build\pyinstaller" --specpath "$root\build" `
    "$root\packaging\launch.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$iscc = Get-Command iscc -ErrorAction SilentlyContinue
$iscc = if ($iscc) { $iscc.Source } else { Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe" }
& $iscc "/DAppVersion=$version" "$root\packaging\installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }

Get-ChildItem "$root\installer\ComputerBasics-Setup-$version.exe"
