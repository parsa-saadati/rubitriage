$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $root '.venv/Scripts/python.exe'
foreach ($service in @('worker','api')) {
    $record = Join-Path $root ".local/$service.pid"
    if (!(Test-Path -LiteralPath $record)) { continue }
    $servicePid = [int](Get-Content -Raw -LiteralPath $record)
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$servicePid"
    if ($process) {
        if ($process.ExecutablePath -ne $python -or $process.CommandLine -notmatch "snaptriage[.]$service") {
            throw "The recorded PID for $service belongs to another process."
        }
        Get-CimInstance Win32_Process -Filter "ParentProcessId=$servicePid" |
            Where-Object CommandLine -eq $process.CommandLine |
            ForEach-Object { Stop-Process -Id $_.ProcessId }
        if (Get-Process -Id $servicePid -ErrorAction SilentlyContinue) { Stop-Process -Id $servicePid }
    }
    Remove-Item -LiteralPath $record
}
$data = Join-Path $root '.local/pgdata'
if (Test-Path -LiteralPath (Join-Path $data 'postmaster.pid')) {
    & pg_ctl stop -D $data -m fast -w
    if ($LASTEXITCODE) { throw 'PostgreSQL stop failed.' }
}
