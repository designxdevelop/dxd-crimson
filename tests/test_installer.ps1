# On the GitHub Windows test machine only, before it tests the command-line installer.
$ErrorActionPreference = 'Stop'
if (!$env:GITHUB_ACTIONS) { throw 'This test changes the current user installation on an ephemeral runner.' }
function Invoke-CrimsonSetup([string]$File) {
  $run = Start-Process -FilePath $File -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru -WindowStyle Hidden
  if ($run.ExitCode) { throw "Installer failed ($($run.ExitCode))." }
}
$app = "$env:LOCALAPPDATA\Programs\Crimson"
$setup = (Resolve-Path .\Crimson-Windows-x86_64-Setup.exe).Path
Invoke-CrimsonSetup $setup
if (!(Test-Path -LiteralPath "$app\Crimson.exe")) { throw 'Missing desktop application.' }
& "$app\bin\crimson.exe" --version
if ($LASTEXITCODE) { throw 'The installed CLI failed.' }
& "$app\share\bridges\ffmpeg\ffmpeg.exe" -version
if ($LASTEXITCODE) { throw 'The bundled FFmpeg failed.' }
& "$app\share\bridges\speech\whisper-cli.exe" --help
if ($LASTEXITCODE) { throw 'The bundled listener failed.' }
Invoke-CrimsonSetup "$env:LOCALAPPDATA\Programs\Crimson Uninstall\unins000.exe"
if (Test-Path -LiteralPath "$app\Crimson.exe") { throw 'Uninstall left Crimson behind.' }
