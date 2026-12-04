param([switch]$Inspect)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$testExe=Join-Path $root 'build-output\AutoAlgoTests.exe'
$argsList=@('/nologo','/target:exe',('/out:'+$testExe))
foreach($name in @('UIAutomationClient.dll','UIAutomationTypes.dll','WindowsBase.dll')) {$argsList+='/r:'+(Join-Path (Split-Path -Parent $compiler) ('WPF\'+$name))}
$argsList+=Join-Path $root 'src\AutoAlgo.cs'
$argsList+=Join-Path $PSScriptRoot 'AutoAlgoTests.cs'
& $compiler $argsList
if($LASTEXITCODE -ne 0) {throw 'Auto Algo test compilation failed'}
if($Inspect) {& $testExe --inspect} else {& $testExe}
if($LASTEXITCODE -ne 0) {throw 'Auto Algo tests failed'}
