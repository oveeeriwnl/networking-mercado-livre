"""CLI sintética do ensaio de interface. Este módulo não abre sockets."""
import copy
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace

from paramiko import HostKeys

SCENARIO = Path(__file__).resolve().parents[1]/"lab"/"campus"/"scenario.json"


def _default(node,scene):
    vlans = {} if node["role"]=="router" else {"1":"default","901":scene["transit"]["name"],
              "1002":"fddi-default","1003":"token-ring-default","1004":"fddinet-default","1005":"trnet-default"}
    if node["id"]=="access-01":
        vlans.update({"10":"VLAN_DADOS","20":"VOZ_ANTIGA"})
    initial = dict(hostname=node["name"],vlans=vlans)
    return dict(running=initial,startup=copy.deepcopy(initial))


def _folder():
    root = os.environ.get("CAMPUS_DEMO_STATE")
    if not root:
        state=os.environ.get("CAMPUS_STATE_DIR")
        if not state:
            raise ValueError("Selecione o diretório privado da demonstração.")
        root=str(Path(state)/"fixture-ios")
    folder=Path(root)
    if not folder.is_absolute() or folder.resolve()!=folder or any((p/".git").exists() for p in (folder,*folder.parents)):
        raise ValueError("A fixture requer diretório absoluto fora do Git.")
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    info=folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode)!=0o700 or info.st_uid!=os.getuid():
        raise ValueError("O estado da fixture precisa ser privado.")
    return folder


def _read(folder,node,scene):
    path=folder/(node["id"]+".json")
    if not path.exists():
        return _default(node,scene)
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode)!=0o600 or info.st_uid!=os.getuid():
        raise ValueError("Estado sintético inválido.")
    return json.loads(path.read_text(encoding="utf-8"))


