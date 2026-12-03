[CmdletBinding(DefaultParameterSetName='Console')]
param(
    [Parameter(Mandatory=$true,ParameterSetName='Instalar')][switch]$InstalarAtalhos,
    [Parameter(Mandatory=$true,ParameterSetName='Console')][ValidateSet('S1','S2')][string]$No,
    [Parameter(Mandatory=$true,ParameterSetName='Console')][Guid]$Projeto,
    [Parameter(ParameterSetName='Console')][switch]$Verificar,
    [ValidatePattern('^[A-Za-z0-9._-]+$')][string]$Distribuicao='Ubuntu',
    [string]$PythonLinux='',
    [string]$EstadoLinux=''
)
$ErrorActionPreference='Stop'
$repo=(Get-Item -LiteralPath $PSScriptRoot).Parent.FullName
$userId=& wsl.exe -d $Distribuicao --exec /usr/bin/id -u
if ($LASTEXITCODE -ne 0 -or "$userId" -notmatch '^[1-9][0-9]{0,8}$') { throw 'Selecione uma distribuicao cujo operador padrao seja um usuario sem privilegios.' }
$linuxHome=& wsl.exe -d $Distribuicao --exec /usr/bin/python3 -I -c 'from pathlib import Path; print(Path.home())'
if ($LASTEXITCODE -ne 0 -or "$linuxHome" -notmatch '^/[A-Za-z0-9._/-]+$') { throw 'Pasta do operador indisponivel.' }
if (-not $EstadoLinux) { $EstadoLinux="$linuxHome/.local/share/atlas-galpao-banca" }
if (-not $PythonLinux) { $PythonLinux="$linuxHome/.local/share/atlas-gns3-aceite/venv/bin/python" }
foreach ($path in @($EstadoLinux,$PythonLinux)) {
    if ($path -notmatch '^/[A-Za-z0-9._/-]+$' -or $path.Split('/') -contains '..') { throw 'Use caminhos Linux absolutos da instalacao.' }
}
# O interpretador de sistema so entra como root para abrir o namespace do gns3server.
# A consulta ao controlador e a abertura do console rodam com a conta do operador.
$preflight=@'
import fcntl, json, os, pwd, stat, subprocess, sys, uuid
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

def need(ok, msg):
    if not ok:
        raise SystemExit(msg)

class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise SystemExit('O controlador redirecionou a consulta; console recusado.')

