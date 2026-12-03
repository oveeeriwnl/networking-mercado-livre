const assert = require("node:assert/strict");
const test = require("node:test");

function testView(View) {
  const frames = new Map();
  let nextFrame = 1;
  const subst = {};
  const restore = [];
  function stub(key, value) {
    restore.push([key,Object.getOwnPropertyDescriptor(globalThis,key)]);
    Object.defineProperty(globalThis, key, {configurable:true, writable:true, value});
  }
  const noop = () => {};
  const ctx = new Proxy({
    measureText: text => ({width:text.length * 4}),
    createLinearGradient: () => ({addColorStop:noop}),
    createRadialGradient: () => ({addColorStop:noop}),
  }, {get:(target, field) => field in target ? target[field] : noop});
  const element = () => ({
    hidden:false, clientWidth:820, clientHeight:360, dataset:{}, style:{},
    append:noop, replaceChildren:noop, setAttribute:noop, removeAttribute:noop, addEventListener:noop,
  });
  const stage=element(), canvas=element();
  const rect={left:12,top:16,width:820,height:360};
  Object.assign(canvas,{closest:()=>stage,getContext:()=>ctx,getBoundingClientRect:()=>rect,setPointerCapture:noop});
  Object.assign(subst,{chassis:canvas,"flat-chassis":element(),"view-mode":element(),rotate:element(),"reset-view":element()});
  const Observer=class {observe(){}};
  stub("document",{getElementById:id=>subst[id],createElement:element});
  stub("window",{devicePixelRatio:1.25});
  stub("ResizeObserver",Observer);stub("MutationObserver",Observer);
  stub("requestAnimationFrame",callback=>{const id=nextFrame++;frames.set(id,callback);return id;});
  stub("cancelAnimationFrame",id=>frames.delete(id));
  function flush() {
    for (const [id, callback] of [...frames]) { frames.delete(id); callback(); }
  }
  const picked=[];
  const view=new View("", name=>picked.push(name));
  view.set({id:"access-02",role:"access",platform:"Cisco IOL L2"},{
    interfaces:{"Ethernet0/0":{oper:"up"},"Ethernet0/1":{oper:"down"}}
  },"Ethernet0/0");
  flush();
  function center(name) {
    const points=view.hits.find(hit=>hit.name===name).opening;
    return {clientX:rect.left+rect.width/canvas.clientWidth*points.reduce((v,p)=>v+p[0],0)/4,
            clientY:rect.top+rect.height/canvas.clientHeight*points.reduce((v,p)=>v+p[1],0)/4};
  }
  function event(kind, position) {
    canvas["onpointer"+kind]({pointerId:1,button:0,isPrimary:true,...position});
  }
  function cleanup() {
    for (const [name,descriptor] of restore.reverse()) {
      if(descriptor) Object.defineProperty(globalThis,name,descriptor); else delete globalThis[name];
    }
  }
  return {view,picked,canvas,rect,flush,center,event,cleanup};
}

test("captura da porta acompanha órbita, resize e coordenada CSS da tela", async () => {
  const {ChassisView}=await import("../campus/static/scene.js");
  const g=testView(ChassisView);
  try {
    const target="Ethernet0/1";
    g.view.turn(-.64,.12);
    g.flush();
    const rotated=g.center(target);
    g.event("down",rotated);g.event("up",rotated);
    assert.deepEqual(g.picked,[target]);
    // A restored pose has a frame queued. The tap happens before its animation callback.
    g.view.resetView();g.flush();
    g.view.turn(-.64,.12);
    g.event("down",rotated);g.event("up",rotated);
    assert.deepEqual(g.picked,[target,target]);
    g.flush();
    g.canvas.clientWidth=456;g.canvas.clientHeight=228;
    Object.assign(g.rect,{left:69,top:34,width:365,height:182.4});
    // Expected center calculated at the new viewport, then restore the old paint.
    g.view.paint(); g.flush();
    const resized=g.center(target);
    g.canvas.clientWidth=820;g.canvas.clientHeight=360;g.view.paint();g.flush();
    g.canvas.clientWidth=456;g.canvas.clientHeight=228;
    g.event("down",resized);g.event("up",resized);
    assert.deepEqual(g.picked,[target,target,target]);
  } finally {g.cleanup();}
});

