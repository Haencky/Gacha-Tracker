& {
    $ErrorActionPreference = 'Stop'

    function Get-InstallPath {
        $log = "$env:USERPROFILE\AppData\LocalLow\miHoYo\Genshin Impact\logs\NativeSDK.log"
        if (-not (Test-Path -LiteralPath $log)) { throw "Log file not found. Start the game once." }

        $match = Select-String -LiteralPath $log -Pattern 'config dir is:\s*(.+?), company name' |
            Select-Object -Last 1
        if (-not $match) { throw "Could not find an installation path." }
        $match.Matches[0].Groups[1].Value.Trim()
    }

    function Get-NewestCache {
        $webCaches = Join-Path (Get-InstallPath) "GenshinImpact_Data\webCaches"
        $newest = Get-ChildItem -LiteralPath $webCaches -Directory |
            Where-Object { $_.Name -match '^\d+(\.\d+){1,3}$' } |
            Sort-Object { [version]$_.Name } |
            Select-Object -Last 1
        if (-not $newest) { throw "No web cache found. Open the wish history in game." }
        Join-Path $newest.FullName "Cache\Cache_Data\data_2"
    }

    function Get-GachaUrl {
        $copy = Join-Path $env:TEMP "genshin_cache.tmp"
        try {
            Copy-Item -LiteralPath (Get-NewestCache) -Destination $copy -Force
            $content = Get-Content -LiteralPath $copy -Raw
        } finally {
            Remove-Item -LiteralPath $copy -Force -ErrorAction SilentlyContinue
        }
        $url = [regex]::Matches($content, 'https://[^\s\x00]+/getGachaLog\?[^\s\x00]+') |
            Select-Object -Last 1 -ExpandProperty Value
        if (-not $url) { throw "No URL found. Open the wish history in game." }
        $url
    }

    try {
        $url = Get-GachaUrl
        $response = Invoke-RestMethod -Uri $url -TimeoutSec 15
        if ($response.retcode -eq -101) { throw "URL expired. Reopen the wish history in game." }
        if ($response.retcode -ne 0) { throw "API error $($response.retcode): $($response.message)" }

        Set-Clipboard -Value $url
        Write-Host "URL copied to clipboard!" -ForegroundColor Green
    } catch {
        Write-Host $_.Exception.Message -ForegroundColor Red
    }
}