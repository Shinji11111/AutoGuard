$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$fixture = Join-Path $root 'build-output\copy-toggle-test-source'
New-Item -ItemType Directory -Path $fixture -Force | Out-Null
# Isolate all account/config writes; production methods are otherwise compiled unchanged.
$core = [IO.File]::ReadAllText((Join-Path $root 'src\Core.cs'))
$core = $core.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "AutoGuard"', 'AppDomain.CurrentDomain.BaseDirectory, "copy-toggle-fixture"')
$core = $core.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)', 'Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "copy-toggle-appdata")')
[IO.File]::WriteAllText((Join-Path $fixture 'Core.cs'), $core)
$multi = [IO.File]::ReadAllText((Join-Path $root 'src\MultiAccount.cs'))
$multi = $multi.Replace('Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), @"MetaQuotes\Terminal\Common\Files\AutoGuardCopy")', 'Path.Combine(Paths.Dir, "Common")')
$multi = $multi.Replace('Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)', 'Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "copy-toggle-appdata")')
[IO.File]::WriteAllText((Join-Path $fixture 'MultiAccount.cs'), $multi)
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$testExe = Join-Path $root 'build-output\CopyToggleTests.exe'
$argsList = @('/nologo','/target:exe','/main:CopyToggleTests',('/out:'+$testExe),'/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.Management.dll','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:System.Web.Extensions.dll')
foreach($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll')) {$argsList += '/r:'+(Join-Path $root ('third_party\webview2\'+$name))}
$argsList += Join-Path $fixture 'Core.cs'
$argsList += Join-Path $fixture 'MultiAccount.cs'
foreach($name in @('UI.cs','Program.cs','Api.cs','Sidebar.cs','WebSidebar.cs','NativeToolboxStyle.cs','ToolboxBackdrop.cs','AutoAlgo.cs','Updater.cs')) {$argsList += Join-Path $root ('src\'+$name)}
foreach($name in @('UIAutomationClient.dll','UIAutomationTypes.dll','WindowsBase.dll')) {$argsList += '/r:'+(Join-Path (Split-Path -Parent $compiler) ('WPF\'+$name))}
$argsList += Join-Path $PSScriptRoot 'CopyToggleTests.cs'
$argsList += '/resource:'+(Join-Path $root 'src\ea\AutoGuard.ex5')+',AutoGuard.ex5'
& $compiler $argsList
if($LASTEXITCODE -ne 0) {throw 'Copy-toggle test compilation failed'}
& $testExe
if($LASTEXITCODE -ne 0) {throw 'Copy-toggle tests failed'}
