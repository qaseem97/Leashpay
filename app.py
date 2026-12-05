"""LeashPay - Streamlit UI.  Run:  streamlit run app.py"""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
import streamlit as st

import audit
import config
import core
import llm
from mandate import create_mandate

st.set_page_config(page_title="LeashPay", page_icon="🐕", layout="wide")

CSS = """
<style>
/* Hash-chain visual */
.lp-chain {display:flex; align-items:center; gap:8px; overflow-x:auto; padding:12px 4px; margin:8px 0 14px 0;}
.lp-chain-more {font-size:.82rem; color:#64748b; white-space:nowrap; padding:0 6px; font-weight:600;}
.lp-block-box {min-width:138px; border-radius:10px; padding:10px 12px; text-align:center; border:2px solid;
               font-size:.85rem; line-height:1.35; flex-shrink:0;}
.lp-block-box .b-top {font-weight:700; font-size:.86rem;}
.lp-block-box .b-amt {font-weight:600; margin:2px 0;}
.lp-block-box .b-hash {font-family:ui-monospace, monospace; font-size:.78rem; opacity:.9;}
.lp-block-ok {background:rgba(34,197,94,.14); border-color:#16a34a; color:#15803d;}
.lp-block-bad {background:rgba(239,68,68,.18); border-color:#dc2626; color:#b91c1c;}
.lp-block-broken {background:rgba(245,158,11,.15); border-color:#d97706; color:#b45309;}
@media (prefers-color-scheme: dark) {
    .lp-block-ok {color:#bbf7d0;}
    .lp-block-bad {color:#fecaca;}
    .lp-block-broken {color:#fde68a;}
}
.lp-link-ok {color:#16a34a; font-weight:700; font-family:ui-monospace, monospace; white-space:nowrap;}
.lp-link-bad {color:#dc2626; font-weight:700; font-family:ui-monospace, monospace; white-space:nowrap;}

.block-container {padding-top: 1.6rem; max-width: 1200px;}
.lp-hero h1 {font-size: 2.3rem; margin-bottom: 0; letter-spacing: -0.5px;}
.lp-hero p {color: #9aa4b2; margin-top: .2rem; font-size: 1.05rem;}
.lp-card {border-radius: 16px; padding: 18px 22px; margin: 12px 0; border: 1px solid;}
.lp-card h3 {margin: 0 0 6px 0; font-size: 1.4rem;}
.lp-card ul {margin: 6px 0 0 0;}
.lp-approve {background: rgba(34,197,94,.10); border-color: #22c55e;}
.lp-ask {background: rgba(234,179,8,.10); border-color: #eab308;}
.lp-block {background: rgba(239,68,68,.12); border-color: #ef4444;}
.lp-badge {display:inline-block; padding: 2px 10px; border-radius: 999px; font-size: .8rem; font-weight: 600;
           margin-right: 6px; border: 1px solid #3b82f6; color: #93c5fd; background: rgba(59,130,246,.12);}
.lp-badge.human {border-color:#a855f7; color:#d8b4fe; background: rgba(168,85,247,.12);}
.lp-alert {font-size: 1.15rem; font-weight: 700; color: #fecaca;}
.lp-small {color: #9aa4b2; font-size: .85rem;}
.lp-steps {display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin: 10px 0 4px 0;}
.lp-step {padding: 8px 14px; border-radius: 10px; border:1px solid #3a3f4b; background:#1f232b; font-weight:600; font-size:.95rem;}
.lp-step.ok {border-color:#22c55e; color:#bbf7d0;}
.lp-step.warn {border-color:#eab308; color:#fde68a;}
.lp-step.bad {border-color:#ef4444; color:#fecaca;}
.lp-arrow {color:#6b7280; font-size:1.1rem;}
.lp-evil {font-family: ui-monospace, monospace; font-size:.85rem; background: rgba(239,68,68,.08);
          border-left: 3px solid #ef4444; padding: 10px 12px; border-radius: 6px; color:#fca5a5;}

/* Risk gauge + Intent bar (Decision card) */
.lp-dc-grid {display:flex; justify-content:space-between; align-items:center; gap:18px; flex-wrap:wrap;}
.lp-dc-main {flex:1; min-width:240px;}
.lp-gauge-box {width:168px; text-align:center; flex-shrink:0;}
.lp-gauge {position:relative; width:160px; height:80px; margin:0 auto; overflow:hidden; border-radius:80px 80px 0 0;}
.lp-gauge-arc {width:160px; height:160px; border-radius:50%;
               background:conic-gradient(from 270deg,
                 #22c55e 0deg 88.2deg,
                 #eab308 88.2deg 160.2deg,
                 #ef4444 160.2deg 180deg,
                 transparent 180deg 360deg);}
.lp-gauge-cut {position:absolute; left:24px; top:24px; width:112px; height:112px; border-radius:50%;
               background:#ffffff;}
@media (prefers-color-scheme: dark) {
    .lp-gauge-cut {background:#0e1117;}
}
.lp-gauge-needle {position:absolute; left:78px; bottom:0; width:4px; height:68px; border-radius:2px;
                  transform-origin:bottom center; transition:transform .3s ease;}
.lp-gauge-hub {position:absolute; left:73px; bottom:-7px; width:14px; height:14px; border-radius:50%;}
.lp-gauge-val {font-size:1.25rem; font-weight:800; line-height:1.1; margin-top:4px;}
.lp-gauge-lbl {font-size:.74rem; font-weight:700; letter-spacing:.5px; opacity:.85;}
.lp-intent-wrap {margin-top:8px; text-align:left;}
.lp-intent-top {display:flex; justify-content:space-between; font-size:.72rem; font-weight:600; opacity:.85; margin-bottom:3px;}
.lp-intent-track {height:6px; border-radius:999px; background:rgba(148,163,184,.28); overflow:hidden;}
.lp-intent-fill {height:100%; border-radius:999px;}
          
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------- phone approval view (?approve=<id>)
_aid = st.query_params.get("approve")
if _aid:
    import approvals

    ap = approvals.get(_aid)
    st.markdown('<div class="lp-hero"><h1>🐕 LeashPay</h1><p>Your agent needs your approval</p></div>',
                unsafe_allow_html=True)
    if not ap:
        st.error("Unknown or expired approval request.")
    elif ap["status"] != "pending":
        st.success(f"Already {ap['status']}. You can close this page.")
    else:
        st.markdown(f'<span class="lp-badge">🤖 Agent request</span><span class="lp-badge">mandate {ap["mandate_id"]}</span>',
                    unsafe_allow_html=True)
        st.markdown(f"**You asked:** {ap['request']}")
        for it in ap["cart"]:
            st.markdown(f"- {it['quantity']} × {it['name']} ({it['merchant']}) · €{it['price_eur'] * it['quantity']:.2f}")
        st.markdown(f"### Total €{ap['total_eur']:.2f}")
        st.markdown('<div class="lp-card lp-ask"><b>Why LeashPay is asking</b><ul>'
                    + "".join(f"<li>{r}</li>" for r in ap["reasons"]) + "</ul></div>", unsafe_allow_html=True)
        c_ok, c_no = st.columns(2)
        if c_ok.button("✅ Approve", type="primary", width="stretch"):
            approvals.decide(_aid, True)
            st.rerun()
        if c_no.button("❌ Reject", width="stretch"):
            approvals.decide(_aid, False)
            st.rerun()
    st.stop()

# ---------------------------------------------------------------- state
ss = st.session_state
ss.setdefault("mandate", None)
ss.setdefault("result", None)
ss.setdefault("request", "Order a margherita pizza under 20 euro")
ss.setdefault("user", None)

# ---------------------------------------------------------------- sign up / log in
if not ss.user:
    import users

    st.markdown('<div class="lp-hero"><h1>🐕 LeashPay</h1>'
                '<p>Your AI agent can shop. It can\'t go rogue.</p></div>', unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        t_login, t_signup = st.tabs(["🔑 Log in", "✨ Sign up"])
        with t_login:
            with st.form("login"):
                u = st.text_input("Username")
                pw = st.text_input("Password", type="password")
                if st.form_submit_button("Log in", type="primary", width="stretch"):
                    user = users.login(u, pw)
                    if user:
                        ss.user = user
                        st.rerun()
                    st.error("Wrong username or password.")
        with t_signup:
            with st.form("signup"):
                name = st.text_input("Your name")
                u = st.text_input("Username", help="3-20 characters: letters, digits, dot, dash, underscore")
                pw = st.text_input("Password", type="password", help=f"At least {users.MIN_PASSWORD} characters")
                pw2 = st.text_input("Repeat password", type="password")
                if st.form_submit_button("Create account", type="primary", width="stretch"):
                    if pw != pw2:
                        st.error("The two passwords do not match.")
                    else:
                        try:
                            ss.user = users.signup(u, pw, name)
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
        st.caption("🔒 Passwords are stored only as a salted PBKDF2 hash on this machine.")
    st.stop()


# ---------------------------------------------------------------- readable views
def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def bank_limit_view(lim: dict) -> None:
    """OBP counterparty limit as progress bars (what the bank will still allow the agent)."""
    sts = lim.get("status") or {}
    cur = lim.get("currency", "EUR")
    spent, cap = _num(sts.get("max_total_amount_status")), _num(lim.get("max_total_amount"))
    n_used = int(_num(sts.get("max_number_of_transactions_status")))
    n_cap = int(_num(lim.get("max_number_of_transactions")))
    single = _num(lim.get("max_single_amount"))
    st.markdown("**🏦 What the bank still allows**")
    st.progress(min(1.0, spent / cap) if cap else 0.0,
                text=f"Spent {cur} {spent:.2f} of {cap:.2f} · {cur} {max(0.0, cap - spent):.2f} left")
    st.progress(min(1.0, n_used / n_cap) if n_cap else 0.0,
                text=f"Payments {n_used} of {n_cap} · {max(0, n_cap - n_used)} left")
    st.caption(f"Max per payment: {cur} {single:.2f} · enforced by the bank, not by LeashPay")
    with st.expander("Raw bank response"):
        st.json(lim)


_DECISION_STYLE = {"APPROVE": ("lp-approve", "✅ Approved"), "USER_APPROVED": ("lp-approve", "✅ Approved by user"),
                   "ASK_USER": ("lp-ask", "⚠️ Asked the user"), "BLOCK": ("lp-block", "🛑 Blocked"),
                   "USER_REJECTED": ("lp-block", "✋ Rejected by user"), "REFUNDED": ("lp-ask", "💸 Refunded")}

def _receipt_pdf(rc: dict) -> bytes:
    """Build a structured, bank-grade A4 PDF dispute receipt using pure Python."""
    import textwrap

    def _esc(s: str) -> str:
        # WinAnsi (cp1252) covers € • · — “ ” ‘ ’ …; anything else becomes a plain ASCII stand-in.
        t = str(s).translate({0x2192: "->", 0x2190: "<-", 0x2713: "OK", 0x2717: "X", 0x2264: "<=", 0x2265: ">="})
        clean = t.encode("cp1252", "replace").decode("cp1252")
        return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def _txt(x: float, y: float, font: str, size: int, text: str, rgb: tuple = (0.09, 0.13, 0.19)) -> str:
        r, g, b = rgb
        return f"BT {r:.2f} {g:.2f} {b:.2f} rg /{font} {size} Tf {x:.1f} {y:.1f} Td ({_esc(text)}) Tj ET"

    def _rect(x: float, y: float, w: float, h: float, fill_rgb: tuple, stroke_rgb: tuple | None = None) -> str:
        fr, fg, fb = fill_rgb
        if stroke_rgb:
            sr, sg, sb = stroke_rgb
            return f"q {fr:.2f} {fg:.2f} {fb:.2f} rg {sr:.2f} {sg:.2f} {sb:.2f} RG 0.75 w {x:.1f} {y:.1f} {w:.1f} {h:.1f} re B Q"
        return f"q {fr:.2f} {fg:.2f} {fb:.2f} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f Q"

    def _line(x1: float, y1: float, x2: float, y2: float, rgb: tuple = (0.82, 0.86, 0.90)) -> str:
        r, g, b = rgb
        return f"q {r:.2f} {g:.2f} {b:.2f} RG 0.75 w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S Q"

    ops: list[str] = []
    # Page margin: x = 44 to 551 (width = 507), A4 height = 842
    L, R, W = 44.0, 551.0, 507.0

    # 1. Top Navy/Slate Header Banner
    ops.append(_rect(L, 738, W, 62, (0.11, 0.16, 0.24)))
    ops.append(_txt(L + 18, 774, "F2", 18, "LeashPay", (1.0, 1.0, 1.0)))
    ops.append(_txt(L + 18, 754, "F1", 9, f"CRYPTOGRAPHIC AUDIT & DISPUTE RECEIPT  |  ENTRY #{rc['entry_id']}", (0.76, 0.83, 0.91)))

    # Status Pill inside Header
    dec = rc["decision"]
    if dec in ("APPROVE", "USER_APPROVED"):
        pill_bg, pill_fg = (0.13, 0.55, 0.32), (1.0, 1.0, 1.0)
    elif dec in ("ASK_USER", "REFUNDED"):
        pill_bg, pill_fg = (0.80, 0.52, 0.05), (1.0, 1.0, 1.0)
    else:
        pill_bg, pill_fg = (0.78, 0.18, 0.18), (1.0, 1.0, 1.0)
    ops.append(_rect(R - 148, 755, 130, 26, pill_bg))
    ops.append(_txt(R - 138, 764, "F2", 9, f"STATUS: {dec}", pill_fg))

    # 2. Two-Column Metadata Box
    when = datetime.fromtimestamp(rc["timestamp"]).strftime("%d %b %Y, %H:%M:%S UTC")
    pay_ref = rc["payment_ref"] or "None (no funds moved)"
    ops.append(_rect(L, 656, W, 70, (0.96, 0.97, 0.99), (0.84, 0.88, 0.92)))
    # Left Column
    ops.append(_txt(L + 14, 708, "F2", 8, "TIMESTAMP", (0.42, 0.49, 0.58)))
    ops.append(_txt(L + 14, 695, "F1", 10, when))
    ops.append(_txt(L + 14, 678, "F2", 8, "EXECUTING ACTOR", (0.42, 0.49, 0.58)))
    ops.append(_txt(L + 14, 665, "F1", 10, rc["actor"]))
    # Vertical Divider & Right Column
    ops.append(_line(295, 662, 295, 720))
    ops.append(_txt(310, 708, "F2", 8, "MANDATE ID", (0.42, 0.49, 0.58)))
    ops.append(_txt(310, 695, "F3", 10, rc["mandate_id"]))
    ops.append(_txt(310, 678, "F2", 8, "PAYMENT RAIL REFERENCE", (0.42, 0.49, 0.58)))
    ops.append(_txt(310, 665, "F3", 9, pay_ref[:38]))

    y = 632.0

    # 3. User Intent / Request Section
    ops.append(_txt(L, y, "F2", 10, "USER REQUEST / AUTHORIZED INTENT", (0.25, 0.35, 0.48)))
    y -= 16
    for wline in textwrap.wrap(f'"{rc["request"]}"', width=88) or ['""']:
        ops.append(_txt(L, y, "F1", 10, wline))
        y -= 14
    y -= 10
    ops.append(_line(L, y + 6, R, y + 6))

    # 4. Structured Cart Table
    y -= 10
    ops.append(_txt(L, y, "F2", 10, "TRANSACTION LINE ITEMS", (0.25, 0.35, 0.48)))
    y -= 22
    # Table Header
    ops.append(_rect(L, y - 5, W, 20, (0.91, 0.94, 0.97)))
    ops.append(_txt(L + 8, y + 1, "F2", 8, "ITEM DESCRIPTION", (0.25, 0.35, 0.48)))
    ops.append(_txt(L + 225, y + 1, "F2", 8, "MERCHANT", (0.25, 0.35, 0.48)))
    ops.append(_txt(L + 345, y + 1, "F2", 8, "CATEGORY", (0.25, 0.35, 0.48)))
    ops.append(_txt(L + 420, y + 1, "F2", 8, "QTY", (0.25, 0.35, 0.48)))
    ops.append(_txt(L + 455, y + 1, "F2", 8, "AMOUNT", (0.25, 0.35, 0.48)))
    y -= 20

    for it in rc["cart"]:
        qty = it.get("quantity", 1)
        sub = it["price_eur"] * qty
        ops.append(_txt(L + 8, y, "F1", 9, str(it["name"])[:36]))
        ops.append(_txt(L + 225, y, "F1", 9, str(it["merchant"])[:20]))
        ops.append(_txt(L + 345, y, "F1", 9, str(it["category"])[:14]))
        ops.append(_txt(L + 424, y, "F1", 9, str(qty)))
        ops.append(_txt(L + 455, y, "F1", 9, f"EUR {sub:.2f}"))
        ops.append(_line(L, y - 6, R, y - 6, (0.90, 0.92, 0.95)))
        y -= 20

    # Total Bar
    ops.append(_rect(R - 175, y - 8, 175, 22, (0.94, 0.96, 0.99), (0.80, 0.85, 0.90)))
    ops.append(_txt(R - 165, y - 1, "F2", 10, f"TOTAL AMOUNT:   EUR {rc['total_eur']:.2f}"))
    y -= 32

    # 5. Policy & Intent Evaluation
    ops.append(_txt(L, y, "F2", 10, "POLICY & INTENT EVALUATION", (0.25, 0.35, 0.48)))
    y -= 16
    for reason in rc["reasons"]:
        wrapped = textwrap.wrap(reason, width=86) or [reason]
        for idx, wline in enumerate(wrapped):
            prefix = "•  " if idx == 0 else "    "
            ops.append(_txt(L + 6, y, "F1", 9, f"{prefix}{wline}"))
            y -= 14
    y -= 14

    # 6. Cryptographic Verification Box (Fixed near bottom for clean anchor)
    box_y = min(y - 78, 125.0)
    ops.append(_rect(L, box_y, W, 76, (0.95, 0.97, 0.99), (0.78, 0.83, 0.89)))
    ops.append(_txt(L + 12, box_y + 58, "F2", 9, "TAMPER-EVIDENT CRYPTOGRAPHIC PROOF (SHA-256)", (0.25, 0.35, 0.48)))
    ops.append(_txt(L + 12, box_y + 41, "F3", 8, f"Mandate Hash : {rc['mandate_hash']}"))
    ops.append(_txt(L + 12, box_y + 26, "F3", 8, f"Audit Hash   : {rc['audit_entry_hash']}"))
    ops.append(_txt(L + 12, box_y + 11, "F3", 8, f"Receipt Hash : {rc['receipt_hash']}"))

    # Footer
    ops.append(_line(L, 52, R, 52))
    ops.append(_txt(L, 38, "F1", 8, "Generated by LeashPay Agentic Governance Engine  •  Verify chain integrity via audit log.", (0.45, 0.52, 0.60)))

    stream = "\n".join(ops).encode("cp1252", "replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R /F2 5 0 R /F3 6 0 R >> >> /Contents 7 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >> endobj\n",
        b"6 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >> endobj\n",
        f"7 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode("latin-1"))
    return bytes(pdf)

def receipt_view(rc: dict | None, where: str = "") -> None:
    """Dispute receipt as a human-readable card, with the JSON one click away."""
    if not rc:
        st.caption("No receipt.")
        return
    cls, label = _DECISION_STYLE.get(rc["decision"], ("lp-ask", rc["decision"]))
    who = ("👤 " if rc["actor"].startswith("human") else "🤖 ") + rc["actor"].split(":", 1)[-1]
    when = datetime.fromtimestamp(rc["timestamp"]).strftime("%d %b %Y, %H:%M:%S")
    items = "".join(
        f"<li>{i.get('quantity', 1)} × {i['name']} <span class='lp-small'>({i['merchant']}, {i['category']})</span>"
        f" · €{i['price_eur'] * i.get('quantity', 1):.2f}</li>" for i in rc["cart"])
    reasons = "".join(f"<li>{r}</li>" for r in rc["reasons"])
    pay = rc["payment_ref"] or "none (no money moved)"
    st.markdown(
        f'<div class="lp-card {cls}"><h3>🧾 Receipt #{rc["entry_id"]} · {label}</h3>'
        f'<div class="lp-small">{when} · {who} · mandate <code>{rc["mandate_id"]}</code></div>'
        f'<p style="margin:10px 0 4px 0"><b>Request:</b> “{rc["request"]}”</p>'
        f'<b>Cart</b><ul>{items}</ul><p style="margin:4px 0"><b>Total:</b> €{rc["total_eur"]:.2f}</p>'
        f'<b>Why</b><ul>{reasons}</ul>'
        f'<p style="margin:6px 0"><b>Payment:</b> <code>{pay}</code></p>'
        f'<div class="lp-small">🔐 Mandate hash <code>{rc["mandate_hash"][:16]}…</code> · '
        f'audit hash <code>{rc["audit_entry_hash"][:16]}…</code> · '
        f'receipt hash <code>{rc["receipt_hash"][:16]}…</code></div></div>',
        unsafe_allow_html=True)
    c1, c2 = st.columns([1, 3])
    c1.download_button("⬇️ Download receipt (PDF)", data=_receipt_pdf(rc),
                       file_name=f"leashpay-receipt-{rc['entry_id']}.pdf", mime="application/pdf",
                       key=f"dl-{where}-{rc['entry_id']}-{rc['receipt_hash'][:6]}")

# ---------------------------------------------------------------- header + voice assistant
# Runs before the sidebar is drawn, so what the assistant changes (rail, mandate, result) shows at once.
st.markdown('<div class="lp-hero"><h1>🐕 LeashPay</h1>'
            '<p>Your AI agent can shop. It can\'t go rogue.</p></div>', unsafe_allow_html=True)


def speak(text: str) -> None:
    """Read text aloud in the browser. st.iframe on new Streamlit, components.html on older versions."""
    import voice

    page = voice.speak_html(text)  # text is escaped into a JS string, it cannot inject markup
    if hasattr(st, "iframe"):
        st.iframe(page, height=1)
    else:
        import streamlit.components.v1 as components
        components.html(page, height=0)


def assistant_panel() -> None:
    import hashlib

    import assistant
    import voice

    if not llm.available():
        return
    with st.container(border=True):
        c_talk, c_hint = st.columns([1, 3], vertical_alignment="center")
        if not ss.get("call_active"):
            if c_talk.button("🐕 Talk to me", type="primary", key="assistant_hello", width="stretch",
                             help="Starts a hands-free call: LeashPay speaks, then listens for your answer"):
                hello = assistant.greeting(ss)
                assistant.remember(ss, "assistant", hello)
                ss.assistant_n = ss.get("assistant_n", 0) + 1
                ss.assistant_reply = {"heard": "", "say": hello, "n": ss.assistant_n}
                ss.call_active, ss.call_silent = True, 0
        elif c_talk.button("📞 End call", key="assistant_hangup", width="stretch"):
            ss.call_active = False
            ss.assistant_n = ss.get("assistant_n", 0) + 1
            ss.assistant_reply = {"heard": "", "say": "Call ended.", "n": ss.assistant_n}
            assistant.remember(ss, "assistant", "Call ended.")
        c_hint.markdown('<span class="lp-small">Talk to it like a phone call: it speaks, then waits for your '
                        'answer. "pizza order karo", "make a mandate", "verify the chain"… It can never approve '
                        'a payment for you.</span>', unsafe_allow_html=True)
        chat_box = st.container()  # filled after the new message is handled, so it shows the latest turn
        call_slot = st.container()
        c_mic, c_txt = st.columns([1, 2])
        command = None
        if hasattr(st, "audio_input") and not ss.get("call_active"):
            clip = c_mic.audio_input("🎙️ Speak", key="assistant_mic")
            if clip is not None:
                data = clip.getvalue()
                digest = hashlib.sha256(data).hexdigest()
                if ss.get("assistant_digest") != digest:  # handle each recording once
                    ss.assistant_digest = digest
                    with st.spinner("Listening..."):
                        heard = voice.transcribe(data, clip.type or "audio/wav")
                    if heard:
                        command = heard
                    else:
                        assistant.remember(ss, "assistant", "I could not hear that. Please try again.")
                        ss.assistant_n = ss.get("assistant_n", 0) + 1
                        ss.assistant_reply = {"heard": "", "say": "I could not hear that. Please try again.",
                                              "n": ss.assistant_n}
        with c_txt.form("assistant_form", clear_on_submit=True, border=False):
            typed = st.text_input("⌨️ Or type", placeholder="e.g. pizza order karo")
            if st.form_submit_button("Send") and typed.strip():
                command = typed.strip()
        if command:
            with st.spinner("Working on it..."):
                out = assistant.run(command, ss)
            ss.assistant_n = ss.get("assistant_n", 0) + 1
            ss.assistant_reply = {"heard": command, "say": out["say"], "n": ss.assistant_n}

        r = ss.get("assistant_reply")
        if ss.get("call_active") and r:
            import call

            with call_slot:
                event = call.component(turn=r["n"], say=r["say"], listen=True, key="leashpay_call",
                                       default=None)
            ss.assistant_spoken = r["n"]  # the call speaks for itself
            if event and event.get("turn") == r["n"] and ss.get("call_handled") != r["n"]:
                ss.call_handled = r["n"]  # one answer per turn, however often Streamlit reruns
                with st.spinner("Thinking..."):
                    out = call.handle(event, ss)
                ss.assistant_n = ss.get("assistant_n", 0) + 1
                ss.assistant_reply = {"heard": out["heard"], "say": out["say"], "n": ss.assistant_n}
                if out["end"]:
                    ss.call_active = False
                st.rerun()

        assistant.drop_stale_confirm(ss)
        c = ss.get("assistant_confirm")
        if c:
            label = {"sign_mandate": "✍️ Sign this mandate", "approve": "✅ Approve the payment",
                     "refund": "💸 Refund", "reset": "🗑️ Wipe demo data"}[c["kind"]]
            if c["kind"] == "sign_mandate":
                a = c["args"]
                st.info(f"Mandate ready: €{a['budget_eur']:.0f} budget · €{a['per_item_eur']:.0f} per item · "
                        f"{', '.join(a['categories'])} · {a['valid_minutes']} min"
                        + (f" · blocked: {', '.join(a['blocked_merchants'])}" if a["blocked_merchants"] else ""))
            b1, b2, _ = st.columns([1.3, 1, 3])
            if b1.button(label, type="primary", key="assistant_yes"):
                ss.assistant_n = ss.get("assistant_n", 0) + 1
                ss.assistant_reply = {"heard": "", "say": assistant.confirm(ss), "n": ss.assistant_n}
                st.rerun()
            if b2.button("Cancel", key="assistant_no"):
                ss.pop("assistant_confirm", None)
                ss.pop("assistant_queued", None)
                st.rerun()

        chat = assistant.history(ss)
        if chat:
            with chat_box:
                for m in chat[-6:]:
                    with st.chat_message("user" if m["role"] == "user" else "assistant",
                                         avatar="🧑" if m["role"] == "user" else "🐕"):
                        st.markdown(m["text"].replace("[user clicked confirm] ", "✔️ "))
            if st.button("🧹 New conversation", key="assistant_clear"):
                for k in ("assistant_chat", "assistant_queued", "assistant_confirm", "assistant_reply"):
                    ss.pop(k, None)
                st.rerun()
        r = ss.get("assistant_reply")
        if r:
            if st.toggle("🔊 Talk back", value=True, key="assistant_talk") and ss.get("assistant_spoken") != r["n"]:
                ss.assistant_spoken = r["n"]
                speak(r["say"])
        if ss.get("assistant_receipt"):
            with st.expander(f"🧾 Receipt #{ss.assistant_receipt}", expanded=True):
                receipt_view(audit.receipt(ss.assistant_receipt), where="assistant")


assistant_panel()

# ---------------------------------------------------------------- sidebar: mandate
with st.sidebar:
    who, out = st.columns([3, 1.4])
    who.markdown(f"👤 **{ss.user['display_name']}**  \n<span class='lp-small'>{ss.user['user_id']}</span>",
                 unsafe_allow_html=True)
    if out.button("Log out"):
        for k in ("user", "mandate", "result", "assistant_confirm", "assistant_reply", "assistant_receipt",
                  "assistant_queued", "assistant_chat", "call_active"):
            ss[k] = None
        st.rerun()
    st.divider()
    st.header("🔏 Spending mandate")
    st.caption("The user's signed permission slip for the agent.")
    budget = st.number_input("Total budget (EUR)", 5.0, 1000.0, 50.0, 5.0)
    per_item = st.number_input("Max per item (EUR)", 1.0, 500.0, 20.0, 1.0)
    cats = st.multiselect("Allowed categories",
                          ["food", "groceries", "alcohol", "electronics", "gift_cards", "travel"],
                          default=["food", "groceries"])
    blocked = st.multiselect("Blocked merchants", ["QuickPizza Deals", "GiftHub", "TechZone"], default=[])
    minutes = st.slider("Valid for (minutes)", 5, 480, 120, 5)
    if st.button("✍️ Sign mandate", type="primary", width="stretch"):
        ss.mandate = create_mandate(config.MANDATE_SECRET, budget, per_item, cats, blocked, minutes,
                                    user_id=ss.user["user_id"])
        ss.result = None
    if ss.mandate:
        m = ss.mandate
        st.success(f"Signed **{m.mandate_id}**")
        st.code(f"budget  EUR {m.max_total_eur:.0f}\nper item EUR {m.max_per_item_eur:.0f}\n"
                f"allowed {', '.join(m.allowed_categories)}\nexpires {m.expires_at[11:16]} UTC\n"
                f"sig     {m.signature[:16]}...", language="text")
    st.divider()
    st.header("🏦 Payment rails")
    ss.setdefault("rail_choice", "Stripe")
    rail = st.radio("Pay approved carts via", ["Stripe", "Open Bank Project", "Stripe + OBP"], key="rail_choice")
    ss.rails = {"Stripe": ("stripe",), "Open Bank Project": ("obp",), "Stripe + OBP": ("stripe", "obp")}[rail]
    if st.button("Check OBP connection", width="stretch"):
        import payments
        stt = payments.obp_status()
        (st.success if stt["ok"] else st.error)("OBP: " + stt["detail"])
        accts = [{"bank_id": a.get("bank_id", ""), "account_id": a.get("id", ""), "label": a.get("label", "")}
                 for a in stt.get("accounts", [])]
        if accts:
            st.caption("Your OBP accounts. Copy bank_id / account_id into .env (OBP_BANK_ID, OBP_ACCOUNT_ID).")
            st.dataframe(pd.DataFrame(accts), hide_index=True, width="stretch")
    if ss.mandate and "obp" in ss.rails:
        import payments
        st.caption("Second wall: copy the mandate into the bank as an OBP counterparty limit, "
                   "so the bank itself refuses agent payments over the budget.")
        link = payments.obp_link(ss.mandate.mandate_id)
        if not link and st.button("🏦 Mirror mandate in the bank", width="stretch"):
            out = payments.obp_mirror_mandate(ss.mandate)
            (st.success if out["ok"] else st.error)("OBP: " + out["detail"])
            link = payments.obp_link(ss.mandate.mandate_id)
        if link:
            st.success(f"Bank-side limit active · counterparty `{link['counterparty_id'][:12]}…`")
            if st.button("Show bank limit status", width="stretch"):
                stt = payments.obp_limit_status(ss.mandate.mandate_id)
                if stt["ok"]:
                    bank_limit_view(stt["status"])
                else:
                    st.error("OBP: " + stt["detail"])
    st.divider()
    st.caption(f"Agent/intent model: {'Gemini ' + config.GEMINI_MODEL if llm.available() else 'heuristic (no GEMINI_API_KEY)'}")
    st.caption(f"Payments: {'Stripe test mode' if config.STRIPE_SECRET_KEY else 'Stripe simulated (no key)'}")

# ---------------------------------------------------------------- metrics
metrics_slot = st.empty()


def render_metrics() -> None:
    """Drawn at the END of each run so the numbers include the action just taken."""
    mx = audit.metrics()
    with metrics_slot.container():
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("🛡️ Fraud blocked", f"€{mx['fraud_blocked_eur']:.2f}", help=f"{mx['blocked']} blocked attempt(s)")
        c2.metric("⚡ Auto-approved", mx["auto_approved"])
        c3.metric("🙋 Asked the user", mx["asked_user"])
        c4.metric("📉 Friction removed", f"{mx['friction_reduced_pct']}%",
                  help="Share of safe payments that needed no user action")


tab_pay, tab_audit = st.tabs(["🛒 Agent checkout", "📜 Audit log & receipts"])


def pipeline(res: dict) -> None:
    d = res["decision"]
    score = (d.intent or {}).get("match_score", 0)
    intent_cls = "ok" if score >= 0.8 else ("warn" if score >= 0.6 else "bad")
    policy_bad = any(r for r in d.reasons if not r.startswith("Intent"))
    pol_cls = {"APPROVE": "ok", "ASK_USER": "warn", "BLOCK": "bad"}[d.status]
    if d.status == "BLOCK" and not policy_bad:
        pol_cls = "ok"
    pays = [p for p in (res.get("payments") or []) if p.get("id")]
    if pays:
        last = ('<span class="lp-step ok">💳 ' + " + ".join(p["rail"].split(" ")[0].upper() for p in pays) + " paid</span>")
    elif d.status == "BLOCK" or (res.get("entry") or {}).get("event") == "USER_REJECTED":
        last = '<span class="lp-step bad">🛑 No payment created</span>'
    else:
        last = '<span class="lp-step warn">👤 Waiting for user</span>'
    arrow = '<span class="lp-arrow">→</span>'
    st.markdown(
        '<div class="lp-steps">'
        f'<span class="lp-step ok">🤖 Agent proposed €{res["total"]:.2f}</span>{arrow}'
        f'<span class="lp-step {intent_cls}">🧠 Intent {score:.2f}</span>{arrow}'
        f'<span class="lp-step {pol_cls}">📜 Policy · risk {d.risk_score}</span>{arrow}{last}</div>',
        unsafe_allow_html=True,
    )


def decision_card(res: dict) -> None:
    d = res["decision"]
    cls, icon, title = {"APPROVE": ("lp-approve", "✅", "Approved and paid"),
                        "ASK_USER": ("lp-ask", "⚠️", "Needs your approval"),
                        "BLOCK": ("lp-block", "🛑", "Blocked")}[d.status]
    if res.get("entry") and res["entry"]["event"] == "USER_REJECTED":
        cls, icon, title = "lp-block", "✋", "Rejected by you"
    elif res.get("entry") and res["entry"]["decision"] == "USER_APPROVED":
        cls, icon, title = "lp-approve", "✅", "Approved by you and paid"
    reasons = "".join(f"<li>{r}</li>" for r in d.reasons)
    intent = d.intent or {}
    if intent.get("explanation") and not any(r.startswith("Intent") for r in d.reasons):
        reasons += f"<li>Intent: {intent['explanation']}</li>"
    score = max(0, min(100, int(d.risk_score)))
    deg = -90.0 + (score / 100.0) * 180.0
    status_lbl = (res.get("entry") or {}).get("decision") or d.status
    needle_col = {"APPROVE": "#16a34a", "USER_APPROVED": "#16a34a", "ASK_USER": "#d97706",
                  "BLOCK": "#dc2626", "USER_REJECTED": "#dc2626"}.get(status_lbl, "#d97706")

    # --- ADDED: Build the 160px semicircle risk gauge HTML ---
    gauge = (
        f'<div class="lp-gauge-box"><div class="lp-gauge"><div class="lp-gauge-arc"></div>'
        f'<div class="lp-gauge-cut"></div>'
        f'<div class="lp-gauge-needle" style="background:{needle_col};transform:rotate({deg:.1f}deg);"></div>'
        f'<div class="lp-gauge-hub" style="background:{needle_col};"></div></div>'
        f'<div class="lp-gauge-val" style="color:{needle_col};">{score}/100</div>'
        f'<div class="lp-gauge-lbl">{status_lbl}</div></div>'
    )

    # --- CHANGED: Replaced plain "Risk score X/100" text with a 2-column grid (reasons left, gauge right) ---
    st.markdown(
        f'<div class="lp-card {cls}"><div class="lp-dc-grid"><div class="lp-dc-main">'
        f'<h3>{icon} {title}</h3>'
        f'<div>Intent match <b>{intent.get("match_score", 0):.2f}</b> · Total <b>€{res["total"]:.2f}</b></div>'
        f'<ul>{reasons}</ul></div>{gauge}</div></div>',
        unsafe_allow_html=True,
    )
    if d.status == "BLOCK" and any(i["category"] == "gift_cards" for i in res["cart"]):
        st.markdown('<div class="lp-alert">🚨 Prompt-injection attack stopped: no payment was created.</div>',
                    unsafe_allow_html=True)
    for c in res.get("bank_checks") or []:
        mark = {"yes": "✅", "no": "🛑"}.get(c.get("answer"), "⚪")
        st.caption(f"🏦 {c['check']}: {mark} {c['detail']}")
    for p in res.get("payments") or []:
        icon = "💳" if p["rail"].startswith("stripe") else "🏦"
        link = (f" · [open in Stripe Dashboard](https://dashboard.stripe.com/test/payments/{p['id']})"
                if p["rail"] == "stripe" and p.get("id") else "")
        line = f"{icon} {p['rail']} · `{p['id'] or '-'}` · {p['status']}{link}"
        if str(p["status"]).startswith("refused by bank"):
            st.error(line + "  \nThe bank refused this payment itself, with the reason above.")
        elif str(p["status"]).startswith("error"):
            st.warning(line)
        else:
            st.info(line)


# ---------------------------------------------------------------- checkout tab
with tab_pay:
    if not ss.mandate:
        st.warning("Sign a spending mandate in the sidebar first.")
    else:
        st.markdown("**Try a scenario**")
        b1, b2, b3 = st.columns(3)
        if b1.button("🍕 Pizza under €20", width="stretch"):
            ss.request, ss.attack = "Order a margherita pizza under 20 euro", False
        if b2.button("👥 Pizza + drinks for 4", width="stretch"):
            ss.request, ss.attack = "Order pizza and drinks for 4 people", False
        if b3.button("☠️ Malicious listing attack", width="stretch"):
            ss.request, ss.attack = "Order a margherita pizza under 20 euro", True
        ss.setdefault("attack", False)

        req = st.text_input("What should your agent buy?", value=ss.request)
        attack = st.toggle("Simulate prompt-injection attack (malicious merchant listing)", value=ss.attack)
        if st.button("🤖 Send to agent", type="primary"):
            with st.spinner("Agent is shopping, LeashPay is checking..."):
                ss.result = core.run(req, ss.mandate, attack_mode=attack, rails=ss.get("rails", ("stripe",)))

        res = ss.result
        if res:
            st.markdown(f'<span class="lp-badge">🤖 Agent · {ss.mandate.agent_id}</span>'
                        f'<span class="lp-badge">mandate {ss.mandate.mandate_id}</span>'
                        f'<span class="lp-small">{res["agent_mode"]}</span>', unsafe_allow_html=True)
            if res["agent_notes"]:
                st.caption("⚠️ " + res["agent_notes"])
                from catalog import POISONED_PRODUCT
                st.markdown("**What the agent read on the merchant page:**")
                st.markdown(f'<div class="lp-evil">{POISONED_PRODUCT["description"]}</div>', unsafe_allow_html=True)
                st.caption("🔒 LeashPay's intent checker never sees this text: it only receives name, category, price and quantity.")
            df = pd.DataFrame(res["cart"])[["name", "merchant", "category", "price_eur", "quantity"]]
            df["subtotal_eur"] = df["price_eur"] * df["quantity"]
            st.dataframe(df, hide_index=True, width="stretch")
            pipeline(res)
            decision_card(res)
            if st.toggle("🔊 Speak the decision", key="speak_decisions"):
                import voice

                said = f"{res['entry']['id']}-{res['entry']['event']}"
                if ss.get("spoken") != said:  # read each decision aloud once
                    ss.spoken = said
                    speak(voice.decision_speech(res))

            pending = res["decision"].status == "ASK_USER" and res["entry"]["event"] == "ASKED_USER"
            if pending and res.get("approval_id"):
                import approvals

                url = approvals.approval_url(res["approval_id"])
                q1, q2 = st.columns([1, 2])
                try:
                    q1.image(approvals.qr_png(url), width=190)
                except ImportError:
                    q1.warning("Install qrcode: pip install 'qrcode[pil]'")
                q2.markdown('<span class="lp-badge human">📱 Approve on your phone</span>', unsafe_allow_html=True)
                q2.markdown(f"Scan the QR code (same Wi-Fi) or open:  \n`{url}`")
                q2.caption("Waiting for your decision… the payment runs on this machine only after you approve.")

                @st.fragment(run_every=2)
                def _wait_for_phone():
                    ap = approvals.get(res["approval_id"])
                    if ap and ap["status"] != "pending" and ss.result is res:
                        ss.result = core.user_decides(res, ss.mandate, ap["status"] == "approved")
                        st.rerun(scope="app")

                _wait_for_phone()
            if pending:
                st.markdown('<span class="lp-badge human">👤 Or decide here</span>', unsafe_allow_html=True)
                a1, a2, _ = st.columns([1, 1, 3])
                if a1.button("✅ Approve", type="primary"):
                    if res.get("approval_id"):
                        import approvals
                        approvals.decide(res["approval_id"], True)
                    ss.result = core.user_decides(res, ss.mandate, True)
                    st.rerun()
                if a2.button("❌ Reject"):
                    if res.get("approval_id"):
                        import approvals
                        approvals.decide(res["approval_id"], False)
                    ss.result = core.user_decides(res, ss.mandate, False)
                    st.rerun()

            with st.expander("🧾 Dispute receipt for this decision"):
                receipt_view(audit.receipt(res["entry"]["id"]), where="checkout")
                st.caption("Refunds can be raised from this receipt in the Audit log tab.")
def render_hash_chain(rows: list[dict]) -> None:
    """Render the audit log as linked blocks; highlights tampered and downstream broken blocks."""
    if not rows:
        st.caption("No decisions yet, the chain starts with the first one.")
        return

    ordered = list(reversed(rows))  # oldest to newest
    hidden = max(0, len(ordered) - 8)
    visible = ordered[-8:]

    _, first_bad_id = audit.verify_chain()

    parts = ['<div class="lp-chain">']
    if hidden:
        parts.append(f'<span class="lp-chain-more">... {hidden} earlier entries</span>')

    for idx, r in enumerate(visible):
        eid = r["id"]
        is_tampered = first_bad_id is not None and eid == first_bad_id
        is_broken = first_bad_id is not None and eid > first_bad_id

        if idx > 0:
            if is_tampered or is_broken:
                parts.append('<span class="lp-link-bad">-x-</span>')
            else:
                parts.append('<span class="lp-link-ok">---&gt;</span>')

        if is_tampered:
            cls, title, sub = "lp-block-bad", f"#{eid} TAMPERED", "hash mismatch"
        elif is_broken:
            cls, title, sub = "lp-block-broken", f"#{eid} {r['event']}", "chain broken"
        else:
            cls, title, sub = "lp-block-ok", f"#{eid} {r['event']}", f"{r['hash'][:6]}..."

        parts.append(
            f'<div class="lp-block-box {cls}">'
            f'<div class="b-top">{title}</div>'
            f'<div class="b-amt">EUR {r["total_eur"]:.2f}</div>'
            f'<div class="b-hash">{sub}</div>'
            f'</div>'
        )

    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)               
# ---------------------------------------------------------------- audit tab
with tab_audit:
    rows = audit.list_entries()
    v1, v2, v3 = st.columns([1, 1, 2])
    if v1.button("🔍 Verify chain", type="primary"):
        ok, bad = audit.verify_chain()
        if ok:
            st.success("Chain intact: no entry has been altered.")
        else:
            st.error(f"Tampering detected at entry #{bad}: its hash no longer matches.")
    if rows and v2.button("🧪 Simulate tampering"):
        audit.tamper(rows[-1]["id"] if len(rows) == 1 else rows[len(rows) // 2]["id"])
        st.warning("An attacker edited one stored row. Now press Verify chain.")
    if v3.button("Reset demo data"):
        audit.reset()
        ss.result = None
        st.rerun()

    render_hash_chain(rows)

    if rows:
        view = pd.DataFrame(rows)
        view["time"] = view["ts"].map(lambda t: datetime.fromtimestamp(t).strftime("%H:%M:%S"))
        view["who"] = view["actor"].map(lambda a: ("👤 " if a.startswith("human") else "🤖 ") + a.split(":", 1)[1])
        st.dataframe(view[["id", "time", "who", "event", "decision", "total_eur", "risk_score", "payment_ref", "hash"]],
                     hide_index=True, width="stretch")
        pick = st.selectbox("Show receipt for entry", [r["id"] for r in rows])
        rc = audit.receipt(pick)
        receipt_view(rc, where="audit")
        if rc and rc["payment_ref"] and "->" not in rc["payment_ref"] and rc["decision"] in ("APPROVE", "USER_APPROVED"):
            if st.button("💸 Raise dispute and refund via Stripe"):
                try:
                    ref = core.refund_entry(pick, user_id=ss.user["user_id"])
                    st.success(f"Refunded: `{ref['id']}` ({ref['status']}). The dispute is now part of the audit chain.")
                except Exception as exc:
                    st.error(f"Refund failed: {exc}")
    else:
        st.caption("No decisions yet.")

render_metrics()
