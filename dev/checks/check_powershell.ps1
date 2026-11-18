[CmdletBinding()]
param(
    [switch]$Write,

    [Parameter(Mandatory, Position = 0, ValueFromRemainingArguments)]
    [string[]]$SourcePath
)

Import-Module PSScriptAnalyzer -MinimumVersion 1.25.0 -ErrorAction Stop

$unformatted = @(
    foreach ($path in $SourcePath) {
        $source = [IO.File]::ReadAllText($path)
        $formatted = Invoke-Formatter -ScriptDefinition $source
        if ($Write) {
            [IO.File]::WriteAllText($path, $formatted)
        }
        elseif ($source -cne $formatted) {
            $path
        }
    }
)

if ($unformatted) {
    Write-Error "PowerShell files require formatting: $($unformatted -join ', ')"
}

$findings = foreach ($path in $SourcePath) {
    Invoke-ScriptAnalyzer -Path $path -Severity Warning, Error
}

if ($findings -or $unformatted) {
    $findings | Format-Table -AutoSize
    exit 1
}