def start():
    mode, uid, state, python, requested, node = sys.argv[1:]
    owner = pwd.getpwuid(int(uid))
    root = Path(state)
    need(root.is_absolute() and root.resolve() == root and root.stat().st_uid == owner.pw_uid
         and stat.S_IMODE(root.stat().st_mode) == 0o700, 'Estado privado do galpao invalido.')
    for name in ('ns.pid', 'id'):
        info = (root / name).lstat()
        need(stat.S_ISREG(info.st_mode) and info.st_uid == owner.pw_uid and not info.st_mode & 0o022
             and info.st_nlink == 1 and info.st_size < 128, 'Registro local do projeto/controlador invalido.')
    pinned = str(uuid.UUID((root / 'id').read_text().strip()))
    need(requested == '-' or pinned == str(uuid.UUID(requested)), 'UUID mudou; confira/reinstale os atalhos.')
    rawpid = (root / 'ns.pid').read_text().strip()
    need(rawpid.isascii() and rawpid.isdigit() and int(rawpid) > 1, 'PID do controlador invalido.')
    process = os.open('/proc/' + rawpid, os.O_RDONLY | os.O_DIRECTORY)
    def read_proc(name):
        with os.fdopen(os.open(name, os.O_RDONLY, dir_fd=process), 'rb') as stream:
            return stream.read(8192)
    need(os.fstat(process).st_uid == owner.pw_uid and read_proc('comm').strip() == b'gns3server',
         'PID fora do controlador do operador.')
    args = read_proc('cmdline').decode().split(chr(0))
    need(any(a == '--config' and b == str(root / 'server.conf') for a, b in zip(args, args[1:])),
         'O controlador pertence a outra configuracao.')
    net = os.open('ns/net', os.O_RDONLY, dir_fd=process)
    need(os.fstat(net).st_ino != os.stat('/proc/self/ns/net').st_ino, 'Namespace compartilhado; console recusado.')
    os.setns(net, os.CLONE_NEWNET)
    os.close(net)
    os.close(process)
    os.setgroups([])
    os.setgid(owner.pw_gid)
    os.setuid(owner.pw_uid)
    need(os.geteuid() != 0, 'Falha ao reduzir privilegios.')
    os.environ.clear()
    os.environ.update(HOME=owner.pw_dir, USER=owner.pw_name, LOGNAME=owner.pw_name,
                      PATH='/usr/local/bin:/usr/bin:/bin', TERM='xterm-256color', LANG='C.UTF-8')
    opener = build_opener(ProxyHandler({}), LocalOnly())
    base = 'http://127.0.0.1:3080/v2/projects/' + pinned
    def fetch(url):
        with opener.open(url, timeout=4) as reply:
            return json.load(reply)
    project = fetch(base)
    need(project['project_id'] == pinned and project['name'] in ('Atlas-Galpao-S1-S2', 'Atlas-Galpao-Linux')
         and project['status'] == 'opened', 'O UUID nao identifica o galpao aberto.')
    records = fetch(base + '/nodes')
    def switch(key):
        matches = [n for n in records if n['name'] == key]
        need(len(matches) == 1, 'Nome de switch ausente ou ambiguo.')
        n = matches[0]
        boot = n.get('properties', {}).get('kernel_command_line', '').split()
        need(n['project_id'] == pinned and n['node_type'] == 'qemu' and n['compute_id'] == 'local'
             and 'atlas.galpao=1' in boot and 'atlas.role=' + key in boot and n['status'] == 'started'
             and n['console_type'] == 'telnet' and type(n['console']) is int and 1 <= n['console'] <= 65535,
             'A VM esperada nao esta iniciada com o perfil serial do galpao.')
        return n
    if mode == 'install':
        for key in ('S1', 'S2'):
            switch(key)
        print(pinned)
        return
    chosen = switch(node)
    if mode == 'check':
        print('Confirmado: ' + node + ' | Linux/QEMU | serial GNS3 | projeto ' + pinned)
        return
    lock = os.open(root / ('console-' + node + '.lock'), os.O_NOFOLLOW | os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('Este console ja tem um atalho aberto.')
    check = subprocess.run(['/usr/bin/ss', '-Hnt', 'state', 'established', 'sport', '=', ':' + str(chosen['console'])],
                           capture_output=True, text=True, timeout=4)
    need(check.returncode == 0 and not check.stdout.strip(), 'Console ocupado ou uso nao verificavel; tente apos a coleta.')
    os.set_inheritable(lock, True)
    print('Abrindo console serial de ' + node + ' no Galpao Linux.', flush=True)
    cli = str(Path.cwd() / 'lab/gns3/linux/console_galpao.py')
    os.execv(python, [python, '-I', '-B', cli, '--projeto', pinned, node])

try:
    start()
except (OSError, ValueError, KeyError, TypeError, TimeoutError) as exc:
    raise SystemExit('Confira o GNS3 do galpao e o cadastro local (' + type(exc).__name__ + ').')
'@
function Invoke-ConsoleLinux([string]$Mode, [string]$Requested, [string]$Device) {
    & wsl.exe -d $Distribuicao -u root --cd $repo --exec /usr/bin/python3 -I -c $preflight $Mode $userId $EstadoLinux $PythonLinux $Requested $Device
    if ($LASTEXITCODE -ne 0) { throw 'Preflight ou console terminou com erro.' }
}
if ($InstalarAtalhos) {
    $id=Invoke-ConsoleLinux 'install' '-' '-'
    if (@($id).Count -ne 1 -or "$id" -notmatch '^[a-f0-9-]{36}$') { throw 'O projeto nao confirmou um UUID.' }
    $desktop=[Environment]::GetFolderPath('DesktopDirectory')
    $shell=New-Object -ComObject WScript.Shell
    foreach ($device in @('S1','S2')) {
        $entry=Join-Path $desktop ("Atlas Galpao - Console $device.lnk")
        $link=$shell.CreateShortcut($entry)
        $description="Console serial Atlas do galpao - $device"
        if ((Test-Path -LiteralPath $entry) -and ($link.Description -ne $description -or -not $link.Arguments.Contains($PSCommandPath))) {
            throw 'O atalho existente pertence a outra instalacao.'
        }
        $link.TargetPath=(Get-Process -Id $PID).Path
        $link.Arguments='-NoProfile -File "' + $PSCommandPath + '" -No ' + $device + ' -Projeto ' + $id + ' -Distribuicao "' + $Distribuicao + '" -PythonLinux "' + $PythonLinux + '" -EstadoLinux "' + $EstadoLinux + '"'
        $link.WorkingDirectory=$repo
        $link.Description=$description
        $link.WindowStyle=1
        $link.Save()
        Write-Output $entry
    }
    return
}
if ($Verificar) { Invoke-ConsoleLinux 'check' $Projeto.ToString() $No; return }
$Host.UI.RawUI.WindowTitle="Atlas Campus | Galpao Linux | Console $No"
Invoke-ConsoleLinux 'open' $Projeto.ToString() $No
