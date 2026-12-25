$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.10+ is required.' }
}
$studioPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $studioPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Could not update pip.' }
& $studioPython -m pip install -r requirements-web.txt
if ($LASTEXITCODE -ne 0) { throw 'Could not install the interface dependencies.' }
& $studioPython -m pip install 'torch==2.11.0+cu128' 'torchvision==0.26.0+cu128' --index-url https://download.pytorch.org/whl/cu128
if ($LASTEXITCODE -ne 0) { throw 'Could not install CUDA PyTorch.' }
& $studioPython -m pip install -r requirements.txt -c requirements-lock.txt
if ($LASTEXITCODE -ne 0) { throw 'Could not install app dependencies.' }
& $studioPython -c "import torch; print('PyTorch:', torch.__version__, 'CUDA:', torch.cuda.is_available()); assert torch.cuda.is_available(), 'CUDA is not available'"
if ($LASTEXITCODE -ne 0) { throw 'CUDA check failed.' }
& $studioPython scripts/download_selector.py
if ($LASTEXITCODE -ne 0) { throw 'Could not download the local object selector. Retry scripts/download_selector.py.' }
Write-Host 'Ready. Double-click start.bat to open ImAIge Studio.' -ForegroundColor Green
