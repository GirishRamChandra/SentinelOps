"""Dashboard presentation constants."""

STYLES = """
<style>
.stApp { background:#0b1018; color:#e4ecf8; }
[data-testid="stAppDeployButton"] { display:none; }
[data-testid="stHeader"] { background:#0b1018; border-bottom:1px solid #162235; }
[data-testid="stSidebar"] { background:#101827; border-right:1px solid #22314a; }
[data-testid="stSidebar"] > div:first-child { padding-top:22px; }
[data-testid="stMainBlockContainer"] { padding-top:4rem; padding-bottom:2rem; max-width:1460px; }
h1, h2, h3, h4 { font-family:Inter,system-ui,sans-serif; letter-spacing:-.025em; }
h1 { font-size:2.02rem!important; line-height:1.2!important; padding:.15rem 0!important; }
h2 { font-size:1.22rem!important; padding:.2rem 0 .2rem!important; }
h3 { font-size:1.07rem!important; }
[data-testid="stCaptionContainer"] p { color:#9daec5; }
[data-testid="stMetric"] { background:#111b2b; border:1px solid #223451; border-radius:10px;
 padding:13px 15px; min-height:90px; }
[data-testid="stMetricValue"] > div { color:#ecf4ff; font-size:1.48rem; font-weight:650; }
[data-testid="stMetricLabel"] { color:#a8bad3; }
[data-testid="stVerticalBlockBorderWrapper"] { border-color:#253750; border-radius:10px; }
[data-testid="stPlotlyChart"] { border:1px solid #223451; border-radius:10px; overflow:hidden; }
[data-testid="stSidebar"] div[role="radiogroup"] label { padding:7px 9px; border-radius:7px; }
[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
 background:#192d48; border-left:2px solid #428cff;
}
.so-brand{ display:flex;gap:11px;align-items:center;margin:5px 0 22px;color:#f1f6ff; }
.so-mark{width:34px;height:34px;border:1px solid #488ef3;background:#153056;color:#86b7ff;
 border-radius:9px;display:grid;place-items:center;font-size:19px;font-weight:700;}
.so-name{font-size:19px;font-weight:720;letter-spacing:-.035em;line-height:1.12;}
.so-sub{color:#91a8c6;font:600 9px ui-monospace,monospace;letter-spacing:.11em;margin-top:4px;}
</style>
"""

BRAND = """
<div class="so-brand"><span class="so-mark">S</span><div>
<div class="so-name">SentinelOps</div><div class="so-sub">OPERATIONS CONSOLE</div>
</div></div>
"""
