$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $projectRoot 'app_data\runtimes'
$comfyRoot = Join-Path $runtimeRoot 'ComfyUI'
$fluxEnvironment = Join-Path $runtimeRoot 'flux-env'
$studioPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$fluxPython = Join-Path $fluxEnvironment 'Scripts\python.exe'
$testedCommit = '7f09d3fa4a783868fe39d4d63cf4f815e58abecd'
New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null
if (!(Test-Path -LiteralPath $comfyRoot)) {
    & git clone --depth 1 https://github.com/Comfy-Org/ComfyUI.git $comfyRoot
    if ($LASTEXITCODE) { throw 'Could not download the official ComfyUI inference runtime.' }
}
$currentCommit = & git -C $comfyRoot rev-parse HEAD
if ($currentCommit -ne $testedCommit) {
    & git -C $comfyRoot fetch --depth 1 origin $testedCommit
    if ($LASTEXITCODE) { throw 'Could not download the tested ComfyUI version.' }
    & git -C $comfyRoot checkout $testedCommit
    if ($LASTEXITCODE) { throw 'Could not select the tested ComfyUI version.' }
}
if (!(Test-Path -LiteralPath $fluxPython)) {
    & $studioPython -m venv $fluxEnvironment
    if ($LASTEXITCODE) { throw 'Could not create the isolated FLUX environment.' }
}
# Share the tested CUDA wheels without upgrading the MOSS/Qwen environment.
$sharedPackages = Join-Path $projectRoot '.venv\Lib\site-packages'
Set-Content -LiteralPath (Join-Path $fluxEnvironment 'Lib\site-packages\imaige-shared.pth') -Value $sharedPackages -Encoding utf8
$cudaVersion = & $fluxPython -c "import torch; print(torch.version.cuda or '0')"
if ($LASTEXITCODE -or [version]$cudaVersion -lt [version]'13.0') {
    # Install only inside this environment; never replace the main studio wheels.
    & $studioPython (Join-Path $PSScriptRoot 'download_flux_runtime.py')
    if ($LASTEXITCODE) { throw 'Could not download the FLUX CUDA 13 wheels.' }
    $wheels = Get-ChildItem -LiteralPath (Join-Path $runtimeRoot 'wheels') -Filter '*.whl' | ForEach-Object { $_.FullName }
    & $fluxPython -m pip install --no-deps --ignore-installed @wheels
    if ($LASTEXITCODE) { throw 'Could not install the FLUX CUDA 13 runtime.' }
}
$requirements = Get-Content (Join-Path $comfyRoot 'requirements.txt') | Where-Object {
    $_ -notmatch '^comfyui-(frontend-package|workflow-templates|embedded-docs)' -and $_ -notmatch '^PyOpenGL|^comfy-angle'
}
$coreRequirements = Join-Path $runtimeRoot 'flux-core-requirements.txt'
$requirements | Set-Content -LiteralPath $coreRequirements
& $fluxPython -m pip install -r $coreRequirements -c (Join-Path $projectRoot 'requirements-flux-lock.txt')
if ($LASTEXITCODE) { throw 'FLUX dependency installation failed.' }
& $fluxPython (Join-Path $PSScriptRoot 'check_flux_runtime.py')
if ($LASTEXITCODE) { throw 'FLUX runtime verification failed.' }
Write-Output 'FLUX runtime ready. Refresh Models in ImAIg3.'
