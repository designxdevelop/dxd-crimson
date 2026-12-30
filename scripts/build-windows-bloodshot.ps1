# Build the same pinned Crimson film as the Linux and Mac packages. Use
# the private, replaceable libav DLLs from our media build; the renderer
# launches the normal standalone FFmpeg for the final H.264 encode.
[CmdletBinding()]
param([string]$Archive, [string]$DxcArchive, [string]$Downloads)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = (Resolve-Path "$PSScriptRoot\..").Path
$bridge = "$root\bridges\bloodshot"
$sdk = "$root\dist\film-sdk"
if (!(Test-Path -LiteralPath "$sdk\COPYING.LGPLv2.1")) {
    throw 'Run scripts/build-port-ffmpeg.sh under MSYS2 UCRT64 before compiling Film.'
}
$stage = Join-Path ([IO.Path]::GetTempPath()) ("cfilm-" + [guid]::NewGuid().ToString('N').Substring(0, 10))
$tree = "$stage\src"
$bin = "$tree\target\win\bin"
$work = "$stage\package"
New-Item -ItemType Directory -Path $work | Out-Null
$original = @{}
try {
    # The app and the renderer use different Blood compilers. Do not let
    # Crimson's C wrapper or store leak into Bloodshot or vice versa.
    foreach ($key in 'BLOOD_BIN','BLOOD_STD_STORE','BLOOD_CC','BLOOD_DB','BLOOD_CACHE_DIR','BLOOD_TOOLCHAIN','BLOODSHOT_TOOLCHAIN_REPO','PATH') {
        $original[$key] = [Environment]::GetEnvironmentVariable($key)
        if ($key -ne 'PATH') { [Environment]::SetEnvironmentVariable($key, $null) }
    }
    $env:BLOOD_CACHE_DIR = "$stage\cache"
    $env:BLOOD_TOOLCHAIN = 'local'
    $env:PATH = "$root\bridges\ffmpeg;$env:PATH"
    $sourceArgs = @()
    if ($Archive) { $sourceArgs = @('--archive', (Resolve-Path -LiteralPath $Archive).Path) }
    python -I "$PSScriptRoot\prepare-bloodshot.py" $tree @sourceArgs
    if ($LASTEXITCODE) { throw 'Preparing the pinned Bloodshot tree failed.' }

    # Upstream verifies the pinned compiler, wgpu, zlib and pkg sources and
    # creates short import libraries from the .def files in our FFmpeg SDK.
    if ($Downloads) {
        # Seed only the archive cache. The pinned upstream setup still verifies each hash.
        $cache = New-Item -ItemType Directory -Force -Path "$tree\target\win\downloads"
        Get-ChildItem -LiteralPath $Downloads -File |
            Where-Object Name -Match '^(blood-|wgpu-windows-|zlib-).+\.(zip|tar\.gz)$' |
            Copy-Item -Destination $cache.FullName
    }
    Push-Location $tree
    try {
        & "$tree\scripts\windows-setup.ps1" -FfmpegRoot $sdk
        & "$tree\scripts\bloodshot.cmd" build crimson_studio
        if ($LASTEXITCODE) { throw 'Building the native Crimson Film host failed.' }
    } finally { Pop-Location }
    Copy-Item -LiteralPath "$tree\target\crimson_studio.exe", "$bin\wgpu_native.dll" -Destination $work
    foreach ($name in 'avcodec','avformat','avutil','swscale') {
        $file = @(Get-ChildItem -LiteralPath $bin -Filter "$name-*.dll" -File)
        if ($file.Count -ne 1) { throw "Expected one $name DLL from the Film SDK." }
        Copy-Item -LiteralPath $file[0].FullName -Destination $work
    }

    # WGPU can use Vulkan or Direct3D 12. DXC is required for the latter's
    # compute tracer on machines without a developer SDK.
    if (!$DxcArchive) {
        $DxcArchive = "$stage\dxc.zip"
        Invoke-WebRequest 'https://github.com/microsoft/DirectXShaderCompiler/releases/download/v1.10.2611/dxc_2026_11_26.zip' -OutFile $DxcArchive -MaximumRetryCount 3
    }
    if ((Get-FileHash -LiteralPath $DxcArchive -Algorithm SHA256).Hash -ne 'c3a3a2ae487b80907671eb2b141749a875fe316f50de228d1bf20eb96374f113') {
        throw 'DirectX Shader Compiler archive did not match the expected SHA-256.'
    }
    Expand-Archive -LiteralPath $DxcArchive -DestinationPath "$stage\dxc"
    Copy-Item -LiteralPath "$stage\dxc\bin\x64\dxcompiler.dll", "$stage\dxc\bin\x64\dxil.dll" -Destination $work
    $notices = "$tree\NOTICE.txt", "$sdk\COPYING.LGPLv2.1", "$sdk\COPYING.winpthreads",
               "$stage\dxc\LICENCE-MIT.txt", "$stage\dxc\LICENSE-LLVM.txt", "$stage\dxc\LICENSE-MS.txt"
    $texts = foreach ($file in $notices) { [IO.File]::ReadAllText($file) }
    [IO.File]::WriteAllText("$work\NOTICE.txt", ($texts -join [Environment]::NewLine))

    # Check the actual isolated binary, not a copy on the build machine's PATH.
    $env:PATH = "$env:SystemRoot\System32"
    $params = & "$work\crimson_studio.exe" --params --json
    if ($LASTEXITCODE -or ($params -join '') -notmatch '"film"') { throw 'The Windows Film host failed its parameter check.' }
    Get-ChildItem -LiteralPath $bridge -Filter '*.dll' -File |
        Where-Object Name -Match '^(avcodec|avformat|avutil|swscale)-\d+\.dll$' | Remove-Item
    Copy-Item "$work\*" -Destination $bridge -Force
    Write-Host "Built $bridge\crimson_studio.exe"
} finally {
    foreach ($key in $original.Keys) { [Environment]::SetEnvironmentVariable($key, $original[$key]) }
    Remove-Item -LiteralPath $stage -Recurse -Force
}
