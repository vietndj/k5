# K5 toolkit for Claude - Windows installer (ASCII only on purpose: PowerShell 5.1 garbles other text).
# No administrator rights, no winget, no account. Everything lives in %USERPROFILE%\.k5_studio
# and the skills in %USERPROFILE%\.claude\skills\k5-*. Uninstall: .k5_studio\k5.cmd go-bo
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "K5 install stopped at: $what (exit $LASTEXITCODE). Run the same command again." } }
$K5 = if ($env:K5_STUDIO_HOME) { $env:K5_STUDIO_HOME } else { Join-Path $env:USERPROFILE '.k5_studio' }
$src = if ($env:K5_NGUON) { $env:K5_NGUON } else { 'https://codeload.github.com/vietndj/k5/zip/refs/heads/main' }
New-Item -ItemType Directory -Force -Path "$K5\bin" | Out-Null
Write-Host '[1/4] Downloading K5 toolkit...'
$new = "$K5\goi_moi"
if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Recurse -Force }
New-Item -ItemType Directory -Force -Path $new | Out-Null
if (Test-Path -LiteralPath $src) { Get-ChildItem -LiteralPath $src -Force | Where-Object { $_.Name -ne '.git' } | Copy-Item -Destination $new -Recurse -Force }
else {
  $zip = "$K5\goi.zip"
  Invoke-WebRequest -UseBasicParsing -Uri $src -OutFile $zip
  Expand-Archive -LiteralPath $zip -DestinationPath "$K5\goi_giai_nen" -Force
  $inner = Get-ChildItem -LiteralPath "$K5\goi_giai_nen" -Directory | Select-Object -First 1
  Copy-Item -Path (Join-Path $inner.FullName '*') -Destination $new -Recurse -Force
  Remove-Item -LiteralPath $zip -Force
  Remove-Item -LiteralPath "$K5\goi_giai_nen" -Recurse -Force
}
if (-not (Test-Path -LiteralPath "$new\may\cai.py")) { throw 'Package incomplete. Run the same command again.' }
if (Test-Path -LiteralPath "$K5\goi") { Remove-Item -LiteralPath "$K5\goi" -Recurse -Force }
Move-Item -LiteralPath $new -Destination "$K5\goi"
Write-Host '[2/4] Preparing a private Python...'
$env:UV_CACHE_DIR = "$K5\uv_cache"; $env:UV_PYTHON_INSTALL_DIR = "$K5\python"; $env:UV_LINK_MODE = 'copy'
$uv = "$K5\bin\uv.exe"
if (-not (Test-Path -LiteralPath $uv)) {
  $arch = 'x86_64'  # also runs on Windows ARM through emulation
  $uz = "$K5\uv.zip"
  Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/astral-sh/uv/releases/latest/download/uv-$arch-pc-windows-msvc.zip" -OutFile $uz
  Expand-Archive -LiteralPath $uz -DestinationPath "$K5\bin" -Force
  Remove-Item -LiteralPath $uz -Force
}
$py = "$K5\venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $py)) { & $uv venv -q --python 3.12 --python-preference only-managed "$K5\venv"; Check 'python' }
Write-Host '[3/4] Installing video libraries (first time: 3-8 minutes)...'
& $uv pip install -q --upgrade --only-binary :all: --python $py -r "$K5\goi\requirements.txt"; Check 'libraries'
Remove-Item -LiteralPath "$K5\uv_cache" -Recurse -Force -ErrorAction SilentlyContinue
Write-Host '[4/4] Adding skills to Claude and self-test...'
$env:PYTHONUTF8 = '1'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
& $py "$K5\goi\may\cai.py"; Check 'self-test'
