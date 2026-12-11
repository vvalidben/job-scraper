param([string]$InnoCompiler = "")
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Create .venv and install requirements.txt first.' }
& $python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Build dependency installation failed.' }
& $python -m PyInstaller --noconfirm --clean --onedir --windowed --name JobSpyStudio --icon jobspy-studio-icon.ico --add-data 'jobspy-studio-icon.ico;.' --add-data 'assets;assets' --add-data 'browser-extension;browser-extension' --add-data 'THIRD_PARTY_NOTICES.md;.' --collect-all jobspy --collect-all pypdf jobspy_launcher.py
if ($LASTEXITCODE -ne 0) { throw 'Application build failed.' }
$smoke = Start-Process -FilePath (Join-Path $PSScriptRoot 'dist\JobSpyStudio\JobSpyStudio.exe') -ArgumentList '--smoke-test' -WindowStyle Hidden -PassThru -Wait
if ($smoke.ExitCode -ne 0) { throw 'Packaged desktop smoke check failed.' }
if (!$InnoCompiler) {
    $candidates = @('tools\inno\ISCC.exe', 'C:\Program Files\Inno Setup 7\ISCC.exe', 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe')
    $InnoCompiler = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (!$InnoCompiler) { throw 'Inno Setup compiler not found. Pass -InnoCompiler with the full ISCC.exe path.' }
& $InnoCompiler installer\JobSpyStudio.iss
if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed.' }
Compress-Archive -LiteralPath (Join-Path $PSScriptRoot 'browser-extension') -DestinationPath (Join-Path $PSScriptRoot 'release\JobSpyStudio-Capture-1.3.0.zip') -Force
Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'release') -Filter '*.exe'
