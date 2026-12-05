"""Mando, the 3D welcome bot on the login page.

A small robot built from Three.js primitives (bundled in static/three.min.js, so it works offline):
it floats, blinks, waves, turns its head towards the mouse and types a welcome message in a
speech bubble. Rendered in its own frame, so nothing here can affect the rest of the app.
"""

from pathlib import Path

import streamlit as st

_THREE = Path(__file__).with_name("static") / "three.min.js"

_PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;background:transparent;overflow:hidden;font-family:Inter,-apple-system,'Segoe UI',sans-serif}
#wrap{position:relative;width:100%;height:100%}
canvas{display:block}
#bubble{position:absolute;left:50%;top:10px;transform:translateX(-50%);max-width:82%;min-height:22px;
 background:#fff;color:#0A2540;border:1px solid #DDE3F7;border-radius:14px;padding:10px 14px;font-size:14px;line-height:1.4;
 box-shadow:0 10px 30px rgba(79,70,229,.18);text-align:center;opacity:0;animation:pop .5s ease-out .4s forwards}
#bubble:after{content:"";position:absolute;left:50%;bottom:-8px;width:14px;height:14px;background:#fff;
 border-right:1px solid #DDE3F7;border-bottom:1px solid #DDE3F7;transform:translateX(-50%) rotate(45deg)}
#bubble b{background:linear-gradient(90deg,#4F46E5,#7C3AED,#0EA5E9);-webkit-background-clip:text;background-clip:text;color:transparent}
.caret{display:inline-block;width:2px;height:15px;background:#4F46E5;margin-left:2px;vertical-align:-2px;animation:blink .8s step-end infinite}
@keyframes blink{50%{opacity:0}}
@keyframes pop{from{opacity:0;transform:translateX(-50%) translateY(8px) scale(.95)}to{opacity:1;transform:translateX(-50%)}}
</style></head><body><div id="wrap"><div id="bubble"><span id="txt"></span><span class="caret"></span></div></div>
<script>__THREE__</script>
<script>
(function(){
var MSGS = __MSGS__;
var wrap=document.getElementById('wrap'), txt=document.getElementById('txt');
// typing loop
var mi=0, ci=0, del=false;
function tick(){
  var m=MSGS[mi];
  var plain=m.replace(/<[^>]+>/g,'');
  function show(n){var v=plain.slice(0,n).replace(/&/g,'&amp;').replace(/</g,'&lt;'); txt.innerHTML=v.replace('Mando','<b>Mando</b>');}
  if(!del){ci++; show(ci); if(ci>=plain.length){del=true; return setTimeout(tick,2600);} }
  else{ci-=2; if(ci<=0){ci=0; del=false; mi=(mi+1)%MSGS.length;} show(ci);}
  setTimeout(tick, del?18:38);
}
setTimeout(tick,700);

var W=wrap.clientWidth, H=wrap.clientHeight;
var renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});
renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2)); renderer.setSize(W,H);
renderer.outputEncoding=THREE.sRGBEncoding;
wrap.appendChild(renderer.domElement);
var scene=new THREE.Scene();
var cam=new THREE.PerspectiveCamera(32,W/H,0.1,100); cam.position.set(0,0.35,9.2);
scene.add(new THREE.HemisphereLight(0xffffff,0xc7d2fe,0.95));
var key=new THREE.DirectionalLight(0xffffff,0.9); key.position.set(3,5,6); scene.add(key);
var rim=new THREE.PointLight(0x7c3aed,1.2,20); rim.position.set(-4,2,-2); scene.add(rim);
var fill=new THREE.PointLight(0x0ea5e9,0.8,20); fill.position.set(4,-1,3); scene.add(fill);

var white=new THREE.MeshStandardMaterial({color:0xf8fafc,roughness:0.35,metalness:0.1});
var indigo=new THREE.MeshStandardMaterial({color:0x8b5cf6,roughness:0.4,metalness:0.2});
var visorM=new THREE.MeshStandardMaterial({color:0x0a2540,roughness:0.15,metalness:0.4});
var glow=new THREE.MeshBasicMaterial({color:0x22d3ee});
var amber=new THREE.MeshStandardMaterial({color:0xf59e0b,emissive:0xf59e0b,emissiveIntensity:0.9});

var bot=new THREE.Group(); scene.add(bot);
// body
var body=new THREE.Mesh(new THREE.CapsuleGeometry(0.78,0.55,12,24),white); body.position.y=-1.05; bot.add(body);
var belt=new THREE.Mesh(new THREE.TorusGeometry(0.80,0.07,12,48),indigo); belt.rotation.x=Math.PI/2; belt.position.y=-1.0; bot.add(belt);
var badge=new THREE.Mesh(new THREE.CircleGeometry(0.2,32),amber); badge.position.set(0,-0.72,0.79); bot.add(badge);
// head
var head=new THREE.Group(); head.position.y=0.42; bot.add(head);
var skull=new THREE.Mesh(new THREE.SphereGeometry(1,40,32),white); skull.scale.set(1.12,0.92,0.98); head.add(skull);
var visor=new THREE.Mesh(new THREE.SphereGeometry(0.72,40,32),visorM); visor.scale.set(1.22,0.82,0.36); visor.position.set(0,0.0,0.9); visor.visible=false; head.add(visor);
var eyes=[];
[-0.32,0.32].forEach(function(x){var e=new THREE.Mesh(new THREE.CapsuleGeometry(0.075,0.14,6,12),glow); e.position.set(x,0.08,1.16); head.add(e); eyes.push(e);});
var smile=new THREE.Mesh(new THREE.TorusGeometry(0.17,0.03,8,24,Math.PI),glow); smile.rotation.z=Math.PI; smile.position.set(0,-0.2,1.13); head.add(smile);
[-1.12,1.12].forEach(function(x){var ear=new THREE.Mesh(new THREE.CylinderGeometry(0.16,0.16,0.14,24),indigo); ear.rotation.z=Math.PI/2; ear.position.set(x,0,0); head.add(ear);});
var stalk=new THREE.Mesh(new THREE.CylinderGeometry(0.035,0.035,0.42,12),indigo); stalk.position.y=1.05; head.add(stalk);
var bulb=new THREE.Mesh(new THREE.SphereGeometry(0.12,20,16),amber); bulb.position.y=1.3; head.add(bulb);
// arms
function arm(side){var g=new THREE.Group(); g.position.set(side*0.92,-0.75,0);
  var a=new THREE.Mesh(new THREE.CapsuleGeometry(0.15,0.5,8,16),white); a.position.y=-0.32; g.add(a);
  var h=new THREE.Mesh(new THREE.SphereGeometry(0.19,20,16),indigo); h.position.y=-0.72; g.add(h);
  bot.add(g); return g;}
