$ErrorActionPreference='Stop'
$d=$PSScriptRoot
$a=[Reflection.Assembly]::LoadFile("$d\out\模组管理器.exe")
$m=$a.GetType("Manager").GetMethod("VerifyOnline",[Reflection.BindingFlags]"Static,NonPublic")
$data=[IO.File]::ReadAllBytes("$d/out/manager-version.txt")
$sig=[IO.File]::ReadAllBytes("$d/out/manager-version.sig")
$args2=[object[]]::new(2);$args2[0]=$data;$args2[1]=$sig
$f=$m.Invoke($null,$args2)
if($f[0] -ne (Get-Content "$d/src/version.txt").Trim()){throw 'wrong release'}
$data[0]=($data[0] -bxor 1)
$rejected=$false
try{$m.Invoke($null,$args2)}catch{$rejected=$true}
if(!$rejected){throw 'Modified manifest accepted'}
'Verified signature and rejected altered manifest'
