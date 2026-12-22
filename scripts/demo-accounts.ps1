# Called only by the local launcher, after the database migration.
$accessDir = Join-Path $root '.local/access'
[void](New-Item -ItemType Directory -Force -Path $accessDir)
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
$acl = [Security.AccessControl.DirectorySecurity]::new()
$acl.SetAccessRuleProtection($true, $false)
$grant = [Security.AccessControl.FileSystemAccessRule]::new($identity,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
$acl.SetAccessRule($grant)
[IO.FileSystemAclExtensions]::SetAccessControl([IO.DirectoryInfo]::new($accessDir), $acl)
$store = Join-Path $accessDir 'accounts.xml'
if (!(Test-Path -LiteralPath $store)) {
    $entries = foreach ($name in @('admin','support','ambassador')) {
        $password = [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
        [pscredential]::new($name,(ConvertTo-SecureString $password -AsPlainText -Force))
    }
    $entries | Export-Clixml -LiteralPath $store -NoClobber
}
$passwords = @{}
foreach ($entry in @(Import-Clixml -LiteralPath $store)) {
    $passwords[$entry.UserName] = $entry.GetNetworkCredential().Password
}
$passwords | ConvertTo-Json -Compress | & $python -m scripts.demo_accounts
if ($LASTEXITCODE) { throw 'Local account initialization failed.' }
