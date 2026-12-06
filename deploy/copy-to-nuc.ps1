[CmdletBinding()]
param(
    [string]$NucHost = 'intelnuc',
    [string]$NucUser = 'jkpieters',
    [string]$RemoteAppPath = '/opt/apps/net-worth-check/app'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if ($NucHost -notmatch '^[a-zA-Z0-9.-]+$') {
    throw 'NucHost bevat ongeldige tekens.'
}
if ($NucUser -notmatch '^[a-z_][a-z0-9_-]*$') {
    throw 'NucUser bevat ongeldige tekens.'
}
if ($RemoteAppPath -notmatch '^/[a-zA-Z0-9._/-]+$') {
    throw 'RemoteAppPath moet een absoluut Linux-pad zonder spaties zijn.'
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$archiveName = "net-worth-check-app-$([guid]::NewGuid().ToString('N')).tar.gz"
$localArchive = Join-Path ([System.IO.Path]::GetTempPath()) $archiveName
$remoteArchive = "/home/$NucUser/$archiveName"
$destination = "${NucUser}@${NucHost}"
$buildInfoPath = Join-Path $projectRoot 'BUILD_INFO'

try {
    # Versie-informatie meegeven: op de NUC is geen .git aanwezig.
    $version = (Get-Content -LiteralPath (Join-Path $projectRoot 'VERSION') -TotalCount 1).Trim()
    $commit = (& git -C $projectRoot rev-parse --short HEAD 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $commit) { $commit = 'onbekend' }
    $dirty = (& git -C $projectRoot status --porcelain 2>$null)
    if ($dirty) {
        $commit = "$commit-dirty"
        Write-Warning 'Er zijn niet-gecommitte wijzigingen; de build wordt gemarkeerd als -dirty.'
    }
    $buildDate = Get-Date -Format 'yyyy-MM-dd HH:mm'
    $buildInfo = "version=$version`ncommit=$commit`nbuilt=$buildDate`n"
    [System.IO.File]::WriteAllText($buildInfoPath, $buildInfo, [System.Text.UTF8Encoding]::new($false))
    Write-Host "Versie $version ($commit) van $buildDate"

    Write-Host 'Applicatiebestanden inpakken...'
    & tar `
        -czf $localArchive `
        --exclude='.git' `
        --exclude='.agents' `
        --exclude='.codex' `
        --exclude='__pycache__' `
        --exclude='*.pyc' `
        --exclude='*.sqlite3' `
        --exclude='*.sqlite3-shm' `
        --exclude='*.sqlite3-wal' `
        --exclude='data' `
        --exclude='backups' `
        --exclude='docker-compose.yml' `
        --exclude='docker-compose.synology.yml' `
        --exclude='DEPLOY_TO_SYNOLOGY.md' `
        -C $projectRoot `
        .
    if ($LASTEXITCODE -ne 0) {
        throw "Inpakken is mislukt met exitcode $LASTEXITCODE."
    }

    Write-Host "Uploaden naar $destination..."
    & scp $localArchive "${destination}:${remoteArchive}"
    if ($LASTEXITCODE -ne 0) {
        throw "Uploaden is mislukt met exitcode $LASTEXITCODE."
    }

    Write-Host "Uitpakken in $RemoteAppPath..."
    $remoteCommand = "tar -xzf '$remoteArchive' -C '$RemoteAppPath' && rm -f '$remoteArchive'"
    & ssh $destination $remoteCommand
    if ($LASTEXITCODE -ne 0) {
        throw "Uitpakken op de NUC is mislukt met exitcode $LASTEXITCODE."
    }

    Write-Host "Gereed: de applicatie staat in $RemoteAppPath."
}
finally {
    if (Test-Path -LiteralPath $buildInfoPath) {
        Remove-Item -LiteralPath $buildInfoPath -Force
    }
    if (Test-Path -LiteralPath $localArchive) {
        Remove-Item -LiteralPath $localArchive -Force
    }
}
