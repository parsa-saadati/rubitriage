# Reveal demo credentials only in the current Windows user's terminal.
param([ValidateSet('admin','support','ambassador')][string]$Username)
$ErrorActionPreference = 'Stop'
$store = Join-Path $PSScriptRoot '../.local/access/accounts.xml'
foreach ($entry in @(Import-Clixml -LiteralPath $store)) {
    if (!$Username -or $entry.UserName -eq $Username) {
        [pscustomobject]@{ Username = $entry.UserName; Password = $entry.GetNetworkCredential().Password }
    }
}
