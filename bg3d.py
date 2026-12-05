"""Light 3D background for the whole LeashPay app.

A slowly rotating "payment network" globe drawn on a fixed canvas behind
the page: nodes, links, green packets that reach their destination and the
odd red packet that gets stopped half-way (a blocked payment).

Pure canvas-2D with a tiny perspective projection - no library, no network,
cheap on CPU. Runs in the main page via st.html (Streamlit >= 1.5x); on older
Streamlit it falls back to components.html and draws into the parent page.
"""

import streamlit as st

_JS = r"""
<span id="lp-bg3d-anchor" style="display:none"></span>
<script>
(function () {
  var D, W;
  try { D = window.parent.document; W = window.parent; } catch (e) { D = document; W = window; }
  if (!D.querySelector('.stApp') ) { D = document; W = window; }
  var ID = 'lp-bg3d';
  var MODE = '__MODE__';

  if (MODE === 'off') {
    var old = D.getElementById(ID);
    if (old) { old.remove(); }
    if (W.__lpBg && W.__lpBg.stop) { W.__lpBg.stop(); }
    W.__lpBg = null;
    var st0 = D.getElementById(ID + '-css'); if (st0) st0.remove();
    return;
  }
  if (D.getElementById(ID)) { return; }           // already running (reruns)

  var app = D.querySelector('.stApp') || D.body;
  var DARK = { bg: '#0e1117', node: [125, 211, 252], link: [129, 140, 248], star: [203, 213, 225], ok: [74, 222, 128], bad: [248, 113, 113], a: 1.0 };
  var LIGHT = { bg: '#ffffff', node: [37, 99, 235],  link: [99, 102, 241],  star: [100, 116, 139], ok: [22, 163, 74],  bad: [220, 38, 38],  a: 0.75 };
  var C = DARK, themeKey = '';

  // The app's own background is made transparent, so the theme is read from the
  // text colour instead (light text = dark theme). Re-checked every ~0.5 s so a
  // switch between light and dark mode is picked up live.
  var css = D.createElement('style');
  css.id = ID + '-css';
  D.head.appendChild(css);
  function syncTheme() {
    var col = W.getComputedStyle(app).color || 'rgb(250,250,250)';
    var m = col.match(/\d+(\.\d+)?/g) || [250, 250, 250];
    var lum = (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]) / 255;
    var key = lum > 0.5 ? 'dark' : 'light';
    if (key === themeKey) return;
    themeKey = key;
    C = key === 'dark' ? DARK : LIGHT;
    css.textContent =
      'html,body{background:' + C.bg + ' !important;}' +
      '.stApp,[data-testid="stAppViewContainer"],[data-testid="stHeader"],[data-testid="stBottomBlockContainer"]{background:transparent !important;}' +
      '.stApp{z-index:1;}' +
      '#' + ID + '{position:fixed;inset:0;width:100vw;height:100vh;z-index:0;pointer-events:none;}';
  }
  syncTheme();
  var lastSync = 0;

  var cv = D.createElement('canvas');
  cv.id = ID;
  D.body.insertBefore(cv, D.body.firstChild);
  var ctx = cv.getContext('2d');

  function rgba(c, a) { return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + (a * C.a).toFixed(3) + ')'; }

  // ---- globe nodes (fibonacci sphere)
  var N = 220, P = [], i, j;
  var ga = Math.PI * (3 - Math.sqrt(5));
  for (i = 0; i < N; i++) {
    var y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), th = ga * i;
    P.push([Math.cos(th) * r, y, Math.sin(th) * r]);
  }
  // ---- links: each node to its 3 nearest
  var E = [], adj = [];
  for (i = 0; i < N; i++) adj.push([]);
  for (i = 0; i < N; i++) {
    var d = [];
    for (j = 0; j < N; j++) if (j !== i) {
      var dx = P[i][0] - P[j][0], dy = P[i][1] - P[j][1], dz = P[i][2] - P[j][2];
      d.push([dx * dx + dy * dy + dz * dz, j]);
    }
    d.sort(function (a, b) { return a[0] - b[0]; });
    for (var k = 0; k < 3; k++) {
      var b = d[k][1];
      if (adj[i].indexOf(b) < 0) { adj[i].push(b); adj[b].push(i); E.push([i, b]); }
    }
  }
  // ---- stars (depth field)
  var S = [];
  for (i = 0; i < 140; i++) S.push([Math.random() * 2 - 1, Math.random() * 2 - 1, Math.random()]);

  // ---- packets: walk a few hops along links
  var K = [], lastSpawn = 0;
  function spawn(t) {
    var a = (Math.random() * N) | 0, path = [a], cur = a;
    for (var h = 0; h < 5; h++) {
      var nb = adj[cur][(Math.random() * adj[cur].length) | 0];
      if (path.indexOf(nb) >= 0) break;
      path.push(nb); cur = nb;
    }
    if (path.length < 3) return;
    var bad = Math.random() < 0.18;
    K.push({ path: path, t0: t, speed: 1.6 + Math.random() * 0.8, bad: bad,
             stopAt: bad ? 1 + Math.random() * (path.length - 2) : path.length - 1, end: 0 });
  }

  var w = 0, h = 0, dpr = 1, mx = 0, my = 0;
  function resize() {
    dpr = Math.min(W.devicePixelRatio || 1, 2);
    w = W.innerWidth; h = W.innerHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resize();
  W.addEventListener('resize', resize);
  W.addEventListener('mousemove', function (e) { mx = e.clientX / w - 0.5; my = e.clientY / h - 0.5; });

  var reduce = W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var running = true, raf = 0, T0 = performance.now();

  function proj(p, ry, rx, cx, cy, R) {
    var x = p[0], y = p[1], z = p[2];
    var c = Math.cos(ry), s = Math.sin(ry);
    var x1 = x * c + z * s, z1 = -x * s + z * c;
    c = Math.cos(rx); s = Math.sin(rx);
    var y1 = y * c - z1 * s, z2 = y * s + z1 * c;
    var f = 3.2 / (3.2 + z2);
    return [cx + x1 * R * f, cy + y1 * R * f, z2, f];
  }

  function frame(now) {
    if (!running) return;
    var t = (now - T0) / 1000;
    if (t - lastSync > 0.5) { syncTheme(); lastSync = t; }
    ctx.clearRect(0, 0, w, h);

    // stars drifting towards the viewer
    for (i = 0; i < S.length; i++) {
      var s0 = S[i];
      s0[2] -= reduce ? 0 : 0.0009;
      if (s0[2] <= 0.02) { s0[0] = Math.random() * 2 - 1; s0[1] = Math.random() * 2 - 1; s0[2] = 1; }
      var sf = 0.35 / s0[2];
      var sx = w / 2 + (s0[0] * sf - mx * 0.15 / s0[2]) * w * 0.5;
      var sy = h / 2 + (s0[1] * sf - my * 0.15 / s0[2]) * h * 0.5;
      if (sx < 0 || sx > w || sy < 0 || sy > h) continue;
      ctx.fillStyle = rgba(C.star, 0.10 + 0.35 * (1 - s0[2]));
      ctx.fillRect(sx, sy, 1.4 * (1 - s0[2]) + 0.4, 1.4 * (1 - s0[2]) + 0.4);
    }

    // globe on the right side, slightly behind the content
    var R = Math.min(w, h) * (w < 800 ? 0.42 : 0.40);
    var cx = w < 800 ? w * 0.5 : w * 0.76, cy = h * 0.56;
    var ry = (reduce ? 0.6 : t * 0.07) + mx * 0.5, rx = 0.38 + my * 0.25;
    var Q = new Array(N);
    for (i = 0; i < N; i++) Q[i] = proj(P[i], ry, rx, cx, cy, R);

    // soft halo
    var g = ctx.createRadialGradient(cx, cy, R * 0.2, cx, cy, R * 1.35);
    g.addColorStop(0, rgba(C.link, 0.07)); g.addColorStop(1, rgba(C.link, 0));
    ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R * 1.35, 0, 6.2832); ctx.fill();

    ctx.lineWidth = 1;
    for (i = 0; i < E.length; i++) {
      var A = Q[E[i][0]], B = Q[E[i][1]];
      var depth = 1 - ((A[2] + B[2]) / 2 + 1) / 2;      // 1 = front
      ctx.strokeStyle = rgba(C.link, 0.04 + 0.20 * depth);
      ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]); ctx.stroke();
    }
    for (i = 0; i < N; i++) {
      var q = Q[i], dd = 1 - (q[2] + 1) / 2;
      ctx.fillStyle = rgba(C.node, 0.10 + 0.55 * dd);
      ctx.beginPath(); ctx.arc(q[0], q[1], (0.6 + 1.5 * dd) * q[3], 0, 6.2832); ctx.fill();
    }

    // packets
    if (!reduce && t - lastSpawn > 0.45 && K.length < 14) { spawn(t); lastSpawn = t; }
    for (i = K.length - 1; i >= 0; i--) {
      var pk = K[i], prog = (t - pk.t0) * pk.speed, col = pk.bad ? C.bad : C.ok;
      if (prog >= pk.stopAt) {                            // arrived (green) or stopped (red)
        if (!pk.end) pk.end = t;
        var age = t - pk.end, nd = pk.path[Math.floor(pk.stopAt)], nq = Q[nd];
        var seg0 = Math.floor(pk.stopAt), fr = pk.stopAt - seg0;
        var ex = nq[0], ey = nq[1];
        if (pk.bad && seg0 + 1 < pk.path.length) {
          var nq2 = Q[pk.path[seg0 + 1]]; ex = nq[0] + (nq2[0] - nq[0]) * fr; ey = nq[1] + (nq2[1] - nq[1]) * fr;
        }
        var al = Math.max(0, 1 - age / 0.9);
        ctx.strokeStyle = rgba(col, 0.8 * al); ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(ex, ey, 3 + age * (pk.bad ? 26 : 16), 0, 6.2832); ctx.stroke();
        if (pk.bad) {                                     // little "x"
          ctx.beginPath(); ctx.moveTo(ex - 4, ey - 4); ctx.lineTo(ex + 4, ey + 4);
          ctx.moveTo(ex + 4, ey - 4); ctx.lineTo(ex - 4, ey + 4); ctx.stroke();
        }
        if (age > 0.9) K.splice(i, 1);
        continue;
      }
      var sg = Math.floor(prog), f2 = prog - sg;
      var p1 = Q[pk.path[sg]], p2 = Q[pk.path[sg + 1]];
      var px = p1[0] + (p2[0] - p1[0]) * f2, py = p1[1] + (p2[1] - p1[1]) * f2;
      // trail
      ctx.strokeStyle = rgba(col, 0.55); ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(p1[0], p1[1]); ctx.lineTo(px, py); ctx.stroke();
      var gg = ctx.createRadialGradient(px, py, 0, px, py, 9);
      gg.addColorStop(0, rgba(col, 0.95)); gg.addColorStop(1, rgba(col, 0));
      ctx.fillStyle = gg; ctx.beginPath(); ctx.arc(px, py, 9, 0, 6.2832); ctx.fill();
    }
    ctx.lineWidth = 1;
    if (!reduce) raf = W.requestAnimationFrame(frame);
  }

  D.addEventListener('visibilitychange', function () {
    if (!W.__lpBg) return;
    if (D.hidden) { W.cancelAnimationFrame(raf); }
    else if (running) { raf = W.requestAnimationFrame(frame); }
  });
  W.__lpBg = { stop: function () { running = false; W.cancelAnimationFrame(raf); } };
  raf = W.requestAnimationFrame(frame);
})();
</script>
"""


def render(enabled: bool = True) -> None:
    """Start (or remove) the animated background. Safe to call on every rerun."""
    js = _JS.replace("__MODE__", "on" if enabled else "off")
    # NB: no "<tag" text inside the script body - Streamlit's sanitizer drops the whole script.
    try:
        st.html(js, unsafe_allow_javascript=True)
    except TypeError:  # older Streamlit: no unsafe_allow_javascript
        import streamlit.components.v1 as components
        components.html(js, height=0)
