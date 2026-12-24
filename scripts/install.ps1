# Installs Crimson on Windows for the current user, or brings it up to date. Nothing needs an administrator.
#   irm https://github.com/designxdevelop/dxd-crimson/releases/latest/download/install.ps1 | iex
# CRIMSON_ARCHIVE=FILE takes that archive instead of the newest release. `install.ps1 -Uninstall` removes the app and
# leaves the videos and settings. It runs in the PowerShell 5.1 that Windows brings along.
param([switch]$Uninstall)

# The user's PATH as it is written, with its %NAMES%, once with this folder or without it.
function Set-CrimsonPath($folder, [bool]$there) {
  $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
  $old = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
  $parts = @($old.Split(';') | Where-Object { $_ -and $_.TrimEnd('\') -ne $folder })
  if ($there) { $parts += $folder }
  if (($parts -join ';') -ne $old) {
    $key.SetValue('Path', ($parts -join ';'), 'ExpandString')
    # Only this tells the programs that run already, so that the next console knows.
    [Environment]::SetEnvironmentVariable('CRIMSON_PATH_CHANGED', $null, 'User')
  }
  $key.Close()
}

function Install-Crimson([bool]$remove) {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'
  $from = 'https://github.com/designxdevelop/dxd-crimson/releases/latest/download'
  $name = 'Crimson-Windows-x86_64.zip'
  $programs = Join-Path $env:LOCALAPPDATA 'Programs'
  $app = Join-Path $programs 'Crimson'
  $link = Join-Path ([Environment]::GetFolderPath('Programs', 'Create')) 'Crimson.lnk'
  # New files wait here, and the old app goes here, so that there is always a whole one.
  $new = Join-Path $programs ".crimson-$PID"
  # Windows may let go of a folder in which a program runs, but lets nobody write to the program itself.
  function Move-Away {
    try {
      Get-ChildItem $app -Recurse -Filter *.exe | ForEach-Object { [IO.File]::Open($_.FullName, 'Open', 'ReadWrite', 'None').Close() }
      Move-Item $app "$new\old"
    } catch { throw 'it is still open, or an agent is using it. Close it, then run this again.' }
  }
  New-Item -ItemType Directory $new -Force | Out-Null
  try {
    if ($remove) {
      if (Test-Path $app) { Move-Away }
      if (Test-Path $link) { Remove-Item $link }
      Set-CrimsonPath "$app\bin" $false
      'Crimson is gone. Your videos and settings are still there.'
      return
    }

    $file = $env:CRIMSON_ARCHIVE
    if (!$file) {
      $file = "$new\$name"
      Write-Host 'Getting Crimson...'
      foreach ($part in $name, 'SHA256SUMS.txt') {
        curl.exe -fSL --proto '=https' --retry 2 --progress-bar -o "$new\$part" "$from/$part"
        if ($LASTEXITCODE) { throw 'the download failed.' }
      }
      $sum = Get-Content "$new\SHA256SUMS.txt" | Where-Object { $_ -match "^[0-9a-f]{64} [ *]$([regex]::Escape($name))$" }
      if (!$sum -or (Get-FileHash $file -Algorithm SHA256).Hash -ne $sum.Substring(0, 64)) { throw 'the download is damaged. Try again.' }
    }
    Expand-Archive -LiteralPath $file $new

    $version = & "$new\Crimson\bin\crimson.exe" --version
    # Windows ends a program at the first instruction that the processor does not know.
    if ($LASTEXITCODE -eq 0xC000001D -or $LASTEXITCODE -eq -1073741795) { throw 'this processor is too old: it has no AVX2.' }
    if ($LASTEXITCODE -or !$version) { throw "it does not run on this Windows ($LASTEXITCODE). It needs Windows 10 or newer." }

    if (Test-Path $app) { Move-Away }
    try { Move-Item "$new\Crimson" $app } catch {
      if (Test-Path "$new\old") { Move-Item "$new\old" $app }
      throw
    }
    Set-CrimsonPath "$app\bin" $true
    if (";$env:Path;" -notlike "*;$app\bin;*") { $env:Path += ";$app\bin" }
    $entry = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    $entry.TargetPath = "$app\Crimson.exe"
    # Not the app's own folder: what Crimson starts would hold on to it.
    $entry.WorkingDirectory = '%USERPROFILE%'
    $entry.Description = 'Make videos from words, footage, voice and music'
    $entry.Save()

    "Installed $version"
    'Open Crimson from the Start menu, or with: crimson'
    if (!(Get-Command ffmpeg -ErrorAction SilentlyContinue)) { 'It works with ffmpeg, which is not here yet. Get it with: winget install Gyan.FFmpeg' }
  } finally { Remove-Item -Recurse -Force $new -ErrorAction SilentlyContinue }
}

# At the end, so a download that breaks off runs nothing.
try { Install-Crimson $Uninstall } catch {
  Write-Host "Crimson: $($_.Exception.Message)" -ForegroundColor Red
  # `iex` runs in the user's own console, which has to stay.
  if ($PSCommandPath) { exit 1 }
}
