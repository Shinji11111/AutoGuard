$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$fixture=Join-Path $root 'build-output\account-removal-fixture'
New-Item -ItemType Directory -Path $fixture -Force | Out-Null
# Compile unchanged account logic with only storage roots redirected. Never touch
# the user's live copy membership, terminals, settings or broker connection.
$literal='"'+$fixture.Replace('\','\\')+'"'
$core=Get-Content -LiteralPath (Join-Path $root 'src\Core.cs') -Raw -Encoding UTF8
$core=$core.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "AutoGuard"',$literal+', "AutoGuard"')
$core=$core.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)',$literal)
$multi=Get-Content -LiteralPath (Join-Path $root 'src\MultiAccount.cs') -Raw -Encoding UTF8
$multi=$multi.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), @"MetaQuotes\Terminal\Common\Files\AutoGuardCopy"',$literal+', "Copy"')
$multi=$multi.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)',$literal)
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
foreach($path in @($removed,($removed+'.bak'))){if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path}}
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
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Call 'ManageDialog' @($null)
$form=$type.GetField('manager',$private).GetValue($null)
try {
    $list=@($form.Controls | ForEach-Object {$_.Controls} | Where-Object {$_ -is [Windows.Forms.ListView]})[0]
    $list.Items[0].Selected=$true;[Windows.Forms.Application]::DoEvents()
    $buttons=@($form.Controls | Where-Object {$_ -is [Windows.Forms.FlowLayoutPanel]} | ForEach-Object {$_.Controls})
    Check (@($buttons | Where-Object {$_.Text -eq 'Remove account' -and $_.Enabled}).Count -eq 1) 'Selected account enables removal'
    $bitmap=New-Object Drawing.Bitmap($form.Width,$form.Height)
    try {$form.DrawToBitmap($bitmap,(New-Object Drawing.Rectangle(0,0,$form.Width,$form.Height)));$bitmap.Save((Join-Path $root 'build-output\sidebar-accounts-preview.png'))}finally{$bitmap.Dispose()}
}finally{$form.Close();$form.Dispose()}
$setup=Join-Path $storage 'terminals/connect-fixture'
foreach($folder in @('config','MQL5/Files')){New-Item -ItemType Directory -Path (Join-Path $setup $folder) -Force | Out-Null}
[IO.File]::WriteAllText((Join-Path $setup 'terminal64.exe'),'fixture, never executed')
[IO.File]::WriteAllText((Join-Path $setup 'config/common.ini'),"Login=123456`r`nServer=Broker-A`r`n")
$pending=Join-Path $storage 'pending-account.ini'
[IO.File]::WriteAllText($pending,('Directory='+$setup))
Check ($type.GetMethod('PendingSetup',$private).Invoke($null,@()) -eq $setup) 'Unfinished native setup recovered from disk'
$type.GetMethod('CompleteBrokerSetup',$private).Invoke($null,@([string]$setup)) | Out-Null
$added=@((Call 'Snapshot') | Where-Object {$_.Id -eq $id})[0]
Check ($added -and !$added.Enabled -and $added.Terminal -eq (Join-Path $setup 'terminal64.exe')) 'Native setup registers its independent terminal with copy OFF'
Check ([IO.File]::ReadAllText((Join-Path $setup 'MQL5/Files/AutoGuard-copy-id.txt')) -eq "$id`n123456`nBroker-A") 'EA binding matches the selected account exactly'
Check (!(Test-Path -LiteralPath $pending)) 'Completed native setup clears pending marker'
Check (![IO.File]::ReadAllText($removed).Contains($id)) 'Explicit native reconnect clears the removal tombstone'
Call 'Load'
Check (@((Call 'Snapshot') | Where-Object {$_.Id -eq $id -and !$_.Enabled}).Count -eq 1) 'Native connection survives restart with copy OFF'
[IO.File]::WriteAllText($pending,('Directory='+$setup))
$rejected=$false
try {$type.GetMethod('CompleteBrokerSetup',$private).Invoke($null,@([string]$setup)) | Out-Null}catch{$rejected=$true}
Check $rejected 'Duplicate native connection cannot take over the registered session'
Remove-Item -LiteralPath $pending
# Dashboard membership regressions: archived JSON must never resurrect a removed account.
$accountsType=$assembly.GetType('AutoGuard.Accounts')
$archive=Join-Path $fixture 'tracker/data';New-Item -ItemType Directory -Path $archive -Force | Out-Null
$history=Join-Path $archive 'account_999999.json'
[IO.File]::WriteAllText($history,'{"meta":{"login":999999,"server":"Removed-Broker"},"trades":[{"id":1}]}')
$visible=$accountsType.GetMethod('Fallback').Invoke($null,@([string]$setup,[string](Split-Path -Parent $archive)))
Check ($visible.Count -eq 1 -and $visible[0].Login -eq '123456') 'Unparsed broker file fallback excludes archived accounts'
Check ([IO.File]::ReadAllText($history).Contains('"id":1')) 'Hiding archived membership preserves trade history'
[IO.File]::WriteAllText((Join-Path $setup 'config/common.ini'),'')
$visible=$accountsType.GetMethod('Fallback').Invoke($null,@([string]$setup,[string](Split-Path -Parent $archive)))
Check ($visible.Count -eq 0) 'Missing current identity does not expose archived accounts'
Call 'Remove' @($id)
Check ($type.GetMethod('IsRemoved',$private).Invoke($null,@('123456','Broker-A'))) 'Removed identity excluded from dashboard roster'
Check (!$type.GetMethod('IsRemoved',$private).Invoke($null,@('123456','Broker-B'))) 'Removal is scoped to exact broker server and login'


$assembly.GetType('AutoGuard.NativeMembershipFixture').GetMethod('Run').Invoke($null,@()) | Out-Null

