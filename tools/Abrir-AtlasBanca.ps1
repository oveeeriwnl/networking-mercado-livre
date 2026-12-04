[CmdletBinding(DefaultParameterSetName="Operador")]
param(
    [Parameter(Mandatory=$true, ParameterSetName="Operador")]
    [Parameter(ParameterSetName="Visita")][string]$EstadoLinux,
    [Parameter(Mandatory=$true, ParameterSetName="Visita")][switch]$VisitaLocal,
    [string]$Distribuicao = "Ubuntu",
    [string]$PythonLinux = "python3",
    [ValidateRange(1,65535)][int]$Porta = 5241,
    [switch]$InstalarAtalho,
    [switch]$InicioIntegrado,
    [string]$DiretorioAtalho,
    [switch]$MensagemDeErro,
    [switch]$SomenteArquivo
)
$ErrorActionPreference = "Stop"
trap {
    if ($MensagemDeErro -and -not $SomenteArquivo -and -not $VisitaLocal) {
        Add-Type -AssemblyName System.Windows.Forms
        [void][Windows.Forms.MessageBox]::Show($_.Exception.Message, "Abrir Atlas Banca")
    }
    throw $_.Exception
}
# Os parâmetros persistidos no atalho são somente caminhos, porta e distribuição.
$repo = (Get-Item -LiteralPath $PSScriptRoot).Parent.FullName
if ($Distribuicao -notmatch '^[A-Za-z0-9._-]+$') { throw "Nome de distribuição inválido." }
$linuxPathPattern = '^/[A-Za-z0-9._/-]+$'
$visitFlag = @()
if ($VisitaLocal) {
    if ($InstalarAtalho -or $DiretorioAtalho -or $SomenteArquivo -or $MensagemDeErro) {
        throw "VisitaLocal inicia apenas o servidor do site declarado."
    }
    $InicioIntegrado = $true
    $visitFlag = @('--visita-local')
    $linuxPathPattern = '^/[A-Za-z0-9._ /-]+$'
    if (-not $EstadoLinux) {
        $accountDir = & wsl.exe -d $Distribuicao --cd '~' --exec pwd -P
        if ($LASTEXITCODE -ne 0 -or @($accountDir).Count -ne 1) { throw "Conta WSL indisponível." }
        $EstadoLinux = "$accountDir/.local/state/atlas-visita-$Porta"
    }
    if (-not $PSBoundParameters.ContainsKey('PythonLinux')) {
        $linuxRepo = & wsl.exe -d $Distribuicao --cd $repo --exec pwd -P
        if ($LASTEXITCODE -ne 0 -or @($linuxRepo).Count -ne 1) { throw "Clone indisponível no WSL." }
        $PythonLinux = "$linuxRepo/.venv/bin/python"
    }
}
if ($EstadoLinux -notmatch $linuxPathPattern -or ($PythonLinux -ne 'python3' -and $PythonLinux -notmatch $linuxPathPattern)) {
    throw "Use caminhos Linux absolutos da instalação local."
}
if ($DiretorioAtalho -and -not $InstalarAtalho) { throw "DiretorioAtalho se aplica ao preparo do atalho." }
if ($InstalarAtalho) {
    if ($InicioIntegrado) {
        & wsl.exe -d $Distribuicao --cd $repo --exec env "CAMPUS_STATE_DIR=$EstadoLinux" $PythonLinux -B -m tools.inicio_banca conferir --porta $Porta
        if ($LASTEXITCODE -ne 0) { throw "Conclua o preparo do perfil integrado deste laboratório." }
    }
    $destination = if ($DiretorioAtalho) { (Resolve-Path -LiteralPath $DiretorioAtalho).Path } else { [Environment]::GetFolderPath("DesktopDirectory") }
    $entry = Join-Path $destination "Abrir Atlas Banca.lnk"
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($entry)
    $shell = Get-Command pwsh.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $shell) { $shell = Get-Command powershell.exe -CommandType Application }
    $link.TargetPath = $shell.Source
    $link.Arguments = '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -WindowStyle Hidden -File "' + $PSCommandPath + '" -EstadoLinux "' + $EstadoLinux + '" -Distribuicao "' + $Distribuicao + '" -PythonLinux "' + $PythonLinux + '" -Porta ' + $Porta
    $link.Arguments += " -MensagemDeErro"
    if ($InicioIntegrado) { $link.Arguments += " -InicioIntegrado" }
    $link.WorkingDirectory = $PSScriptRoot
    $link.Description = "Entrar no laboratório Atlas Campus desta conta"
    $link.WindowStyle = 7
    $link.Save()
    Write-Output $entry
    exit 0
}
if ($InicioIntegrado) {
    # O WSL pode escutar em sua própria rede mesmo quando o Windows já serve outro processo.
    $listeners = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | Where-Object LocalPort -eq $Porta)
    foreach ($listener in $listeners) {
        $process = Get-Process -Id $listener.OwningProcess -ErrorAction Stop
        $trustedRelays = @(
            (Join-Path $env:ProgramFiles 'WSL\wslrelay.exe'),
            (Join-Path $env:SystemRoot 'System32\lxss\tools\wslhost.exe')
        )
        if ($listener.LocalAddress -notin @('127.0.0.1','::1') -or $process.Path -notin $trustedRelays) {
            throw "A porta escolhida está ocupada no Windows por outro serviço. Escolha uma porta livre."
        }
    }
    if ($VisitaLocal) {
        & wsl.exe -d $Distribuicao --cd $repo --exec env "CAMPUS_STATE_DIR=$EstadoLinux" $PythonLinux -B -m tools.inicio_banca preparar --porta $Porta @visitFlag
        if ($LASTEXITCODE -ne 0) { throw "Confira o venv, estado privado e a disponibilidade desta porta para visita local." }
    }
    & wsl.exe -d $Distribuicao --cd $repo --exec env "CAMPUS_STATE_DIR=$EstadoLinux" $PythonLinux -B -m tools.inicio_banca garantir --porta $Porta @visitFlag
    if ($LASTEXITCODE -ne 0) { throw "A unidade, porta ou cadastro divergem do perfil integrado. Confira o preparo antes de tentar novamente." }
    # Só emitir o convite depois que a origem Windows responder diretamente como bancada.
    Add-Type -AssemblyName System.Net.Http
    $handler = [Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $handler.AllowAutoRedirect = $false
    $http = [Net.Http.HttpClient]::new($handler)
    $http.Timeout = [TimeSpan]::FromSeconds(2)
    $ready = $false
    try {
        for ($n = 0; $n -lt 12; $n++) {
            try {
                $body = $http.GetStringAsync("http://127.0.0.1:$Porta/api/session").GetAwaiter().GetResult()
                $envelope = ConvertFrom-Json $body
                if ($envelope.mode -ne 'banca' -or $envelope.authorized -ne $false) { break }
                if ($VisitaLocal) {
                    $design = ConvertFrom-Json $http.GetStringAsync("http://127.0.0.1:$Porta/api/scenario").GetAwaiter().GetResult()
                    if ($design.mode -ne 'visita' -or $design.default_site -ne 'site-demo') { break }
                }
                $ready = $true
                break
            } catch {
                Start-Sleep -Milliseconds 250
            }
        }
    } finally { $http.Dispose() }
    if (-not $ready) { throw "O endereço do Windows não confirmou a origem local da bancada. Verifique a porta." }
}
if ($VisitaLocal) {
    Write-Output "http://127.0.0.1:$Porta/"
    return
}
$privateFile = & wsl.exe -d $Distribuicao --cd $repo --exec env "CAMPUS_STATE_DIR=$EstadoLinux" $PythonLinux -m campus.banca --emitir --porta $Porta
if ($LASTEXITCODE -ne 0 -or @($privateFile).Count -ne 1) { throw "Bancada indisponível. Confira a porta e o estado privado." }
$pattern = '^' + [regex]::Escape($EstadoLinux.TrimEnd('/')) + '/\.banca-' + $Porta + '/[a-f0-9]{64}\.html$'
if ($privateFile -cnotmatch $pattern) { throw "A bancada não confirmou o arquivo privado de entrada." }
$linuxPath = "\\wsl.localhost\" + $Distribuicao + $privateFile.Replace('/','\')
$folder = Join-Path ([Environment]::GetFolderPath("LocalApplicationData")) "AtlasCampus\Entradas"
[void][IO.Directory]::CreateDirectory($folder)
if ((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw "Use uma pasta local de entrada sem redirecionamento."
}
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
# Modifica somente a DACL. Set-Acl pode solicitar SeSecurityPrivilege ao reaplicar
# a segurança de um diretório que já existe, inclusive na conta proprietária.
function Test-EntryDacl($security, $identity) {
    $entries = @($security.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier]))
    if (-not $security.AreAccessRulesProtected -or $entries.Count -ne 1) { return $false }
    $entry = $entries[0]
    return ($entry.IdentityReference.Value -eq $identity.Value -and
        $entry.AccessControlType -eq [Security.AccessControl.AccessControlType]::Allow -and
        $entry.FileSystemRights -eq [Security.AccessControl.FileSystemRights]::FullControl -and
        $entry.InheritanceFlags -eq [Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit' -and
        $entry.PropagationFlags -eq [Security.AccessControl.PropagationFlags]::None)
}
$currentAcl = Get-Acl -LiteralPath $folder
if ($currentAcl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $sid.Value) {
    throw "A pasta de entrada precisa pertencer à conta Windows atual."
}
if (-not (Test-EntryDacl $currentAcl $sid)) {
    $grant = '*' + $sid.Value + ':(OI)(CI)F'
    & "$env:SystemRoot\System32\icacls.exe" $folder '/inheritance:r' '/grant:r' $grant | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-EntryDacl (Get-Acl -LiteralPath $folder) $sid)) {
        throw "Não foi possível confirmar acesso exclusivo da conta à pasta de entrada."
    }
}
# A cópia herda somente a DACL do usuário. O nome GUID não contém o convite.
$entryFile = Join-Path $folder (([Guid]::NewGuid().ToString("N")) + ".html")
try {
    $inputFile = [IO.File]::OpenRead($linuxPath)
    try {
        $outputFile = [IO.File]::Open($entryFile, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try { $inputFile.CopyTo($outputFile) } finally { $outputFile.Dispose() }
    } finally { $inputFile.Dispose() }
    if ($SomenteArquivo) {
        Write-Output $entryFile
        return
    }
    $browsers = @(
        (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'),
        (Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Google\Chrome\Application\chrome.exe'),
        (Join-Path $env:LocalAppData 'Google\Chrome\Application\chrome.exe'),
        (Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft\Edge\Application\msedge.exe')
    )
    $browser = $browsers | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    if (-not $browser) { throw "Instale um navegador compatível ou use o login da aplicação." }
    $uri = [Uri]::new($entryFile).AbsoluteUri
    # Um perfil só da bancada evita que o seletor de perfis de navegação interrompa o POST local.
    $profileDir = Join-Path ([Environment]::GetFolderPath("LocalApplicationData")) "AtlasCampus\Navegador"
    if ($env:ATLAS_BANCA_PERFIL_TESTE) {
        if ($env:ATLAS_BANCA_PERFIL_TESTE -cnotmatch '^[0-9a-f]{32}$') { throw "Identificador de perfil de teste inválido." }
        $profileDir = Join-Path ([Environment]::GetFolderPath("LocalApplicationData")) ("AtlasCampus\Navegador-Teste\" + $env:ATLAS_BANCA_PERFIL_TESTE)
    }
    $browserArgs = @("--no-first-run", "--no-default-browser-check", "--user-data-dir=`"$profileDir`"", "--new-window", $uri)
    Start-Process -FilePath $browser -ArgumentList $browserArgs
    $until = [datetime]::UtcNow.AddSeconds(95)
    while ([datetime]::UtcNow -lt $until -and (Test-Path -LiteralPath $linuxPath)) { Start-Sleep -Seconds 1 }
}
finally {
    if (-not $SomenteArquivo -and [IO.File]::Exists($entryFile)) { [IO.File]::Delete($entryFile) }
}
