# Run in PowerShell 7 on the Windows machine that will retain the credentials.
[CmdletBinding()]
param([ValidateSet('Init', 'Show', 'Verifiers')][string]$Action = 'Init')
$ErrorActionPreference = 'Stop'
if (!$IsWindows) { throw 'Windows user-bound credential protection is required.' }
$dir = Join-Path $PSScriptRoot '../.local/access'
$file = Join-Path $dir 'render-demo.xml'
if ($Action -eq 'Init') {
    if (Test-Path -LiteralPath $file) { throw 'Render credentials already exist.' }
    [void](New-Item -ItemType Directory -Force -Path $dir)
    $entries = foreach ($name in @('demo.admin','demo.support','demo.ambassador')) {
        $random = [Security.Cryptography.RandomNumberGenerator]::GetBytes(24)
        $secret = [Convert]::ToBase64String($random).Replace('+','-').Replace('/','_')
        [pscredential]::new($name,(ConvertTo-SecureString $secret -AsPlainText -Force))
    }
    $entries | Export-Clixml -LiteralPath $file -NoClobber
    return
}
$passwords = @{}
foreach ($entry in @(Import-Clixml -LiteralPath $file)) {
    $passwords[$entry.UserName] = $entry.GetNetworkCredential().Password
}
if ($Action -eq 'Show') {
    $passwords.GetEnumerator() | Sort-Object Name | Format-Table -AutoSize
} else {
    Push-Location (Join-Path $PSScriptRoot '..')
    try {
        $passwords | ConvertTo-Json -Compress | & ./.venv/Scripts/python -m snaptriage.render_demo --verifiers
        if ($LASTEXITCODE) { throw 'Could not generate password verifiers.' }
    } finally { Pop-Location }
}