class Device:
    evidence_type="fixture"

    def __init__(self,target):
        import fcntl
        self.scene=json.loads(SCENARIO.read_text(encoding="utf-8"))
        self.nodes={node["id"]:node for node in self.scene["nodes"]}
        self.node=self.nodes[target["id"]]
        if self.node["ip"]!=target["ip"] or self.node["role"]!=target["role"]:
            raise ValueError("Perfil de demonstração desconhecido.")
        keys=HostKeys(str(target["known_hosts"])).lookup(target["ip"])
        if not keys or len(keys)!=1:
            raise ValueError("Uma chave pública sintética por endereço é obrigatória.")
        key=next(iter(keys.values()))
        self.remote_conn=SimpleNamespace(transport=SimpleNamespace(get_remote_server_key=lambda:key))
        self.folder=_folder()
        self.lock=os.open(self.folder/(self.node["id"]+".lock"),os.O_CREAT|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        try:
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.state=_read(self.folder,self.node,self.scene)
        except BaseException:
            os.close(self.lock)
            raise
        self.in_config=False
        self.vid=None

    def disconnect(self):
        if self.lock is not None:
            os.close(self.lock)
            self.lock=None

    def store(self):
        fd,name=tempfile.mkstemp(dir=self.folder,prefix=".em-gravacao-")
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as stream:
                json.dump(self.state,stream,ensure_ascii=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name,self.folder/(self.node["id"]+".json"))
        finally:
            Path(name).unlink(missing_ok=True)

    def peers(self):
        for link in self.scene["links"]:
            if self.node["id"] not in (link["a"],link["b"]):
                continue
            side,other=("a","b") if link["a"]==self.node["id"] else ("b","a")
            peer=self.nodes[link[other]]
            hostname=_read(self.folder,peer,self.scene)["running"]["hostname"]
            yield link[side+"_port"],hostname,link[other+"_port"],link

    def configuration(self,source):
        cfg=self.state[source]
        router=self.node["role"]=="router"
        lines=["! Fixture de CLI do campus", "version 17.12","hostname "+cfg["hostname"],"!"]
        if not router:
            lines.append("vtp mode transparent")
            for vid,name in sorted(cfg["vlans"].items(),key=lambda item:int(item[0])):
                if vid not in {"1","1002","1003","1004","1005"}:
                    lines.extend(["vlan "+vid," name "+name,"!"])
        lines.extend(["vrf definition clab-mgmt"," address-family ipv4"," exit-address-family","!",
                      "interface Ethernet0/0"," description GERENCIA"])
        if not router:
            lines.append(" no switchport")
        lines.extend([" vrf forwarding clab-mgmt"," ip address "+self.node["ip"]+" 255.255.255.240"," no shutdown","!"])
        for local,_,_,link in self.peers():
            lines += ["interface "+local," description "+link["mode"]]
            if not router:
                lines.extend([" switchport mode trunk"," switchport trunk allowed vlan "+",".join(map(str,link["allowed_vlans"]))])
            lines += [" no shutdown","!"]
        if self.node["role"] == "access":
            for number, admin in ((2, "shutdown"), (3, "no shutdown")):
                lines.extend([f"interface Ethernet0/{number}", f" description BANCADA-{number}",
                              " switchport mode access", " switchport access vlan 1", " " + admin, "!"])
        if router:
            lines.extend(["interface Ethernet0/1.901"," encapsulation dot1Q 901",
                          " ip address "+self.node["transit_ip"]+" 255.255.255.248","!",
                          "interface Loopback0"," ip address "+self.scene["loopback"]["address"]+" 255.255.255.255","!"])
        else:
            lines.extend(["interface Vlan901"," ip address "+self.node["transit_ip"]+" 255.255.255.248","!"])
        lines.extend(["line vty 0 4"," transport input ssh","!","end"])
        return "\n".join(lines)

    def telemetry(self):
        result=[]
        for line in self.configuration("running").splitlines():
            if line.startswith("interface "):
                port = line[10:]
                state = "up, line protocol is up"
                if self.node["role"] == "access":
                    state = {"Ethernet0/2":"administratively down, line protocol is down",
                             "Ethernet0/3":"down, line protocol is down (notconnect)"}.get(port, state)
                result.append(port+" is "+state)
            elif line.startswith(" description "):
                result.append("  Description: "+line[13:])
        return "\n".join(result)

    def find_prompt(self):
        return self.state["running"]["hostname"] + "#"

    def send_command(self,cmd,**kwargs):
        reply = self.reply(cmd)
        if kwargs.get("strip_prompt") is False:
            frame = reply + "\n" + self.find_prompt() if reply else self.find_prompt()
            return cmd + "\n" + frame if kwargs.get("strip_command") is False else frame
        return reply

    def reply(self,cmd):
        if cmd == "terminal length 0":
            return ""
        cfg=self.state["running"]
        if cmd=="show version":
            return ("Cisco IOS Software, Campus Fixture Software, Version SIMULADA\n"
                    "Processor board ID DEMO-"+self.node["id"].upper())
        if cmd in {"show running-config","show startup-config"}:
            return self.configuration("running" if cmd=="show running-config" else "startup")
        if cmd=="show vlan brief" and self.node["role"]!="router":
            lines=["VLAN Name                             Status    Ports","---- -------------------------------- --------- ----------------"]
            lines.extend(f"{vid:<4} {name:<32} active" for vid,name in sorted(cfg["vlans"].items(),key=lambda it:int(it[0])))
            return "\n".join(lines)
        if cmd=="show vtp status":
            return "VTP Operating Mode : Transparent"
        if cmd=="show interfaces switchport" and self.node["role"]!="router":
            groups=["Name: Et0/0\nSwitchport: Disabled"]
            for local,_,_,link in self.peers():
                short=local.replace("Ethernet","Et")
                allowed=",".join(map(str,link["allowed_vlans"]))
                groups.append(f"Name: {short}\nSwitchport: Enabled\nOperational Mode: trunk\n"
                              f"Access Mode VLAN: 1 (default)\nTrunking Native Mode VLAN: 1 (default)\n"
                              f"Trunking VLANs Enabled: {allowed}")
            if self.node["role"] == "access":
                for number in (2, 3):
                    groups.append(f"Name: Et0/{number}\nSwitchport: Enabled\nOperational Mode: down\n"
                                  "Access Mode VLAN: 1 (default)")
            return "\n\n".join(groups)
        if cmd=="show interfaces":
            return self.telemetry()
        if cmd=="show cdp neighbors detail":
            return "\n".join("------------\nDevice ID: "+peer+"\nInterface: "+local+
                             ", Port ID (outgoing port): "+remote for local,peer,remote,_ in self.peers())
        if cmd=="show lldp neighbors detail":
            return "% LLDP is not enabled"
        if not self.in_config:
            return "% Invalid input"
        if cmd=="end":
            self.in_config=False
            self.vid=None
        elif cmd=="exit":
            self.vid=None
        elif cmd.startswith("vlan "):
            self.vid=str(int(cmd[5:]))
            cfg["vlans"].setdefault(self.vid,f"VLAN{int(self.vid):04d}")
            self.store()
        elif cmd.startswith("name ") and self.vid:
            cfg["vlans"][self.vid]=cmd[5:]
            self.store()
        elif cmd.startswith("hostname "):
            cfg["hostname"]=cmd[9:]
            self.store()
        else:
            return "% Invalid input"
        return cfg["hostname"]+("(config)#" if self.in_config else "#")

    def enable(self):
        return None

    def config_mode(self):
        self.in_config=True

    def check_config_mode(self):
        return self.in_config

    def set_base_prompt(self):
        return self.state["running"]["hostname"]

    def save_config(self,cmd):
        if cmd!="write memory":
            return "% Invalid input"
        self.state["startup"]=copy.deepcopy(self.state["running"])
        self.store()
        return "Building configuration...\n[OK]"


def connect(target):
    return Device(target)
