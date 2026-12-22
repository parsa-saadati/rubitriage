# Dot-source from PowerShell to set DATABASE_URL in the current terminal.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$localDir = Join-Path $projectRoot '.local'
$dataDir = Join-Path $localDir 'pgdata'
$passwordFile = Join-Path $localDir 'pg.password'
[void](New-Item -ItemType Directory -Path $localDir -Force)
if (!(Test-Path $passwordFile)) {
    if (Test-Path (Join-Path $dataDir 'PG_VERSION')) { throw 'Local PostgreSQL password file is missing.' }
    [IO.File]::WriteAllText($passwordFile, [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))
}
if (!(Test-Path (Join-Path $dataDir 'PG_VERSION'))) {
    & initdb -D $dataDir -U snaptriage --encoding=UTF8 --locale=C --auth=scram-sha-256 "--pwfile=$passwordFile"
    if ($LASTEXITCODE) { throw 'initdb failed' }
}
& pg_ctl status -D $dataDir *> $null
if ($LASTEXITCODE -ne 0) {
    & pg_ctl start -D $dataDir -l (Join-Path $localDir 'postgres.log') -o '-h 127.0.0.1 -p 54842' -w
    if ($LASTEXITCODE) { throw 'PostgreSQL startup failed. See .local/postgres.log.' }
}
$localPassword = [IO.File]::ReadAllText($passwordFile).Trim()
$env:DATABASE_URL = "postgresql://snaptriage:${localPassword}@127.0.0.1:54842/postgres"
Remove-Variable localPassword
