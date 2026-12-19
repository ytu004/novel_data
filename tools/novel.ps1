[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('status', 'validate', 'init-chapter', 'init-sandbox', 'context', 'briefing', 'gate', 'sync-indexes')]
    [string]$Command = 'status',
    [int]$Volume = 1,
    [int]$Chapter = 1,
    [string]$Out = '',
    [string]$Label = 'exp-a',
    [switch]$Json
)

$root = Split-Path -Parent $PSScriptRoot
$pyEntry = Join-Path $PSScriptRoot 'novel.py'
$pyArgs = @($pyEntry, '--root', $root)
if ($Json) { $pyArgs += '--json' }

$pyArgs += $Command
switch ($Command) {
    { $_ -in @('init-chapter', 'context', 'briefing', 'gate') } {
        $pyArgs += @('--volume', $Volume, '--chapter', $Chapter)
        if ($Out -and $_ -in @('context', 'briefing')) {
            $pyArgs += @('--out', $Out)
        }
    }
    'init-sandbox' {
        $pyArgs += @('--volume', $Volume, '--chapter', $Chapter, '--label', $Label)
    }
}

& python @pyArgs
exit $LASTEXITCODE
