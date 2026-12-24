# Makes dist\Crimson-Windows-x86_64.zip from bin\crimson.exe, with everything Crimson brings along.
# scripts\install.ps1 puts it in its place.
#   CRIMSON_CERTIFICATE           a certificate for signing: a .pfx file, or that file as Base64
#   CRIMSON_CERTIFICATE_PASSWORD  its password
# Without a certificate nothing is signed, and Windows warns about a program it does not know.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-Location "$PSScriptRoot\.."
$work = Join-Path ([IO.Path]::GetTempPath()) "crimson-package-$PID"
$app = "$work\Crimson"
New-Item -ItemType Directory "$app\bin", "$app\share\python", dist -Force | Out-Null

# A file from the web, but only the one that is meant.
function Get-Exactly($url, $sha256) {
  $file = Join-Path $work (Split-Path $url -Leaf)
  Invoke-WebRequest $url -OutFile $file -MaximumRetryCount 4 -RetryIntervalSec 15
  if ((Get-FileHash $file).Hash -ne $sha256) { throw "$url is not the file it was." }
  $file
}
function Invoke-Tool($program) {
  & $program @args
  if ($LASTEXITCODE) { throw "$(Split-Path $program -Leaf) failed." }
}
$studio = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -property installationPath

try {
  $version = (Invoke-Tool bin\crimson.exe --version).Split(' ')[1]
  Copy-Item bin\crimson.exe "$app\bin"

  # Its icon, and what Explorer and the task manager say about it.
  $rcedit = Get-Exactly https://github.com/electron/rcedit/releases/download/v2.0.0/rcedit-x64.exe 3e7801db1a5edbec91b49a24a094aad776cb4515488ea5a4ca2289c400eade2a
  Invoke-Tool $rcedit "$app\bin\crimson.exe" --set-icon scripts\crimson.ico --set-file-version $version --set-product-version $version `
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

  Copy-Item -Recurse opencode.json, bridges, web, fonts, .opencode "$app\share"
  Copy-Item LICENSE "$app\share\LICENSE.txt"
  Copy-Item THIRD-PARTY-NOTICES.txt "$app\share"
  Set-Content "$app\share\VERSION" $version
  Get-ChildItem $app -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse
  # Python for the bridges. Windows has none of its own.
  Expand-Archive (Get-Exactly https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip 52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964) "$app\share\python"

  if ($env:CRIMSON_CERTIFICATE) {
    $pfx = $env:CRIMSON_CERTIFICATE
    if (!(Test-Path $pfx -ErrorAction SilentlyContinue)) {
      $pfx = "$work\certificate.pfx"
      [IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:CRIMSON_CERTIFICATE))
    }
    $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" | Select-Object -Last 1
    Invoke-Tool $signtool.FullName sign /q /fd SHA256 /td SHA256 /tr http://timestamp.digicert.com /d Crimson /f $pfx /p "$env:CRIMSON_CERTIFICATE_PASSWORD" "$app\Crimson.exe" "$app\bin\crimson.exe"
  }

  $zip = "$pwd\dist\Crimson-Windows-x86_64.zip"
  Remove-Item $zip -ErrorAction SilentlyContinue
  Compress-Archive $app $zip
  Get-Item $zip
} finally { Remove-Item -Recurse -Force $work }
