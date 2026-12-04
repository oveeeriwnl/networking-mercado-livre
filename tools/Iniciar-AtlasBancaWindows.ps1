[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$EstadoLinux,
    [Parameter(Mandatory=$true)][string]$PythonLinux,
    [string]$PythonWindows,
    [string]$Distribuicao = "Ubuntu",
    [ValidateRange(1024,65535)][int]$Porta = 5241,
    [ValidateRange(1024,65535)][int]$PortaInterna = 5256,
    [switch]$PerfilIntegrado,
    [switch]$Fixture
)
$ErrorActionPreference = "Stop"
$repo = (Get-Item -LiteralPath $PSScriptRoot).Parent.FullName
if ($Distribuicao -notmatch '^[A-Za-z0-9._-]+$' -or $Porta -eq $PortaInterna -or ($PerfilIntegrado -and $Fixture)) {
    throw "Confira a distribuição, o modo e as duas portas locais."
}
$linuxPath = '^/[A-Za-z0-9._ /-]+$'
foreach ($path in @($EstadoLinux,$PythonLinux)) {
    if ($path -notmatch $linuxPath -or $path.Split('/') -contains '..' -or $path.EndsWith('/')) {
        throw "Use caminhos absolutos Linux da instalação local."
    }
}
if (-not $PythonWindows) {
    $command = Get-Command pythonw.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command) { throw "Informe o caminho de pythonw.exe instalado na conta Windows." }
    $PythonWindows = $command.Source
}
$PythonWindows = (Resolve-Path -LiteralPath $PythonWindows).Path
if ((Split-Path $PythonWindows -Leaf) -ne "pythonw.exe" -or -not (Test-Path -LiteralPath $PythonWindows -PathType Leaf)) {
    throw "Use pythonw.exe para iniciar o mediador sem janela."
}
$broker = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "atlas_windows_broker.py")).Path
$key = "\\wsl.localhost\" + $Distribuicao + $EstadoLinux.Replace('/','\') + "\.broker-local-key"
$arguments = '-B "' + $broker + '" --porta ' + $Porta + ' --backend-port ' + $PortaInterna + ' --key-file "' + $key + '"'
$existing = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq $Porta)
foreach ($listener in $existing) {
    $process = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $listener.OwningProcess)
    if ($listener.LocalAddress -ne '127.0.0.1' -or $process.ExecutablePath -ne $PythonWindows -or
        -not $process.CommandLine.EndsWith(" " + $arguments, [StringComparison]::Ordinal)) {
        throw "A porta pública já pertence a outro processo. O serviço existente foi preservado."
    }
}
$mode = @()
if ($PerfilIntegrado) { $mode += '--perfil-integrado' }
if ($Fixture) { $mode += '--fixture' }
$wslRepo = $repo
$wslPrefix = "\\wsl.localhost\" + $Distribuicao + "\"
if ($repo.StartsWith($wslPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    $wslRepo = '/' + $repo.Substring($wslPrefix.Length).Replace('\','/')
}
& wsl.exe -d $Distribuicao --cd $wslRepo --exec env "CAMPUS_STATE_DIR=$EstadoLinux" $PythonLinux -B -m tools.inicio_banca_windows --porta $Porta --interna $PortaInterna @mode
if ($LASTEXITCODE -ne 0) { throw "O backend privado WSL não confirmou a partida." }

$started = $null
if (-not $existing) {
    $started = Start-Process -FilePath $PythonWindows -ArgumentList $arguments -WorkingDirectory $repo -WindowStyle Hidden -PassThru
}
Add-Type -AssemblyName System.Net.Http
$handler = [Net.Http.HttpClientHandler]::new()
$handler.UseProxy = $false
$handler.AllowAutoRedirect = $false
$client = [Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromSeconds(2)
$url = "http://127.0.0.1:$Porta"
$ready = $false
try {
    $deadline = [datetime]::UtcNow.AddSeconds(12)
    while ([datetime]::UtcNow -lt $deadline) {
        if ($started -and $started.HasExited) { break }
        try {
            $session = ConvertFrom-Json $client.GetStringAsync("$url/api/session").GetAwaiter().GetResult()
            if ($session.mode -eq 'banca' -and $session.authorized -eq $true) {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 250
        }
    }
} finally {
    $client.Dispose()
    if (-not $ready -and $started -and -not $started.HasExited) { $started.Kill() }
}
if (-not $ready) { throw "A sessão Windows direta não foi comprovada. Confira a porta interna, a conta e o journal privado." }
Write-Output "$url/#bancada"
