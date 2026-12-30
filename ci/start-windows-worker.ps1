# Run from the trusted tools folder, never from an unchecked source ZIP.
#requires -Version 7.4
param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9-]*$')][string]$ReturnTo
)
$ErrorActionPreference = 'Stop'
$job = Join-Path ([IO.Path]::GetTempPath()) ("cw-" + [Guid]::NewGuid().ToString("N").Substring(0, 10))
New-Item -ItemType Directory -Path $job | Out-Null
try {
    # Verify the private copy. The expected hash comes from the release Mac's own console.
    $copy = Join-Path $job 'source.zip'
    Copy-Item -LiteralPath $Archive -Destination $copy
    if ((Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash -ne $Sha256) {
        throw 'Source archive mismatch. Compare with the digest from the release Mac.'
    }
    $src = Join-Path $job 'src'
    Expand-Archive -LiteralPath $copy -DestinationPath $src
    & {
        . "$PSScriptRoot\Enter-CrimsonBuild.ps1"
        Push-Location -LiteralPath $src
        try {
            & python -X utf8 ci/local_windows.py --return-to $ReturnTo
            if ($LASTEXITCODE) { throw "The Windows worker failed ($LASTEXITCODE)." }
        } finally { Pop-Location }
    }
} finally {
    Remove-Item -LiteralPath $job -Recurse -Force
}
