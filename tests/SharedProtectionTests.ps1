$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    & python -X utf8 (Join-Path $PSScriptRoot 'GenerateSharedProtectionFixture.py')
    if($LASTEXITCODE -ne 0){throw 'Fixture generation failed'}
    $runner=Join-Path $root 'build-output\SharedProtectionTests.exe'
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" '/nologo' ('/out:'+$runner) (Join-Path $root 'build-output\SharedProtectionFixture.cs')
    if($LASTEXITCODE -ne 0){throw 'Fixture compilation failed'}
    $fixture=Join-Path $root ('build-output\shared-protection-'+[Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $fixture | Out-Null
    $owner=Start-Process -FilePath $runner -ArgumentList @('hold',('"'+$fixture+'"')) -WindowStyle Hidden -PassThru
    try {
        $deadline=[DateTime]::UtcNow.AddSeconds(10)
        while(!(Test-Path -LiteralPath (Join-Path $fixture 'ready')) -and [DateTime]::UtcNow -lt $deadline){Start-Sleep -Milliseconds 50}
        if(!(Test-Path -LiteralPath (Join-Path $fixture 'ready'))){throw 'Owner fixture did not start'}
        & $runner probe $fixture
        if($LASTEXITCODE -ne 0){throw 'Concurrent ownership test failed'}
    } finally {
        [IO.File]::WriteAllText((Join-Path $fixture 'release'),'release')
        if(!$owner.WaitForExit(10000)){throw 'Owner fixture did not finish'}
    }
    & $runner read $fixture
    if($LASTEXITCODE -ne 0){throw 'Restart authority test failed'}
} finally {Pop-Location}
