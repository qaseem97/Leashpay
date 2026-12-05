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

st.set_page_config(page_title="Mandato", page_icon="assets/logo_mark.svg", layout="wide")
LOGO_MARK = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA2NCA2NCI+PGRlZnM+PGxpbmVhckdyYWRpZW50IGlkPSJnIiB4MT0iMCIgeTE9IjAiIHgyPSIxIiB5Mj0iMSI+PHN0b3Agb2Zmc2V0PSIwIiBzdG9wLWNvbG9yPSIjNjM2NkYxIi8+PHN0b3Agb2Zmc2V0PSIuNSIgc3RvcC1jb2xvcj0iIzhCNUNGNiIvPjxzdG9wIG9mZnNldD0iMSIgc3RvcC1jb2xvcj0iI0VDNDg5OSIvPjwvbGluZWFyR3JhZGllbnQ+PC9kZWZzPjxyZWN0IHdpZHRoPSI2NCIgaGVpZ2h0PSI2NCIgcng9IjE1IiBmaWxsPSJ1cmwoI2cpIi8+PHBhdGggZD0iTTE2IDQ2IFYyMCBMMzIgMzYgTDQ4IDIwIFY0NiIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjRkZGRkZGIiBzdHJva2Utd2lkdGg9IjYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCIvPjxjaXJjbGUgY3g9IjMyIiBjeT0iNDgiIHI9IjMuNCIgZmlsbD0iI0ZDRDM0RCIvPjwvc3ZnPgo="
HERO = (f'<div class="lp-head"><img src="{LOGO_MARK}" alt="Mandato logo">'
        '<div><div class="t">Mandato</div><div class="s">Your agent’s mandate, enforced on every payment</div></div>'
        '<span class="lp-env">Test mode</span></div>')
try:
    if st.session_state.get("user"):
        st.logo("assets/logo.svg", size="large", icon_image="assets/logo_mark.svg")
except Exception:  # older Streamlit
    pass

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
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
          
