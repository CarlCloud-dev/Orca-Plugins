$ErrorActionPreference = 'Stop'
$desktop = Join-Path $env:LOCALAPPDATA 'Programs\orca\Orca.exe'
$cli = Join-Path $env:LOCALAPPDATA 'Programs\orca\resources\bin\orca.exe'
$cliEntry = Join-Path $env:LOCALAPPDATA 'Programs\orca\resources\app.asar.unpacked\out\cli\index.js'
$desktopArg = [regex]::Escape($desktop)
$cliEntryArg = [regex]::Escape($cliEntry)
$cliCommand = "^(?:`"$desktopArg`"|$desktopArg)\s+(?:`"$cliEntryArg`"|$cliEntryArg)(?:\s|$)"
$daemonRoot = Join-Path $env:LOCALAPPDATA 'Orca\daemon-host-profiles\'
$comparison = [StringComparison]::OrdinalIgnoreCase
$processes = Get-CimInstance -ClassName Win32_Process -Filter "Name='Orca.exe' OR Name='orcad.exe'" -Property ProcessId,ParentProcessId,ExecutablePath,CommandLine
$cliLaunchers = @($processes | Where-Object ExecutablePath -EQ $cli | ForEach-Object ProcessId)

foreach ($process in $processes) {
    $path = [string]$process.ExecutablePath
    $command = [string]$process.CommandLine
    if ($path -eq $cli) { continue }
    if ($path -eq $desktop -and $process.ParentProcessId -in $cliLaunchers -and $command -match $cliCommand) {
        continue
    }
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
