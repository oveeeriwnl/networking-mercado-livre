# Execute no PowerShell da conta que possui as distribuições. Consultas ao WSL podem acordá-las.
$ErrorActionPreference = 'Stop'
(Get-Date).ToUniversalTime().ToString('o')
(Get-CimInstance Win32_OperatingSystem).Caption
wsl.exe --list --verbose
Get-NetRoute | Select-Object AddressFamily, DestinationPrefix | Sort-Object AddressFamily, DestinationPrefix -Unique
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object LocalPort -eq 5188 | Select-Object LocalAddress, LocalPort
$cisco = '^(vios.*l2|ioll2|i86bi.*l2|cml2?|refplat|iosvl2|x86_64_crb_linux)|iol[-_]l2'
foreach ($folder in 'Downloads','Documents','Desktop') {
    $target = Join-Path $env:USERPROFILE $folder
    if (Test-Path -LiteralPath $target) {
        Get-ChildItem -LiteralPath $target -File -Depth 2 -ErrorAction SilentlyContinue |
            Where-Object Name -Match $cisco | Select-Object Name,Length
    }
}
$probe = @'
printf 'Distro e kernel: '; . /etc/os-release; echo "$PRETTY_NAME"; uname -a | cut -d' ' -f1,3,12
nproc; free -h | head -2; df -h / | tail -1
ls -l /dev/kvm 2>/dev/null || echo sem-KVM
ip -br address; ip -4 route; ip -6 route; ss -H -lnt 'sport = :5188'
for cmd in docker containerlab qemu-system-x86_64; do command -v "$cmd" || true; done
if command -v docker >/dev/null && timeout 5 docker info >/dev/null 2>&1; then
  docker version --format '{{.Client.Version}} / {{.Server.Version}}'
  docker context show
  docker image ls --format '{{.Repository}}:{{.Tag}}'
  docker ps -a --format '{{.Names}} {{.Image}} {{.State}}'
  docker network ls --format '{{.Name}}'
  for id in $(docker network ls -q); do
    docker network inspect "$id" --format '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}'
  done
else
  echo 'Docker indisponível neste contexto'
fi
if command -v containerlab >/dev/null; then containerlab version; fi
find /opt /home /srv /root /var/lib/libvirt/images -xdev -maxdepth 5 \( -iname '*.clab.y*ml' -o -iname '*iol*l2*' -o -iname '*vios*l2*' -o -iname '*qcow2' -o -iname '*refplat*' -o -iname 'x86_64_crb_linux*' \) -print 2>/dev/null | head -100
if [ -f /opt/juniper-evpn/topology.clab.yml ]; then
  grep -E '^name:|^[[:space:]]+(kind|image|network|ipv4-subnet):' /opt/juniper-evpn/topology.clab.yml
fi
'@
$payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($probe.Replace("`r","")))
foreach ($distro in 'Ubuntu','JuniperLab') {
    Write-Host "WSL $distro"
    wsl.exe -d $distro -u root --exec bash -c "echo $payload | base64 -d | bash"
}
