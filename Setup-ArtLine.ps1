param(
  [string]$DataRoot = $PSScriptRoot,
  [switch]$RuntimeOnly
)
$ErrorActionPreference = 'Stop'
$pythonInstall = Get-ItemProperty 'Registry::HKEY_CURRENT_USER\Software\Python\PythonCore\3.8\InstallPath' -ErrorAction SilentlyContinue
$runtimeDir = if ($pythonInstall) { $pythonInstall.'(default)' } else { '' }
$venvDir = Join-Path $DataRoot '.artline-venv'
$modelDir = Join-Path $DataRoot 'models'
$pythonExe = if ($runtimeDir) { Join-Path $runtimeDir 'python.exe' } else { '' }
$venvPython = Join-Path $venvDir 'Scripts\python.exe'
$checkpoint = Join-Path $modelDir 'ArtLine_650.pkl'

if (-not (Test-Path -LiteralPath $venvPython)) {
  if (-not $pythonExe -or -not (Test-Path -LiteralPath $pythonExe)) {
    $runtimeDir = Join-Path $DataRoot 'ArtLinePython'
    $pythonExe = Join-Path $runtimeDir 'python.exe'
    if (-not (Test-Path -LiteralPath $pythonExe)) {
      $installer = Join-Path $env:TEMP "aira-python-3.8-$PID.exe"
      try {
        Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.8.10/python-3.8.10-amd64.exe' -OutFile $installer
        $signature = Get-AuthenticodeSignature -FilePath $installer
        if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
          throw 'Could not verify the Python Software Foundation signature.'
        }
        $installArgs = "/quiet InstallAllUsers=0 Include_launcher=0 Include_test=0 Include_doc=0 Include_tcltk=0 AssociateFiles=0 Shortcuts=0 PrependPath=0 TargetDir=`"$runtimeDir`""
        $install = Start-Process -FilePath $installer -ArgumentList $installArgs -Wait -PassThru -WindowStyle Hidden
        if ($install.ExitCode -ne 0) { throw "Python 3.8 setup failed with exit code $($install.ExitCode)." }
      } finally {
        Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue
      }
    }
  }
  & $pythonExe -m venv $venvDir
  if ($LASTEXITCODE -ne 0) { throw 'Could not create the ArtLine Python environment.' }
}

$pending = Join-Path $venvDir '.aira-installing'
Set-Content -LiteralPath $pending -Value 'Preparing'
& $venvPython -m pip install --no-cache-dir --only-binary=:all: 'torch==1.6.0+cpu' 'torchvision==0.7.0+cpu' -f 'https://download.pytorch.org/whl/torch_stable.html'
if ($LASTEXITCODE -ne 0) { throw 'Could not install the ArtLine PyTorch runtime.' }
& $venvPython -m pip install --no-cache-dir 'fastai==1.0.61' 'numpy==1.19.5' 'pandas==1.1.2' 'Pillow<10'
if ($LASTEXITCODE -ne 0) { throw 'Could not install FastAI for ArtLine.' }
& $venvPython -c 'from fastai.vision import load_learner; import torch'
if ($LASTEXITCODE -ne 0) { throw 'ArtLine runtime could not load.' }
Remove-Item -LiteralPath $pending -Force
if ($RuntimeOnly) { return }

New-Item -ItemType Directory -Force -Path $modelDir | Out-Null
if (-not (Test-Path $checkpoint)) {
  $checkpointPart = "$checkpoint.part"
  Write-Host 'Downloading ArtLine portrait weights (about 356 MB)…'
  & curl.exe -L --fail --retry 5 -o $checkpointPart 'https://www.dropbox.com/s/starqc9qd2e1lg1/ArtLine_650.pkl?dl=1'
  if ($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $checkpointPart).Hash -ne 'f4a323992ee59c8fed4af0b5ec23b0a008b45d57b0d4420b2e1ca2f76f351f9e') {
    throw 'ArtLine checkpoint download did not complete. Re-run this setup script to download it again.'
  }
  Move-Item -LiteralPath $checkpointPart -Destination $checkpoint -Force
}

Write-Host 'ArtLine is installed for RoboGenius. Restart Run-RoboGenius.ps1 to use it.'
