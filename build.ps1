param([string]$Output = '')
$ErrorActionPreference = 'Stop'
if (!$Output) { $Output = Join-Path $PSScriptRoot 'build-output\AutoGuard-staging.exe' }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $compiler)) { $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
$sourceEA = Join-Path $PSScriptRoot 'src\ea\AutoGuard.mq5'
$binaryEA = Join-Path $PSScriptRoot 'src\ea\AutoGuard.ex5'
$binarySR = Join-Path $PSScriptRoot 'src\ea\AutoGuardMajorSR.ex5'
if (!(Test-Path -LiteralPath $binaryEA)) { throw 'Compile src\ea\AutoGuard.mq5 in MetaEditor first.' }
if (!(Test-Path -LiteralPath $binarySR)) { throw 'Compile src\ea\AutoGuardMajorSR.mq5 in MetaEditor first.' }
foreach ($eaSource in Get-ChildItem -LiteralPath (Split-Path -Parent $sourceEA) -File) {
    if ($eaSource.FullName -ne $binaryEA -and $eaSource.FullName -ne $binarySR -and $eaSource.Extension -in @('.mq5','.mqh','.ex5') -and $eaSource.LastWriteTimeUtc -gt (Get-Item -LiteralPath $binaryEA).LastWriteTimeUtc) {
        throw ('EA source is newer than its binary: ' + $eaSource.Name + '. Recompile in MetaEditor.')
    }
}
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$trackerRoot = Join-Path $PSScriptRoot 'src\tracker'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'src\ui-refresh.js') -Destination (Join-Path $trackerRoot 'dashboard\ui-refresh.js') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'icon.ico') -Destination (Join-Path $trackerRoot 'dashboard\favicon.ico') -Force
$archivePath = Join-Path $PSScriptRoot 'build-output\tracker.zip'
[IO.Directory]::CreateDirectory((Split-Path -Parent $archivePath)) | Out-Null
$stream = [IO.File]::Open($archivePath, [IO.FileMode]::Create)
$zip = New-Object IO.Compression.ZipArchive($stream, [IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($file in Get-ChildItem -LiteralPath $trackerRoot -File -Recurse) {
        $relative = $file.FullName.Substring($trackerRoot.Length + 1).Replace('\', '/')
        if ($relative -match '(^|/)(data|__pycache__)(/|$)' -or $relative -in @('config.json','tracker.log','python_missing.txt','.embedded') -or $relative.EndsWith('.pyc')) { continue }
        [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $file.FullName, $relative) | Out-Null
    }
} finally { $zip.Dispose(); $stream.Dispose() }
$buildArgs = @('/nologo','/target:winexe',('/out:' + $Output),('/win32icon:' + (Join-Path $PSScriptRoot 'icon.ico')),('/win32manifest:' + (Join-Path $PSScriptRoot 'src\AutoGuard.manifest')),
    '/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:System.Management.dll','/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
    ('/resource:' + $binaryEA + ',AutoGuard.ex5'),('/resource:' + $binarySR + ',AutoGuardMajorSR.ex5'),('/resource:' + $archivePath + ',tracker.zip'))
foreach ($name in @('Core.cs','UI.cs','Program.cs','Api.cs','Sidebar.cs','WebSidebar.cs','NativeToolboxStyle.cs','ToolboxBackdrop.cs','MultiAccount.cs','AutoAlgo.cs','Updater.cs')) { $buildArgs += Join-Path $PSScriptRoot ('src\' + $name) }
foreach ($name in @('UIAutomationClient.dll','UIAutomationTypes.dll','WindowsBase.dll')) {
    $buildArgs += '/r:' + (Join-Path (Split-Path -Parent $compiler) ('WPF\'+$name))
}
$buildArgs += '/r:System.Web.Extensions.dll'
foreach ($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll')) {
    $buildArgs += '/r:' + (Join-Path $PSScriptRoot ('third_party\webview2\'+$name))
}
foreach ($name in @('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll')) {
    $buildArgs += '/resource:' + (Join-Path $PSScriptRoot ('third_party\webview2\'+$name)) + ',' + $name
}
foreach ($name in @('sidebar-reference.html','sidebar-live.js','sidebar-effects.js','sidebar-effects.css','toolbox-geography.json','ui-refresh.js')) {
    $buildArgs += '/resource:' + (Join-Path $PSScriptRoot ('src\'+$name)) + ',' + $name
}
foreach ($name in @('Inter-Regular.ttf','Inter-SemiBold.ttf','Inter-Bold.ttf')) {
    $buildArgs += '/resource:' + (Join-Path $PSScriptRoot ('third_party\inter\' + $name)) + ',' + $name
}
& $compiler $buildArgs
if ($LASTEXITCODE -ne 0) { throw 'C# compilation failed.' }
Write-Output ('Built launcher with EA and tracker: ' + $Output)

