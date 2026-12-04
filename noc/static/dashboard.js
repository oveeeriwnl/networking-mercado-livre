import {mountPortal} from "./portal.js";
import {Chassis} from "./chassis.js";

const el=id=>document.getElementById(id);
const labels={up:"Ativa",down:"Inativa","admin-down":"Desativada (adm.)",unknown:"Desconhecido"};
const numberOrder=(a,b)=>String(a).localeCompare(String(b),"pt-BR",{numeric:true});
const sortKeys=obj=>Object.keys(obj||{}).sort(numberOrder);
const own=(obj,key)=>Object.prototype.hasOwnProperty.call(obj||{},key);
const show=(v,empty="Desconhecido")=>v===null||v===undefined||v===""?empty:
  typeof v==="object"?JSON.stringify(v):String(v);
const modeLabel=m=>({access:"Access",trunk:"Trunk"}[m]||show(m));
const dom=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
const option=(value,label)=>new Option(label,value);
const state={inventory:[],endpoints:[],target:null,data:null,ports:[],port:null,filter:"",ticket:null,epoch:0,busy:false};
const chassis=new Chassis(name=>selectPort(name));
const operationOptions=[...el("kind").options].map(o=>[o.value,o.textContent]);
const escapePart=value=>encodeURIComponent(String(value));
const targetURL=()=>"/api/targets/"+escapePart(state.target.id);
const csrf=document.querySelector('meta[name="noc-token"]').content;

