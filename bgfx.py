"""Interactive background for LeashPay: a slow "aurora" gradient (fintech style) plus a fine
dot grid that lights up around the mouse pointer.

Pure canvas-2D, no library, no network. Runs in the main page via st.html (Streamlit >= 1.5x);
on older Streamlit it falls back to components.html and draws into the parent page.
NB: no text that looks like an HTML tag inside the script body - Streamlit's sanitizer would
drop the whole script.
"""

import streamlit as st

_JS = r"""
<span id="lp-bgfx-anchor" style="display:none"></span>
<script>
(function () {
  var D, W;
  try { D = window.parent.document; W = window.parent; } catch (e) { D = document; W = window; }
  if (!D.querySelector('.stApp')) { D = document; W = window; }
  var ID = 'lp-bgfx';
  var MODE = '__MODE__';
  ['lp-bg3d', 'lp-bg3d-css'].forEach(function (x) { var o = D.getElementById(x); if (o) o.remove(); });
  if (W.__lpBg && W.__lpBg.stop) { W.__lpBg.stop(); W.__lpBg = null; }

  if (MODE === 'off') {
    ['', '-css'].forEach(function (s) { var o = D.getElementById(ID + s); if (o) o.remove(); });
    if (W.__lpFx && W.__lpFx.stop) { W.__lpFx.stop(); }
    W.__lpFx = null;
    return;
  }
  if (D.getElementById(ID)) { return; }

  var app = D.querySelector('.stApp') || D.body;
  var DARK = { bg: '#0b1020', blobs: [[99, 102, 241], [139, 92, 246], [20, 184, 166], [14, 165, 233]], ba: 0.30,
               dot: [148, 163, 184], hot: [242, 181, 68], da: 0.10 };
  var LIGHT = { bg: '#f7f8fc', blobs: [[99, 102, 241], [168, 85, 247], [45, 212, 191], [56, 189, 248]], ba: 0.16,
                dot: [100, 116, 139], hot: [217, 119, 6], da: 0.12 };
  var C = DARK, themeKey = '';
  var css = D.createElement('style');
  css.id = ID + '-css';
  D.head.appendChild(css);
  function syncTheme() {
    var col = W.getComputedStyle(app).color || 'rgb(250,250,250)';
    var m = col.match(/\d+(\.\d+)?/g) || [250, 250, 250];
    var key = (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]) / 255 > 0.5 ? 'dark' : 'light';
    if (key === themeKey) return;
    themeKey = key; C = key === 'dark' ? DARK : LIGHT;
    css.textContent =
      'html,body{background:' + C.bg + ' !important;}' +
      '.stApp,[data-testid="stAppViewContainer"],[data-testid="stHeader"],[data-testid="stBottomBlockContainer"]{background:transparent !important;}' +
      '.stApp{z-index:1;}' +
      '#' + ID + '{position:fixed;inset:0;width:100vw;height:100vh;z-index:0;pointer-events:none;}';
  }
  syncTheme();

  var cv = D.createElement('canvas');
  cv.id = ID;
  D.body.insertBefore(cv, D.body.firstChild);
  var ctx = cv.getContext('2d');
  var w = 0, h = 0, dpr = 1, mx = -9999, my = -9999, sx = -9999, sy = -9999;
  function resize() {
    dpr = Math.min(W.devicePixelRatio || 1, 2);
    w = W.innerWidth; h = W.innerHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resize();
  W.addEventListener('resize', resize);
  W.addEventListener('mousemove', function (e) { mx = e.clientX; my = e.clientY; });
  D.addEventListener('mouseleave', function () { mx = -9999; my = -9999; });
  function rgba(c, a) { return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a.toFixed(3) + ')'; }

  var reduce = W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var running = true, raf = 0, T0 = performance.now(), lastSync = 0;
  var GAP = 30, R = 190;

  function frame(now) {
    if (!running) return;
    var t = reduce ? 8 : (now - T0) / 1000;
    if (t - lastSync > 0.5) { syncTheme(); lastSync = t; }
    ctx.clearRect(0, 0, w, h);

    // aurora: four soft colour fields drifting slowly
    var S = Math.max(w, h);
    var paths = [[0.18, 0.12, 0.05, 0.07], [0.82, 0.18, 0.04, 0.06], [0.70, 0.88, 0.06, 0.04], [0.25, 0.80, 0.035, 0.05]];
    for (var i = 0; i < 4; i++) {
      var p = paths[i];
      var cx = w * (p[0] + 0.10 * Math.sin(t * p[2] * 2 + i));
      var cy = h * (p[1] + 0.10 * Math.cos(t * p[3] * 2 + i * 1.7));
      var r = S * (0.42 + 0.05 * Math.sin(t * 0.2 + i));
      var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
      g.addColorStop(0, rgba(C.blobs[i], C.ba));
      g.addColorStop(1, rgba(C.blobs[i], 0));
      ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
    }

    // pointer spotlight (eased)
    sx += (mx - sx) * 0.12; sy += (my - sy) * 0.12;
    if (sx > -1000) {
      var sg = ctx.createRadialGradient(sx, sy, 0, sx, sy, R * 1.6);
      sg.addColorStop(0, rgba(C.hot, 0.08)); sg.addColorStop(1, rgba(C.hot, 0));
      ctx.fillStyle = sg; ctx.fillRect(sx - R * 2, sy - R * 2, R * 4, R * 4);
    }

    // dot grid that lights up near the pointer
    var off = (t * 6) % GAP;
    for (var y = (off % GAP) - GAP; y < h + GAP; y += GAP) {
      for (var x = 0; x < w + GAP; x += GAP) {
        var dx = x - sx, dy = y - sy, d = Math.sqrt(dx * dx + dy * dy);
        if (d < R) {
          var k = 1 - d / R;
          ctx.fillStyle = rgba(C.hot, 0.12 + 0.55 * k * k);
          ctx.beginPath(); ctx.arc(x, y, 1.1 + 1.4 * k, 0, 6.2832); ctx.fill();
        } else {
          ctx.fillStyle = rgba(C.dot, C.da);
          ctx.fillRect(x - 0.6, y - 0.6, 1.2, 1.2);
        }
      }
    }
    if (!reduce || sx > -1000) raf = W.requestAnimationFrame(frame);
  }
  D.addEventListener('visibilitychange', function () {
    if (!W.__lpFx) return;
    if (D.hidden) { W.cancelAnimationFrame(raf); } else if (running) { raf = W.requestAnimationFrame(frame); }
  });
  W.__lpFx = { stop: function () { running = false; W.cancelAnimationFrame(raf); } };
  raf = W.requestAnimationFrame(frame);
})();
</script>
"""


def render(enabled: bool = True) -> None:
    """Start (or remove) the background. Safe to call on every rerun."""
    js = _JS.replace("__MODE__", "on" if enabled else "off")
    try:
        st.html(js, unsafe_allow_javascript=True)
    except TypeError:  # older Streamlit
        import streamlit.components.v1 as components
        components.html(js, height=0)
