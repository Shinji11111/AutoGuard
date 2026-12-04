$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$exe=Join-Path $root 'build-output\ToolboxBackdropTests.exe'
& $compiler /nologo /target:exe ('/out:'+$exe) ('/win32manifest:'+(Join-Path $root 'src\AutoGuard.manifest')) /r:System.Windows.Forms.dll /r:System.Drawing.dll (Join-Path $PSScriptRoot 'ToolboxBackdropTests.cs')
if($LASTEXITCODE -ne 0){throw 'Artwork test compilation failed'}
& $exe $root
if($LASTEXITCODE -ne 0){throw 'Artwork tests failed'}
