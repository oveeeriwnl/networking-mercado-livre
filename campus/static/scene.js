import { pendingCisco } from "./provisioning.js";
// Procedural enclosure. Socket positions address virtual IOL interfaces by name.
// A missing interface has a neutral lens and cannot be picked as telemetry.
const DEFAULT_ANGLE = 0.48;
const DEFAULT_PITCH = 0.33;
const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
const lights = {
  graphite: {
    floor: "#323c41", edge: "#172025", top: ["#a7afb0", "#858f92", "#606d73"],
    side: ["#434d51", "#263136"], front: ["#677277", "#444e54", "#313c43"],
    border: "#bcc1c0", deck: "#899396", slot: "#3c464a", label: "#303c42",
  },
  warm: {
    floor: "#524b42", edge: "#262726", top: ["#c9bdab", "#a79c8d", "#80786d"],
    side: ["#554f49", "#353330"], front: ["#7b7267", "#5d574e", "#46423c"],
    border: "#d0c4b1", deck: "#a89e90", slot: "#514d47", label: "#433d35",
  },
};
const signal = {
  up: "#81dfb2", down: "#ff8c84", disabled: "#ebbd66", unknown: "#878f8e",
};
function portState(data) {
  if (!data) return "unknown";
  if (data.admin === "down" || data.admin === "admin-down") return "disabled";
  return data.oper === "up" || data.oper === "down" ? data.oper : "unknown";
}
// The server validates the hardware-model field. A declared virtual profile is the fallback.
export function chassisIdentity(node, snapshot) {
  const model = typeof snapshot?.model_observed === "string" ? snapshot.model_observed.trim() : "";
  const pending = pendingCisco(node, snapshot);
  if (model && !pending) return {model, note:snapshot.evidence_type === "fixture" ? "modelo simulado" : "modelo observado"};
  const platform = typeof node?.platform === "string" ? node.platform.trim() : "";
  if (/^Cisco (?:IOL(?: L[23])?|IOSv(?:L2)?)$/i.test(platform)) {
    return pending ? {model:platform, note:"modelo previsto", image:pending.image} : {model:platform, note:"modelo declarado"};
  }
  return {model:"Modelo não confirmado", note:""};
}
function renderPlate(element, identity) {
  const model = document.createElement("strong");
  model.textContent = identity.model;
  element.replaceChildren(model);
  for (const line of [identity.note, identity.image].filter(Boolean)) {
    const source = document.createElement("small");
    source.textContent = line;
    element.append(source);
  }
}
function portBindings(node, interfaces) {
  const bindings = new Map(), ambiguous = new Set();
  // As baias representam adaptadores virtuais do perfil declarado. Interfaces
  // fora do mapa permanecem selecionáveis pelo nome no inspetor.
  const platform = node?.platform?.trim() || "";
  let format;
  if (/^Cisco IOL(?: L[23])?$/i.test(platform) || (!platform && node?.kind === "cisco_iol")) {
    format = /^(?:Ethernet|Et)(\d+)\/([0-3])$/i;
  } else if (/^Cisco IOSv(?:L2)?$/i.test(platform)) {
    format = /^(?:GigabitEthernet|Gi)(0)\/([0-3])$/i;
  } else return bindings;
  for (const [name, data] of Object.entries(interfaces || {})) {
    const match = format.exec(name);
    if (!match) continue;
    const index = Number(match[1]) * 4 + Number(match[2]);
    if (bindings.has(index)) ambiguous.add(index);
    bindings.set(index, {name, data});
  }
  for (const index of ambiguous) bindings.delete(index);
  return bindings;
}
function lighting(ctx, start, end, colors) {
  const gradient = ctx.createLinearGradient(start[0], start[1], end[0], end[1]);
  colors.forEach((color, i) => gradient.addColorStop(i / (colors.length - 1), color));
  return gradient;
}
function path(ctx, points) {
  ctx.beginPath();
  points.forEach(([x, y], i) => i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y));
  ctx.closePath();
}
function inside(p, polygon) {
  let odd = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [ax, ay] = polygon[i], [bx, by] = polygon[j];
    if ((ay > p[1]) !== (by > p[1]) && p[0] < (bx - ax) * (p[1] - ay) / (by - ay) + ax) odd = !odd;
  }
  return odd;
}
// Front-panel units are shared by the planar drawing and the camera projection.
// Layout illustrates virtual interface groups; it does not assert physical hardware.
const RJ45 = {width:14.4, height:10.7};
const SFP = {width:15.6, height:7.4};
function envelope(x, y, width, height) { return {x, y, width, height}; }

