$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$version = python -c "from wolf_update import VERSION; print(VERSION)"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$compiler = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Inno Setup 6\ISCC.exe'
if (-not (Test-Path -LiteralPath $compiler)) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $compiler = $cmd.Source }
    else { throw 'Inno Setup 6 compiler not installed' }
}
$argsList = @("/DAppVersion=$version")
foreach ($language in @('Slovak','Czech')) {
    if (Test-Path (Join-Path (Split-Path $compiler) "Languages\$language.isl")) {
        $argsList += "/DWith$language"
    }
}
& $compiler @argsList installer.iss
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$setup = Join-Path $PSScriptRoot "release\v$version\WOLF-PC-Cleaner-Setup.exe"
if (-not (Test-Path -LiteralPath $setup)) { throw 'Setup missing' }
Get-FileHash -LiteralPath $setup -Algorithm SHA256
