const turn = 2 * Math.PI;
const mint = '#9ce9ac';
const amber = '#ffc071';

function arc(ctx, radius, start, end, color, width) {
  ctx.beginPath();
  ctx.arc(0, 0, radius, start, end);
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
}

// Measure distance along each route so signals maintain their speed through bends.
function route(ctx, points, phase, energized, color) {
  ctx.beginPath();
  points.forEach(([x,y], i) => i ? ctx.lineTo(x,y) : ctx.moveTo(x,y));
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.4;
  ctx.stroke();
  const [x,y] = points.at(-1);
  ctx.beginPath();
  ctx.arc(x,y,2.6,0,turn);
  ctx.stroke();
  if (energized) signal(ctx, points, phase, amber);
}

function signal(ctx, points, phase, color) {
  const lengths = points.slice(1).map(([x,y], i) => Math.hypot(x-points[i][0], y-points[i][1]));
  let distance = phase * lengths.reduce((sum,n) => sum+n,0);
  for (const [i,length] of lengths.entries()) {
    if (distance <= length) {
      const [a,b] = points[i], [c,d] = points[i+1];
      const f = distance/length;
      ctx.save();
      ctx.fillStyle = ctx.shadowColor = color;
      ctx.shadowBlur = 7;
      ctx.beginPath();
      ctx.arc(a+(c-a)*f,b+(d-b)*f,2.2,0,turn);
      ctx.fill();
      ctx.restore();
      break;
    }
    distance -= length;
  }
}

const layouts = {
  iris: { arms:6, routes:[[[24,-6],[45,-6],[66,15],[91,15]], [[38,-13],[51,-13],[72,8],[82,8]]], rings:[105,112] },
  quadrant: { arms:4, routes:[[[18,8],[43,8],[62,27],[94,27]],[[20,18],[39,18],[60,39],[83,39]],[[25,32],[37,32],[57,52],[72,52]]], rings:[96,108] },
  nested: { arms:4, routes:[[[31,0],[51,0],[60,9],[87,9],[96,0],[108,0]]], rings:[28,40,55,70,86,109] },
  radial: { arms:8, routes:[[[21,0],[98,0]],[[30,4],[62,4],[72,14],[91,14]],[[33,-5],[55,-5],[66,-16],[82,-16]]], rings:[109] }
};

const radialRoutes = layouts.radial.routes.map(points => [[0, 0], ...points]);
const travelTime = 0.8;
const amberRotation = 0.06;
const mintRotation = -0.19;

export function advanceRadialSignals(state, time, dt, mode, level) {
  const mintTarget = Number(mode === "listen");
  state.centerTint += (mintTarget - state.centerTint) * (1 - Math.exp(-dt / 0.105));
  const speaking = level >= 0.085;
  const blend = 1 - Math.exp(-dt / 0.11);
  for (const [ring, activeMode, speed] of [
    [state.amber, "speak", amberRotation],
    [state.mint, "listen", mintRotation],
  ]) {
    const target = Number(speaking && mode === activeMode);
    ring.activity += (target - ring.activity) * blend;
    ring.angle += speed * (1 + 0.4 * ring.activity) * dt;
  }

  state.dots = state.dots.filter(dot => time - dot.born < travelTime);
  if (mode === "idle" || !speaking) {
    state.next = time;
    return;
  }

  if (mode !== state.mode) state.next = time;
  state.mode = mode;
  if (time < state.next) return;

  const listening = mode === "listen";
  for (const offset of [0, 4]) {
    state.dots.push({
      born: time,
      arm: (state.step * 3 + offset) % layouts.radial.arms,
      path: Math.floor(state.step / 4) % radialRoutes.length,
      listening,
    });
  }
  state.step++;
  state.next = time + 0.2 - 0.11 * Math.min(1, level);
}

function radialOrbits(ctx, time, outerRing, sweep, openingTime) {
  arc(ctx, 103, 0, turn, '#709a7c', 1.1);
  arc(ctx, 131, 0, turn, '#709a7c', 1.1);
  for (let i = 0; i < 4; i++) {
    const start = i * turn / 4 + time * 0.13 + sweep;
    arc(ctx, 120, start, start + 1.05, '#a0e9ad', 1.8);
  }
  for (let i = 0; i < 3; i++) {
    const start = i * turn / 3 + outerRing.angle + mintRotation * openingTime - sweep;
    arc(ctx, 125, start, start + 1.38, '#81bc95', 1.1 + 0.8 * outerRing.activity);
    arc(ctx, 128, start, start + 0.24, mint, 2 + 1.5 * outerRing.activity);
  }
}

function blendRgb(from, to, amount) {
  return from.map((channel, index) => Math.round(channel + (to[index] - channel) * amount)).join(",");
}