var armL=arm(-1), armR=arm(1);
// soft shadow
var sc=document.createElement('canvas'); sc.width=sc.height=128; var sx=sc.getContext('2d');
var gr=sx.createRadialGradient(64,64,0,64,64,64); gr.addColorStop(0,'rgba(79,70,229,0.35)'); gr.addColorStop(1,'rgba(79,70,229,0)');
sx.fillStyle=gr; sx.fillRect(0,0,128,128);
var shadow=new THREE.Mesh(new THREE.PlaneGeometry(2.6,0.8),new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(sc),transparent:true,depthWrite:false}));
shadow.position.y=-2.35; shadow.rotation.x=-Math.PI/2.4; scene.add(shadow);
// orbiting sparkles
var sparks=[]; for(var i=0;i!==14;i++){var s=new THREE.Mesh(new THREE.SphereGeometry(0.035,8,8),new THREE.MeshBasicMaterial({color:[0x6366f1,0x0ea5e9,0xf59e0b,0x22c55e][i%4]}));
  s.userData={r:1.9+Math.random()*0.6,a:Math.random()*6.28,s:0.3+Math.random()*0.5,y:(Math.random()-0.5)*2.2}; scene.add(s); sparks.push(s);}
bot.position.y=-0.15;

// mouse: whole page if we can reach it, else this frame
var mx=0,my=0;
function track(e,rect){var cx=rect?rect.left+rect.width/2:W/2, cy=rect?rect.top+rect.height/2:H/2;
  mx=Math.max(-1,Math.min(1,(e.clientX-cx)/400)); my=Math.max(-1,Math.min(1,(e.clientY-cy)/300));}
try{var fr=window.frameElement; window.parent.document.addEventListener('mousemove',function(e){track(e,fr?fr.getBoundingClientRect():null);});}catch(err){}
document.addEventListener('mousemove',function(e){track(e,null);});

var t0=performance.now(), blinkAt=1.5;
function frame(now){
  var t=(now-t0)/1000;
  // dance: bounce on the beat, sway, alternate arms, and a spin every 8 s
  var beat=t*3.2, bounce=Math.abs(Math.sin(beat))*0.24;
  bot.position.y=-0.25+bounce;
  shadow.scale.setScalar(1-bounce*0.5);
  bot.rotation.z=Math.sin(beat)*0.13;
  head.rotation.z=Math.sin(beat+1.2)*0.16;
  armR.rotation.z=2.15+Math.sin(beat*2)*0.55;
  armL.rotation.z=-2.15+Math.sin(beat*2+Math.PI)*0.55;
  var cyc=t%8, spin=0;
  if(cyc<1.1){var p=cyc/1.1; spin=(p<0.5?2*p*p:1-Math.pow(-2*p+2,2)/2)*Math.PI*2;}
  bot.rotation.y=spin+mx*0.18;
  head.rotation.y+=((mx*0.5)-head.rotation.y)*0.08;
  head.rotation.x+=((my*0.3)-head.rotation.x)*0.08;
  if(t>blinkAt){var k=(t-blinkAt)/0.16; var sy=k<1?Math.abs(1-2*k):1; eyes.forEach(function(e){e.scale.y=Math.max(0.1,sy);}); if(k>=1)blinkAt=t+2+Math.random()*3;}
  amber.emissiveIntensity=0.7+0.5*Math.sin(t*4);
  sparks.forEach(function(s){var u=s.userData; u.a+=0.01*u.s*3; s.position.set(Math.cos(u.a)*u.r,u.y+Math.sin(t*u.s*2)*0.15,Math.sin(u.a)*u.r*0.6);});
  renderer.render(scene,cam); requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
window.addEventListener('resize',function(){W=wrap.clientWidth;H=wrap.clientHeight;renderer.setSize(W,H);cam.aspect=W/H;cam.updateProjectionMatrix();});
})();
</script></body></html>"""

DEFAULT_MSGS = [
    "Hi, I'm <b>Mando</b> 👋 I keep your AI agent within its mandate.",
    "Sign a mandate, and your agent can only spend what you allow.",
    "Prompt-injection attacks? I block them before any money moves.",
    "Log in to get started. Your wallet will thank you. 💜",
]


def render(height: int = 330, messages: list[str] | None = None) -> None:
    import json

    page = (_PAGE.replace("__THREE__", _THREE.read_text(encoding="utf-8"))
            .replace("__MSGS__", json.dumps(messages or DEFAULT_MSGS)))
    if hasattr(st, "iframe"):
        st.iframe(page, height=height)
    else:
        import streamlit.components.v1 as components
        components.html(page, height=height)