async function request(url,payload) {
  const options={headers:{Accept:"application/json"},credentials:"same-origin",cache:"no-store"};
  if(payload!==undefined){
    options.method="POST";options.headers["Content-Type"]="application/json";options.headers["X-NOC-Token"]=csrf;
    options.body=JSON.stringify(payload);
  }
  const response=await fetch(url,options);
  const data=await response.json().catch(()=>{throw new Error("A resposta HTTP não contém o JSON do painel (HTTP "+response.status+").");});
  if(!response.ok||data.error){const err=new Error(data.error||"Falha HTTP "+response.status);err.data=data;throw err;}
  return data;
}
function notice(text="",bad=false) {
  const n=el("notice");n.textContent=text;n.hidden=!text;n.classList.toggle("error",bad);
}
function controls() {
  el("refresh").disabled=!state.target||state.busy;
  el("register-open").disabled=state.busy;
  el("preview").disabled=state.busy||!state.data||!el("kind").options.length;
  el("apply").disabled=state.busy||!state.ticket;
  for(const b of el("targets").querySelectorAll("button")) b.disabled=state.busy;
  for(const n of el("operation").querySelectorAll("input,select")) n.disabled=state.busy;
  portal.validationControls();
}
function invalidate() {state.ticket=null;el("review").hidden=true;controls();}
function resetReport() {
  el("outcome").hidden=true;el("checks").replaceChildren();
  el("rpcs").closest("details").open=false;
  el("rpc-note").textContent="Aguardando aplicação de uma operação.";
  el("rpcs").replaceChildren();
}
function rpcReport(rpc,recovery) {
  el("rpcs").closest("details").open=Boolean(rpc?.length||recovery);
  el("rpc-note").textContent=recovery?show(recovery):(rpc?.length?"RPCs informados pelo servidor.":"Sem RPCs de aplicação registrados.");
  el("rpcs").replaceChildren(...(Array.isArray(rpc)?rpc:[]).map(x=>dom("li",show(x))));
}
function statusOf(config,oper) {
  if(config.enabled===false||oper==="admin-down"||oper==="administratively-down") return "admin-down";
  return oper==="up"?"up":oper==="down"?"down":"unknown";
}
function portVlans(config) {
  if(config.mode==="access"&&config.access_vlan!=null) return [String(config.access_vlan)];
  if(config.mode==="trunk"&&Array.isArray(config.trunk_vlans)) return config.trunk_vlans.map(String);
  return [];
}
function portList(data) {
  const cfg=data.config?.interfaces||{},ops=data.state?.interfaces||{};
  return [...new Set([...Object.keys(cfg),...Object.keys(ops)])].sort(numberOrder).map(name=>{
    const config=cfg[name]||{},observed=ops[name]||{},oper=String(observed.oper_status||"").toLowerCase();
    const status=statusOf(config,oper);
    return {name,config,observed,status,label:labels[status],vlans:portVlans(config)};
  });
}
function statusChip(s){
  const chip=dom("span",undefined,"status");chip.append(dom("i",undefined,"dot "+s),document.createTextNode(labels[s]));
  return chip;
}
el("legend").replaceChildren(...Object.keys(labels).map(statusChip));
function renderInventory() {
  el("targets").replaceChildren();
  for(const t of state.inventory) {
    const b=dom("button",undefined,"target");b.type="button";
    b.setAttribute("aria-current",String(String(t.id)===String(state.target?.id)));
    b.append(dom("strong",t.name),dom("small",t.ip));
    b.onclick=()=>loadTarget(t);el("targets").append(b);
  }
  el("inventory-count").textContent=String(state.inventory.length);
  el("inventory-empty").textContent="Cadastre o primeiro equipamento para consultar o laboratório.";
  el("inventory-empty").hidden=state.inventory.length>0;
  controls();
}
async function readInventory(pickId=null) {
  const data=await request("/api/inventory");
  state.inventory=data.targets||[];state.endpoints=data.endpoints||[];
  renderInventory();
  const target=state.inventory.find(t=>String(t.id)===String(pickId))||state.inventory[0];
  if(target) await loadTarget(target);
}
async function loadTarget(t) {
  if(state.busy) return;
  const epoch=++state.epoch;
  const previousId=state.target?.id;
  state.target=t;state.data=null;portal.reset();
  if(previousId!==t.id){state.port=null;state.filter="";}
  invalidate();resetReport();renderInventory();
  el("workspace").hidden=true;
  el("device-name").textContent=t.name;el("device-id").textContent=t.ip;
  notice("Consultando o equipamento por NETCONF…");
  try {
    const data=await request(targetURL());
    if(epoch!==state.epoch) return;
    state.data=data;renderData();
    notice();
  }catch(error){if(epoch===state.epoch) notice(error.message,true);}
  controls();
}
function fact(caption,value,mismatch=false) {
  const s=dom("span",caption+" ");s.append(dom("b",show(value),mismatch?"different":undefined));return s;
}
function renderData(){
  const d=state.data,t=state.target;
  state.ports=portList(d);
  el("device-name").textContent=d.config?.hostname||t.name;
  el("device-id").textContent=t.name+" / "+t.ip;
  el("read-at").textContent="Leitura "+new Date().toLocaleTimeString("pt-BR");
  el("metric-total").textContent=String(state.ports.length);
  el("metric-up").textContent=String(state.ports.filter(p=>p.status==="up").length);
  el("metric-vlans").textContent=String(Object.keys(d.config?.vlans||{}).length);
  document.querySelectorAll(".panel-context").forEach(n=>{n.textContent=t.name+" · "+t.ip;});
  const actual=d.state?.serial_observed??d.state?.serial;
  const profile=String(d.profile||"");
  const isJunos=profile.toLowerCase().includes("junos");
  el("model-label").textContent=isJunos?"Junos PTX · interfaces virtuais":"Switch Linux · interfaces virtuais";
  if(isJunos)el("metric-vlans").textContent="—";
  const allowed=Array.isArray(d.allowed_operations)?d.allowed_operations:isJunos?["hostname"]:operationOptions.map(o=>o[0]);
  const kinds=el("kind"),previousKind=kinds.value;
  kinds.replaceChildren(...operationOptions.filter(([key])=>allowed.includes(key)).map(([key,label])=>option(key,label)));
  if(allowed.includes(previousKind))kinds.value=previousKind;
  const serialDiff=actual!=null && t.serial!=null && String(actual)!==String(t.serial);
  el("facts").replaceChildren(fact("Hostname lido",d.config?.hostname),fact("SN declarado",t.serial),fact("SN observado",actual,serialDiff));
  if(profile) el("facts").append(fact("Perfil",profile));
  if(d.state?.model)el("facts").append(fact("Modelo lido",d.state.model));
  if(d.state?.version)el("facts").append(fact("Versão lida",d.state.version));
  if(d.state?.serial_scope) el("facts").append(fact("Escopo do serial",d.state.serial_scope));
  if(serialDiff) el("facts").append(fact("Identidade","Serial divergente",true));
  if(el("op-target"))el("op-target").textContent=t.name+" · "+t.ip;
  chassis.deviceName=String(d.config?.hostname||t.name);
  chassis.logical=isJunos;
  el("workspace").hidden=false;
  const vlans=d.config?.vlans||{};
  const vids=[...new Set([...Object.keys(vlans),...state.ports.flatMap(p=>p.vlans)])].sort(numberOrder);
  el("vlan-filter").replaceChildren(option("","Todas"),...vids.map(v=>option(v,v+(own(vlans,v)?" · "+vlans[v]:""))));
  if(!vids.includes(state.filter)) state.filter="";
  el("vlan-filter").value=state.filter;
  const body=el("vlans-body");body.replaceChildren();
  for(const id of sortKeys(vlans)){
    const tr=dom("tr");tr.append(dom("td",id),dom("td",show(vlans[id])),
      dom("td",state.ports.filter(p=>p.vlans.includes(id)).map(p=>p.name).join(", ")||"Nenhuma associação lida"));body.append(tr);
  }
  el("vlan-count").textContent=isJunos&&!allowed.includes("vlan")?"Sem informação no perfil":String(Object.keys(vlans).length);
  el("capabilities").replaceChildren(...(d.capabilities||[]).map(c=>dom("li",show(c))));
  renderPorts();
  operationFields();
  portal.update(d);
  controls();
}
function renderPorts(){
  const visible=state.ports.filter(p=>!state.filter||p.vlans.includes(state.filter));
  if(!visible.some(p=>p.name===state.port)) state.port=visible[0]?.name??null;
  const sel=el("port-select");sel.replaceChildren(...visible.map(p=>option(p.name,p.name)));
  sel.disabled=!visible.length;sel.value=state.port||"";
  const body=el("ports-body");body.replaceChildren();
  for(const p of visible) {
    const tr=dom("tr");if(p.name===state.port) tr.className="selected-row";
    const btn=dom("button",p.name,"link");btn.type="button";btn.onclick=()=>selectPort(p.name);
    btn.setAttribute("aria-pressed",String(p.name===state.port));
    const a=dom("td"),b=dom("td");a.append(btn);b.append(statusChip(p.status));
    tr.append(a,b,dom("td",modeLabel(p.config.mode)),dom("td",p.vlans.join(", ")||"—"));body.append(tr);
  }
  el("ports-empty").hidden=visible.length>0;
  chassis.setPorts(state.ports.map(p=>({...p,matches:!state.filter||p.vlans.includes(state.filter)})),state.port);
  const p=visible.find(v=>v.name===state.port), dl=el("port-fields");dl.replaceChildren();
  if(!p) return;
  const cfg=p.config,obs=p.observed,peer=obs.peer||null;
  const isJunos=state.data?.profile==="junos-ptx-lab";
  const adminLabel=isJunos?"Admin. na telemetria":"Admin. configurado";
  const rows=[["Descrição",show(cfg.description,"Sem descrição lida")],[adminLabel,cfg.enabled===true?"Habilitada":cfg.enabled===false?"Desabilitada":"Desconhecido"],
    ["Operacional lido",show(obs.oper_status)],["Modo local",modeLabel(cfg.mode)],["VLANs locais",p.vlans.join(", ")||"Sem associação lida"],
    ["Pacotes RX / TX",show(obs.rx_packets,"—")+" / "+show(obs.tx_packets,"—")],["Lado remoto",peer?show(peer.device)+" / "+show(peer.interface):"Desconhecido"]];
  if(obs.admin_status) rows.push(["Admin. lido",String(obs.admin_status)]);
  if(Array.isArray(obs.addresses)&&obs.addresses.length) rows.push(["Endereços lidos",obs.addresses.join(", ")]);
  if(peer){
    const remoteVlans=portVlans(peer).sort(numberOrder),localVlans=[...p.vlans].sort(numberOrder);
    rows.push(["Evidência do par",show(peer.source)],["Operacional remoto",show(peer.oper_status)],
      ["Modo remoto",modeLabel(peer.mode)],["VLANs remotas",remoteVlans.join(", ")||"Sem associação lida"]);
    if(cfg.mode && peer.mode && localVlans.length && remoteVlans.length) {
      const aligned=cfg.mode===peer.mode&&JSON.stringify(localVlans)===JSON.stringify(remoteVlans);
      rows.push(["Comparação local/remota",aligned?"Modo e VLANs coincidem":"Modo ou VLANs divergentes"]);
    }
  }
  for(const [k,v] of rows) dl.append(dom("dt",k),dom("dd",v));
}
function selectPort(name){
  if(state.port===name) return;
  state.port=name;renderPorts();
  const field=el("operation").elements.namedItem("interface");
  if(field&&!state.busy){field.value=name;invalidate();seedInterface();}
}
el("vlan-filter").onchange=()=>{state.filter=el("vlan-filter").value;renderPorts();};
el("port-select").onchange=()=>selectPort(el("port-select").value);
el("refresh").onclick=()=>state.target&&loadTarget(state.target);

