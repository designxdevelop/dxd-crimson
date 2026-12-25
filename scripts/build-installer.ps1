# Compile the same archive used by the updater. For a release, its programs are signed first.
param([string]$Archive = "$PSScriptRoot\..\dist\Crimson-Windows-x86_64.zip")
$ErrorActionPreference = 'Stop'
$compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source
if (!$compiler) { $compiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
if (!(Test-Path -LiteralPath $compiler)) { throw 'Install Inno Setup 6 to build the Windows installer.' }
$dir = (Get-Item -LiteralPath $Archive).Directory.FullName
$stage = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) "crimson-installer-$PID")
try {
  Expand-Archive -LiteralPath $Archive -DestinationPath $stage.FullName
  $version = Get-Content -LiteralPath "$stage\Crimson\share\VERSION" -TotalCount 1
  if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'The archive has no valid version.' }
  & $compiler /Qp "/DStage=$stage" "/DVersion=$version" "/O$dir" "$PSScriptRoot\Crimson.iss"
  if ($LASTEXITCODE) { throw "Inno Setup failed ($LASTEXITCODE)." }
} finally {
  if ($stage.Parent.FullName -eq [IO.Path]::GetTempPath().TrimEnd('\') -and $stage.Name -eq "crimson-installer-$PID") {
    Remove-Item -Recurse -Force -LiteralPath $stage.FullName
  }
}
