#!/usr/bin/env pwsh
$script = Join-Path $PSScriptRoot 'wiki.py'
$python3 = Get-Command python3 -ErrorAction SilentlyContinue
if ($python3) {
    & $python3.Source $script @args
    exit $LASTEXITCODE
}
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) {
    & $py.Source -3 $script @args
    exit $LASTEXITCODE
}
$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) {
    & $python.Source $script @args
    exit $LASTEXITCODE
}
[Console]::Error.WriteLine('Python 3 was not found (tried python3, py -3, python).')
exit 1