function field(caption,name,kind,values=[],value=""){
  const label=dom("label",caption);
  const input=document.createElement(kind==="select"?"select":"input");
  input.name=name;input.required=name!=="description";
  if(kind==="select") input.replaceChildren(...values.map(([id,title])=>option(id,title)));
  else{input.type=kind;input.autocomplete="off";if(kind==="number"){input.min="1";input.max="4094";input.step="1";}}
  input.value=value??"";label.append(input);el("op-fields").append(label);return input;
}
function operationFields(){
  if(!state.data)return;
  const kind=el("kind").value,c=state.data.config||{},all=state.ports.map(p=>[p.name,p.name]);
  el("op-fields").replaceChildren();
  if(!kind)return;
  if(kind==="hostname") field("Novo hostname","hostname","text",[],c.hostname).maxLength=63;
  else if(kind==="vlan"){field("ID da VLAN","id","number");field("Nome","name","text").maxLength=64;}
  else{
    const iface=field("Interface","interface","select",all,state.port||all[0]?.[0]);
    if(kind==="description") field("Descrição","description","text").maxLength=250;
    if(kind==="admin") field("Administração","enabled","select",[["true","Habilitar"],["false","Desabilitar"]],"true");
    if(kind==="access") field("VLAN de acesso","vlan","number");
    if(kind==="trunk") field("VLANs permitidas (IDs com vírgula)","vlans","text");
    iface.onchange=()=>{invalidate();seedInterface();};seedInterface();
  }
}
function seedInterface(){
  const f=el("operation").elements, name=f.namedItem("interface")?.value;
  const c=state.data?.config?.interfaces?.[name]||{};
  const set=(key,v)=>{const n=f.namedItem(key);if(n)n.value=v??"";};
  set("description",c.description); set("enabled",c.enabled==null?"":String(c.enabled));
  set("vlan",c.access_vlan);set("vlans",(c.trunk_vlans||[]).join(", "));
}
el("kind").onchange=()=>{invalidate();operationFields();};
el("operation").addEventListener("input",invalidate);
el("operation").addEventListener("change",invalidate);
function operation(){
  const o={kind:el("kind").value,...Object.fromEntries(new FormData(el("operation")))};
  if("id" in o)o.id=Number(o.id);if("vlan" in o)o.vlan=Number(o.vlan);
  if("enabled" in o)o.enabled=o.enabled==="true";
  if("vlans" in o){
    const ids=o.vlans.split(",").map(s=>s.trim());
    if(ids.some(x=>!/^\d{1,4}$/.test(x)||Number(x)<1||Number(x)>4094)) throw Error("Informe IDs de VLAN entre 1 e 4094, separados por vírgulas.");
    o.vlans=ids.map(Number);if(new Set(o.vlans).size!==o.vlans.length)throw Error("A lista de VLANs contém IDs repetidos.");
  }
  return o;
}
function comparison(mount,columns,records) {
  const box=el(mount);box.replaceChildren();
  if(!records?.length){box.append(dom("p",mount==="diff"?"O estado esperado já coincide com a configuração lida.":"Nenhuma comparação por campo retornada."));return;}
  const table=dom("table"),head=dom("thead"),header=dom("tr"),body=dom("tbody");
  for(const [title] of columns)header.append(dom("th",title));head.append(header);
  for(const r of records){const row=dom("tr");for(const [,key] of columns)row.append(dom("td",key==="ok"?(r.ok?"Conforme":"Divergente"):show(r[key],"—")));body.append(row);}
  table.append(head,body);const scroll=dom("div",undefined,"table-scroll");scroll.append(table);box.append(scroll);
}
function taskError(error){
  notice(error.message,true);
  rpcReport(error.data?.rpc,error.data?.recovery);
  el("outcome").hidden=false;
  el("outcome-text").textContent=[error.message,error.data?.recovery].filter(Boolean).join(" ");
  el("checks").replaceChildren();
  if(error.data?.checks?.length)comparison("checks",[["Campo","path"],["Esperado","expected"],["Observado","observed"],["Resultado","ok"]],error.data.checks);
}
el("operation").onsubmit=async e=>{
  e.preventDefault();if(state.busy||!state.data)return;
  if(portal.comparing()){await portal.compare();return;}
  let op;try{op=operation();}catch(error){notice(error.message,true);return;}
  const epoch=state.epoch;
  invalidate();resetReport();state.busy=true;controls();notice("Calculando a diferença…");
  try{
    const plan=await request(targetURL()+"/preview",op);
    if(epoch!==state.epoch)return;
    if(!plan.token) throw Error("O servidor não retornou o token da prévia.");
    comparison("diff",[["Campo","path"],["Antes","before"],["Esperado","expected"]],plan.delta);
    state.ticket=plan.token;
    el("review").hidden=false;notice("Prévia pronta. Confira o equipamento e os campos antes de aplicar.");
  }catch(error){taskError(error);}finally{state.busy=false;controls();}
};
el("apply").onclick=async()=>{
  if(!state.ticket||state.busy)return;
  const token=state.ticket;const path=targetURL();
  state.ticket=null;state.busy=true;controls();notice("Aplicando a configuração e consultando o resultado…");
  try{
    const result=await request(path+"/apply",{token});
    el("review").hidden=true;el("outcome").hidden=false;
    el("outcome-text").textContent=[result.message,result.recovery].filter(Boolean).join(" ");
    comparison("checks",[["Campo","path"],["Esperado","expected"],["Observado","observed"],["Resultado","ok"]],result.checks);
    rpcReport(result.rpc,result.recovery);
    try{
      state.data=await request(path);renderData();
      notice(result.status==="ok"?"Operação concluída. A leitura do equipamento foi atualizada.":"Confira o resultado da operação.",result.status!=="ok");
    }catch(error){state.data=null;notice("Aplicação respondida. Falhou a atualização posterior do painel. "+error.message,true);}
  }catch(error){
    el("review").hidden=true;
    try{state.data=await request(path);renderData();}
    catch(readError){state.data=null;error.message+=" A releitura falhou. A vista do chassi mostra o estado anterior.";}
    taskError(error);
  }finally{state.busy=false;controls();}
};
el("register-open").onclick=()=>{
  const box=el("registration");
  el("endpoints").replaceChildren(...state.endpoints.map(ip=>option(ip,ip)));
  el("register-help").textContent=state.endpoints.length?"O IP precisa estar autorizado na configuração do servidor.":"Nenhum IP foi autorizado no servidor.";
  el("register-submit").disabled=!state.endpoints.length;el("register-error").hidden=true;box.showModal();
};
el("register-close").onclick=()=>el("registration").close();
el("register-form").onsubmit=async e=>{
  e.preventDefault();const f=e.currentTarget,data=Object.fromEntries(new FormData(f));el("register-submit").disabled=true;
  try{
    const saved=await request("/api/inventory",data);el("registration").close();f.reset();
    const inv=await request("/api/inventory");state.inventory=inv.targets||[];state.endpoints=inv.endpoints||[];renderInventory();
    const t=state.inventory.find(t=>String(t.id)===String(saved.id??saved.target?.id))||state.inventory.find(t=>t.ip===data.ip&&t.name===data.name);
    if(t)await loadTarget(t);
  }catch(error){el("register-error").textContent=error.message;el("register-error").hidden=false;notice(error.message,true);}
  finally{el("register-submit").disabled=!state.endpoints.length;}
};
const portal=mountPortal({
  request, url:targetURL, operation, invalidate,
  available:()=>Boolean(state.data)&&!state.busy,
  locked:()=>state.busy,
  lock:value=>{state.busy=value;controls();},
});
readInventory().catch(error=>{el("inventory-empty").textContent="Inventário indisponível.";notice(error.message,true);});
