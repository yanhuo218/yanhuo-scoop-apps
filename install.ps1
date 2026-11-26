param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._-]*$')]
    [string]$App,

    [Parameter(Position = 1)]
    [string]$Version
)

$ErrorActionPreference = 'Stop'
$defaultManifest = Join-Path $PSScriptRoot "bucket\$App.json"

if (-not $PSBoundParameters.ContainsKey('Version')) {
    scoop install $defaultManifest
    exit $LASTEXITCODE
}

$manifest = Get-Content -LiteralPath $defaultManifest -Raw -Encoding UTF8 | ConvertFrom-Json
$catalog = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'versions.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$rules = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'version-rules.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$rule = $rules.$App
$versions = $catalog.$App.PSObject.Properties
if ($rule) {
    $versions = $versions | Where-Object {
        $_.Name -match '^([0-9]+)\.' -and
            [int]$Matches[1] -ge $rule.majorMin -and
            [int]$Matches[1] -le $rule.majorMax -and
            $_.Name -notin $rule.excludedVersions
    }
}
$release = $versions | Where-Object Name -EQ $Version | Select-Object -First 1

if (-not $release -and $Version -match '^\d+$') {
    $release = $versions | Where-Object Name -Match "^$Version\.\d+(\.\d+){0,2}$" |
        Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1
}

if (-not $release) {
    throw "软件 $App 未收录版本 $Version。"
}

foreach ($property in $release.Value.PSObject.Properties) {
    $manifest | Add-Member -NotePropertyName $property.Name -NotePropertyValue $property.Value -Force
}
$manifest.version = $release.Name

$tempDir = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$manifestPath = Join-Path $tempDir "$App.json"
$null = New-Item -ItemType Directory -Path $tempDir
try {
    $manifest | ConvertTo-Json -Depth 16 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    scoop install $manifestPath
    exit $LASTEXITCODE
} finally {
    if (Test-Path -LiteralPath $manifestPath) {
        Remove-Item -LiteralPath $manifestPath
    }
    Remove-Item -LiteralPath $tempDir
}
