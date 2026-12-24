# FreeType and HarfBuzz for a Windows build of Crimson, put into native/port/windows by vcpkg. They go into the
# program itself, but share the C runtime DLL with it, as Blood links its programs.
$ErrorActionPreference = 'Stop'
$kind = 'x64-windows-static-md-release'
$vcpkg = if ($env:VCPKG_INSTALLATION_ROOT) { $env:VCPKG_INSTALLATION_ROOT } else { $env:VCPKG_ROOT }
if (!$vcpkg) { throw 'Install vcpkg and set VCPKG_ROOT to its folder.' }
& "$vcpkg\vcpkg.exe" install --classic "freetype[core]:$kind" "harfbuzz[core,freetype]:$kind"
if ($LASTEXITCODE) { throw 'vcpkg did not build the libraries.' }
$to = "$PSScriptRoot\..\native\port\windows"
Remove-Item -Recurse -Force $to -ErrorAction SilentlyContinue
New-Item -ItemType Directory $to | Out-Null
foreach ($part in 'include', 'lib') { Copy-Item -Recurse "$vcpkg\installed\$kind\$part" $to }
Get-ChildItem "$to\lib", "$to\include"
