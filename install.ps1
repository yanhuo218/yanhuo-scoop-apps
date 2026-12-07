param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9._-]*$')]
    [string]$App,

    [Parameter(Position = 1)]
    [string]$Version,

    [switch]$List
)

$ErrorActionPreference = 'Stop'
$bucketDir = Join-Path $PSScriptRoot 'bucket'
$defaultManifest = Join-Path $bucketDir "$App.json"

if (-not (Test-Path -LiteralPath $defaultManifest)) {
    $available = Get-ChildItem -LiteralPath $bucketDir -Filter '*.json' |
        ForEach-Object { $_.BaseName } | Sort-Object
    $hint = if ($available) { "可用软件：$($available -join ', ')。" } else { '' }
    throw "未找到软件清单 $App。$hint"
}

if (-not $List -and -not $PSBoundParameters.ContainsKey('Version')) {
    scoop install $defaultManifest
    exit $LASTEXITCODE
}

$manifest = Get-Content -LiteralPath $defaultManifest -Raw -Encoding UTF8 | ConvertFrom-Json
$catalog = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'versions.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$rules = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'version-rules.json') -Raw -Encoding UTF8 | ConvertFrom-Json

$appCatalog = $catalog.PSObject.Properties[$App]
if (-not $appCatalog -or -not $appCatalog.Value) {
    throw "软件 $App 尚未在 versions.json 中收录历史版本，请直接省略 -Version 安装默认版本。"
}

$ruleProp = $rules.PSObject.Properties[$App]
$rule = if ($ruleProp) { $ruleProp.Value } else { $null }

$versions = @($appCatalog.Value.PSObject.Properties)
if ($rule) {
    $majorMinProp = $rule.PSObject.Properties['majorMin']
    $majorMaxProp = $rule.PSObject.Properties['majorMax']
    $excludedProp = $rule.PSObject.Properties['excludedVersions']
    $majorMin = if ($majorMinProp) { $majorMinProp.Value } else { $null }
    $majorMax = if ($majorMaxProp) { $majorMaxProp.Value } else { $null }
    $excluded = if ($excludedProp -and $excludedProp.Value) { @($excludedProp.Value) } else { @() }

    $versions = @($versions | Where-Object {
        $name = $_.Name
        if ($excluded.Count -gt 0 -and $name -in $excluded) {
            return $false
        }
        if ($null -ne $majorMin -or $null -ne $majorMax) {
            if ($name -notmatch '^([0-9]+)(?:\.|$)') {
                return $false
            }
            $major = [int]$Matches[1]
            if ($null -ne $majorMin -and $major -lt [int]$majorMin) {
                return $false
            }
            if ($null -ne $majorMax -and $major -gt [int]$majorMax) {
                return $false
            }
        }
        return $true
    })
}

if ($List) {
    if ($versions.Count -eq 0) {
        Write-Output "软件 $App 没有可用的历史版本。"
        exit 0
    }
    foreach ($entry in $versions) {
        $marker = if ($entry.Name -eq $manifest.version) { ' (默认)' } else { '' }
        Write-Output "$($entry.Name)$marker"
    }
    exit 0
}

$release = $versions | Where-Object Name -EQ $Version | Select-Object -First 1

if (-not $release -and $Version -match '^\d+(\.\d+)*$') {
    $escapedPrefix = [regex]::Escape($Version)
    $release = $versions | Where-Object Name -Match "^$escapedPrefix\." | Select-Object -First 1
}

if (-not $release) {
    throw "软件 $App 未收录版本 $Version。可运行 .\install.ps1 -App $App -List 查看可用版本。"
}

foreach ($property in $release.Value.PSObject.Properties) {
    $manifest | Add-Member -NotePropertyName $property.Name -NotePropertyValue $property.Value -Force
}
$manifest.version = $release.Name

$tempDir = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$manifestPath = Join-Path $tempDir "$App.json"
$null = New-Item -ItemType Directory -Path $tempDir
try {
    $json = ($manifest | ConvertTo-Json -Depth 16) + [Environment]::NewLine
    [System.IO.File]::WriteAllText($manifestPath, $json, [System.Text.UTF8Encoding]::new($false))
    scoop install $manifestPath
    exit $LASTEXITCODE
} finally {
    if (Test-Path -LiteralPath $manifestPath) {
        Remove-Item -LiteralPath $manifestPath
    }
    Remove-Item -LiteralPath $tempDir
}
