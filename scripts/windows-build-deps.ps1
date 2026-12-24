# FreeType and HarfBuzz for a Windows build of Crimson, put into native/port/windows by vcpkg. They go into the
# program itself, but share the C runtime DLL with it, as Blood links its programs.
$ErrorActionPreference = 'Stop'
$kind = 'x64-windows-static-md-release'
$vcpkg = if ($env:VCPKG_INSTALLATION_ROOT) { $env:VCPKG_INSTALLATION_ROOT } else { $env:VCPKG_ROOT }
if (!$vcpkg) { throw 'Install vcpkg and set VCPKG_ROOT to its folder.' }
& "$vcpkg\vcpkg.exe" install --classic "freetype[core]:$kind" "harfbuzz[core,freetype]:$kind"
if ($LASTEXITCODE) { throw 'vcpkg did not build the libraries.' }
$to = "$PSScriptRoot\..\native\port\windows"
New-Item -ItemType Directory -Force "$to\include", "$to\lib" | Out-Null
foreach ($name in 'freetype2', 'harfbuzz') { Copy-Item -Recurse -Force "$vcpkg\installed\$kind\include\$name" "$to\include" }
Copy-Item "$vcpkg\installed\$kind\include\ft2build.h" "$to\include" -ErrorAction SilentlyContinue
foreach ($name in 'freetype', 'harfbuzz') { Copy-Item -Force "$vcpkg\installed\$kind\lib\$name.lib" "$to\lib" }
Get-ChildItem -Recurse "$to\lib"