export function faceLayout(role) {
  const router = role === "router";
  const height = router ? 62 : role === "core" ? 54 : 46;
  const panels = [], ports = [];
  function panel(kind, x, y, width, height) {
    panels.push({kind, ...envelope(x, y, width, height)});
  }
  function port(kind, index, x, y) {
    const {width, height} = kind === "rj45" ? RJ45 : SFP;
    const hit = envelope(x - 1.25, y - 1, width + 2.5, height + 2);
    ports.push({kind, index, ...envelope(x, y, width, height), hit});
  }

  if (router) {
    panel("ethernet", 78, 5, 110, height - 10);
    for (let slot = 0; slot < 4; slot++) port("rj45", slot, 88 + slot * 24.5, (height - RJ45.height) / 2);
    for (let bay = 0; bay < 2; bay++) panel("module", 194 + bay * 94, 5, 89.7, height - 10);
  } else {
    const pairHeight = RJ45.height * 2 + 3;
    for (let group = 0; group < 6; group++) {
      const left = 76 + group * 39.4;
      panel("bank", left, 3.7, 37.6, height - 7.4);
      for (let slot = 0; slot < 4; slot++) {
        const x = left + 2.45 + (slot % 2) * 18.2;
        const y = (height - pairHeight) / 2 + (slot < 2 ? RJ45.height + 3 : 0);
        port("rj45", group * 4 + slot, x, y);
      }
    }
    panel("uplink", 318, 4.2, 76, height - 8.4);
    for (let slot = 0; slot < 4; slot++) port("sfp", null, 320.5 + slot * 18.4, height * .23);
  }
  return {width:402, depth:router ? 214 : role === "core" ? 201 : 187, height, panels, ports};
}
function camera(shape, viewport, angle, pitch, zoom, flat) {
  const {width: w, depth: d, height: h} = shape;
  const ca = Math.cos(angle), sa = Math.sin(angle), cp = Math.cos(pitch), sp = Math.sin(pitch);
  function offset(x, y, z) {
    const dx = x - w / 2, dy = y - h / 2, dz = z - d / 2;
    if (flat) return [dx, -dy];
    const ground = sa * dx - ca * dz;
    const lens = 1100 / (1100 - dy * sp - ground * cp);
    return [(dx * ca + dz * sa) * lens, (-dy * cp + ground * sp) * lens];
  }
  const corners = [];
  for (const x of [-8, w + 8]) for (const y of [0, h]) for (const z of [0, d]) corners.push(offset(x, y, z));
  const xs = corners.map(p => p[0]), ys = corners.map(p => p[1]);
  const left = Math.min(...xs), top = Math.min(...ys);
  const sw = Math.max(...xs) - left, sh = Math.max(...ys) - top;
  const {width, height, mini} = viewport;
  const pad = mini ? 3 : Math.min(42, width * .052);
  const scale = Math.min((width - 2 * pad) / sw, (height * (mini ? .87 : .72)) / sh) * zoom;
  const cx = (width - sw * scale) / 2 - left * scale;
  const cy = (height - sh * scale) / 2 - top * scale - (mini ? 0 : Math.min(9, height * .025));
  return {scale, at(x, y, z) {const [u, v] = offset(x, y, z); return [cx + u * scale, cy + v * scale];}};
}
function studio(ctx, width, height, skin, projection, shape) {
  const glow = ctx.createRadialGradient(width * .4, height * .29, 1, width * .4, height * .29, Math.max(width * .72, height));
  glow.addColorStop(0, skin.floor);
  glow.addColorStop(1, skin.edge);
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, width, height);
  const {width: w, depth: d} = shape;
  const footprint = [[0, -2, 0], [w, -2, 0], [w, -2, d], [0, -2, d]];
  const outline = footprint.map(p => projection.at(...p));
  ctx.save();
  // Translucent contact shadow under the equipment, painted only on a scene update.
  ctx.shadowColor = "rgba(5,10,13,.64)";
  ctx.shadowBlur = Math.min(20, .034 * width);
  ctx.shadowOffsetY = Math.max(3, .017 * height);
  path(ctx, outline); ctx.fillStyle = "rgba(8,14,17,.56)"; ctx.fill();
  ctx.restore();
}
function draw(canvas, node, angle, options) {
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return [];
  const ctx = canvas.getContext("2d");
  if (!ctx) return [];
  const mini = Boolean(options.mini);
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const px = Math.round(width * ratio), py = Math.round(height * ratio);
  if (canvas.width !== px || canvas.height !== py) {canvas.width = px; canvas.height = py;}
  ctx.setTransform(px / width, 0, 0, py / height, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const shape = faceLayout(node.role);
  const {width: w, depth: d, height: h} = shape;
  const {scale, at} = camera(shape, {width,height,mini}, angle, options.pitch ?? DEFAULT_PITCH, options.zoom ?? 1, false);
  const skin = lights[options.warm ? "warm" : "graphite"];
  if (!mini) studio(ctx, width, height, skin, {at}, shape);
  function polygon(points, color, line, thickness = .5) {
    const screen = points.map(p => at(...p));
    path(ctx, screen);ctx.fillStyle = color;ctx.fill();
    if (line) {ctx.lineWidth = Math.max(.36, thickness * scale);ctx.strokeStyle = line;ctx.stroke();}
    return screen;
  }
  const front = (x, y, a, b, color, z = -.35, line) => polygon([[x,y,z],[x+a,y,z],[x+a,y+b,z],[x,y+b,z]],color,line);
  const lid = (x, z, a, b, color, y = h) => polygon([[x,y,z],[x+a,y,z],[x+a,y,z+b],[x,y,z+b]],color);
  function cap(x, z) {
    lid(x, z, 2.7, 2.7, "#657175");
    lid(x + .45, z + .4, 1.8, 1.9, "#a4adab");
    lid(x + .7, z + 1.15, 1.25, .48, "#4d5a5e");
  }
  const bindings = portBindings(node, options.interfaces);
  const hits = [];
  function socket(port) {
    const {x, y, width:a, height:b, index} = port;
    const uplink = port.kind === "sfp";
    const value = uplink ? null : bindings.get(index);
    const active = value && value.name === options.selected;
    const frame = active ? "#a7edf5" : uplink ? "#a4b2b3" : "#a2abad";
    const outer = front(x, y, a, b, frame, -.65);
    front(x + .54, y + .55, a - 1.08, b - 1.1, "#5b676c", -.75);
    front(x + 1, y + 1.05, a - 2, b - 2.15, "#121b20", -.85);
    if (!mini) {
      if (uplink) {
        front(x + 1.3, y + 1.5, a - 2.6, 1.05, "#a0b1b5", -.94);
        front(x + 2, y + b - 2, a - 4, .6, "#48575b", -.94);
      } else {
        // RJ45 shell, contact row and keyed cut-out.
        front(x + 1.65, y + b - 3.6, a - 3.3, 2.2, "#393c37", -.98);
        for (let pin = 0; pin < 8; pin++)
          front(x + 2.35 + (a - 4.7) * pin / 7, y + b - 3.25, .44, 1.4, "#c0ae88", -1.05);
        front(x + a * .30, y + 1.08, a * .40, 1.75, "#627075", -.97);
      }
    }
    const led = portState(value?.data);
    front(x + a - 3.4, y + b + .62, 2.8, .94, signal[led], -.74);
    if (active) {
      path(ctx, outer);ctx.strokeStyle = "#b7eff3";ctx.lineWidth = Math.max(1.4,scale * 1.08);ctx.stroke();
    }
    if (value) {
      const {x, y, width, height} = port.hit;
      const outline = [[x,y], [x+width,y], [x+width,y+height], [x,y+height]].map(([u,v]) => at(u,v,-.65));
      hits.push({name:value.name, outline, opening:outer});
    }
  }
  const sideX = angle >= 0 ? w : 0;
  const sideFace = (z,y,a,b,col) => polygon([[sideX,y,z],[sideX,y,z+a],[sideX,y+b,z+a],[sideX,y+b,z]],col);
  if (Math.abs(angle) > .035) {
    sideFace(0,0,d,h,lighting(ctx, at(sideX,h,0), at(sideX,0,d), skin.side));
    sideFace(4,h-1.5,d-8,.52,"#889296");
    sideFace(1, 1, d-2, 2.8, "#263137");
    sideFace(2, 4.1, d-4, .75, "#647075");
    for (let i=0;i<22;i++) {
      const z = 16 + i * 5.2;
      sideFace(z, h * .24, 2.8, h * .50, "#192428");
      sideFace(z, h * .24, .52, h * .50, "#6c777a");
    }
  }
  // Folded upper sheet, chamfers and recessed ventilation grilles.
  lid(0,0,w,d,lighting(ctx, at(16,h,d), at(w,h,0), skin.top));
  lid(0,.7,w,1.7,skin.border);lid(1,1.9,w-2,.5,"#69767b");
  lid(0,2,1.25,d-3,"#bdc2bf");lid(w-1.7,3,1.4,d-5,"#606b70");
  if (!mini) {
    lid(8,d-8,w-16,.74,"#637074");lid(8,d-7.2,w-16,.49,skin.border);
    for (const x of [8,w-11]) for (const z of [6,d-14]) cap(x,z);
    for (let bank=0;bank<2;bank++) {
      const startX = w - 141 + bank * 53;
      for(let r=0;r<4;r++) for(let c=0;c<9;c++) {
        const x=startX + c*4.35, z=d*.49 + r*10;
        lid(x,z,2.05,6.25,skin.slot);lid(x+.14,z,1.9,.62,skin.border);
      }
    }
    // Embossed ports motif on the cover. The chassis carries no vendor branding.
    const mx=29,mz=32;
    lid(mx,mz,24,12,skin.slot);lid(mx+1.1,mz+1,21.8,10,skin.deck);
    for(let i=0;i<3;i++) lid(mx+4+i*6,mz+4,4.0,4.5,skin.slot);
  }
  front(0,0,w,h,lighting(ctx,at(0,h,0),at(w*.64,0,0),skin.front),0);
  // Folded front flanges meet the lid and the lower return on the visible side.
  polygon([[0,h,2.6],[w,h,2.6],[w,h-1.6,0],[0,h-1.6,0]],skin.border);
  polygon([[0,0,0],[w,0,0],[w,2.6,-1.4],[0,2.6,-1.4]],"#243037");
  front(0,h-1.65,w,1.35,skin.border);front(1,h-2.8,w-2,.75,"#899393");
  front(0,0,w,2.3,"#253139");front(3,2.3,w-6,.60,"#98a3a2");
  for (const x of [-7,w]) {
    front(x,1.1,7,h-2.2,"#6c777b",0);front(x,1.1,1.15,h-2.2,"#a6aeae",-.16);
    for (const y of [h*.2,h*.72]) {front(x+1.6,y,3.9,2.6,"#1c272d");front(x+1.7,y-.25,3.7,.4,"#a0a6a5");}
  }
  function label(text,x,y,size,color,bold=false) {
    if (mini || scale * size < 4.2) return;
    const a=at(x,y,-.9), b=at(x+1,y,-.9), c=at(x,y-1,-.9);
    ctx.save();ctx.transform(b[0]-a[0],b[1]-a[1],c[0]-a[0],c[1]-a[1],a[0],a[1]);
    ctx.fillStyle=color;ctx.font=(bold?"600 ":"500 ")+size+"px system-ui, sans-serif";
    ctx.fillText(text,0,0);ctx.restore();
  }
  const identity = options.identity || chassisIdentity(node);
  front(5,4.5,66,h-9,"#26323a");
  front(6,5.6,64,.46,"#8c9799");
  ctx.save();
  ctx.font = "600 8.1px system-ui, sans-serif";
  const modelSize = 8.1 * Math.min(1, 59 / Math.max(1, ctx.measureText(identity.model).width));
  ctx.restore();
  const titleY = identity.image ? .66 : identity.note ? .52 : .42;
  label(identity.model,8.4,h*titleY,modelSize,"#f1f4ef",true);
  if (identity.note) label(identity.note,8.4,h*(identity.image ? .44 : .24),5.6,"#ced9d9");
  if (identity.image) label(identity.image,8.4,h*.22,5.4,"#ced9d9");
  if (options.onSmallPlate) {
    const origin=at(8,h*.5,0), across=at(9,h*.5,0), below=at(8,h*.5-1,0);
    const factor=Math.min(Math.hypot(across[0]-origin[0],across[1]-origin[1]),
                          Math.hypot(below[0]-origin[0],below[1]-origin[1]));
    options.onSmallPlate(modelSize*factor < 12 || (identity.note && (identity.image ? 5.4 : 5.6)*factor < 9.5));
  }
  for (const {kind, x, y, width, height} of shape.panels) {
    if (kind === "bank") {
      front(x, y, width, height, "#323d42");
      continue;
    }
    const vent = kind === "module";
    front(x, y, width, height, vent ? "#333e45" : "#737e82");
    front(x + 1.4, y + 1.4, width - 2.8, height - 2.8, vent ? "#687276" : "#39464c");
    if (vent) {
      for (let rib = 0; rib < 9; rib++) front(x + 10 + rib * 7.4, y + 9, 2.5, height - 18, "#303b40");
      for (const pin of [x + 3, x + width - 6]) front(pin, y + 4, 2.5, 3.1, "#a4aaaa");
    } else if (kind === "uplink") label("Uplink", x + 4, h - 11, 3.8, "#bcc5c4");
  }
  for (const port of shape.ports) socket(port);
  return hits;
}
export function drawDevice(canvas, role, angle = DEFAULT_ANGLE, mini = false) {
  draw(canvas,{role},angle,{mini});
}

function place(part, rect, shape) {
  // Translate the panel's bottom-origin coordinates to CSS, preserving a uniform scale.
  part.style.left = (rect.x / shape.width * 100) + "%";
  part.style.bottom = (rect.y / shape.height * 100) + "%";
  part.style.width = (rect.width / shape.width * 100) + "%";
  part.style.height = (rect.height / shape.height * 100) + "%";
}

function flatPanel(host, node, interfaces, selected, onPort, identity) {
  const focusedPort = host.contains(document.activeElement) ? document.activeElement?.dataset.portName : null;
  const bindings = portBindings(node, interfaces);
  const shape = faceLayout(node.role);
  const bezel = document.createElement("div");
  bezel.className = "flat-bezel";
  bezel.style.aspectRatio = shape.width + " / " + shape.height;
  // Mobile browsers may dispatch click to a nearby button even on a blank bay.
  // Resolve a pointer selection from its unadjusted down/up coordinates.
  let pressedPort = null;
  const portAt = event => {
    const target = document.elementFromPoint(event.clientX, event.clientY)?.closest(".flat-port-hit");
    return target && bezel.contains(target) ? target.dataset.portName : null;
  };
  bezel.onpointerdown = event => { pressedPort = event.isPrimary ? portAt(event) : null; };
  bezel.onpointercancel = () => { pressedPort = null; };
  bezel.onpointerup = event => {
    if (pressedPort !== portAt(event)) pressedPort = null;
  };
  bezel.onclick = event => {
    const button = event.target.closest(".flat-port-hit");
    const name = event.detail === 0 ? button?.dataset.portName : pressedPort;
    pressedPort = null;
    if (name) onPort?.(name);
  };
  const part = (className, rect, tag = "span") => {
    const element = document.createElement(tag);
    element.className = className;
    place(element, rect, shape);
    bezel.append(element);
    return element;
  };
  const plate = part("flat-label", envelope(5, 4.5, 66, shape.height - 9), "div");
  renderPlate(plate, identity);
  for (const region of shape.panels) {
    const module = part("flat-panel", region);
    module.dataset.kind = region.kind;
    module.setAttribute("aria-hidden", "true");
    if (region.kind === "uplink") module.textContent = "Uplink";
  }
  let restoreFocus;
  const stateText = {up:"up", down:"down", disabled:"admin-down", unknown:"desconhecido"};
  for (const port of shape.ports) {
    const value = port.kind === "rj45" ? bindings.get(port.index) : null;
    const state = portState(value?.data);
    const jack = part("flat-socket", port);
    jack.dataset.kind = port.kind;
    jack.dataset.state = state;
    jack.setAttribute("aria-hidden", "true");
    if (!value) continue;
    jack.dataset.portName = value.name;
    const hit = part("flat-port-hit", port.hit, "button");
    hit.type = "button";
    hit.dataset.portName = value.name;
    hit.title = value.name + " · " + stateText[state];
    hit.setAttribute("aria-label", hit.title);
    hit.setAttribute("aria-pressed", String(value.name === selected));
    jack.classList.toggle("is-selected", value.name === selected);
    if (value.name === focusedPort) restoreFocus = hit;
  }
  host.replaceChildren(bezel);
  restoreFocus?.focus({preventScroll:true});
}
export class ChassisView {
  constructor(prefix = "", onPortSelect) {
    const find = name => document.getElementById(prefix + name);
    this.canvas = find("chassis");
    this.flatHost = find("flat-chassis");
    this.toggle = find("view-mode");
    this.rotate = find("rotate");
    this.reset = find("reset-view");
    this.onPort = onPortSelect;
    this.angle = DEFAULT_ANGLE; this.pitch = DEFAULT_PITCH; this.zoom = 1;
    this.targetVersion = 0;
    this.pending = 0; this.hits = []; this.flatDirty = true;
    this.haveCanvas = Boolean(this.canvas.getContext("2d"));
    // Both views are static until the operator interacts with the device.
    this.flat = !this.haveCanvas;
    this.stage = this.canvas.closest(".chassis-wrap") || this.canvas.parentElement;
    this.readout = document.createElement("div");
    this.readout.id = prefix + "scene-model";
    this.readout.className = "scene-model-readout";
    this.readout.dataset.compact = "false";
    this.stage.append(this.readout);
    this.canvas.setAttribute("aria-describedby", this.readout.id);
    this.flatHost.setAttribute("aria-describedby", this.readout.id);
    this.toggle.onclick = () => {this.flat = !this.flat; this.paint();};
    this.rotate.onclick = () => {
      const angles = [DEFAULT_ANGLE, .69, -.53, 0];
      const current = angles.indexOf(this.angle);
      this.angle=angles[(current+1)%angles.length];this.paint();
    };
    if(this.reset) this.reset.onclick=()=>this.resetView();
    this.canvas.onkeydown = event => {
      switch(event.key) {
        case "ArrowLeft": this.turn(-.095,0);break;
        case "ArrowRight": this.turn(.095,0);break;
        case "ArrowUp": this.turn(0,.07);break;
        case "ArrowDown": this.turn(0,-.07);break;
        case "+": case "=": this.zoom=clamp(this.zoom+.06,.80,1.12);this.paint();break;
        case "-": this.zoom=clamp(this.zoom-.06,.80,1.12);this.paint();break;
        case "Home": this.resetView();break;
        default:return;
      }
      event.preventDefault();
    };
    const hitAt = event => {
      if (!this.node || this.flat) return null;
      const cv = this.canvas;
      // Inputs and ResizeObserver can arrive before the next animation callback.
      if (this.pending || cv.clientWidth !== this.frameWidth || cv.clientHeight !== this.frameHeight) {
        this.renderNow();
      }
      const rect = cv.getBoundingClientRect();
      if (!rect.width || !rect.height) return null;
      const point = [(event.clientX - rect.left) * this.frameWidth / rect.width,
                     (event.clientY - rect.top) * this.frameHeight / rect.height];
      return this.hits.find(hit => inside(point, hit.outline)) || null;
    };
    let pointer = null;
    const moveGesture = event => {
      const dx = event.clientX - pointer.lastX, dy = event.clientY - pointer.lastY;
      const displacement = Math.hypot(event.clientX - pointer.x, event.clientY - pointer.y);
      if (displacement > 4) pointer.dragging = true;
      if (!pointer.dragging) return;
      this.canvas.style.cursor = "grabbing";
      if (dx || dy) this.turn(dx * .005, dy * .003);
      pointer.lastX = event.clientX; pointer.lastY = event.clientY;
    };
    this.canvas.onpointerdown = event => {
      if (pointer || event.button !== 0 || !event.isPrimary) return;
      pointer = {id:event.pointerId, version:this.targetVersion, port:hitAt(event)?.name,
                 x:event.clientX, y:event.clientY, lastX:event.clientX, lastY:event.clientY, dragging:false};
      this.canvas.setPointerCapture(event.pointerId);
    };
    this.canvas.onpointermove = event => {
      if (pointer) {
        if (pointer.id === event.pointerId) moveGesture(event);
        return;
      }
      const hit = hitAt(event);
      this.canvas.style.cursor = hit ? "pointer" : "grab";
      if (hit) this.canvas.title = hit.name;
      else this.canvas.removeAttribute("title");
    };
    this.canvas.onpointerup = event => {
      if (pointer?.id !== event.pointerId) return;
      // Some releases carry the final position without an intervening pointermove.
      moveGesture(event);
      const hit = pointer.dragging || pointer.version !== this.targetVersion ? null : hitAt(event);
      const selected = hit && hit.name === pointer.port;
      pointer = null;
      this.canvas.style.cursor = hit ? "pointer" : "grab";
      if (selected) this.onPort?.(hit.name, this.node.id);
    };
    this.canvas.onpointercancel = this.canvas.onlostpointercapture = event => {
      if (pointer?.id === event.pointerId) pointer = null;
      this.canvas.style.cursor = "grab";
    };
    this.canvas.addEventListener("contextlost",event=>{event.preventDefault();this.haveCanvas=false;this.flat=true;this.paint();});
    this.canvas.addEventListener("contextrestored",()=>{this.haveCanvas=true;this.paint();});
    new ResizeObserver(()=>this.paint()).observe(this.stage);
    new MutationObserver(()=>this.paint()).observe(this.stage,{attributes:true,attributeFilter:["data-light"]});
  }
  resetView() {this.angle=DEFAULT_ANGLE;this.pitch=DEFAULT_PITCH;this.zoom=1;this.paint();}
  turn(azimuth,elevation=0) {
    this.angle=clamp(this.angle+azimuth,-.82,.82);
    this.pitch=clamp(this.pitch+elevation,.13,.75);
    this.paint();
  }
  set(node,snapshot,selected,onPortSelect) {
    const targetChanged=node?.id!==this.node?.id || node?.role!==this.node?.role;
    if(onPortSelect) this.onPort=onPortSelect;
    const changed = targetChanged || node!==this.node || snapshot!==this.snapshot || selected!==this.selected;
    this.node=node;this.snapshot=snapshot;this.selected=selected;
    if(!changed)return;
    this.identity=chassisIdentity(node,snapshot);
    renderPlate(this.readout,this.identity);
    this.flatDirty=true;
    if(targetChanged) { this.targetVersion++; this.resetView(); } else this.paint();
  }
  paint() {
    if (!this.node || this.pending) return;
    this.pending = requestAnimationFrame(() => {
      this.pending = 0;
      this.renderNow();
    });
  }
  renderNow() {
    if (this.pending) cancelAnimationFrame(this.pending);
    this.pending = 0;
    if(!this.node || !this.stage.clientWidth || !this.stage.clientHeight) {
      this.hits = []; this.frameWidth = 0; this.frameHeight = 0; return;
    }
    this.canvas.hidden=this.flat;this.flatHost.hidden=!this.flat;
    this.rotate.hidden=this.flat;if(this.reset)this.reset.hidden=this.flat;
    this.toggle.disabled=!this.haveCanvas;
    this.toggle.textContent=this.flat?(this.haveCanvas?"Ver em 3D":"Vista frontal"):"Vista frontal";
    this.toggle.setAttribute("aria-pressed",String(this.flat));
    if(this.flat) {
      this.hits=[];
      if(this.flatDirty) {
        const id = this.node.id, version = this.targetVersion;
        flatPanel(this.flatHost,this.node,this.snapshot?.interfaces,this.selected,name=>{
          if (version === this.targetVersion) this.onPort?.(name, id);
        },this.identity);
        this.flatDirty=false;
      }
      const plate = this.flatHost.querySelector(".flat-label");
      const compact = this.flatHost.clientWidth < 760 || plate.scrollHeight > plate.clientHeight;
      this.readout.dataset.compact=String(compact);
    } else this.hits=draw(this.canvas,this.node,this.angle,{
      pitch:this.pitch,zoom:this.zoom,interfaces:this.snapshot?.interfaces,selected:this.selected,
      identity:this.identity,onSmallPlate:compact=>{this.readout.dataset.compact=String(Boolean(compact));},
      warm:["warm","quente"].includes(this.stage.dataset.light),
    });
    this.frameWidth = this.canvas.clientWidth;
    this.frameHeight = this.canvas.clientHeight;
  }
}
