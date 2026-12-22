# Start an isolated local demo using the installed PostgreSQL tools.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $root
try {
    $python = Join-Path $root '.venv/Scripts/python.exe'
    if (!(Test-Path -LiteralPath $python)) { throw 'Create the Python environment first. See README.md.' }
    if (!(Test-Path 'web/dist/index.html')) { throw 'Build the UI with npm --prefix web run build first.' }
    . ./scripts/local-postgres.ps1
    $env:DEMO_MODE = 'true'
    $env:RUBI_RATE_STORE = 'postgres'
    $env:SNAPTRIAGE_ENCODER = Join-Path $root '.local/encoder'
    & $python scripts/fetch_encoder.py $env:SNAPTRIAGE_ENCODER
    if ($LASTEXITCODE) { throw 'Could not verify the search encoder.' }
    $env:RUBI_TESSDATA = Join-Path $root '.local/tessdata'
    & $python scripts/fetch_encoder.py $env:RUBI_TESSDATA --ocr
    if ($LASTEXITCODE) { throw 'Could not verify the OCR language files.' }
    & $python -m snaptriage.bootstrap
    if ($LASTEXITCODE) { throw 'Database initialization failed.' }

    . ./scripts/demo-accounts.ps1

    foreach ($dbService in @('api','worker')) {
        $secretFile = Join-Path $root ".local/access/$dbService.password"
        if (!(Test-Path -LiteralPath $secretFile)) {
            [IO.File]::WriteAllText($secretFile, [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))
        }
        [Environment]::SetEnvironmentVariable("RUBI_$($dbService.ToUpper())_PASSWORD_FILE",$secretFile,'Process')
    }
    & $python -m snaptriage.runtime_db
    if ($LASTEXITCODE) { throw 'Could not provision service accounts.' }

    foreach ($service in @('api','worker')) {
        $pidFile = Join-Path $root ".local/$service.pid"
        if (Test-Path -LiteralPath $pidFile) {
            $pidValue = [int](Get-Content -Raw $pidFile)
            $process = Get-CimInstance Win32_Process -Filter "ProcessId=$pidValue"
            if ($process -and $process.ExecutablePath -eq $python -and $process.CommandLine -match "snaptriage[.]$service") { continue }
        }
        $arguments = if ($service -eq 'api') {
            @('-m','uvicorn','snaptriage.api:app','--host','127.0.0.1','--port','8776','--no-proxy-headers')
        } else { @('-m','snaptriage.worker') }
        $runtimeSecret = [IO.File]::ReadAllText((Join-Path $root ".local/access/$service.password")).Trim()
        $env:DATABASE_URL = "postgresql://rubi_${service}:${runtimeSecret}@127.0.0.1:54842/postgres"
        $launch = @{}
        $modelSecret = Join-Path $root '.local/access/gemini.dpapi'
        if ($service -eq 'api' -and ($env:GEMINI_API_KEY -or $env:GEMINI_API_KEY_FILE)) {
            $launch.Environment = @{ GEMINI_API_KEY = $null; GEMINI_API_KEY_FILE = $null }
        }
        if ($service -eq 'worker' -and (Test-Path -LiteralPath $modelSecret)) {
            $credential = [pscredential]::new('gemini', ((Get-Content -Raw -LiteralPath $modelSecret).Trim() | ConvertTo-SecureString))
            $launch.Environment = @{
                GEMINI_API_KEY_FILE = $null
                GEMINI_API_KEY = $credential.GetNetworkCredential().Password
                SNAPTRIAGE_TRIAGE = 'gemini'
                SNAPTRIAGE_GEMINI_MODEL = 'gemini-3.1-flash-lite'
                SNAPTRIAGE_PRICES_JSON = '{"gemini-3.1-flash-lite":{"version":"standard-text","input":0.25,"cached":0.025,"output":1.50}}'
            }
        }
        $child = Start-Process @launch -FilePath $python -ArgumentList $arguments -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardError ".local/$service.err.log" -RedirectStandardOutput ".local/$service.log"
        $child.Id | Set-Content $pidFile
        Start-Sleep -Milliseconds 750
        if ($child.HasExited) { throw "$service stopped. Check .local/$service.err.log" }
    }
    $ready = $false
    foreach ($attempt in 1..15) {
        try {
            $config = Invoke-RestMethod 'http://127.0.0.1:8776/v1/config' -TimeoutSec 2
            if ($config.demo) { $ready = $true; break }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (!$ready) { throw 'The demo API did not become ready.' }
    Write-Output 'RubiTriage http://127.0.0.1:8776/'
} finally { Pop-Location }
