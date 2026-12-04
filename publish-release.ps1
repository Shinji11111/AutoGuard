param([string]$Version = '', [string]$Notes = '', [string]$Repo = '')
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
if (!$Version) {
    $spec = Get-Content -LiteralPath (Join-Path $root 'src\tracker\live_rules.json') -Raw | ConvertFrom-Json
    $Version = $spec.build_id
}
if (!$Version) { throw 'Could not determine release version.' }
$tag = if ($Version.StartsWith('v')) { $Version } else { 'v' + $Version }

$gh = (Get-Command gh -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1)
if (!$gh) {
    $candidate = 'C:\Program Files\GitHub CLI\gh.exe'
    if (Test-Path -LiteralPath $candidate) { $gh = $candidate }
}
if (!$gh) { throw 'GitHub CLI (gh) is required.' }
& $gh auth status | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'GitHub CLI is not authenticated. Run gh auth login first.' }

$assets = @('AutoGuard.exe', 'AutoGuard.exe.sha256', 'AutoGuard.zip', 'AutoGuard.zip.sha256')
foreach ($name in $assets) {
    $full = Join-Path $root $name
    if (!(Test-Path -LiteralPath $full -PathType Leaf)) { throw ('Missing release asset: ' + $name + '. Run deliver.ps1 first.') }
}

foreach ($bin in @('AutoGuard.exe', 'AutoGuard.zip')) {
    $actual = (Get-FileHash -LiteralPath (Join-Path $root $bin) -Algorithm SHA256).Hash.ToLowerInvariant()
    $recorded = ((Get-Content -LiteralPath (Join-Path $root ($bin + '.sha256')) -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
    if ($actual -ne $recorded) { throw ('Checksum mismatch for ' + $bin + ': ' + $actual + ' != ' + $recorded) }
}

Push-Location $root
try {
    $existingTag = git tag -l $tag
    if (!$existingTag) {
        git tag -a $tag -m ("AutoGuard " + $tag)
        if ($LASTEXITCODE -ne 0) { throw 'Failed to create git tag.' }
    }
    git push origin $tag
    if ($LASTEXITCODE -ne 0) { throw 'Failed to push git tag to origin.' }

    $repoArgs = @()
    if ($Repo) { $repoArgs = @('--repo', $Repo) }
    $exists = $false
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $gh release view $tag @repoArgs *> $null
    if ($LASTEXITCODE -eq 0) { $exists = $true }
    $ErrorActionPreference = $prevPref

    if ($exists) {
        & $gh release upload $tag (Join-Path $root 'AutoGuard.exe') (Join-Path $root 'AutoGuard.exe.sha256') (Join-Path $root 'AutoGuard.zip') (Join-Path $root 'AutoGuard.zip.sha256') --clobber @repoArgs
        if ($LASTEXITCODE -ne 0) { throw 'Failed to upload assets to existing GitHub release.' }
    } else {
        $notesArgs = if ($Notes) { @('--notes', $Notes) } else { @('--generate-notes') }
        & $gh release create $tag (Join-Path $root 'AutoGuard.exe') (Join-Path $root 'AutoGuard.exe.sha256') (Join-Path $root 'AutoGuard.zip') (Join-Path $root 'AutoGuard.zip.sha256') --title ("AutoGuard " + $tag) @notesArgs @repoArgs
        if ($LASTEXITCODE -ne 0) { throw 'Failed to create GitHub release.' }
    }
    Write-Output ('Published GitHub release ' + $tag)
} finally {
    Pop-Location
}
