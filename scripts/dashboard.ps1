$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$plugin = Join-Path $root '.build\client\bin\session-manager-plugin.exe'
if (Test-Path -LiteralPath $plugin) {
    if ((Get-AuthenticodeSignature $plugin).Status -ne 'Valid') { throw 'Invalid Session Manager signature' }
    $env:Path = (Split-Path $plugin) + ';' + $env:Path
}
Get-Command session-manager-plugin -ErrorAction Stop | Out-Null
$instance = $env:AUTOPULSE_RUNNER_INSTANCE_ID
if ([string]::IsNullOrWhiteSpace($instance)) {
    try { $instance = terraform "-chdir=$root\infrastructure" output -raw runner_instance_id } catch { }
    if ($instance -notmatch '^i-[a-f0-9]+$') { $instance = 'i-0b3d1c1d3adb6284f' }
}
if ($instance -notmatch '^i-[a-f0-9]+$') { throw 'Missing runner instance' }
aws ssm start-session --region ap-southeast-2 --target $instance --document-name AWS-StartPortForwardingSession --parameters 'portNumber=8501,localPortNumber=8501'
