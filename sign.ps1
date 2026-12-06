param([string]$Key = (Join-Path $env:LOCALAPPDATA 'DongyueSWManager/signing-private.xml'))
$ErrorActionPreference='Stop'
$r=[Security.Cryptography.RSACryptoServiceProvider]::new()
$r.PersistKeyInCsp=$false
$r.FromXmlString([IO.File]::ReadAllText($Key))
if($r.ToXmlString($false) -cne [IO.File]::ReadAllText("$PSScriptRoot/src/public.xml").Trim()){throw 'Signing key mismatch'}
$p="$PSScriptRoot/out/manager-version.txt"
$b=[IO.File]::ReadAllBytes($p)
$f=([Text.Encoding]::ASCII.GetString($b)).Split('|')
$i=Get-Item "$PSScriptRoot/out/manager-setup.exe"
if($i.Length -ne [long]$f[2] -or (Get-FileHash $i.FullName).Hash -ne $f[1]){throw 'Build hash mismatch'}
$sig=$r.SignData($b,[Security.Cryptography.CryptoConfig]::MapNameToOID('SHA256'))
[IO.File]::WriteAllBytes("$PSScriptRoot/out/manager-version.sig",$sig)
Write-Output ('Signed v'+$f[0])