function radialPulse(ctx, time, energy, lamp, highlight) {
  const breath = (1 + Math.sin(time * 1.7)) / 2;
  const core = 16 + 2 * breath + energy * 9;
  const light = ctx.createRadialGradient(0, 0, 1, 0, 0, core);
  light.addColorStop(0, 'rgb(' + highlight + ')');
  light.addColorStop(0.56, 'rgb(' + lamp + ')');
  light.addColorStop(1, 'rgba(' + lamp + ',0.32)');
  ctx.fillStyle = light;
  ctx.beginPath();
  ctx.arc(0, 0, core, 0, turn);
  ctx.fill();
  const ring = core + 4;
  for (let i = 0; i < 4; i++) {
    const start = time * 0.31 + i * turn / 4;
    arc(ctx, ring, start, start + 1.03, 'rgb(' + lamp + ')', 1.6);
  }
}

export function drawCircuit(ctx, name, time, energy, mode, radialSignals, assembly) {
  const {arms,routes,rings} = layouts[name];
  const active = mode !== 'idle';
  const listening = mode === 'listen';
  const radial = name === "radial";
  const tint = radial ? radialSignals.centerTint : Number(listening);
  const lamp = blendRgb([255, 186, 92], [158, 244, 178], tint);
  ctx.translate(140,140);
  ctx.save();
  if (assembly) ctx.scale(assembly.seed, assembly.seed);
  const radius = (radial ? 46 + 12 * energy : 34) + 23*energy + 3*Math.sin(time*1.4);
  const glow = ctx.createRadialGradient(0,0,1,0,0,radius);
  glow.addColorStop(0,'rgba('+lamp+','+(.23+.47*energy)+')');
  glow.addColorStop(.42,'rgba('+lamp+','+(.07+.17*energy)+')');
  glow.addColorStop(1,'rgba('+lamp+',0)');
  ctx.fillStyle = glow;
  ctx.fillRect(-radius,-radius,2*radius,2*radius);
  ctx.restore();
  const openingTime = assembly?.elapsed ?? 0;
  // The extra turn eases into a fixed angle while the baseline spin continues.
  const sweep = assembly ? (assembly.sweep ?? 1.35 * assembly.rings) : 0;
  const orbitTime = time + openingTime;
  ctx.save();
  if (assembly) {
    ctx.globalAlpha *= assembly.rings;
    const scale = .24 + .76 * assembly.rings;
    ctx.scale(scale, scale);
  }
  if (radial) radialOrbits(ctx, orbitTime, radialSignals.mint, sweep, openingTime);
  rings.forEach((r,i) => {
    const sectors = name==='iris'?3:4;
    const angle = radial ? radialSignals.amber.angle + amberRotation * openingTime + sweep : time*(i%2 ? -.085 : .06) + i*.63;
    const width = radial ? 2.7 + 1.7 * radialSignals.amber.activity : i%2 ? 1 : 2.7;
    for(let j=0;j<sectors;j++){
      const start = angle+j*turn/sectors;
      arc(ctx,r,start,start+turn/sectors*(name==='radial'?.40:.76),i%3===0?amber:'#79b98d',width);
    }
  });
  ctx.restore();
  ctx.save();
  if (assembly) {
    ctx.rotate((1 - assembly.traces) * .48);
    ctx.beginPath();
    ctx.arc(0, 0, 101 * assembly.traces, 0, turn);
    ctx.clip();
  }
  for(let i=0;i<arms;i++){
    ctx.save();
    ctx.rotate(i*turn/arms);
    routes.forEach((points,j)=>{
      const phase=(time*.39+i*.381+j*.23)%1;
      route(ctx,points,listening?1-phase:phase,!radial && active && (j===0 || (i+j)%3===0),j===0?mint:'#5c9772');
    });
    ctx.restore();
  }
  ctx.restore();
  ctx.save();
  if (assembly) {
    ctx.globalAlpha *= assembly.rings;
  }
  ctx.rotate(-orbitTime * .047 - sweep * .65);
  for(let i=0;i<60;i++){
    ctx.rotate(turn/60);
    ctx.fillStyle=i%5?'#41644e':'#9cc7a4';
    ctx.fillRect(116,0,i%5?2:5,1);
  }
  ctx.restore();
  if (radial) {
    for (const dot of radialSignals.dots) {
      const progress = (time - dot.born) / travelTime;
      ctx.save();
      ctx.rotate(dot.arm * turn / arms);
      signal(ctx, radialRoutes[dot.path], dot.listening ? 1 - progress : progress, dot.listening ? mint : amber);
      ctx.restore();
    }
    if (assembly) ctx.scale(assembly.seed, assembly.seed);
    radialPulse(ctx, time, energy, lamp, blendRgb([255, 242, 205], [234, 255, 237], tint));
    return;
  }
  ctx.fillStyle='rgb('+lamp+')';
  ctx.beginPath();
  if(name==='quadrant'){
    const d=8+3*energy;
    ctx.moveTo(0,-d);ctx.lineTo(d,0);ctx.lineTo(0,d);ctx.lineTo(-d,0);ctx.closePath();
  }else ctx.arc(0,0,(name==='nested'?11:6)+3*energy,0,turn);
  ctx.fill();
  arc(ctx,16+energy*2,0,turn,listening?mint:amber,1.4);
}