.lp-hero h1 .lp-mark {height: 46px; width: 46px; vertical-align: -7px; margin-right: 14px; border-radius: 12px;}
/* ===== professional light theme (fintech dashboard) ===== */
html, body, .stApp, [data-testid="stMarkdownContainer"], button, input, textarea, select, h1, h2, h3, h4 {font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif !important;}
.stApp {background: #F6F8FB;}
.block-container {padding-top: 1.4rem; max-width: 1240px;}
[data-testid="stSidebar"] {background: #FFFFFF !important; border-right: 1px solid #E3E8EF;}
[data-testid="stHeader"] {background: rgba(246,248,251,.85);}
.lp-head {display: flex; align-items: center; gap: 14px; margin: 4px 0 18px 0;}
.lp-head img {width: 40px; height: 40px; border-radius: 10px;}
.lp-head .t {font-size: 1.45rem; font-weight: 700; color: #0A2540; letter-spacing: -0.4px; line-height: 1.1;}
.lp-head .s {font-size: .9rem; color: #5B6B82;}
.lp-env {margin-left: auto; font-size: .74rem; font-weight: 600; color: #4338CA; background: #EEF2FF;
    border: 1px solid #C7D2FE; border-radius: 999px; padding: 4px 10px;}
[data-testid="stMetric"] {background: #FFFFFF; border: 1px solid #E3E8EF; border-radius: 12px; padding: 14px 18px;
    box-shadow: 0 1px 2px rgba(16,24,40,.05);}
[data-testid="stMetricLabel"] p {color: #5B6B82 !important; font-size: .8rem !important; font-weight: 600 !important;
    text-transform: uppercase; letter-spacing: .5px;}
[data-testid="stMetricValue"] {color: #0A2540; font-weight: 700; font-size: 1.75rem;}
div[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] details, [data-testid="stForm"] {
    background: #FFFFFF; border: 1px solid #E3E8EF !important; border-radius: 12px; box-shadow: 0 1px 2px rgba(16,24,40,.05);}
.stButton button, .stFormSubmitButton button, .stDownloadButton button {border-radius: 8px !important; font-weight: 600 !important;}
button[kind="primary"], button[kind="primaryFormSubmit"] {background: #4F46E5 !important; border: 1px solid #4F46E5 !important; color: #FFFFFF !important;}
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover {background: #4338CA !important; border-color: #4338CA !important;}
button[kind="secondary"], button[kind="secondaryFormSubmit"] {background: #FFFFFF !important; border: 1px solid #D0D7E2 !important; color: #0A2540 !important;}
button[kind="secondary"]:hover {border-color: #4F46E5 !important; color: #4338CA !important;}
[data-testid="stPageLink"] a {border: 1px solid #E3E8EF; border-radius: 8px; padding: 8px 12px; background: #FFFFFF;}
[data-testid="stPageLink"] a:hover {border-color: #4F46E5; background: #F5F7FF;}
.lp-page-title {margin: 4px 0 16px 0;}
.lp-page-title .kicker {font-size: .72rem; font-weight: 700; letter-spacing: 1.2px; text-transform: uppercase; color: #4F46E5;}
.lp-page-title h2 {margin: 2px 0 4px 0; padding: 0; font-size: 1.6rem; font-weight: 700; color: #0A2540;}
.lp-page-title p {color: #5B6B82; margin: 0;}
.lp-side-user {font-size: .95rem; margin: 2px 0 14px 0; color: #0A2540;}
.lp-side-card {border-radius: 10px; padding: 11px 13px; margin: 0 0 10px 0; border: 1px solid #E3E8EF; background: #FFFFFF;}
.lp-side-card.ok {border-left: 3px solid #16A34A;}
.lp-side-card .t {font-weight: 600; font-size: .78rem; color: #5B6B82; text-transform: uppercase; letter-spacing: .5px;}
.lp-side-card .v {font-size: .95rem; font-weight: 600; color: #0A2540; margin-top: 3px;}
.lp-side-card .s {font-size: .8rem; color: #5B6B82; margin-top: 2px;}
.lp-ov {display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin: 4px 0 18px 0;}
.lp-ov-card {border-radius: 12px; padding: 18px; border: 1px solid #E3E8EF; background: #FFFFFF; box-shadow: 0 1px 2px rgba(16,24,40,.05);}
.lp-ov-card:hover {border-color: #C7D2FE;}
.lp-ov-card .n {width: 28px; height: 28px; border-radius: 8px; background: #EEF2FF; color: #4F46E5;
    display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: .85rem; margin-bottom: 12px;}
.lp-ov-card h4 {margin: 0 0 6px 0; padding: 0; font-size: 1rem; font-weight: 700; color: #0A2540;}
.lp-ov-card p {margin: 0; font-size: .86rem; color: #5B6B82; line-height: 1.5;}
@media (max-width: 900px) {.lp-ov {grid-template-columns: repeat(2, 1fr);}}
/* decision pipeline + cards */
.lp-step {background: #FFFFFF !important; border: 1px solid #E3E8EF !important; color: #0A2540 !important; border-radius: 8px; font-size: .9rem;}
.lp-step.ok {background: #F0FDF4 !important; border-color: #86EFAC !important; color: #166534 !important;}
.lp-step.warn {background: #FFFBEB !important; border-color: #FCD34D !important; color: #92400E !important;}
.lp-step.bad {background: #FEF2F2 !important; border-color: #FCA5A5 !important; color: #991B1B !important;}
.lp-arrow {color: #94A3B8 !important;}
.lp-card {background: #FFFFFF !important; border: 1px solid #E3E8EF !important; border-left-width: 5px !important;
    border-radius: 12px; box-shadow: 0 1px 2px rgba(16,24,40,.05); color: #0A2540;}
.lp-card h3 {color: #0A2540;}
.lp-approve {border-left-color: #16A34A !important;}
.lp-ask {border-left-color: #D97706 !important;}
.lp-block {border-left-color: #DC2626 !important;}
.lp-gauge-cut {background: #FFFFFF !important;}
.lp-badge {border-color: #C7D2FE !important; color: #4338CA !important; background: #EEF2FF !important;}
.lp-badge.human {border-color: #E9D5FF !important; color: #7E22CE !important; background: #FAF5FF !important;}
.lp-alert {color: #B91C1C !important;}
.lp-small, .lp-hero p {color: #5B6B82 !important;}
.lp-evil {background: #FEF2F2 !important; color: #991B1B !important; border-left-color: #DC2626 !important;}
.lp-block-ok {background: #F0FDF4 !important; border-color: #16A34A !important; color: #166534 !important;}
.lp-block-bad {background: #FEF2F2 !important; border-color: #DC2626 !important; color: #991B1B !important;}
.lp-block-broken {background: #FFFBEB !important; border-color: #D97706 !important; color: #92400E !important;}
.lp-chain-more {color: #5B6B82 !important;}
[data-testid="stHeaderActionElements"], .lp-ov-card h4 a {display: none !important;}
/* login */
.lp-login-hero {text-align: center; margin: 6vh 0 18px 0;}
.lp-login-hero.bot {margin-top: -6px;}
.lp-login-hero img {width: 56px; height: 56px; border-radius: 14px;}
.lp-login-hero h1 {font-size: 2.1rem; font-weight: 700; margin: 12px 0 4px 0; padding: 0; color: #0A2540; letter-spacing: -0.6px;}
.lp-login-hero p {color: #5B6B82; font-size: 1.02rem; margin: 0;}
.lp-chips {display: flex; justify-content: center; gap: 8px; flex-wrap: wrap; margin: 16px 0 6px 0;}
.lp-chips span {font-size: .8rem; padding: 5px 11px; border-radius: 999px; border: 1px solid #E3E8EF; background: #FFFFFF; color: #334155;}
/* ===== colour + effects layer ===== */
.stApp {background:
    radial-gradient(900px 500px at 0% 0%, rgba(99,102,241,.10), transparent 60%),
    radial-gradient(800px 500px at 100% 0%, rgba(14,165,233,.10), transparent 60%),
    radial-gradient(900px 600px at 50% 100%, rgba(168,85,247,.08), transparent 60%), #F6F8FB !important;}
@keyframes lpFade {from {opacity: 0; transform: translateY(8px);} to {opacity: 1; transform: none;}}
@keyframes lpShine {0% {background-position: 0% 50%;} 50% {background-position: 100% 50%;} 100% {background-position: 0% 50%;}}
/* hero banner */
.lp-head {position: relative; overflow: hidden; padding: 22px 26px; border-radius: 16px; margin: 6px 0 20px 0;
    background: linear-gradient(120deg, #4F46E5 0%, #7C3AED 35%, #DB2777 72%, #F59E0B 100%); background-size: 200% 200%;
    animation: lpShine 14s ease infinite, lpFade .5s ease-out both; box-shadow: 0 14px 36px rgba(124,58,237,.30);}
.lp-head::after {content: ""; position: absolute; inset: 0; pointer-events: none;
    background-image: radial-gradient(rgba(255,255,255,.18) 1px, transparent 1px); background-size: 18px 18px;
    mask-image: linear-gradient(90deg, transparent 30%, #000); -webkit-mask-image: linear-gradient(90deg, transparent 30%, #000);}
.lp-head img {background: #fff; padding: 4px; width: 46px; height: 46px; box-shadow: 0 4px 14px rgba(0,0,0,.15); position: relative; z-index: 1;}
.lp-head .t {color: #FFFFFF !important; font-size: 1.6rem; position: relative; z-index: 1;}
.lp-head .s {color: rgba(255,255,255,.85) !important; position: relative; z-index: 1;}
.lp-env {position: relative; z-index: 1; background: rgba(255,255,255,.16) !important; color: #FFFFFF !important;
    border: 1px solid rgba(255,255,255,.35) !important; backdrop-filter: blur(4px);}
/* metric cards: one colour each */
[data-testid="stMetric"] {position: relative; overflow: hidden; transition: transform .18s ease, box-shadow .18s ease; animation: lpFade .5s ease-out both;}
[data-testid="stMetric"]:hover {transform: translateY(-3px); box-shadow: 0 10px 24px rgba(16,24,40,.10);}
[data-testid="stMetric"]::before {content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: #4F46E5;}
[data-testid="stColumn"]:nth-child(1) [data-testid="stMetric"]::before {background: linear-gradient(#F43F5E, #E11D48);}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"]::before {background: linear-gradient(#22C55E, #16A34A);}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"]::before {background: linear-gradient(#F59E0B, #D97706);}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"]::before {background: linear-gradient(#6366F1, #8B5CF6);}
[data-testid="stColumn"]:nth-child(1) [data-testid="stMetricValue"] {color: #BE123C;}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetricValue"] {color: #15803D;}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetricValue"] {color: #B45309;}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetricValue"] {color: #4338CA;}
/* overview step cards */
.lp-ov-card {transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease; animation: lpFade .5s ease-out both;}
.lp-ov-card:hover {transform: translateY(-4px); box-shadow: 0 14px 30px rgba(79,70,229,.14); border-color: #A5B4FC;}
.lp-ov-card:nth-child(2) {animation-delay: .06s;} .lp-ov-card:nth-child(3) {animation-delay: .12s;} .lp-ov-card:nth-child(4) {animation-delay: .18s;}
.lp-ov-card .n {color: #FFFFFF !important; width: 34px; height: 34px; border-radius: 10px; box-shadow: 0 6px 14px rgba(79,70,229,.25);}
.lp-ov-card:nth-child(1) .n {background: linear-gradient(135deg, #6366F1, #4F46E5) !important;}
.lp-ov-card:nth-child(2) .n {background: linear-gradient(135deg, #0EA5E9, #0284C7) !important;}
.lp-ov-card:nth-child(3) .n {background: linear-gradient(135deg, #F59E0B, #D97706) !important;}
.lp-ov-card:nth-child(4) .n {background: linear-gradient(135deg, #22C55E, #16A34A) !important;}
/* buttons */
button[kind="primary"], button[kind="primaryFormSubmit"] {background: linear-gradient(135deg, #6366F1, #8B5CF6 50%, #DB2777) !important;
    border: none !important; box-shadow: 0 6px 16px rgba(79,70,229,.30); transition: transform .15s ease, box-shadow .2s ease, filter .2s ease;}
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover {transform: translateY(-1px); box-shadow: 0 10px 24px rgba(79,70,229,.38); filter: brightness(1.05);}
button[kind="secondary"] {transition: transform .15s ease, box-shadow .2s ease, border-color .2s ease;}
button[kind="secondary"]:hover {transform: translateY(-1px); box-shadow: 0 6px 16px rgba(16,24,40,.08);}
[data-testid="stPageLink"] a {transition: transform .15s ease, box-shadow .2s ease;}
[data-testid="stPageLink"] a:hover {transform: translateY(-1px); box-shadow: 0 6px 16px rgba(79,70,229,.12);}
/* page title */
.lp-page-title {animation: lpFade .45s ease-out both;}
.lp-page-title .kicker {background: linear-gradient(90deg, #7C3AED, #DB2777); -webkit-background-clip: text; background-clip: text; color: transparent !important;}
/* decision cards: tinted */
.lp-card {animation: lpFade .45s ease-out both; transition: box-shadow .2s ease;}
.lp-card:hover {box-shadow: 0 12px 28px rgba(16,24,40,.08);}
.lp-approve {background: linear-gradient(90deg, #ECFDF5 0%, #FFFFFF 62%) !important;}
.lp-ask {background: linear-gradient(90deg, #FFFBEB 0%, #FFFFFF 62%) !important;}
.lp-block {background: linear-gradient(90deg, #FEF2F2 0%, #FFFFFF 62%) !important;}
.lp-step {transition: transform .15s ease; animation: lpFade .4s ease-out both;}
.lp-step:hover {transform: translateY(-2px);}
/* sidebar */
.lp-side-card {transition: border-color .2s ease, box-shadow .2s ease;}
.lp-side-card:hover {border-color: #C7D2FE; box-shadow: 0 6px 16px rgba(79,70,229,.08);}
.lp-side-card.ok {background: linear-gradient(90deg, #F0FDF4, #FFFFFF) !important;}
/* login */
.lp-login-hero img {box-shadow: 0 12px 30px rgba(79,70,229,.35); animation: lpFade .5s ease-out both;}
.lp-login-hero h1 {background: linear-gradient(90deg, #4F46E5, #8B5CF6, #DB2777, #F59E0B); -webkit-background-clip: text; background-clip: text; color: transparent !important;}
.lp-chips span {transition: border-color .2s ease, color .2s ease;}
.lp-chips span:hover {border-color: #A5B4FC; color: #4338CA;}
@media (prefers-reduced-motion: reduce) {* {animation: none !important; transition: none !important;}}
/* ===== motion layer ===== */
@keyframes lpPop {0% {opacity: 0; transform: translateY(14px) scale(.96);} 60% {opacity: 1; transform: translateY(-2px) scale(1.01);} 100% {transform: none;}}
@keyframes lpSweep {0% {transform: translateX(-120%) skewX(-20deg);} 60%, 100% {transform: translateX(260%) skewX(-20deg);}}
@keyframes lpSlideIn {from {opacity: 0; transform: translateX(-18px);} to {opacity: 1; transform: none;}}
@keyframes lpStep {from {opacity: 0; transform: translateX(-10px) scale(.9);} to {opacity: 1; transform: none;}}
@keyframes lpNeedle {from {transform: rotate(-90deg);}}
@keyframes lpShake {0%, 100% {transform: translateX(0);} 20%, 60% {transform: translateX(-6px);} 40%, 80% {transform: translateX(6px);}}
@keyframes lpPulseRed {0% {box-shadow: 0 0 0 0 rgba(220,38,38,.35);} 100% {box-shadow: 0 0 0 18px rgba(220,38,38,0);}}
@keyframes lpPulseGreen {0% {box-shadow: 0 0 0 0 rgba(22,163,74,.30);} 100% {box-shadow: 0 0 0 16px rgba(22,163,74,0);}}
@keyframes lpPulseAmber {0%, 100% {box-shadow: 0 0 0 0 rgba(217,119,6,.28);} 50% {box-shadow: 0 0 0 10px rgba(217,119,6,0);}}
@keyframes lpFloat {0%, 100% {transform: translateY(0);} 50% {transform: translateY(-6px);}}
@keyframes lpDrop {from {opacity: 0; transform: translateY(-14px);} to {opacity: 1; transform: none;}}
/* hero: light sweep */
.lp-head::before {content: ""; position: absolute; top: -20%; bottom: -20%; left: 0; width: 28%; pointer-events: none; z-index: 0;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,.28), transparent); animation: lpSweep 5.5s ease-in-out 0.6s infinite;}
/* metrics pop in one after another */
[data-testid="stMetric"] {animation: lpPop .55s cubic-bezier(.2,.8,.2,1) both;}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] {animation-delay: .08s;}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] {animation-delay: .16s;}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] {animation-delay: .24s;}
.lp-ov-card {animation: lpPop .55s cubic-bezier(.2,.8,.2,1) both;}
/* decision pipeline reveals step by step */
.lp-steps > * {animation: lpStep .38s ease-out both;}
.lp-steps > :nth-child(2) {animation-delay: .15s;} .lp-steps > :nth-child(3) {animation-delay: .30s;}
.lp-steps > :nth-child(4) {animation-delay: .45s;} .lp-steps > :nth-child(5) {animation-delay: .60s;}
.lp-steps > :nth-child(6) {animation-delay: .75s;} .lp-steps > :nth-child(7) {animation-delay: .90s;}
/* decision cards */
.lp-card {animation: lpSlideIn .5s ease-out 1s both;}
.lp-approve {animation: lpSlideIn .5s ease-out 1s both, lpPulseGreen 1.1s ease-out 1.5s 2;}
.lp-ask {animation: lpSlideIn .5s ease-out 1s both, lpPulseAmber 1.8s ease-in-out 1.5s 3;}
.lp-block {animation: lpSlideIn .5s ease-out 1s both, lpPulseRed 1s ease-out 1.5s 3;}
.lp-gauge-needle {animation: lpNeedle 1.1s cubic-bezier(.2,.9,.25,1.15) 1.2s both;}
.lp-alert {display: inline-block; animation: lpShake .5s ease-in-out 1.6s 2;}
/* hash chain */
.lp-block-box {animation: lpDrop .4s ease-out both;}
.lp-chain > :nth-child(3) {animation-delay: .1s;} .lp-chain > :nth-child(5) {animation-delay: .2s;}
.lp-chain > :nth-child(7) {animation-delay: .3s;} .lp-chain > :nth-child(9) {animation-delay: .4s;}
.lp-chain > :nth-child(11) {animation-delay: .5s;} .lp-chain > :nth-child(13) {animation-delay: .6s;}
.lp-block-bad {animation: lpDrop .4s ease-out both, lpShake .45s ease-in-out .6s 2, lpPulseRed 1s ease-out .6s 3;}
/* buttons + login */
button[kind="primary"]:active {transform: scale(.97);}
.lp-login-hero img {animation: lpFade .5s ease-out both, lpFloat 4s ease-in-out .6s infinite;}
.lp-chips span {animation: lpPop .5s ease-out both;}
.lp-chips span:nth-child(2) {animation-delay: .08s;} .lp-chips span:nth-child(3) {animation-delay: .16s;} .lp-chips span:nth-child(4) {animation-delay: .24s;}
/* ===== richer colour: dark navy sidebar, tinted canvas, focus rings ===== */
[data-testid="stSidebar"] {background: linear-gradient(180deg, #1E1B4B 0%, #312E81 45%, #581C87 100%) !important; border-right: none !important;}
[data-testid="stSidebar"] * {color: #E2E8F0;}
[data-testid="stSidebar"] .lp-side-user b {color: #FFFFFF;}
[data-testid="stSidebar"] .lp-small, [data-testid="stSidebar"] [data-testid="stCaptionContainer"] * {color: #94A3B8 !important;}
[data-testid="stSidebar"] .lp-side-card {background: rgba(255,255,255,.06) !important; border: 1px solid rgba(255,255,255,.12) !important;}
[data-testid="stSidebar"] .lp-side-card:hover {border-color: rgba(165,180,252,.6) !important; box-shadow: 0 6px 18px rgba(0,0,0,.25);}
[data-testid="stSidebar"] .lp-side-card.ok {background: linear-gradient(90deg, rgba(34,197,94,.18), rgba(255,255,255,.04)) !important; border-left: 3px solid #22C55E !important;}
[data-testid="stSidebar"] .lp-side-card .t {color: #A5B4FC !important;}
[data-testid="stSidebar"] .lp-side-card .v {color: #FFFFFF !important;}
[data-testid="stSidebar"] .lp-side-card .s {color: #94A3B8 !important;}
[data-testid="stSidebar"] button[kind="secondary"] {background: rgba(255,255,255,.06) !important; border: 1px solid rgba(255,255,255,.22) !important; color: #FFFFFF !important;}
[data-testid="stSidebar"] button[kind="secondary"]:hover {border-color: #A5B4FC !important; color: #FFFFFF !important;}
.stApp {background:
    radial-gradient(900px 520px at 0% 0%, rgba(99,102,241,.13), transparent 60%),
    radial-gradient(800px 520px at 100% 0%, rgba(14,165,233,.12), transparent 60%),
    radial-gradient(1000px 650px at 50% 110%, rgba(236,72,153,.10), transparent 60%), #F6F5FE !important;}
.stTextInput input:focus, .stNumberInput input:focus, textarea:focus {box-shadow: 0 0 0 3px rgba(99,102,241,.25) !important; border-color: #6366F1 !important;}
[data-baseweb="tag"] {background: linear-gradient(135deg, #8B5CF6, #DB2777) !important;}
[data-baseweb="tag"] span {color: #FFFFFF !important;}
.lp-page-title h2 {background: linear-gradient(90deg, #1E1B4B, #7C3AED 60%, #DB2777); -webkit-background-clip: text; background-clip: text; color: transparent !important;}
/* typewriter tagline + button shine */
@keyframes lpType {from {width: 0;}}
@keyframes lpCaret {50% {border-color: transparent;}}
.lp-head .s {display: inline-block; overflow: hidden; white-space: nowrap; border-right: 2px solid rgba(255,255,255,.8);
    width: 37ch; animation: lpType 1.6s steps(37) .3s both, lpCaret .8s step-end 6;}
button[kind="primary"], button[kind="primaryFormSubmit"] {position: relative; overflow: hidden;}
button[kind="primary"]::after, button[kind="primaryFormSubmit"]::after {content: ""; position: absolute; top: 0; bottom: 0; left: -60%; width: 40%;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,.45), transparent); transform: skewX(-20deg); transition: left .6s ease;}
button[kind="primary"]:hover::after, button[kind="primaryFormSubmit"]:hover::after {left: 120%;}
/* ===== tints where everything was plain white ===== */
.lp-head .s {width: auto !important; max-width: 46ch; border-right: none !important; animation: lpTypeMax 1.6s steps(37) .3s both !important;}
@keyframes lpTypeMax {from {max-width: 0;}}
[data-testid="stColumn"]:nth-child(1) [data-testid="stMetric"] {background: linear-gradient(135deg, #FFF1F2 0%, #FFFFFF 70%) !important; border-color: #FECDD3 !important;}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] {background: linear-gradient(135deg, #ECFDF5 0%, #FFFFFF 70%) !important; border-color: #BBF7D0 !important;}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] {background: linear-gradient(135deg, #FFFBEB 0%, #FFFFFF 70%) !important; border-color: #FDE68A !important;}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] {background: linear-gradient(135deg, #EEF2FF 0%, #FFFFFF 70%) !important; border-color: #C7D2FE !important;}
.lp-ov-card:nth-child(1) {background: linear-gradient(160deg, #EEF2FF 0%, #FFFFFF 65%) !important; border-color: #C7D2FE !important;}
.lp-ov-card:nth-child(2) {background: linear-gradient(160deg, #E0F2FE 0%, #FFFFFF 65%) !important; border-color: #BAE6FD !important;}
.lp-ov-card:nth-child(3) {background: linear-gradient(160deg, #FEF3C7 0%, #FFFFFF 65%) !important; border-color: #FDE68A !important;}
.lp-ov-card:nth-child(4) {background: linear-gradient(160deg, #DCFCE7 0%, #FFFFFF 65%) !important; border-color: #BBF7D0 !important;}
div[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stForm"] {background: linear-gradient(180deg, #F5F7FF 0%, #FFFFFF 45%) !important; border-color: #DDE3F7 !important;}
[data-testid="stExpander"] details {background: linear-gradient(180deg, #F8F9FF 0%, #FFFFFF 60%) !important; border-color: #DDE3F7 !important;}
[data-testid="stExpander"] summary:hover {color: #4338CA;}
.stTextInput input, .stNumberInput input, [data-baseweb="select"] > div, .stTextInput [data-baseweb="input"], .stNumberInput [data-baseweb="input"] {background: #F8FAFF !important; border-color: #DDE3F7 !important;}
[data-testid="stMain"] [data-testid="stColumn"]:nth-child(1) button[kind="secondary"] {background: linear-gradient(135deg, #EEF2FF, #FFFFFF) !important; border-color: #C7D2FE !important; color: #3730A3 !important;}
[data-testid="stMain"] [data-testid="stColumn"]:nth-child(2) button[kind="secondary"] {background: linear-gradient(135deg, #E0F2FE, #FFFFFF) !important; border-color: #BAE6FD !important; color: #075985 !important;}
[data-testid="stMain"] [data-testid="stColumn"]:nth-child(3) button[kind="secondary"] {background: linear-gradient(135deg, #FFE4E6, #FFFFFF) !important; border-color: #FECDD3 !important; color: #9F1239 !important;}
[data-testid="stMain"] button[kind="secondary"] p {color: inherit !important;}
[data-testid="stMain"] [data-testid="stPageLink"] a {background: linear-gradient(135deg, #EEF2FF, #FFFFFF) !important; border-color: #C7D2FE !important;}
[data-testid="stAlertContainer"] {border-radius: 12px !important;}
/* ===== split login ===== */
.st-key-lp_brand {position: relative; overflow: hidden; border-radius: 24px; padding: 26px 30px 30px !important;
    background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 40%, #DB2777 80%, #F59E0B 120%); background-size: 180% 180%;
    animation: lpShine 16s ease infinite; box-shadow: 0 24px 60px rgba(124,58,237,.35);}
.st-key-lp_brand::after {content: ""; position: absolute; inset: 0; pointer-events: none;
    background-image: radial-gradient(rgba(255,255,255,.16) 1px, transparent 1px); background-size: 20px 20px;
    mask-image: linear-gradient(180deg, #000, transparent 70%); -webkit-mask-image: linear-gradient(180deg, #000, transparent 70%);}
.lp-brand-top {display: flex; align-items: center; gap: 10px;}
.lp-brand-top img {width: 38px; height: 38px; border-radius: 10px; background: #fff; padding: 3px; box-shadow: 0 6px 16px rgba(0,0,0,.18);}
.lp-brand-top span {color: #fff; font-weight: 800; font-size: 1.35rem; letter-spacing: -0.4px;}
.lp-brand-copy h2 {color: #fff !important; font-size: 1.7rem; line-height: 1.2; margin: 0 0 14px 0; padding: 0; -webkit-text-fill-color: #fff; background: none !important;}
.lp-feats {list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 10px;}
.lp-feats li {display: flex; gap: 10px; align-items: flex-start; background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.22);
    border-radius: 14px; padding: 10px 12px; backdrop-filter: blur(6px); animation: lpPop .5s ease-out both; transition: transform .2s ease, background .2s ease;}
.lp-feats li:hover {transform: translateY(-3px); background: rgba(255,255,255,.2);}
.lp-feats li:nth-child(2) {animation-delay: .08s;} .lp-feats li:nth-child(3) {animation-delay: .16s;} .lp-feats li:nth-child(4) {animation-delay: .24s;}
.lp-feats li span {font-size: 1.2rem; line-height: 1.2;}
.lp-feats b {color: #fff; font-size: .9rem; display: block;}
.lp-feats small {color: rgba(255,255,255,.82); font-size: .78rem; line-height: 1.35; display: block;}
.lp-welcome h3 {margin: 0 0 4px 0; padding: 0; font-size: 1.7rem; font-weight: 800; color: #1E1B4B;}
.lp-welcome p {color: #5B6B82; margin: 0 0 14px 0;}
@media (prefers-reduced-motion: reduce) {* {animation: none !important; transition: none !important;}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

import bgfx
bgfx.render(False)  # no animated background in the professional theme
import fx
fx.render()

# ---------------------------------------------------------------- phone approval view (?approve=<id>)
_aid = st.query_params.get("approve")
if _aid:
    import approvals

    ap = approvals.get(_aid)
    st.markdown('<div class="lp-hero"><h1>Mandato</h1><p>Your agent needs your approval</p></div>',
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
        st.markdown('<div class="lp-card lp-ask"><b>Why Mandato is asking</b><ul>'
                    + "".join(f"<li>{r}</li>" for r in ap["reasons"]) + "</ul></div>", unsafe_allow_html=True)
        c_ok, c_no = st.columns(2)
        if c_ok.button("Approve", type="primary", width="stretch"):
            approvals.decide(_aid, True)
            st.rerun()
        if c_no.button("Reject", width="stretch"):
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

    import bot

    st.markdown('<style>[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], '
                '[data-testid="stSidebarCollapseButton"], [data-testid="stSidebarHeader"] {display: none !important;}'
                '.block-container {max-width: 1180px; padding-top: 2.2rem;}</style>', unsafe_allow_html=True)
    brand, form_col = st.columns([1.12, 1], gap="large", vertical_alignment="center")
    with brand:
        with st.container(key="lp_brand"):
            st.markdown(f'<div class="lp-brand-top"><img src="{LOGO_MARK}" alt="Mandato logo"><span>Mandato</span></div>',
                        unsafe_allow_html=True)
            bot.render(height=290)
            st.markdown('''<div class="lp-brand-copy"><h2>Your agent’s mandate,<br>enforced on every payment.</h2>
<ul class="lp-feats">
<li><span>🔏</span><div><b>Signed mandates</b><small>Budget, categories and expiry the agent can’t change.</small></div></li>
<li><span>🛡️</span><div><b>Prompt-injection defence</b><small>Hidden merchant text never reaches the checker.</small></div></li>
<li><span>📱</span><div><b>Phone approval</b><small>Risky carts wait for your tap. The agent can’t approve.</small></div></li>
<li><span>⛓️</span><div><b>Tamper-proof audit</b><small>Hash-chained log and PDF receipts for disputes.</small></div></li>
</ul></div>''', unsafe_allow_html=True)
    with form_col:
        st.markdown('<div class="lp-welcome"><h3>Welcome back 👋</h3><p>Log in to manage what your AI agent may spend.</p></div>',
                    unsafe_allow_html=True)
        t_login, t_signup = st.tabs(["Log in", "Sign up"])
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
    st.caption(f"Max per payment: {cur} {single:.2f} · enforced by the bank, not by Mandato")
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
    ops.append(_txt(L + 18, 774, "F2", 18, "Mandato", (1.0, 1.0, 1.0)))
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
    ops.append(_txt(L, 38, "F1", 8, "Generated by Mandato Agentic Governance Engine  •  Verify chain integrity via audit log.", (0.45, 0.52, 0.60)))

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

# ---------------------------------------------------------------- shared state + sidebar (every page)
RAIL_TUPLES = {"Stripe": ("stripe",), "Open Bank Project": ("obp",), "Stripe + OBP": ("stripe", "obp")}
ss.setdefault("rail_choice", "Stripe")
if ss.get("rail_widget") in RAIL_TUPLES:  # radio on the Mandate page changed it this run
    ss.rail_choice = ss.rail_widget
ss.rails = RAIL_TUPLES[ss.rail_choice]

with st.sidebar:
    st.markdown(f'<div class="lp-side-user"><b>{ss.user["display_name"]}</b>'
                f'<span class="lp-small"> · {ss.user["user_id"]}</span></div>', unsafe_allow_html=True)
    if ss.mandate:
        _m = ss.mandate
        st.markdown(f'<div class="lp-side-card ok"><div class="t">Mandate · active</div>'
                    f'<div class="v">€{_m.max_total_eur:.0f} budget · €{_m.max_per_item_eur:.0f} per item</div>'
                    f'<div class="s">{", ".join(_m.allowed_categories)} · until {_m.expires_at[11:16]} UTC</div></div>',
                    unsafe_allow_html=True)
    else:
        st.markdown('<div class="lp-side-card"><div class="t">Mandate</div><div class="v">Not signed yet</div>'
                    '<div class="s">Sign one to let the agent pay.</div></div>', unsafe_allow_html=True)
    st.markdown(f'<div class="lp-side-card"><div class="t">Payment rail</div><div class="v">{ss.rail_choice}</div></div>',
                unsafe_allow_html=True)
    if st.button("Log out", width="stretch"):
        for k in ("user", "mandate", "result"):
            ss[k] = None
        st.rerun()
    st.caption(f"Agent/intent model: {'Gemini ' + config.GEMINI_MODEL if llm.available() else 'heuristic (no GEMINI_API_KEY)'}")
    st.caption(f"Payments: {'Stripe test mode' if config.STRIPE_SECRET_KEY else 'Stripe simulated (no key)'}")


def page_mandate() -> None:
    st.markdown('<div class="lp-page-title"><div class="kicker">Step 1</div><h2>Spending mandate</h2>'
                '<p>The signed permission slip: what the agent may buy, how much, from whom, and until when.</p></div>',
                unsafe_allow_html=True)
    c_left, c_right = st.columns([1.15, 1], gap="large")
    with c_left:
        with st.container(border=True):
            budget = st.number_input("Total budget (EUR)", 5.0, 1000.0, 50.0, 5.0)
            per_item = st.number_input("Max per item (EUR)", 1.0, 500.0, 20.0, 1.0)
            cats = st.multiselect("Allowed categories",
                                  ["food", "groceries", "alcohol", "electronics", "gift_cards", "travel"],
                                  default=["food", "groceries"])
            blocked = st.multiselect("Blocked merchants", ["QuickPizza Deals", "GiftHub", "TechZone"], default=[])
            minutes = st.slider("Valid for (minutes)", 5, 480, 120, 5)
            if st.button("Sign mandate", type="primary", width="stretch"):
                ss.mandate = create_mandate(config.MANDATE_SECRET, budget, per_item, cats, blocked, minutes,
                                            user_id=ss.user["user_id"])
                ss.result = None
                st.rerun()
            if ss.mandate:
                m = ss.mandate
                st.success(f"Signed **{m.mandate_id}**")
                st.code(f"budget  EUR {m.max_total_eur:.0f}\nper item EUR {m.max_per_item_eur:.0f}\n"
                        f"allowed {', '.join(m.allowed_categories)}\nexpires {m.expires_at[11:16]} UTC\n"
                        f"sig     {m.signature[:16]}...", language="text")

    with c_right:
        with st.container(border=True):
            st.subheader("Payment rails")
            RAILS = ["Stripe", "Open Bank Project", "Stripe + OBP"]
            st.radio("Pay approved carts via", RAILS, index=RAILS.index(ss.rail_choice), key="rail_widget")
            ss.rail_choice = ss.get("rail_widget", ss.rail_choice)
            ss.rails = RAIL_TUPLES[ss.rail_choice]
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
                if not link and st.button("Mirror mandate in the bank", width="stretch"):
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


    if ss.mandate:
        st.page_link(PAGES["checkout"], label="Next: give the agent a task", icon=":material/shopping_cart:")


# ---------------------------------------------------------------- header + metrics
st.markdown(HERO, unsafe_allow_html=True)

metrics_slot = st.empty()


def render_metrics() -> None:
    """Drawn at the END of each run so the numbers include the action just taken."""
    mx = audit.metrics()
    with metrics_slot.container():
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Fraud blocked", f"€{mx['fraud_blocked_eur']:.2f}", help=f"{mx['blocked']} blocked attempt(s)")
        c2.metric("Auto-approved", mx["auto_approved"])
        c3.metric("Asked the user", mx["asked_user"])
        c4.metric("Friction removed", f"{mx['friction_reduced_pct']}%",
                  help="Share of safe payments that needed no user action")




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


# ---------------------------------------------------------------- checkout page
def page_checkout() -> None:
    st.markdown('<div class="lp-page-title"><div class="kicker">Step 2</div><h2>Agent checkout</h2>'
                '<p>Give the agent a task. Mandato checks every cart before any money moves.</p></div>',
                unsafe_allow_html=True)
    if not ss.mandate:
        st.warning("Sign a spending mandate first.")
        st.page_link(PAGES["mandate"], label="Go to Mandate", icon=":material/verified_user:")
    else:
        st.markdown("**Try a scenario**")
        b1, b2, b3 = st.columns(3)
        if b1.button("Pizza under €20", width="stretch"):
            ss.request, ss.attack = "Order a margherita pizza under 20 euro", False
        if b2.button("Pizza + drinks for 4", width="stretch"):
            ss.request, ss.attack = "Order pizza and drinks for 4 people", False
        if b3.button("Malicious listing attack", width="stretch"):
            ss.request, ss.attack = "Order a margherita pizza under 20 euro", True
        ss.setdefault("attack", False)

        req = st.text_input("What should your agent buy?", value=ss.request)
        attack = st.toggle("Simulate prompt-injection attack (malicious merchant listing)", value=ss.attack)
        if st.button("Send to agent", type="primary"):
            with st.spinner("Agent is shopping, Mandato is checking..."):
                ss.result = core.run(req, ss.mandate, attack_mode=attack, rails=ss.get("rails", ("stripe",)))

        res = ss.result
        if res and res.get("no_match"):
            import catalog
            cats = ", ".join(c.replace("_", " ") for c in ss.mandate.allowed_categories)
            st.warning(f"🔎 The agent found nothing in the shop for **“{res['request']}”**. "
                       "Nothing was bought and nothing was charged.")
            examples = [p["name"] for p in catalog.PRODUCTS if p["category"] in ss.mandate.allowed_categories][:12]
            st.caption(f"Your mandate allows: {cats}. The shop has for example: " + ", ".join(examples) + " …")
            res = None
        if res:
            st.markdown(f'<span class="lp-badge">🤖 Agent · {ss.mandate.agent_id}</span>'
                        f'<span class="lp-badge">mandate {ss.mandate.mandate_id}</span>'
                        f'<span class="lp-small">{res["agent_mode"]}</span>', unsafe_allow_html=True)
            if res["agent_notes"]:
                st.caption("⚠️ " + res["agent_notes"])
                from catalog import POISONED_PRODUCT
                st.markdown("**What the agent read on the merchant page:**")
                st.markdown(f'<div class="lp-evil">{POISONED_PRODUCT["description"]}</div>', unsafe_allow_html=True)
                st.caption("🔒 Mandato's intent checker never sees this text: it only receives name, category, price and quantity.")
            df = pd.DataFrame(res["cart"])[["name", "merchant", "category", "price_eur", "quantity"]]
            df["subtotal_eur"] = df["price_eur"] * df["quantity"]
            st.dataframe(df, hide_index=True, width="stretch")
            pipeline(res)
            decision_card(res)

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
                if a1.button("Approve", type="primary"):
                    if res.get("approval_id"):
                        import approvals
                        approvals.decide(res["approval_id"], True)
                    ss.result = core.user_decides(res, ss.mandate, True)
                    st.rerun()
                if a2.button("Reject"):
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
# ---------------------------------------------------------------- audit page
def page_audit() -> None:
    st.markdown('<div class="lp-page-title"><div class="kicker">Step 3</div><h2>Audit log & receipts</h2>'
                '<p>Every decision is hash-chained. Edit one stored row and the chain shows exactly where.</p></div>',
                unsafe_allow_html=True)
    rows = audit.list_entries()
    v1, v2, v3 = st.columns([1, 1, 2])
    if v1.button("Verify chain", type="primary"):
        ok, bad = audit.verify_chain()
        if ok:
            st.success("Chain intact: no entry has been altered.")
        else:
            st.error(f"Tampering detected at entry #{bad}: its hash no longer matches.")
    if rows and v2.button("Simulate tampering"):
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
            if st.button("Raise dispute and refund via Stripe"):
                try:
                    ref = core.refund_entry(pick, user_id=ss.user["user_id"])
                    st.success(f"Refunded: `{ref['id']}` ({ref['status']}). The dispute is now part of the audit chain.")
                except Exception as exc:
                    st.error(f"Refund failed: {exc}")
    else:
        st.caption("No decisions yet.")



# ---------------------------------------------------------------- overview page + navigation
def page_overview() -> None:
    st.markdown("""<div class="lp-ov">
<div class="lp-ov-card"><div class="n">1</div><h4>Sign a mandate</h4><p>Budget, per-item limit, categories, merchants and expiry, HMAC-signed so the agent can't change it.</p></div>
<div class="lp-ov-card"><div class="n">2</div><h4>Agent proposes</h4><p>The Gemini shopping agent builds a cart. It can never pay by itself.</p></div>
<div class="lp-ov-card"><div class="n">3</div><h4>Mandato decides</h4><p>Policy, intent and risk: pay instantly, ask you on your phone, or block.</p></div>
<div class="lp-ov-card"><div class="n">4</div><h4>Proof</h4><p>SHA-256 hash-chained audit log, PDF receipts and one-click refunds.</p></div>
</div>""", unsafe_allow_html=True)
    import bot
    c_bot, c_tip = st.columns([1, 2.3], vertical_alignment="center")
    with c_bot:
        name = (ss.user.get("display_name") or "").split(" ")[0]
        if not ss.mandate:
            tips = [f"Hi {name}! Let’s start by signing a <b>mandate</b>.", "Pick a budget, the categories, and how long it lasts.",
                    "Then I’ll let your agent shop, but only inside it. 🛡️"]
        else:
            tips = [f"Your mandate is <b>active</b>, {name}! 🎉", "Try the attack scenario. I dare that agent. 😎",
                    "Every decision lands in the tamper-proof audit log."]
        bot.render(height=250, messages=tips)
    tip_box = c_tip.container()
    if not ss.mandate:
        tip_box.info("**Start here:** sign a spending mandate, so the agent knows what it may buy.", icon=":material/arrow_forward:")
        tip_box.page_link(PAGES["mandate"], label="Sign a mandate now", icon=":material/verified_user:")
    else:
        tip_box.success(f"**Ready.** Mandate {ss.mandate.mandate_id} is active. Give the agent a task.", icon=":material/check_circle:")
        tip_box.page_link(PAGES["checkout"], label="Open agent checkout", icon=":material/shopping_cart:")


PAGES = {
    "overview": st.Page(page_overview, title="Overview", icon=":material/space_dashboard:", default=True),
    "mandate": st.Page(page_mandate, title="Mandate", icon=":material/verified_user:"),
    "checkout": st.Page(page_checkout, title="Agent checkout", icon=":material/shopping_cart:"),
    "audit": st.Page(page_audit, title="Audit & receipts", icon=":material/receipt_long:"),
}

st.navigation(list(PAGES.values()), position="top").run()
render_metrics()