test("soltar o arraste, cancelar e tocar outra baia não selecionam a porta de destino", async () => {
  const {ChassisView}=await import("../campus/static/scene.js");
  const g=testView(ChassisView);
  try {
    const port=g.center("Ethernet0/1"),other=g.center("Ethernet0/0");
    g.event("down",other);g.event("up",port); // release without a last pointermove
    assert.deepEqual(g.picked,[]);
    g.flush();
    const live=g.center("Ethernet0/1");
    g.event("down",live);g.event("move",{clientX:live.clientX+46,clientY:live.clientY});
    g.event("move",live);g.event("up",live);
    assert.deepEqual(g.picked,[]);
    g.event("down",live);g.event("cancel",live);g.event("up",live);
    assert.deepEqual(g.picked,[]);
    g.flush();
    const tap=g.center("Ethernet0/1");
    g.event("down",tap);g.event("up",tap);
    assert.deepEqual(g.picked,["Ethernet0/1"]);
  } finally {g.cleanup();}
});

test("o gesto exige a mesma identidade de nó e interface do início ao fim", async () => {
  const {ChassisView} = await import("../campus/static/scene.js");
  const g = testView(ChassisView);
  try {
    const original = g.view.node, snapshot = g.view.snapshot;
    const renamed = {...original, name:"Renomeada"};
    const selected = [];
    const capture = (name,id) => selected.push([id,name]);
    g.view.set(original,snapshot,null,capture);
    g.flush();
    const center = g.center("Ethernet0/1");
    g.event("down", center);
    g.view.set({...original, id:"outro-id"},snapshot,null);
    g.view.set(renamed,snapshot,null);
    g.event("up", center);
    assert.deepEqual(selected, []);
    g.event("down", center);
    g.view.set({...renamed,name:"Nome atualizado"},snapshot,null);
    g.event("up", center);
    assert.deepEqual(selected, [[original.id,"Ethernet0/1"]]);
    const ambiguous = {interfaces:{"Ethernet0/1":{oper:"up"},"Et0/1":{oper:"down"},
      "Ethernet0/0":{oper:"up"},"Loopback0":{oper:"up"}}};
    g.view.set(renamed,ambiguous,null);
    g.flush();
    assert.deepEqual(g.view.hits.map(hit => hit.name), ["Ethernet0/0"]);
    g.view.set(renamed,null,null);
    g.flush();
    assert.equal(g.view.hits.length, 0);
  } finally {g.cleanup();}
});

test("IOSv e IOSvL2 ligam cada baia somente ao adaptador observado previsto no perfil", async () => {
  const {ChassisView} = await import("../campus/static/scene.js");
  const g = testView(ChassisView);
  try {
    const observed = {interfaces:{
      "Gi0/3":{oper:"up"}, "GigabitEthernet0/2":{admin:"down",oper:"down"},
      "Gi0/0":{}, "GigabitEthernet0/0":{}, "Gi1/2":{}, "Ethernet0/1":{}, "Loopback0":{}
    }};
    for (const [role,platform] of [["router","Cisco IOSv"],["access","Cisco IOSvL2"]]) {
      g.view.set({id:"virtual-" + role,role,platform},observed,null);
      for (const [width,height,factor] of [[1440,405,1],[690,286,.76],[390,242,.76]]) {
        g.canvas.clientWidth=width; g.canvas.clientHeight=height;
        Object.assign(g.rect,{left:49,top:28,width:width*factor,height:height*factor});
        g.view.turn(-.31,.04); g.flush();
        assert.deepEqual(g.view.hits.map(hit=>hit.name), ["GigabitEthernet0/2","Gi0/3"]);
        for (const name of ["Gi0/3","GigabitEthernet0/2"]) {
          const center=g.center(name);
          g.event("down",center); g.event("up",center);
          assert.equal(g.picked.at(-1),name);
        }
      }
    }
    g.view.set({id:"outro",role:"access",platform:"Hardware sem perfil",kind:"qemu"},observed,null);
    g.flush();
    assert.equal(g.view.hits.length,0);
  } finally {g.cleanup();}
});
