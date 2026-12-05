"""Event animations for the LeashPay dashboard.

Watches the page for new decision cards and changed metric values, then plays a short effect:
confetti for an approved payment, a red edge flash for a blocked attack, an amber glow when the
user is asked, and a bump on a metric whose number changed. Pure DOM + canvas, no library.
NB: no text that looks like an HTML tag inside the script body - Streamlit's sanitizer would
drop the whole script.
"""

import streamlit as st

_JS = r"""
<span id="lp-fx-anchor" style="display:none"></span>
<script>
(function () {
  var D, W;
  try { D = window.parent.document; W = window.parent; } catch (e) { D = document; W = window; }
  if (!D.querySelector('.stApp')) { D = document; W = window; }
  if (W.__lpFxEvents) { return; }
  W.__lpFxEvents = true;
  var reduce = W.matchMedia && W.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var css = D.createElement('style');
  css.textContent =
    '@keyframes lpEdgeRed{0%{opacity:0}15%{opacity:1}100%{opacity:0}}' +
    '@keyframes lpEdgeAmber{0%{opacity:0}20%{opacity:1}100%{opacity:0}}' +
    '@keyframes lpBump{0%{transform:scale(1)}35%{transform:scale(1.14)}100%{transform:scale(1)}}' +
    '.lp-edge{position:fixed;inset:0;pointer-events:none;z-index:99998;}' +
    '.lp-edge.red{box-shadow:inset 0 0 140px 30px rgba(220,38,38,.55);animation:lpEdgeRed 1.4s ease-out forwards;}' +
    '.lp-edge.amber{box-shadow:inset 0 0 120px 20px rgba(217,119,6,.40);animation:lpEdgeAmber 1.6s ease-out forwards;}' +
    '.lp-bump{display:inline-block;animation:lpBump .6s ease-out;}';
  D.head.appendChild(css);

  function edge(kind) {
    var e = D.createElement('div');
    e.className = 'lp-edge ' + kind;
    D.body.appendChild(e);
    W.setTimeout(function () { e.remove(); }, 1700);
  }

  function confetti(x, y) {
    var cv = D.createElement('canvas');
    cv.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:99999;';
    var dpr = Math.min(W.devicePixelRatio || 1, 2), w = W.innerWidth, h = W.innerHeight;
    cv.width = w * dpr; cv.height = h * dpr;
    D.body.appendChild(cv);
    var ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var cols = ['#4F46E5', '#7C3AED', '#0EA5E9', '#22C55E', '#F59E0B', '#F43F5E'];
    var P = [];
    for (var i = 0; i !== 150; i++) {
      var a = -Math.PI / 2 + (Math.random() - 0.5) * 1.9, sp = 7 + Math.random() * 9;
      P.push({x: x, y: y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, r: 3 + Math.random() * 4,
              c: cols[i % cols.length], rot: Math.random() * 6.28, vr: (Math.random() - 0.5) * 0.4,
              sq: Math.random() > 0.5});
    }
    var t0 = performance.now();
    function step(now) {
      var t = (now - t0) / 1000;
      ctx.clearRect(0, 0, w, h);
      for (var k = 0; k !== P.length; k++) {
        var p = P[k];
        p.vy += 0.32; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.rot += p.vr;
        ctx.save(); ctx.globalAlpha = Math.max(0, 1 - t / 2.2);
        ctx.translate(p.x, p.y); ctx.rotate(p.rot); ctx.fillStyle = p.c;
        if (p.sq) { ctx.fillRect(-p.r, -p.r / 2, p.r * 2, p.r); }
        else { ctx.beginPath(); ctx.arc(0, 0, p.r / 1.4, 0, 6.2832); ctx.fill(); }
        ctx.restore();
      }
      if (t > 2.3) { cv.remove(); } else { W.requestAnimationFrame(step); }
    }
    W.requestAnimationFrame(step);
  }

  function play(card) {
    if (card.dataset.lpFx) return;
    card.dataset.lpFx = '1';
    if (reduce) return;
    var r = card.getBoundingClientRect();
    var cx = r.left + r.width / 2, cy = Math.min(W.innerHeight * 0.6, Math.max(120, r.top + 40));
    if (card.classList.contains('lp-approve')) { W.setTimeout(function () { confetti(cx, cy); }, 1100); }
    else if (card.classList.contains('lp-block')) { W.setTimeout(function () { edge('red'); }, 1100); }
    else if (card.classList.contains('lp-ask')) { W.setTimeout(function () { edge('amber'); }, 1100); }
  }

  var seen = new WeakSet();
  function scan() {
    D.querySelectorAll('.lp-card.lp-approve, .lp-card.lp-block, .lp-card.lp-ask').forEach(function (c) {
      // receipts reuse the same classes: only decision cards on the checkout page play effects
      if (c.querySelector('.lp-gauge')) { if (!seen.has(c)) { seen.add(c); play(c); } }
    });
    D.querySelectorAll('[data-testid="stMetricValue"]').forEach(function (m) {
      var v = m.textContent;
      if (m.__lpLast !== undefined && m.__lpLast !== v && !reduce) {
        var inner = m.firstElementChild || m;
        inner.classList.remove('lp-bump'); void inner.offsetWidth; inner.classList.add('lp-bump');
      }
      m.__lpLast = v;
    });
  }
  // cards already on screen when the page loads were seen before: mark them quietly
  D.querySelectorAll('.lp-card').forEach(function (c) { seen.add(c); c.dataset.lpFx = '1'; });
  new W.MutationObserver(function () { W.requestAnimationFrame(scan); })
    .observe(D.body, {childList: true, subtree: true, characterData: true});
  scan();
})();
</script>
"""


def render() -> None:
    """Install the event animations once per browser tab. Safe to call on every rerun."""
    try:
        st.html(_JS, unsafe_allow_javascript=True)
    except TypeError:  # older Streamlit
        import streamlit.components.v1 as components
        components.html(_JS, height=0)
