$ErrorActionPreference = "Stop"
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$dest = Join-Path $env:LOCALAPPDATA "Kitchen"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
& robocopy $src $dest /E /NFL /NDL /NJH /NJS /XD __pycache__ .venv venv logs dist /XF *.db app.log test_config.json
if ($LASTEXITCODE -ge 8) { throw "Copy failed: $LASTEXITCODE" }
py -3 -m pip install -r (Join-Path $dest "requirements.txt")
$py = (Get-Command py -ErrorAction Stop).Source
$desktop = [Environment]::GetFolderPath("Desktop")
$lnk = Join-Path $desktop "Kitchen.lnk"
$shell = New-Object -ComObject WScript.Shell
$sc = $shell.CreateShortcut($lnk)
$sc.TargetPath = $py
$sc.Arguments = "-3 `"$dest\app.py`""
$sc.WorkingDirectory = $dest
$sc.Description = "Recipe book"
$sc.Save()
Write-Host "Installed: $dest"
Write-Host "Shortcut: $lnk"
