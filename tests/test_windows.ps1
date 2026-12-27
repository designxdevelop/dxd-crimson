# Installs a package from scripts\package-windows.ps1 for somebody whose folders have a space and an umlaut, makes a small
# video with it and opens the window. For a computer that may be changed, such as one of GitHub's:
#   tests\test_windows.ps1 Crimson-Windows-x86_64.zip [folder for the results]
param([Parameter(Mandatory)][string]$Archive, [string]$Out = 'out')
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$archivePath = (Resolve-Path $Archive).Path
$results = (New-Item -ItemType Directory $Out -Force).FullName
$install = (Resolve-Path "$PSScriptRoot\..\scripts\install.ps1").Path
function Assert($what, $so) { if ($so) { "ok    $what" } else { "not so: $what"; $script:wrong = $true } }
# Windows PowerShell 5.1, as people have it.
function Start-Install { $said = powershell.exe -NoProfile -ExecutionPolicy Bypass -File $install @args 2>&1 | Out-String; $said | Out-Host; $script:code = $LASTEXITCODE; $script:said = $said }
function Save-Screen($name) {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $img = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($img).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
  $img.Save("$results\$name.png")
}
function Wait-Window($seconds) {
  foreach ($i in 1..($seconds * 4)) {
    $it = Get-Process Crimson -ErrorAction SilentlyContinue | Where-Object MainWindowHandle -ne 0
    if ($it) { return $it }
    Start-Sleep -Milliseconds 250
  }
}

$person = "C:\Users Test\Jörg"
Remove-Item -Recurse -Force $person -ErrorAction SilentlyContinue
$env:USERPROFILE = $person
$env:LOCALAPPDATA = "$person\AppData\Local"
$env:APPDATA = "$person\AppData\Roaming"
$env:TEMP = $env:TMP = "$person\AppData\Local\Temp"
New-Item -ItemType Directory $env:TEMP, $env:APPDATA -Force | Out-Null
$python = (Get-Command python.exe).Source
# Nothing else that the computer happens to have.
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
$app = "$env:LOCALAPPDATA\Programs\Crimson"
$link = "$([Environment]::GetFolderPath('Programs', 'Create'))\Crimson.lnk"
$key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
$key.SetValue('Path', '%USERPROFILE%\own;C:\other\', 'ExpandString')
function Get-UserPath { $key.GetValue('Path', '', 'DoNotExpandEnvironmentNames') }

$env:CRIMSON_ARCHIVE = $archivePath
Start-Install
Assert 'it installs' ($code -eq 0 -and $said -match 'Installed crimson \d')
Assert 'the PATH has its folder, and the rest as it was' ((Get-UserPath) -eq "%USERPROFILE%\own;C:\other\;$app\bin")
Assert 'the portable skill is installed' (Test-Path "$env:USERPROFILE\.agents\skills\crimson\SKILL.md")
Start-Install
Assert 'a second time brings it up to date' ($code -eq 0 -and (Get-UserPath) -eq "%USERPROFILE%\own;C:\other\;$app\bin")
Assert 'nothing is left over' (!(Get-ChildItem "$env:LOCALAPPDATA\Programs" -Force | Where-Object Name -ne Crimson))
Assert 'the Start menu has it' (Test-Path $link)
$info = (Get-Item "$app\Crimson.exe").VersionInfo
Assert 'the program says who it is' ($info.ProductName -eq 'Crimson' -and $info.FileVersion -like "$(Get-Content "$app\share\VERSION")*")
Get-AuthenticodeSignature "$app\Crimson.exe", "$app\bin\crimson.exe" | Format-Table Status, StatusMessage, SignerCertificate | Out-String

$env:Path += ";$app\bin;$app\share\bridges\ffmpeg"
Set-Location $person
crimson --version
crimson doctor
& $python -X utf8 "$PSScriptRoot\..\ci\creative.py" "$app\bin\crimson.exe" $results
if ($LASTEXITCODE) { throw 'Setup or filming a website failed' }
crimson app --headless-render "$results\home.png"
Assert 'the window is drawn without a screen' ((Get-Item "$results\home.png").Length -gt 20000)
crimson init 'Windows Reel' --id windows-reel --brief Test --aspect 16:9 --fps 30
crimson render windows-reel
$video = Get-ChildItem $person -Recurse -Filter *.mp4 | Where-Object FullName -match 'windows-reel\\exports' | Select-Object -First 1
Copy-Item $video.FullName "$results\reel.mp4"
$said = ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames,color_transfer -of csv=p=0 "$results\reel.mp4"
$said
Assert 'it makes a video' ("$said" -match 'h264,1920,1080')
ffmpeg -v error -y -ss 1 -i "$results\reel.mp4" -frames:v 1 "$results\frame.png"

# The app itself, as people start it.
Start-Process $link
$window = Wait-Window 30
Assert 'the Start menu opens the window' ($window -and $window.Path -eq "$app\Crimson.exe")
Start-Sleep 5
Save-Screen window
Assert 'it stays open' (!$window.HasExited)
Start-Install
Assert 'an open app is not replaced' ($code -ne 0 -and $said -match 'still open' -and (Test-Path "$app\bin\crimson.exe"))
Stop-Process $window; $window.WaitForExit()
# From a console the command opens the app and ends.
crimson app
Assert 'the command ends well' ($LASTEXITCODE -eq 0)
$window = Wait-Window 30
Assert 'the command opens the app' ($window -and $window.Path -eq "$app\Crimson.exe")
Stop-Process $window; $window.WaitForExit()

# Opening Home migrates older project folders into .crimson packages and keeps their exports.
$video = Get-ChildItem $person -Recurse -Filter 'windows-reel-master.mp4' | Select-Object -First 1
Assert 'opening the app keeps the video' ($video -and (Test-Path -LiteralPath $video.FullName))
Start-Install -Uninstall
Assert 'it can be removed' ($code -eq 0 -and !(Test-Path $app) -and !(Test-Path $link) -and (Get-UserPath) -eq '%USERPROFILE%\own;C:\other\')
Assert 'and leaves the videos' (Test-Path -LiteralPath $video.FullName)
if ($wrong) { exit 1 }
