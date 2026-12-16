# CI: simulate a fresh learner account whose folder has Vietnamese letters and a space. ASCII only.
$ErrorActionPreference = 'Stop'
$n = 'Nguy' + [char]0x1EC5 + 'n Th' + [char]0x1EED
$h = Join-Path $env:RUNNER_TEMP $n
New-Item -ItemType Directory -Force -Path $h | Out-Null
$repo = (Get-Location).Path
$env:USERPROFILE = $h; $env:HOME = $h; $env:K5_NGUON = $repo
$env:PATH = "$env:SystemRoot\system32;$env:SystemRoot;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
Get-Content -Raw "$repo\cai.ps1" | Invoke-Expression
if ($LASTEXITCODE -ne 0) { exit 1 }
$env:K5_STUDIO_HOME = "$h\.k5_studio"
$ErrorActionPreference = 'Continue'
& "$h\.k5_studio\k5.cmd" kho; if ($LASTEXITCODE -ne 0) { exit 2 }
& 'C:\Program Files\Git\bin\bash.exe' -c '"$(cygpath -u "$K5_STUDIO_HOME")/k5" ho-so nghe=banh'; if ($LASTEXITCODE -ne 0) { exit 3 }
& "$h\.k5_studio\venv\Scripts\python.exe" "$repo\thu\thu_may.py"; if ($LASTEXITCODE -ne 0) { exit 4 }
& "$h\.k5_studio\k5.cmd" nhap "https://www.youtube.com/watch?v=jNQXAC9IVRw"
Get-ChildItem "$h\.claude\skills" | ForEach-Object { $_.Name }
exit 0
