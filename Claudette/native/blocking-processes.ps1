$ErrorActionPreference = 'Stop'
$desktop = Join-Path $env:LOCALAPPDATA 'Programs\orca\Orca.exe'
$cli = Join-Path $env:LOCALAPPDATA 'Programs\orca\resources\bin\orca.exe'
$daemonRoot = Join-Path $env:LOCALAPPDATA 'Orca\daemon-host-profiles\'
$comparison = [StringComparison]::OrdinalIgnoreCase
$processes = Get-CimInstance -ClassName Win32_Process -Filter "Name='Orca.exe' OR Name='orcad.exe'" -Property ProcessId,ExecutablePath,CommandLine

foreach ($process in $processes) {
    $path = [string]$process.ExecutablePath
    $command = [string]$process.CommandLine
    if ($path -eq $cli) { continue }
    $isolatedHost = $path.StartsWith($daemonRoot, $comparison)
    if (($path -eq $desktop -or $isolatedHost) -and $command -match '(?:^|\s)--type=crashpad-handler(?:\s|$)') {
        continue
    }
    if ($isolatedHost) {
        $entry = Join-Path (Split-Path -LiteralPath $path) 'resources\app.asar.unpacked\out\main\daemon-entry.js'
        if ($command.Contains($entry, $comparison) -and $command -match '(?:^|\s)--pid-record(?:=|\s)') {
            continue
        }
    }
    $process.ProcessId
}
