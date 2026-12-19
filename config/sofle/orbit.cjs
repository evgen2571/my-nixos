// SPDX-License-Identifier: GPL-2.0-or-later
// Run: node orbit.cjs (writes orbit.h and sofle-orbit.svg).
const fs = require("node:fs");
const W=32, H=128, N=36, FPS=12, TAU=2*Math.PI;
function scene(frame) {
  const p = new Set();
  const pixel = (x,y) => y*W+x;
  const put = (x,y) => {
    if (x<0 || x>=W || y<0 || y>=H) throw Error("Pixel out of bounds");
    p.add(pixel(x,y));
  };
  const cross = (x,y) => {
    put(x,y); put(x-1,y); put(x+1,y); put(x,y-1); put(x,y+1);
  };
  let seed=2571;
  const rnd = n => ((seed=(Math.imul(seed,1664525)+1013904223)>>>0)>>>8)%n;
  for (let i=0;i<32;i++) put(2+rnd(28),7+rnd(113));
  for (const [x,y] of [[7,23],[25,39],[6,95],[24,109]]) cross(x,y);
  // Keep the outline and both halves of the ring identical in every frame.
  const body = new Set(), backRing = new Set(), frontRing = new Set();
  for (let i=0;i<320;i++) {
    const t=i*TAU/320, x=Math.round(15.5+13.5*Math.cos(t));
    const y=Math.round(64+4.7*Math.sin(t)-4*Math.cos(t));
    (i<=160 ? frontRing : backRing).add(pixel(x,y));
  }
  const inDisk = (x,y) => (x-15.5)**2+(y-64)**2<=9.3**2;
  for (const z of backRing) if (!inDisk(z%W, Math.floor(z/W))) body.add(z);
  for (let y=53;y<=75;y++) for (let x=5;x<=26;x++) {
    if (!inDisk(x,y)) continue;
    p.delete(pixel(x,y));
    if ([[1,0],[-1,0],[0,1],[0,-1]].some(([u,v])=>!inDisk(x+u,y+v))) body.add(pixel(x,y));
  }
  for (const z of frontRing) body.add(z);
  for (const z of body) p.add(z);
  const closeToBody = (x,y) => {
    for(let v=-1;v<=1;v++) for(let u=-1;u<=1;u++) if(body.has(pixel(x+u,y+v))) return true;
    return false;
  };
  const phase=frame*TAU/N;
  // Surface bands move across the sphere, with a dark pixel of clearance at the rim.
  for(const [y,offset,size] of [[58,0.35,0.56],[60,1.42,0.82],[62,0.82,0.47]]) {
    const width=Math.sqrt(7.7**2-(y-64)**2);
    for(let x=8;x<=23;x++) {
      const u=(x-15.5)/width;
      if(Math.abs(u)>=1 || closeToBody(x,y)) continue;
      const lon=Math.asin(u)-phase+offset;
      if(Math.cos(lon)>Math.cos(size) || (y===60 && Math.cos(lon+Math.PI)>0.88)) put(x,y);
    }
  }
  for (const j of [-2,-1,0]) {
    const t=(frame+j)*TAU/N, x=Math.round(15.5+12*Math.cos(t)), y=Math.round(64+41*Math.sin(t));
    if (j===0) {
      // The whole sprite passes behind Saturn instead of merging into the ring.
      if ([[0,0],[1,0],[-1,0],[0,1],[0,-1]].every(([u,v])=>!closeToBody(x+u,y+v) && !inDisk(x+u,y+v))) cross(x,y);
    } else if (!closeToBody(x,y) && !inDisk(x,y)) put(x,y);
  }
  return p;
}
const scenes=Array.from({length:N},(_,i)=>scene(i));
const frames=scenes.map(p=>{
  const buf=new Uint8Array(W*H/8);
  for(const z of p) {
    const x=z%W, y=Math.floor(z/W);
    buf[x+W*(y>>3)]|=1<<(y&7);
  }
  for(let y=0;y<H;y++) for(let x=0;x<W;x++)
    if (Boolean(buf[x+W*(y>>3)] & 1<<(y&7))!==p.has(y*W+x)) throw Error("Round-trip failed");
  return buf;
});
if(new Set(frames.map(f=>f.join(","))).size!==N) throw Error("Duplicate frames");
const common=[...scenes[0]].filter(z=>scenes.every(p=>p.has(z)));
const path = p=>p.map(z=>"M"+z%W+" "+Math.floor(z/W)+"h1v1h-1z").join(" ");
const svg=['<svg xmlns="http://www.w3.org/2000/svg" width="160" height="640" viewBox="0 0 32 128" shape-rendering="crispEdges">',
  '<title>Orbit — 32 by 128 OLED preview</title>', '<rect width="32" height="128" fill="black"/>',
  '<path fill="white" d="'+path(common)+'"/>'];
for(let i=0;i<N;i++) {
  const times=[0,...(i?[i/N]:[]),...(i+1<N?[(i+1)/N]:[]),1];
  const values=[...(i?["hidden"]:[]),"visible",...(i+1<N?["hidden"]:[])];
  values.push(values[0]);
  if(times.length!==values.length) throw Error("Animation timing mismatch");
  svg.push('<path fill="white" visibility="'+values[0]+'" d="'+path([...scenes[i]].filter(z=>!common.includes(z)))+'">'
    +'<animate attributeName="visibility" calcMode="discrete" dur="'+N/FPS+'s" repeatCount="indefinite" keyTimes="'
    +times.map(t=>t.toFixed(9)).join(";")+'" values="'+values.join(";")+'"/></path>');
}
fs.writeFileSync("sofle-orbit.svg",svg.concat("</svg>","").join("\n"));
const c=["// SPDX-License-Identifier: GPL-2.0-or-later","// Generated from orbit.cjs. Portrait QMK page order.",
  "#pragma once","#include <stdint.h>","enum { ORBIT_N = "+N+", ORBIT_FPS = "+FPS+" };",
  "static const uint8_t orbit[ORBIT_N]["+W*H/8+"] = {"];
for(const buf of frames) {
  c.push("    {");
  for(let i=0;i<buf.length;i+=16)
    c.push("        "+Array.from(buf.slice(i,i+16),v=>"0x"+v.toString(16).padStart(2,"0")).join(", ")+",");
  c.push("    },");
}
fs.writeFileSync("orbit.h",c.concat("};","").join("\n"));
