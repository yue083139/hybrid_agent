$probeRoot=[IO.Path]::GetFullPath((Join-Path (Get-Location).Path '.tmp'))
$probePath=Join-Path $probeRoot ('key-acl-'+[Guid]::NewGuid().ToString('N'))
if (-not $probePath.StartsWith($probeRoot+[IO.Path]::DirectorySeparatorChar)) { throw 'UNSAFE_PROBE_PATH' }
New-Item -ItemType Directory -Path $probePath -ErrorAction Stop | Out-Null
try {
 $currentSid=[Security.Principal.WindowsIdentity]::GetCurrent().User
 $expected=@($currentSid.Value,'S-1-5-18','S-1-5-32-544')
 $acl=Get-Acl -LiteralPath $probePath
 $acl.SetAccessRuleProtection($true,$false)
 foreach ($entry in @($acl.Access)) { $acl.RemoveAccessRuleSpecific($entry) }
 foreach ($sid in $expected) {
  $identity=New-Object Security.Principal.SecurityIdentifier($sid)
  $rule=New-Object Security.AccessControl.FileSystemAccessRule($identity,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
  $acl.AddAccessRule($rule)
 }
 Set-Acl -LiteralPath $probePath -AclObject $acl -ErrorAction Stop
 $actual=Get-Acl -LiteralPath $probePath
 $actualIds=@($actual.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value })
 $pass=$actual.AreAccessRulesProtected -and -not (Compare-Object ($expected|Sort-Object) ($actualIds|Sort-Object))
 @{synthetic_only=$true; protected_acl=$actual.AreAccessRulesProtected; principals_match=[bool]$pass; passed=[bool]$pass} | ConvertTo-Json | Set-Content -Encoding utf8 probes/results/2026-10-11-key-directory-acl.json
 if (-not $pass) { throw 'ACL_PROBE_FAILED' }
} finally { Remove-Item -LiteralPath $probePath -Force -ErrorAction Stop }
