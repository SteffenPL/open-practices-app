# Run in PowerShell from the project directory.
& {
    $ErrorActionPreference = 'Stop'
    $secret = Read-Host 'Paste your Open Practices token' -AsSecureString
    $token = [System.Net.NetworkCredential]::new('', $secret).Password
    if ($token -cnotmatch '^op_[A-Za-z0-9_-]+$') { throw 'Invalid token; nothing saved.' }

    $dir = New-Item -ItemType Directory -Force -Path ./config
    if ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Expected a local config directory.' }
    $path = Join-Path $dir.FullName 'open-practices.json'
    if (Test-Path -LiteralPath $path -PathType Container) { throw 'Expected a regular file.' }
    $tmp = Join-Path $dir.FullName ([IO.Path]::GetRandomFileName())
    try {
        $file = New-Item -ItemType File -Path $tmp
        $acl = Get-Acl -LiteralPath $file.FullName
        $acl.SetAccessRuleProtection($true, $false)
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().User
        $acl.SetAccessRule([Security.AccessControl.FileSystemAccessRule]::new($user, 'FullControl', 'Allow'))
        Set-Acl -LiteralPath $tmp -AclObject $acl
        [IO.File]::WriteAllText($tmp, (@{token = $token} | ConvertTo-Json -Compress))
        Move-Item -LiteralPath $tmp -Destination $path -Force
        Write-Host 'Saved token to ./config/open-practices.json'
    } finally {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp }
        $secret.Dispose()
    }
}
