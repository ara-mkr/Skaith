# Install the finished package and use it like a person would: open it, close it, uninstall it.
# Run from the repository root: pwsh desktop/windows/test.ps1
$ErrorActionPreference = 'Stop'
$out = New-Item -ItemType Directory -Force desktop/build/windows-test
$records = Join-Path $out.FullName 'records'
$env:HELIX_HOME = $records

function Run($file, $arguments, $seconds, $what) {
  $p = Start-Process $file -ArgumentList $arguments -PassThru
  $null = $p.Handle  # without this the exit code is lost
  if (-not $p.WaitForExit($seconds * 1000)) { $p.Kill($true); Fail "$what did not finish" }
  if ($p.ExitCode -ne 0) { Fail "$what ended with code $($p.ExitCode)" }
  Write-Host "ok: $what"
}

function Fail($why) {
  if (Test-Path "$records/helix.log") { Get-Content "$records/helix.log" -Tail 60 }
  Write-Host "::error::$why"
  exit 1
}

function Photograph($name) {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $area = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $image = [System.Drawing.Bitmap]::new($area.Width, $area.Height)
  [System.Drawing.Graphics]::FromImage($image).CopyFromScreen(0, 0, 0, 0, $image.Size)
  $image.Save((Join-Path $out.FullName $name))
}

$setup = (Get-Item desktop/dist/Skaith-windows-*-setup.exe).FullName
Run $setup @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') 180 'install'
$app = "$env:LOCALAPPDATA\Programs\Skaith\Skaith.exe"
if (-not (Test-Path $app)) { Fail 'the app is not where it should be' }
if (-not (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Skaith.lnk")) { Fail 'no Start menu entry' }

Run $app '--self-test' 120 'self-test'
Run $app '--window-test' 120 'window and notification'

# Now as a person: open it, look at it, close it with the X.
$p = Start-Process $app -PassThru
$null = $p.Handle
for ($i = 0; $i -lt 60 -and -not $p.MainWindowHandle; $i++) { Start-Sleep 1; $p.Refresh() }
if (-not $p.MainWindowHandle) { Fail 'no window appeared' }
Start-Sleep 12
Photograph 'window.png'
$null = $p.CloseMainWindow()
if (-not $p.WaitForExit(30000)) { Fail 'the app kept running after its window was closed' }
if ($p.ExitCode -ne 0) { Fail "closing ended with code $($p.ExitCode)" }
Write-Host 'ok: opened and closed'

$before = (Get-ChildItem $records -Recurse -File).Count
Run "$env:LOCALAPPDATA\Programs\Skaith\unins000.exe" @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') 120 'uninstall'
for ($i = 0; $i -lt 20 -and (Test-Path $app); $i++) { Start-Sleep 1 }
if (Test-Path $app) { Fail 'uninstalling left the app behind' }
if ((Get-ChildItem $records -Recurse -File).Count -lt $before) { Fail 'uninstalling removed records' }
Write-Host 'ok: uninstalled, records kept'
