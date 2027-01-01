# Makes dist\Crimson-Windows-x86_64.zip from bin\crimson.exe, with everything Crimson brings along.
# scripts\install.ps1 puts it in its place.
# The package is unsigned. The windows-installer job of .github/workflows/build.yml signs its programs.
param([string]$StudioRoot, [string]$Downloads)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location "$PSScriptRoot\.."
$work = Join-Path ([IO.Path]::GetTempPath()) "crimson-package-$PID"
$app = "$work\Crimson"
New-Item -ItemType Directory "$app\bin", "$app\share\python", dist -Force | Out-Null

# A file from the web, but only the one that is meant.
function Get-Exactly($url, $sha256) {
  $file = Join-Path $work (Split-Path $url -Leaf)
  if ($Downloads) {
    $file = Join-Path $Downloads (Split-Path $url -Leaf)
  } else {
    Invoke-WebRequest $url -OutFile $file -MaximumRetryCount 4 -RetryIntervalSec 15
  }
  if ((Get-FileHash $file).Hash -ne $sha256) { throw "$url is not the file it was." }
  $file
}
function Invoke-Tool($program) {
  & $program @args
  if ($LASTEXITCODE) { throw "$(Split-Path $program -Leaf) failed." }
}
$studio = if ($StudioRoot) {
  (Resolve-Path -LiteralPath $StudioRoot).Path
} else {
  & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath
}
if (!$studio) { throw 'Specify -StudioRoot with the Visual C++ tools and redistributable.' }

try {
  $version = (Invoke-Tool bin\crimson.exe --version).Split(' ')[1]
  $build = (Invoke-Tool bin\crimson.exe --build).Trim()
  Copy-Item bin\crimson.exe "$app\bin"

  # Its icon, and what Explorer and the task manager say about it.
  $rcedit = Get-Exactly https://github.com/electron/rcedit/releases/download/v2.0.0/rcedit-x64.exe 3e7801db1a5edbec91b49a24a094aad776cb4515488ea5a4ca2289c400eade2a
  Invoke-Tool $rcedit "$app\bin\crimson.exe" --set-icon scripts\crimson.ico --set-file-version "$version.$build" --set-product-version "$version.$build" `
    --set-version-string ProductName Crimson --set-version-string FileDescription Crimson --set-version-string CompanyName 'Design X Develop LLC' `
    --set-version-string LegalCopyright 'Copyright (c) 2026 Design X Develop LLC. MIT License.' --set-version-string InternalName Crimson --set-version-string OriginalFilename Crimson.exe

  # The app is the same program with another mark in its header, for which Windows opens no console window.
  $bytes = [IO.File]::ReadAllBytes("$app\bin\crimson.exe")
  $mark = [BitConverter]::ToInt32($bytes, 0x3c) + 0x5c
  if ($bytes[$mark] -ne 3) { throw 'crimson.exe is not a console program.' }
  $bytes[$mark] = 2
  [IO.File]::WriteAllBytes("$app\Crimson.exe", $bytes)

  # Microsoft's runtime for C programs, which not every Windows has. Each program looks for it in its own folder.
  $runtime = Get-ChildItem "$studio\VC\Redist\MSVC\*\x64\Microsoft.VC*.CRT\vcruntime140*.dll" | Where-Object Name -in vcruntime140.dll, vcruntime140_1.dll
  foreach ($dll in $runtime) { Copy-Item $dll "$app\bin"; Copy-Item $dll $app }
  # Everything else the program asks for has to be a part of Windows.
  $dumpbin = Get-ChildItem "$studio\VC\Tools\MSVC\*\bin\Hostx64\x64\dumpbin.exe" | Select-Object -Last 1
  $needs = Invoke-Tool $dumpbin.FullName /nologo /dependents "$app\Crimson.exe" | Select-String '^\s+(\S+\.dll)$' | ForEach-Object { $_.Matches[0].Groups[1].Value }
  $windows = 'advapi32 bcrypt comctl32 comdlg32 credui crypt32 d3d11 d3d12 dcomp dwmapi dwrite dxgi gdi32 imm32 kernel32 mfplat mmdevapi ntdll ole32 oleaut32 propsys shell32 shlwapi user32 userenv version winmm ws2_32'.Split(' ')
  $missing = $needs | Where-Object { $_ -notlike 'api-ms-win-*' -and [IO.Path]::GetFileNameWithoutExtension($_) -notin $windows -and !(Test-Path "$app\bin\$_") }
  if ($missing -or !$needs) { throw "The package lacks: $missing" }

  foreach ($file in 'ffmpeg\ffmpeg.exe', 'ffmpeg\ffprobe.exe', 'ffmpeg\COPYING.txt', 'speech\whisper-cli.exe', 'speech\whisper-LICENSE.txt',
                    'bloodshot\crimson_studio.exe', 'bloodshot\NOTICE.txt', 'bloodshot\wgpu_native.dll', 'bloodshot\dxcompiler.dll', 'bloodshot\dxil.dll') {
    if (!(Test-Path -LiteralPath "bridges\$file")) { throw "Build $file before packaging." }
  }
  Copy-Item -Recurse opencode.json, bridges, assets, fonts, .opencode, skills "$app\share"
  $film = "$app\share\bridges\bloodshot"
  foreach ($dll in $runtime) { Copy-Item $dll $film }
  foreach ($name in 'avcodec','avformat','avutil','swscale') {
    if (@(Get-ChildItem -LiteralPath $film -Filter "$name-*.dll" -File).Count -ne 1) { throw "Missing or ambiguous Film library: $name" }
  }
  New-Item -ItemType Directory "$app\share\scripts", "$app\share\examples\custom-film" -Force | Out-Null
  Copy-Item scripts\crimson-film-code.py, scripts\portable-bloodshot-pose.blood, scripts\portable-bloodshot-canvas.h "$app\share\scripts"
  Copy-Item examples\custom-film\scene.blood "$app\share\examples\custom-film"
  Copy-Item LICENSE "$app\share\LICENSE.txt"
  Copy-Item THIRD-PARTY-NOTICES.txt "$app\share"
  Copy-Item src\bloodsynth\NOTICE.md "$app\share\Bloodsynth-NOTICE.md"
  Copy-Item src\blood_sound\NOTICE.md "$app\share\Blood-Sound-NOTICE.md"
  Set-Content "$app\share\VERSION" $version
  Set-Content "$app\share\BUILD" $build
  Get-ChildItem $app -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse
  # Python for the bridges. Windows has none of its own.
  Expand-Archive (Get-Exactly https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip 52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964) "$app\share\python"

  $zip = "$pwd\dist\Crimson-Windows-x86_64.zip"
  Remove-Item $zip -ErrorAction SilentlyContinue
  Compress-Archive $app $zip
  Get-Item $zip
} finally { Remove-Item -Recurse -Force $work }
