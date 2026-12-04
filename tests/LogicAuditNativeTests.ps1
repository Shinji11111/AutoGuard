$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$fixture=Join-Path $root 'build-output\account-removal-fixture'
New-Item -ItemType Directory -Path $fixture -Force | Out-Null
# Compile unchanged account logic with only storage roots redirected. Never touch
# the user's live copy membership, terminals, settings or broker connection.
$literal='"'+$fixture.Replace('\','\\')+'"'
$core=Get-Content -LiteralPath (Join-Path $root 'src\Core.cs') -Raw -Encoding UTF8
$core=$core.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "AutoGuard"',$literal+', "AutoGuard"')
$multi=Get-Content -LiteralPath (Join-Path $root 'src\MultiAccount.cs') -Raw -Encoding UTF8
$multi=$multi.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), @"MetaQuotes\Terminal\Common\Files\AutoGuardCopy"',$literal+', "Copy"')
$core=$core.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),@"MetaQuotes\Terminal\Common\Files\AutoGuardProtection\v1"',$literal+', @"Protection"')
$corePath=Join-Path $fixture 'Core.cs';$multiPath=Join-Path $fixture 'MultiAccount.cs'
[IO.File]::WriteAllText($corePath,$core);[IO.File]::WriteAllText($multiPath,$multi)
$dll=Join-Path $fixture 'AccountRemovalTests.dll'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$args=@('/nologo','/target:library',('/out:'+$dll),'/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.Management.dll','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:System.Web.Extensions.dll')
foreach($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll')){$args+='/r:'+(Join-Path $root ('third_party\webview2\'+$name))}
$args+=$corePath;$args+=$multiPath;$args+=Join-Path $root 'tests/NativeMembershipFixture.cs'
foreach($name in @('UI.cs','Program.cs','Api.cs','Sidebar.cs','WebSidebar.cs','NativeToolboxStyle.cs','ToolboxBackdrop.cs','AutoAlgo.cs','Updater.cs')){$args+=Join-Path $root ('src\'+$name)}
foreach($name in @('UIAutomationClient.dll','UIAutomationTypes.dll','WindowsBase.dll')) {$args+='/r:'+(Join-Path (Split-Path -Parent $compiler) ('WPF\'+$name))}
& (Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe') $args
if($LASTEXITCODE -ne 0){throw 'Fixture compilation failed'}
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes($dll));$type=$assembly.GetType('AutoGuard.MultiAccount')
$private=[Reflection.BindingFlags]'Static,NonPublic'
$id=$type.GetMethod('Identity',$private).Invoke($null,@('123456','Broker-A'))
$other=$type.GetMethod('Identity',$private).Invoke($null,@('654321','Broker-B'))
$storage=Join-Path $fixture 'AutoGuard';New-Item -ItemType Directory -Path $storage -Force | Out-Null
$config=Join-Path $storage 'copy-accounts.ini';$removed=Join-Path $storage 'removed-accounts.ini'
foreach($file in @($removed,($removed+'.bak'),(Join-Path $storage 'verified-native-membership.ini'))){if(Test-Path -LiteralPath $file){Remove-Item -LiteralPath $file}}
$terminal=Join-Path $fixture 'terminal64.exe';[IO.File]::WriteAllText($terminal,'terminal preserved')
$rows="$id=123456|Broker-A|$terminal|0`r`n$other=654321|Broker-B|$terminal|0"
[IO.File]::WriteAllText($config,$rows)
function Call($method,$values=@()){$type.GetMethod($method).Invoke($null,$values)}
function Check($condition,$name){if(!$condition){throw $name};Write-Output ('PASS '+$name)}
Call 'Load'
$items=$type.GetField('Items',$private).GetValue($null)
foreach($item in $items){$item.Enabled=$true}
$type.GetMethod('Publish',$private).Invoke($null,@()) | Out-Null
Call 'Remove' @($id)
$snapshot=Call 'Snapshot'
Check ($snapshot.Count -eq 1 -and $snapshot[0].Id -eq $other -and $snapshot[0].Enabled) 'Removal preserves the other enabled account'
$members=[IO.File]::ReadAllText((Join-Path $fixture 'Copy\members.csv'))
Check (!$members.Contains($id) -and $members.Contains($other)) 'Removed account excluded from new copy membership'
Check (![IO.File]::ReadAllText($config).Contains($id)) 'Saved connection removed'
Check ([IO.File]::ReadAllText($terminal) -eq 'terminal preserved') 'MT5 installation remains intact'
Call 'Load';Check ((Call 'Snapshot').Count -eq 1) 'Removal persists across restart'
[IO.File]::WriteAllText($config,$rows);Call 'Load'
Check ((Call 'Snapshot').Count -eq 1) 'Tombstone prevents stale saved connection from returning'
$assembly.GetType('AutoGuard.NativeMembershipFixture').GetMethod('Run').Invoke($null,@()) | Out-Null
# Durable store tests use the compiled production class, with workspace-only paths.
$store=$assembly.GetType('AutoGuard.RemovalStore');$flags=[Reflection.BindingFlags]'Static,NonPublic'
$set=$store.GetMethod('Set',$flags);$read=$store.GetMethod('Read',$flags)
$storePath=Join-Path $fixture ('durability-'+[Guid]::NewGuid().ToString('N')+'.ini')
$set.Invoke($null,@([string]$storePath,[string]$id,$true)) | Out-Null
$set.Invoke($null,@([string]$storePath,[string]$other,$true)) | Out-Null
Check ($read.Invoke($null,@([string]$storePath)).Count -eq 2) 'Versioned removal commits preserve earlier removals'
Check (Test-Path -LiteralPath ($storePath+'.bak')) 'Atomic replace retains last-good removal snapshot'
[IO.File]::WriteAllText($storePath,';AutoGuardRemoval|1|999|corrupt')
$rejected=$false;try{$read.Invoke($null,@([string]$storePath)) | Out-Null}catch{$rejected=$true}
Check $rejected 'Unreadable/corrupt state cannot become an empty removal set'
$rejected=$false;try{$set.Invoke($null,@([string]$storePath,[string]$id,$false)) | Out-Null}catch{$rejected=$true}
Check $rejected 'Corrupt removal state cannot authorize resurrection'


# Session startup must preserve both terminal permissions and saved chart bytes.
$profile=Join-Path $fixture 'permission-profile'
$chartDir=Join-Path $profile 'MQL5/Profiles/Charts/Default'
New-Item -ItemType Directory -Path $chartDir -Force | Out-Null
$chart=Join-Path $chartDir 'chart01.chr'
$content="<chart>`r`n<expert>`r`nname=AutoGuard`r`nexpertmode=0`r`n<inputs>`r`nInpDemoOnly=true`r`n</inputs>`r`n</expert>`r`n</chart>"
[IO.File]::WriteAllText($chart,$content,[Text.Encoding]::Unicode)
$before=[IO.File]::ReadAllBytes($chart)
$profileName=$type.GetMethod('EnableSavedExpert',$private).Invoke($null,@([string]$profile))
Check ($profileName -eq 'Default') 'Saved profile detected without enabling its EA'
Check ([Convert]::ToBase64String($before) -eq [Convert]::ToBase64String([IO.File]::ReadAllBytes($chart))) 'Saved expertmode and inputs remain byte-for-byte unchanged'
$account=[Activator]::CreateInstance($assembly.GetType('AutoGuard.CopyAccount'))
$account.Login='123456';$account.Server='Broker-A'
$startup=$type.GetMethod('CopyStartupConfig',$private).Invoke($null,[object[]]@($account.PSObject.BaseObject,'EURUSD','M15','Default'))
Check ($startup -notmatch 'Enabled=|AllowLiveTrading=|AllowDllImport=') 'Opening session does not overwrite terminal trading permissions'
# Migration validates all local state before publishing a shared schema.
$migration=$assembly.GetType('AutoGuard.StopAuthorityMigration')
$prepare=$migration.GetMethod('Prepare',$private);$directory=$migration.GetMethod('AccountDirectory',$private)
$login='123456';$server='Broker-A';$hash=[uint32]2166136261
foreach($letter in $server.ToCharArray()){$hash=[uint32]((([long]$hash -bxor [long][char]$letter)*16777619) -band 4294967295L)}
$stem='AG4.'+$login+'.'+$hash+'.42.'
$localA=Join-Path $fixture 'migration-a';$localB=Join-Path $fixture 'migration-b'
foreach($local in @($localA,$localB)){New-Item -ItemType Directory -Path $local -Force | Out-Null;[IO.File]::WriteAllText((Join-Path $local ($stem+'lockedSL.csv')),'96')}
[IO.File]::WriteAllText((Join-Path $localA ($stem+'profitSL5.csv')),'100.4')
$prepare.Invoke($null,[object[]]@($login,$server,[string[]]@($localA,$localB))) | Out-Null
$shared=$directory.Invoke($null,@($login,$server))
Check ([IO.File]::ReadAllText((Join-Path $shared ($stem+'profitSL5.csv'))).StartsWith('100.4,1,1')) 'Migration retains accepted profit authority across terminal-local stores'
Check ([IO.File]::ReadAllText((Join-Path $localA ($stem+'profitSL5.csv'))) -eq '100.4') 'Migration preserves legacy source records'
$owner=[IO.File]::Open((Join-Path $shared 'owner.bin'),[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
try{$rejected=$false;try{$prepare.Invoke($null,[object[]]@($login,$server,[string[]]@($localA,$localB))) | Out-Null}catch{$rejected=$true};Check $rejected 'Migration cannot race an account protection owner'}finally{$owner.Dispose()}
