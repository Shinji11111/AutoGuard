$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$root=Split-Path -Parent $PSScriptRoot
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Join-Path $root 'build-output/AutoGuard-staging.exe')))
$type=$assembly.GetType('AutoGuard.MultiAccount')
$flags=[Reflection.BindingFlags]'Static,NonPublic'
function Check($ok,$name){if(!$ok){throw $name};Write-Output ('PASS '+$name)}
$identity=$type.GetMethod('Identity',$flags)
$a=$identity.Invoke($null,@('123456','Broker-A'))
$b=$identity.Invoke($null,@('123456','Broker-B'))
Check ($a -ne $b -and $a -match '^[a-f0-9]{24}$') 'Broker server is part of the account identity'
Check ($a -eq $identity.Invoke($null,@('123456','Broker-A'))) 'Account identity remains stable across restarts'
$configArgs=$type.GetMethod('PortableConfigArguments',$flags).Invoke($null,@("C:\Users\Test User\account.ini"))
Check ($configArgs -eq '/portable /config:"C:\Users\Test User\account.ini"') 'MT5 config switch quotes only its path value, including spaces'
$files=$type.GetMethod('IsInstallationFile',$flags)
foreach($file in @('terminal64.exe','runtime.dll','resources.pak')){Check ($files.Invoke($null,@($file))) ('Required installation file permitted: '+$file)}
foreach($file in @('accounts.dat','login.ini','autoguard-login.ini','password.txt','settings.json','AutoGuard.exe')){Check (!$files.Invoke($null,@($file))) ('Private/configuration file excluded: '+$file)}
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class LoginMenuFixture {
 [DllImport("user32.dll")] public static extern IntPtr CreateMenu();
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern bool AppendMenu(IntPtr menu,uint flags,UIntPtr id,string text);
 [DllImport("user32.dll")] public static extern bool DestroyMenu(IntPtr menu);
}
'@
$menu=[LoginMenuFixture]::CreateMenu();$sub=[LoginMenuFixture]::CreateMenu()
try {
 [LoginMenuFixture]::AppendMenu($sub,0,[UIntPtr]::new([UInt64]12345),'&Login to Trade Account...') | Out-Null
 [LoginMenuFixture]::AppendMenu($sub,0,[UIntPtr]::new([UInt64]23456),'&Open an Account...') | Out-Null
 [LoginMenuFixture]::AppendMenu($menu,16,[UIntPtr]::new([UInt64]$sub.ToInt64()),'&File') | Out-Null
 Check ($type.GetMethod('LoginCommand',$flags).Invoke($null,@($menu)) -eq 12345) 'MT5 login command is resolved from the menu rather than a guessed command ID'
 Check ($type.GetMethod('MenuCommand',$flags).Invoke($null,@($menu,'Open an Account')) -eq 23456) 'Native broker search resolves the actual MT5 menu command'
 Check ($type.GetMethod('MenuCommand',$flags).Invoke($null,@($menu,'Unavailable')) -eq 0) 'Missing native menu command returns safe fallback'
} finally {[LoginMenuFixture]::DestroyMenu($menu) | Out-Null}
$fixture=Join-Path $root 'build-output/broker-search-fixture'
New-Item -ItemType Directory -Path (Join-Path $fixture 'config') -Force | Out-Null
$ini=Join-Path $fixture 'config/common.ini'
try {
 [IO.File]::WriteAllText($ini,"[Common]`r`nLogin=12345678`r`nServer=Example Broker-Demo`r`n")
 $selected=$type.GetMethod('SelectedSetupAccount',$flags).Invoke($null,@([string]$fixture))
 Check ($selected.Login -eq '12345678' -and $selected.Server -eq 'Example Broker-Demo') 'Native selection imports exact MT5 account and server'
 Check (!$selected.Enabled -and $selected.Id -eq $identity.Invoke($null,@('12345678','Example Broker-Demo'))) 'Imported account has stable identity and copying OFF'
 Check ($selected.Terminal -eq (Join-Path $fixture 'terminal64.exe')) 'Selection retains its independent terminal'
 [IO.File]::WriteAllText($ini,"Login=0`r`nServer=`r`n")
 $rejected=$false
 try {$type.GetMethod('SelectedSetupAccount',$flags).Invoke($null,@([string]$fixture)) | Out-Null} catch {$rejected=$true}
 Check $rejected 'Unfinished native login cannot register an account'
} finally {Remove-Item -LiteralPath $ini}
$type.GetMethod('ManageDialog').Invoke($null,[object[]]@($null)) | Out-Null
$form=$type.GetField('manager',$flags).GetValue($null)
try {
 [Windows.Forms.Application]::DoEvents()
 $buttons=@($form.Controls | Where-Object {$_ -is [Windows.Forms.FlowLayoutPanel]} | ForEach-Object {$_.Controls})
 Check (@($buttons | Where-Object {$_.Text -eq 'Add account / Login'}).Count -eq 1) 'Account manager exposes Add account / Login without MT5 navigation'
 Check (@($buttons | Where-Object {$_.Text -eq 'Login selected in MT5' -and !$_.Enabled}).Count -eq 1) 'Empty selection disables login safely'
 Check (@($buttons | Where-Object {$_.Text -eq 'Reconnect session' -and !$_.Enabled}).Count -eq 1) 'Stopped sessions have a dedicated reconnect action with safe empty selection'
 Check (@($buttons | Where-Object {$_.Text -eq 'Remove account' -and !$_.Enabled}).Count -eq 1) 'Empty selection disables account removal safely'
 Check ($form.BackColor.R -lt 30 -and $form.ForeColor.R -gt 200) 'Account manager uses a readable dark palette'
 $first=$form
 $type.GetMethod('ManageDialog').Invoke($null,[object[]]@($null)) | Out-Null
 Check ([object]::ReferenceEquals($first,$type.GetField('manager',$flags).GetValue($null))) 'Repeated navigation reuses the account window'
} finally {$form.Close();$form.Dispose()}

