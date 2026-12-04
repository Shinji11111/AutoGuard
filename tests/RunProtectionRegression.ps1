$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$compiler=Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$exe=Join-Path $root 'build-output/ProtectionTests.exe'
$argsList=@('/nologo','/target:exe','/main:ProtectionTests',('/out:'+$exe),'/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.Management.dll','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:System.Web.Extensions.dll')
foreach($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll')) {$argsList+='/r:'+(Join-Path $root ('third_party/webview2/'+$name))}
foreach($name in @('UIAutomationClient.dll','UIAutomationTypes.dll','WindowsBase.dll')) {$argsList+='/r:'+(Join-Path (Split-Path -Parent $compiler) ('WPF/'+$name))}
foreach($name in @('Core.cs','UI.cs','Program.cs','Api.cs','Sidebar.cs','WebSidebar.cs','NativeToolboxStyle.cs','ToolboxBackdrop.cs','MultiAccount.cs','AutoAlgo.cs','Updater.cs')) {$argsList+=Join-Path $root ('src/'+$name)}
$argsList+=Join-Path $PSScriptRoot 'ProtectionTests.cs'
$argsList+='/resource:'+(Join-Path $root 'src/ea/AutoGuard.ex5')+',AutoGuard.ex5'
& $compiler $argsList
if($LASTEXITCODE -ne 0){throw 'Protection fixture compilation failed'}
& $exe
if($LASTEXITCODE -ne 0){throw 'Protection fixture failed'}
