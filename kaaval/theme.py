"""Design tokens + CSS copied from the Figma file 'Kaaval Sangili – Dare Officer App (Tamil, mobile)'.
Figma variables (Kaaval/Colors) → TOKENS; components (AppBar, HS Card, Chips, Buttons, Progress) → CSS below."""
import html

TOKENS = dict(navy="#1F3A68", bg="#F4F6FA", card="#FFFFFF", border="#E1E6EF", text="#1B2430", muted="#5B6675", success="#1E8E4E", successbg="#E6F4EA", warn="#B26A00", warnbg="#FFF4D6", danger="#B3261E", dangerbg="#FDECEA", infobg="#EAF1FB")
T = TOKENS
CHIP = {"info": (T["infobg"], T["navy"]), "ok": (T["successbg"], T["success"]), "warn": (T["warnbg"], T["warn"]), "bad": (T["dangerbg"], T["danger"]), "gray": ("#EEF0F4", T["muted"])}
DARE_TONE = {"visited": "info", "nb": "warn", "seen": "ok", "ret": "bad", "missed": "bad", "pending": "warn", "none": "bad", "jail": "gray"}
GRADE_TONE = {"A+": "bad", "A": "warn", "B": "info", "C": "gray"}


def chip_html(text, tone="info"):
    bg, fg = CHIP[tone]; return f'<span class="ks-chip" style="background:{bg};color:{fg}">{html.escape(str(text))}</span>'


def appbar_html(title, sub=""):
    return f'<div class="ks-appbar"><span class="t">{html.escape(title)}</span>' + (f'<span class="s">{html.escape(sub)}</span>' if sub else "") + "</div>"


CSS = f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Tamil:wght@400;500;600;700&display=swap');
html,body,.stApp,button,input,textarea,select,p,label,h1,h2,h3,li,td,th{{font-family:'Noto Sans Tamil','Noto Sans',system-ui,sans-serif!important}}
html{{font-size:17px}}
.stApp{{background:{T['bg']};color:{T['text']}}}
.block-container{{max-width:1200px;padding-top:1rem}}
/* AppBar (Figma: navy bar, white 18/28 semibold) */
.ks-appbar{{background:{T['navy']};color:#fff;border-radius:14px;padding:14px 20px;margin:0 0 14px;display:flex;flex-wrap:wrap;gap:4px 14px;align-items:center}}
.ks-appbar .t{{font-size:18px;line-height:28px;font-weight:600}} .ks-appbar .s{{font-size:13px;opacity:.85}}
/* Cards (HS Card: radius 16, 1px border, 16 padding) */
[data-testid=stVerticalBlockBorderWrapper]{{background:{T['card']};border:1px solid {T['border']}!important;border-radius:16px!important}}
.ks-chip{{display:inline-block;border-radius:999px;padding:4px 12px;font-size:13px;line-height:20px;margin:0 6px 4px 0;white-space:nowrap}}
.ks-sub{{font-size:13px;line-height:20px;color:{T['muted']}}} .ks-name{{font-size:16px;line-height:26px;font-weight:600;color:{T['text']}}}
/* Buttons: 56px, radius 12, 17px semibold. Primary = navy fill; secondary = white + 1.5px navy border */
.stButton button,.stDownloadButton button,.stLinkButton a{{min-height:56px;border-radius:12px;font-size:17px!important;font-weight:600;line-height:24px}}
.stButton button[kind=primary],.stDownloadButton button[kind=primary]{{background:{T['navy']};border:1.5px solid {T['navy']};color:#fff}}
.stButton button[kind=secondary],.stDownloadButton button[kind=secondary],.stLinkButton a{{background:{T['card']};border:1.5px solid {T['navy']};color:{T['navy']}}}
/* Inputs */
[data-baseweb=select]>div,.stTextInput input,.stTextArea textarea,.stNumberInput input{{min-height:3rem;border-radius:12px;border-color:{T['border']}}}
/* Progress bar: 10px, radius 6 */
[data-testid=stProgress] div[role=progressbar]{{height:10px;border-radius:6px;background:{T['border']}}}
[data-testid=stProgress] div[role=progressbar]>div{{background:{T['navy']};border-radius:6px}}
/* Metric Card */
[data-testid=stMetric]{{background:{T['card']};border:1px solid {T['border']};border-left:5px solid {T['navy']};border-radius:14px;padding:14px 18px}}
[data-testid=stMetricValue]{{color:{T['navy']};font-weight:700}}
/* Sidebar + nav (active item = infobg pill like Figma BottomNav) */
[data-testid=stSidebar]{{background:{T['navy']}}} [data-testid=stSidebar] *{{color:#EAF0FB!important}} [data-testid=stIconMaterial],[class*=material-symbols]{{font-family:"Material Symbols Rounded"!important}}
[data-testid=stSidebar] .stButton button{{background:transparent;border:1px solid #8FA5CC;min-height:3rem}}
[data-testid=stSidebar] [data-testid=stAlert] *{{color:#5C4400!important}}
[data-testid=stSidebar] [role=radiogroup] label{{padding:9px 10px!important;font-size:1.05rem;border-radius:12px}}
[data-testid=stSidebar] [role=radiogroup] label:has(input:checked){{background:{T['infobg']};font-weight:700}}
[data-testid=stSidebar] [role=radiogroup] label:has(input:checked) *{{color:{T['navy']}!important}}
[data-testid=stSidebar] [role=radiogroup] label>div:first-child{{display:none}}
h1,h2,h3{{color:{T['navy']};font-weight:600}}
[data-testid=stDataFrame]{{border-radius:12px}} [data-baseweb=tab-list]{{gap:6px}}
@media (max-width:640px){{html{{font-size:16px}}.block-container{{padding:3.5rem 20px 4rem}}.ks-appbar{{padding:12px 16px}}h1{{font-size:1.6rem!important}}h2,h3{{font-size:1.25rem!important}}.stButton button,.stDownloadButton button,.stLinkButton a{{width:100%}}}}
</style>"""
