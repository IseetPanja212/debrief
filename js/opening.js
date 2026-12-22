// Debrief's opening: the object comes apart, shows what's inside, then locks back together.
'use strict';
const Opening = (() => {
const cl=(x)=>Math.max(0,Math.min(1,x)),mix=(a,b,k)=>a+(b-a)*k;
const io=(t,a,b)=>{const x=cl((t-a)/(b-a));return x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2},out=(t,a,b)=>1-Math.pow(1-cl((t-a)/(b-a)),4);
const back=(t,a,b)=>{const x=cl((t-a)/(b-a))-1;return x<=-1?0:1+2.2*x*x*x+1.2*x*x};
const el=(p,c,h='')=>{const e=document.createElement('div');e.className=c;e.innerHTML=h;p.append(e);return e};
// ---------- Debrief
function deb(st){
  const iso=st.querySelector('.iso'),pa=el(iso,'L paper');
  const lns=[],T=['Weekly sync, Donor CRM','Marcus: test import worked, but','4,000 records have duplicates.','Vendor keeps old system to March','(nobody has that in writing)','Receipts could go out twice','if we slip past the 28th.','Agreed: freeze until January 6.','Dev to open a vendor ticket today','Next sync Monday, same time'];
  T.forEach((s,i)=>{const e=el(pa,'ln',s);e.style.top=(28+i*41)+'px';lns.push(e)});
  const S=[[2,'#ffbb73','4,000 records have duplicates.','Issue','Marcus',222],[3,'#ffe066','Vendor keeps old system to March','Assumption','Not confirmed yet',254],[5,'#ff9cbc','Receipts could go out twice','Risk','Elena, 28 Dec',208],[7,'#9be6a8','Agreed: freeze until January 6.','Decision','Until 6 Jan',232],[8,'#9cc9ff','Dev to open a vendor ticket today','Action','Dev, today',256]]
   .map(([r,c,q,k,o,w],i)=>{const e=el(iso,'st L',`<span class="q">${q}</span><span class="k">${k}</span><span class="o">${o}</span>`);e.style.background=c;return{e,l:lns[r],w,i,x:-289,y:-206+r*41,q:e.children[0],k:e.children[1],o:e.children[2]}});
  return(t,mx,my)=>{
    const lay=io(t,1.9,4.6),en=io(t,4.4,5.8);
    iso.style.transform=`translate(${mix(125,0,lay)}px,0) rotateX(${mix(mix(18,42,lay),16,en)+my*-12}deg) rotateY(${mix(-14,-6,en)+mx*14}deg) rotateZ(${mix(mix(-3,-16,lay),-2,en)}deg)`;
    for(const s of S){const pen=io(t,.4+s.i*.28,.8+s.i*.28),up=io(t,2+s.i*.12,3+s.i*.12),go=io(t,3.3+s.i*.17,4.5+s.i*.17),dn=io(t,4.6,5.6);
      const w=mix(s.w,236,go),h=mix(28,70,go);
      Object.assign(s.e.style,{width:w+'px',height:h+'px',left:mix(s.x,62,go)+'px',top:mix(s.y,-219+s.i*88,go)+'px',borderRadius:mix(3,8,go)+'px',opacity:pen>0?1:0,clipPath:pen<1?`inset(0 ${(1-pen)*100}% 0 0)`:'none',transform:`translateZ(${1+up*(90+s.i*16)*(1-dn)+dn*12}px)`,boxShadow:up>0?`0 ${up*22}px ${up*30}px -10px rgba(40,45,35,${.32*up})`:'none'});
      s.l.style.opacity=1-.84*cl(up*3);s.q.style.opacity=1-cl(go*2.4);s.k.style.opacity=s.o.style.opacity=cl(go*2.4-1.3)}
  }}

const LOOK = `*{box-sizing:border-box}:host{display:block}.fit{position:relative;width:100%}.stage{position:absolute;left:0;top:0;height:630px;transform-origin:0 0}.obj{position:absolute;right:0;top:0;width:750px;height:630px}
.txt{position:absolute;left:64px;top:0;height:630px;width:430px;display:flex;flex-direction:column;justify-content:center;z-index:5;pointer-events:none}
.nm{font:700 30px Fam;margin-bottom:22px}.txt h2{font:700 54px/1.03 Fam;letter-spacing:-1.2px;margin:0 0 20px;text-wrap:balance}.txt p{margin:0;font-size:20px}
canvas{position:absolute;left:0;top:0;width:750px;height:630px}
.scene{position:absolute;right:0;top:0;width:720px;height:630px;perspective:1700px}
.iso,.iso .L{position:absolute;transform-style:preserve-3d}.iso{left:50%;top:50%}
.tag{position:absolute;left:0;top:0;font:600 17px Pub;white-space:nowrap;opacity:0;pointer-events:none;z-index:6}
.deb{background:#e9ebe6;color:#1b1d22}.deb .txt p{color:#454a53}
.deb .paper{left:-310px;top:-235px;width:330px;height:470px;background:#fdfdfb;border-radius:4px;box-shadow:0 40px 60px -20px rgba(40,45,35,.35),0 2px 4px rgba(0,0,0,.12);padding:26px 26px;font:400 17px/30px News;color:#33373e}
.deb .ln{position:absolute;left:26px;height:30px;white-space:nowrap}
.deb .st{position:absolute;overflow:hidden;border-radius:3px;transform-origin:0 50%}.deb .st span{position:absolute;white-space:nowrap}
.deb .st .q{left:5px;top:0;font:400 17px/28px News;color:#1b1d22}.deb .st .k{left:16px;top:10px;font:700 20px/24px Fam}.deb .st .o{left:16px;top:37px;font:400 15px/20px Pub;color:#25282d}`;
const about = {"name": "Debrief", "line": "Messy notes in. Clean log out.", "sub": "Meeting notes sorted by AI on your own computer", "bg": "#e9ebe6", "dark": false, "from": 0.2, "to": 5.9, "speed": 1.15, "still": 8};
// One moving picture, drawn from a clock, so it can be played, paused or photographed at any moment.
// card: with the headline beside it (the app's intro, link pictures, videos). Without: the object alone (the website).
return function Opening(host, { card = false } = {}) {
  const W = card ? 1200 : 750, root = host.attachShadow({ mode: 'open' }), sheet = new CSSStyleSheet();
  sheet.replaceSync(LOOK); root.adoptedStyleSheets = [sheet];
  root.innerHTML = `<div class="fit"><div class="stage deb">${card ? `<div class="txt"><b class="nm">${about.name}</b><h2>${about.line}</h2><p>${about.sub}</p></div>` : ''}<div class="obj" aria-hidden="true"><div class="scene"><div class="iso"></div></div></div></div></div>`;
  const fit = root.querySelector('.fit'), stage = root.querySelector('.stage'), obj = root.querySelector('.obj');
  fit.style.aspectRatio = `${W}/630`; stage.style.width = W + 'px'; stage.style.background = 'none';
  const draw = deb(obj);
  let t = 0, mx = 0, my = 0, tx = 0, ty = 0, on = true, run = null, raf = 0, last = 0;
  const paint = () => draw(t, mx, my);
  const size = () => { stage.style.transform = `scale(${fit.clientWidth / W})`; paint(); };
  new ResizeObserver(size).observe(fit);
  new IntersectionObserver((e) => { on = e[0].isIntersecting; if (on) wake(); }).observe(fit);
  function tick(now) {
    const d = Math.min(0.05, (now - last) / 1000); last = now; raf = 0;
    if (run) { t += d * run.speed; if (t >= run.to) { t = run.to; const r = run; run = null; r.done?.(); } }
    mx += (tx - mx) * 0.08; my += (ty - my) * 0.08; paint();
    if (on && (run || Math.abs(tx - mx) + Math.abs(ty - my) > 0.002)) raf = requestAnimationFrame(tick); // rest when nothing moves
  }
  function wake() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(tick); } }
  const area = card ? window : fit;
  area.addEventListener('pointermove', function move(e) { if (!fit.isConnected) { area.removeEventListener('pointermove', move); return; } const r = fit.getBoundingClientRect(); tx = (e.clientX - r.left) / r.width - 0.5; ty = (e.clientY - r.top) / r.height - 0.5; wake(); });
  fit.addEventListener('pointerleave', () => { tx = ty = 0; wake(); });
  Opening.ready.then(size);
  return {
    get t() { return t; },
    seek(x) { run = null; t = x; paint(); },
    play({ from = about.from, to = 8.6, speed = 1, done } = {}) { t = from; run = { to, speed, done }; wake(); },
  };
};
})();
Opening.about = {"name": "Debrief", "line": "Messy notes in. Clean log out.", "sub": "Meeting notes sorted by AI on your own computer", "bg": "#e9ebe6", "dark": false, "from": 0.2, "to": 5.9, "speed": 1.15, "still": 8};
Opening.ready = Promise.all([["Fam", 700, "familjen-grotesk-latin-700-normal"], ["Pub", 400, "public-sans-latin-400-normal"], ["Pub", 600, "public-sans-latin-600-normal"], ["News", 400, "newsreader-latin-400-normal"]].map(([n, w, f]) => { const x = new FontFace(n, `url(fonts/${f}.woff2)`, { weight: String(w) }); document.fonts.add(x); return x.load().catch(() => {}); }));
