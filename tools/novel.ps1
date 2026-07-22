[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('status', 'validate', 'init-chapter', 'context', 'gate')]
    [string]$Command = 'status',
    [int]$Volume = 1,
    [int]$Chapter = 1,
    [string]$Out = ''
)

$root = Split-Path -Parent $PSScriptRoot
$engine = Join-Path $root 'plugins\webnovel-production\scripts\novelctl.ps1'
$arguments = @{
    Command = $Command
    Root = $root
    Volume = $Volume
    Chapter = $Chapter
}
if ($Out) { $arguments.Out = $Out }

& $engine @arguments
exit $LASTEXITCODE
