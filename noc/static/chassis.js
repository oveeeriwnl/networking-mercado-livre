// Malha procedural com projeção em perspectiva. Desenha sob demanda, sem recursos externos.
const PALETTE = {up:"#82f3b8", down:"#ffac86", "admin-down":"#b4a8fa", unknown:"#91a1b7"};
const LIMIT = 24;
const byId = (id) => document.getElementById(id);
const clamp = (v,a,b) => Math.min(b,Math.max(a,v));
const inside = (x,y,p) => {
  let hit=false;
  for(let i=0,j=p.length-1;i<p.length;j=i++){
    const [a,b]=p[i], [c,d]=p[j];
    if((b>y)!==(d>y) && x<(c-a)*(y-b)/(d-b)+a) hit=!hit;
  }
  return hit;
};

export class Chassis {
  constructor(onSelect) {
    this.select=onSelect;
    this.canvas=byId("chassis");
    this.ctx=this.canvas.getContext("2d");
    this.flat=!this.ctx || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.ports=[];
    this.page=0;
    this.hits=[];
    this.frame=0;
    this.reset();
    const cv=this.canvas;
    this.pointers=new Map();
    cv.addEventListener("pointerdown",e=>{
      cv.setPointerCapture(e.pointerId);
      this.pointers.set(e.pointerId,[e.clientX,e.clientY]);
      this.dragged=this.pointers.size>1;
      this.start=[e.clientX,e.clientY];
    });
    cv.addEventListener("pointermove",e=>{
      const prev=this.pointers.get(e.pointerId);
      if(!prev){
        const r=cv.getBoundingClientRect();
        const hit=this.hits.findLast(p=>inside(e.clientX-r.left,e.clientY-r.top,p.points));
        const port=this.visible?.find(p=>p.name===hit?.key);
        cv.title=port?port.name+" · "+port.label+(port.vlans.length?" · VLAN "+port.vlans.join(", "):""):"Arraste para girar";
        return;
      }
      const dx=e.clientX-prev[0], dy=e.clientY-prev[1];
      if(Math.hypot(e.clientX-this.start[0],e.clientY-this.start[1])>4) this.dragged=true;
      if(this.pointers.size===2) {
        const other=[...this.pointers].find(([i])=>i!==e.pointerId)[1];
        const old=Math.hypot(prev[0]-other[0],prev[1]-other[1]);
        const next=Math.hypot(e.clientX-other[0],e.clientY-other[1]);
        if(old>2) this.zoom=clamp(this.zoom*next/old,.65,1.8);
      } else if(this.dragged) {
        this.yaw+=dx*.009;
        this.pitch=clamp(this.pitch+dy*.008,-.52,1.18);
      }
      this.pointers.set(e.pointerId,[e.clientX,e.clientY]);
      this.redraw();
    });
    cv.addEventListener("pointerup",e=>{
      this.pointers.delete(e.pointerId);
      if(!this.dragged) {
        const r=cv.getBoundingClientRect(), x=e.clientX-r.left, y=e.clientY-r.top;
        const hit=this.hits.findLast(p=>inside(x,y,p.points));
        if(hit) this.select(hit.key);
      }
    });
    cv.addEventListener("pointercancel",e=>this.pointers.delete(e.pointerId));
    cv.addEventListener("wheel",e=>{e.preventDefault();this.scale(Math.exp(-clamp(e.deltaY,-120,120)*.002));},{passive:false});
    byId("zoom-in").onclick=()=>this.scale(1.15);
    byId("zoom-out").onclick=()=>this.scale(1/1.15);
    byId("view-reset").onclick=()=>this.reset();
    byId("view-toggle").onclick=()=>{this.flat=!this.flat;this.show();};
    byId("view-toggle").disabled=!this.ctx;
    byId("prev-ports").onclick=()=>{this.page--;this.show();};
    byId("next-ports").onclick=()=>{this.page++;this.show();};
    if(window.ResizeObserver) new ResizeObserver(()=>this.redraw()).observe(cv);
    else window.addEventListener("resize",()=>this.redraw());
    this.show();
  }
  reset() {this.yaw=-.49;this.pitch=.54;this.zoom=1;this.redraw();}
  scale(ratio) {this.zoom=clamp(this.zoom*ratio,.65,1.8);this.redraw();}
  setPorts(ports,selected) {
    this.ports=ports;
    this.selected=selected;
    const index=ports.findIndex(p=>p.name===selected);
    this.page=index<0?0:Math.floor(index/LIMIT);
    this.show();
  }
  show() {
    this.page=clamp(this.page,0,Math.max(0,Math.ceil(this.ports.length/LIMIT)-1));
    this.visible=this.ports.slice(this.page*LIMIT,(this.page+1)*LIMIT);
    this.canvas.hidden=this.flat;
    const list=byId("flat-ports");
    list.hidden=!this.flat;
    byId("view-toggle").setAttribute("aria-pressed",String(this.flat));
    byId("view-toggle").textContent=this.flat&&this.ctx?"Vista 3D":"Vista 2D";
    byId("zoom-in").disabled=this.flat;
    byId("zoom-out").disabled=this.flat;
    byId("view-reset").disabled=this.flat;
    byId("pages").hidden=this.ports.length<=LIMIT;
    byId("prev-ports").disabled=this.page===0;
    byId("next-ports").disabled=(this.page+1)*LIMIT>=this.ports.length;
    byId("page-label").textContent=(this.page+1)+" / "+Math.ceil(this.ports.length/LIMIT);
    list.replaceChildren();
    if(this.flat) {
      for(const p of this.visible) {
        const b=document.createElement("button");
        b.type="button";b.disabled=!p.matches;b.title=p.label;
        b.append(document.createTextNode(p.name),Object.assign(document.createElement("small"),{textContent:p.label+" · "+(p.vlans.length?"VLAN "+p.vlans.join(", "):"Sem VLAN lida")}));
        b.setAttribute("aria-label",p.name+" · "+p.label);
        b.setAttribute("aria-pressed",String(p.name===this.selected));
        if(p.name===this.selected) b.className="selected";
        const icon=document.createElement("i");icon.className="dot "+p.status;b.prepend(icon);
        b.onclick=()=>this.select(p.name);list.append(b);
      }
      if(!this.visible.length) list.textContent="Nenhuma interface nesta vista.";
    } else this.redraw();
  }
  redraw() {
    if(!this.frame && this.ctx) this.frame=requestAnimationFrame(()=>{this.frame=0;this.draw();});
  }
  draw() {
    const c=this.ctx, cv=this.canvas;
    if(this.flat||!cv.clientWidth||!cv.clientHeight) return;
    const w=cv.clientWidth,h=cv.clientHeight,dpr=Math.min(window.devicePixelRatio||1,2);
    if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)) {
      cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr);
    }
    c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h);
    const sy=Math.sin(this.yaw),cy=Math.cos(this.yaw),sp=Math.sin(this.pitch),cp=Math.cos(this.pitch);
    const scale=Math.min(w/11.5,h/4.45)*this.zoom;
    const project=([x,y,z])=>{
      const xr=x*cy+z*sy,zr=-x*sy+z*cy;
      const yp=y*cp-zr*sp,zp=y*sp+zr*cp,f=17/(17-zp);
      return [w*.5+xr*scale*f,h*.47-yp*scale*f,zp];
    };
    // Sombra de apoio abaixo do equipamento.
    const floor=c.createRadialGradient(w*.5,h*.78,4,w*.5,h*.78,Math.max(20,w*.43));
    floor.addColorStop(0,"rgba(0,0,6,.90)");floor.addColorStop(1,"rgba(6,16,18,0)");
    c.save();c.translate(w*.5,h*.77);c.scale(1,.20);c.translate(-w*.5,-h*.77);
    c.fillStyle=floor;c.fillRect(0,h*.77-w*.4,w,w*.8);c.restore();
    const faces=[[],[]];
    const face=(vertices,color,layer=0,key=null)=>{
      const pts=vertices.map(project);
      const [a,b,d]=pts;
      if((b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0])>=0) return;
      faces[layer].push({pts,color,key,depth:pts.reduce((s,p)=>s+p[2],0)/pts.length});
    };
    const box=(x,y,z,X,Y,Z,colors,layer=0)=>{
      const [front,side,top]=colors;
      face([[x,y,Z],[X,y,Z],[X,Y,Z],[x,Y,Z]],front,layer);
      face([[X,y,z],[x,y,z],[x,Y,z],[X,Y,z]],side,layer);
      face([[x,y,z],[x,y,Z],[x,Y,Z],[x,Y,z]],side,layer);
      face([[X,y,Z],[X,y,z],[X,Y,z],[X,Y,Z]],side,layer);
      face([[x,Y,Z],[X,Y,Z],[X,Y,z],[x,Y,z]],top,layer);
      face([[x,y,z],[X,y,z],[X,y,Z],[x,y,Z]],side,layer);
    };
    const front=(x,y,X,Y,z,color,key=null)=>face([[x,y,z],[X,y,z],[X,Y,z],[x,Y,z]],color,1,key);
    const lid=(x,z,X,Z,y,color)=>face([[x,y,Z],[X,y,Z],[X,y,z],[x,y,z]],color,1);
    // Corpo, orelhas de rack e linha de junção da tampa.
    box(-4.75,-.64,-1.55,4.75,.64,1.55,this.logical?["#414a6b","#283149","#8396b9"]:["#50576a","#2d3448","#8b95af"]);
    for(const x of [-5.06,4.75]) box(x,-.63,1.30,x+.31,.63,1.55,["#728180","#445558","#879591"]);
    front(-4.74,.54,4.74,.58,1.554,"#9ea8a0");
    front(-4.74,-.60,4.74,-.55,1.554,"#25393c");
    for(const x of [-4.90,4.90]) for(const y of [-.36,.36]) {
      front(x-.055,y-.065,x+.055,y+.065,1.558,"#283b3c");
      front(x-.032,y-.012,x+.032,y+.012,1.559,"#b1bab2");
    }
    const sheen=c.createLinearGradient(w*.19,h*.2,w*.85,h*.65);
    sheen.addColorStop(0,"#a3b4c8");sheen.addColorStop(.42,"#75849d");sheen.addColorStop(1,this.logical?"#455675":"#4f5d72");
    lid(-4.70,-1.5,4.70,1.5,.643,sheen);
    // Junos usa módulos de dados; o switch Linux representa duas interfaces veth por padrão.
    const slots=this.logical?32:18;
    for(let i=0;i<slots;i++) {
      const x=this.logical?-1.4+i*.13:1+i*.145;
      lid(x,-1.15,x+.05,-.05,.646,"#424d60");
      lid(x+.047,-1.15,x+.068,-.05,.647,"#8695a8");
    }
    for(let i=0;i<9;i++) front(-4.53+i*.115,-.21,-4.48+i*.115,.16,1.56,"#243438");
    front(-4.54,.28,-3.58,.33,1.562,"#b4c4a8");
    // Nervuras e parafusos da tampa são independentes do número de interfaces.
    for(const z of [-1.40,1.39])lid(-4.58,z,4.53,z+.018,.649,"#596764");
    for(const x of [-4.51,4.51])for(const z of [-1.31,1.26]){
      lid(x-.048,z-.046,x+.048,z+.046,.651,"#536260");
      lid(x-.03,z-.008,x+.03,z+.008,.652,"#a1aaa2");
    }
    for(let k=0;k<3;k++)lid(-4.34+k*.18,-1.01,-4.23+k*.18,-.62,.649,"#5a6a66");
    const ports=this.visible||[];
    const sparse=ports.length<=8;
    const stamps=[];
    if(sparse){
      // Grade de ventilação sem associação a interfaces de rede.
      for(let row=0;row<3;row++)for(let col=0;col<11;col++){
        const x=2.96+col*.12,y=-.32+row*.12;front(x,y,x+.061,y+.051,1.562,"#26383b");
      }
      stamps.push({x:1.62,y:.24,size:.19,text:this.deviceName||"",color:"#d3d9d0"});
    }
    const columns=Math.min(12,Math.max(1,ports.length));
    const start=-3.17, span=7.55, step=Math.min(sparse?1.22:.69,span/columns);
    ports.forEach((port,i)=>{
      const x=start+(i%columns)*step, y=ports.length>12?(i<12?.07:-.45):-.22;
      const pw=Math.min(sparse?.86:.51,step*.83), z=1.57,active=port.name===this.selected;
      const key=port.matches?port.name:null;
      // Junos pode anunciar interfaces internas e lógicas. Cada célula é um registro de RPC.
      if(this.logical){
        front(x-.025,y-.02,x+pw+.025,y+.35,z,active?"#d7ddff":"#778b97",key);
        front(x,y,x+pw,y+.33,z+.01,"#354959",key);
        front(x+.04,y+.24,x+pw-.04,y+.30,z+.015,PALETTE[port.status]||PALETTE.unknown,key);
        stamps.push({x:x+.03,y:y+.205,size:.10,text:String(i+1+this.page*LIMIT),color:"#e2e9e7"});
        return;
      }
      front(x-.045,y-.05,x+pw+.045,y+.39,z,active?"#d7ddff":port.matches?"#93a29f":"#596565",key);
      front(x,y,x+pw,y+.34,z+.008,"#172a2e",key);
      front(x+.06,y+.12,x+pw-.06,y+.30,z+.012,"#07171b",key);
      for(let n=0;n<6;n++) {
        const pin=x+.075+n*(pw-.15)/6;
        front(pin,y+.05,pin+.019,y+.11,z+.015,"#a29870",key);
      }
      front(x,y+.365,x+.22,y+.46,z+.018,port.matches?(PALETTE[port.status]||PALETTE.unknown):"#566463",key);
      if(ports.length<=12)stamps.push({x:x-.01,y:y-.1,size:.15,text:port.name,color:port.matches?"#e0e5dc":"#92a19c"});
      if(port.matches&&sparse){
        const hint=port.vlans.join(",");
        stamps.push({x:x+.21,y:y+.433,size:.10,text:hint?"V"+hint:"—",color:"#d1d9c9"});
      }
    });
    this.hits=[];
    for(const group of faces) {
      group.sort((a,b)=>a.depth-b.depth);
      for(const f of group) {
        c.fillStyle=f.color;c.beginPath();
        for(let i=0;i<f.pts.length;i++){const p=f.pts[i];if(i)c.lineTo(p[0],p[1]);else c.moveTo(p[0],p[1]);}
        c.closePath();c.fill();
        if(f.key && Object.values(PALETTE).includes(f.color)) {c.save();c.shadowBlur=5;c.shadowColor=f.color;c.fill();c.restore();}
        if(f.key) this.hits.push({key:f.key,points:f.pts});
      }
    }
    // Inscrições projetadas no mesmo plano das portas, legíveis de frente.
    for(const mark of stamps){
      const a=project([mark.x,mark.y,1.61]), b=project([mark.x+1,mark.y,1.61]), d=project([mark.x,mark.y-1,1.61]);
      const bx=b[0]-a[0],by=b[1]-a[1],dx=d[0]-a[0],dy=d[1]-a[1];
      if(bx*dy-by*dx<=0)continue;
      c.save();c.transform(bx/100,by/100,dx/100,dy/100,a[0],a[1]);
      c.font="600 "+mark.size*100+"px Consolas,monospace";
      c.textBaseline="top";c.fillStyle=mark.color;c.fillText(mark.text,0,0,220);c.restore();
    }
  }
}
