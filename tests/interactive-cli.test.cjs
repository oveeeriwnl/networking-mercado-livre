const assert = require("node:assert/strict");
const fs = require("node:fs");
const {setImmediate:scheduleNow} = require("node:timers/promises");
class UI {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children=[]; this.listeners={}; this.textContent=""; this.open=false; this.value=""; this.clientHeight=100; this.scrollHeight=100; this.scrollTop=0; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  setAttribute(name,value) { this.attrs??={}; this.attrs[name]=String(value); }
  addEventListener(name,listener) { (this.listeners[name]??=[]).push(listener); }
  showModal() { this.open=true; }
  close() { this.open=false; this.fire("close"); }
  focus() { document.activeElement=this; }
  fire(name,init={}) { const event={preventDefault(){this.prevented=true;},...init}; for(const listener of this.listeners[name]||[]) listener(event); return event; }
  find(fn) { if(fn(this)) return this; for(const node of this.children){ const got=node.find(fn);if(got)return got; } }
}
global.document={createElement:tag=>new UI(tag),activeElement:null,body:new UI("body")};
global.window=new UI("window");window.getSelection=()=>null;
const timers=new Map();
let counter=0;
global.setTimeout = callback => {timers.set(++counter,callback);return counter;};
global.clearTimeout = key => timers.delete(key);
function poll(){const last = Array.from(timers.values()).at(-1); if(last)last();}
let count=0;
const ok = (description, callback) => Promise.resolve().then(callback).then(()=>{console.log("OK",description);count++;});
(async()=>{
  const modulePath = require("node:path").join(__dirname, "..", "campus", "static", "interactive-cli.js");
  const text = fs.readFileSync(modulePath);
  const {initInteractiveCLI}=await import("data:text/javascript;base64,"+text.toString("base64"));
  const root=new UI("dialog");
  let node={name:"S1 ?",id:"S1 ?"}, allowed=false, calls=[], output="", failStatus=0, openWait=null, tells=0, inputBlocked, blockedOnOpen;
  const terminal = initInteractiveCLI({root,selected:()=>node,authorized:()=>allowed,tell:()=>++tells,api:async(url,body)=>{
    calls.push({url,...body});
    if(body.action==="open") {
      if(openWait) await openWait;
      return {terminal:"oid",active:true,input_blocked:blockedOnOpen,output:"\x1b[31mA\x1b[0m\r\n<img src=x>\r\nR1>"};
    }
    if(body.action==="close")return {};
    if(failStatus) throw Object.assign(new Error("server should not show verbatim"),{status:failStatus});
    return {active:true,output,input_blocked:inputBlocked};
  }});
  const field=root.find(x=>x.id==="interactive-cli-input");
  const screen=root.find(x=>x.tagName==="PRE");
  const form=root.find(x=>x.tagName==="FORM");
  const status=root.find(x=>x.attrs?.role==="status");
  await ok("bloqueia sessão anônima e não consulta API",async()=>{await terminal.open();assert.equal(calls.length,0);assert.equal(tells,1);});
  await ok("abre só sob ação autorizada e saída sem HTML",async()=>{allowed=true;await terminal.open();assert.equal(calls[0].url,"/api/nodes/S1%20%3F/terminal");assert.equal(calls[0].action,"open");assert.equal(screen.textContent,"A\n<img src=x>\nR1>");assert.equal(screen.children.length,0);});
  await ok("sugestão é rascunho e Enter envia CR",async()=>{const hint=root.find(x=>x.tagName==="BUTTON" && x.textContent==="show version");hint.fire("click");assert.equal(field.value,"show version");assert.equal(calls.length,1);form.fire("submit");await scheduleNow();assert.equal(calls.at(-1).input,"show version\r");assert.equal(field.value,"");});
  await ok("histórico recupera consulta aprovada e ignora segredos amplos",async()=>{field.value="username lab secret minha-senha";form.fire("submit");await scheduleNow();assert.equal(calls.at(-1).input,"username lab secret minha-senha\r");field.fire("keydown",{key:"ArrowUp"});assert.equal(field.value,"show version");field.fire("keydown",{key:"ArrowDown"});assert.equal(field.value,"");});
  await ok("Tab possui saída por Shift+Tab, ? com Shift envia sem Enter, Backspace remoto",async()=>{assert.equal(field.fire("keydown",{key:"Tab",shiftKey:false}).prevented,undefined);field.value="show in";assert.equal(field.fire("keydown",{key:"Tab",shiftKey:true}).prevented,undefined);assert.equal(field.fire("keydown",{key:"Tab",shiftKey:false}).prevented,true);await scheduleNow();assert.equal(calls.at(-1).input,"show in\t");field.value="ter";field.fire("keydown",{key:"?",shiftKey:true});await scheduleNow();assert.equal(calls.at(-1).input,"ter?");field.fire("keydown",{key:"Backspace"});await scheduleNow();assert.equal(calls.at(-1).input,"\x7f");form.fire("submit");await scheduleNow();assert.equal(calls.at(-1).input,"\r");});
  await ok("bloqueia credencial pedida pelo IOS e permite cancelar com Ctrl+C",async()=>{output="\r\nPassword:";poll();await scheduleNow();assert.equal(field.type,"password");assert.equal(field.disabled,true);assert.match(status.textContent,/cadastro protegido/);const before=calls.length;form.fire("submit");await scheduleNow();assert.equal(calls.length,before);output="\r\nR1#";const cancel=root.find(x=>x.tagName==="BUTTON"&&x.textContent==="Ctrl+C");cancel.fire("click");await scheduleNow();assert.equal(calls.at(-1).input,"\x03");assert.equal(field.type,"text");assert.equal(field.value,"");assert.match(screen.textContent,/R1#$/);});
  await ok("input_blocked bloqueia sem texto e false libera apos Ctrl+C",async()=>{output="";inputBlocked=true;field.value="rascunho pendente";poll();await scheduleNow();assert.equal(field.value,"");assert.equal(field.type,"password");assert.equal(field.disabled,true);const cancel=root.find(x=>x.tagName==="BUTTON"&&x.textContent==="Ctrl+C");assert.equal(document.activeElement,cancel);inputBlocked=false;cancel.fire("click");await scheduleNow();assert.equal(calls.at(-1).input,"\x03");assert.equal(field.type,"text");assert.equal(document.activeElement,field);inputBlocked=undefined;});
  await ok("input_blocked no open bloqueia mesmo com prompt redigido",async()=>{terminal.close();blockedOnOpen=true;await terminal.open();assert.equal(field.type,"password");assert.equal(field.disabled,true);assert.doesNotMatch(screen.textContent,/Password:/);terminal.close();blockedOnOpen=undefined;await terminal.open();});
  await ok("pager IOS passa espaço sem enviar Enter",async()=>{output="\r\n --More--";poll();await scheduleNow();const pager=root.find(x=>x.tagName==="BUTTON"&&x.textContent==="Espaço · Próxima página");assert.equal(pager.hidden,false);output="\r\nR1#";pager.fire("click");await scheduleNow();assert.equal(calls.at(-1).input," ");assert.equal(pager.hidden,true);});
  await ok("troca de alvo fecha o canal anterior e limpa saída",async()=>{node={id:"S2",name:"S2"};terminal.selectionChanged();await scheduleNow();assert.equal(calls.at(-1).url,"/api/nodes/S1%20%3F/terminal");assert.equal(calls.at(-1).action,"close");assert.equal(screen.textContent,"");assert.equal(root.open,false);});
  await ok("abertura antiga fecha só o canal antigo",async()=>{let done;openWait=new Promise(resolve=>done=resolve);const old=terminal.open();node={id:"S3",name:"S3"};terminal.selectionChanged();done();await old;openWait=null;assert.equal(calls.at(-1).url,"/api/nodes/S2/terminal");assert.equal(calls.at(-1).action,"close");assert.equal(root.open,false);});
  await ok("403 apaga memória e não expõe erro bruto",async()=>{await terminal.open();failStatus=403;poll();await scheduleNow();assert.equal(screen.textContent,"");assert.equal(field.disabled,true);assert.match(status.textContent,/sessão local expirou/);assert.doesNotMatch(status.textContent,/server should not show/);assert.equal(calls.at(-1).action,"close");terminal.close();});
  console.log("Teste isolado: "+count+"/"+count);
})().catch(error=>{console.error(error);process.exitCode=1;});
