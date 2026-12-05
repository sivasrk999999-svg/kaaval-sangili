"""Tanglish search: Tamil script -> Roman letters -> loose phonetic key, so 'Kutti', 'Kutty', 'kuttee', 'குட்டி' all match."""
import re
TV = {"அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ee", "உ": "u", "ஊ": "oo", "எ": "e", "ஏ": "ae", "ஐ": "ai", "ஒ": "o", "ஓ": "o", "ஔ": "au"}
TC = {"க": "k", "ங": "ng", "ச": "s", "ஞ": "nj", "ட": "t", "ண": "n", "த": "t", "ந": "n", "ப": "p", "ம": "m", "ய": "y", "ர": "r", "ல": "l", "வ": "v",
      "ழ": "l", "ள": "l", "ற": "r", "ன": "n", "ஜ": "j", "ஷ": "sh", "ஸ": "s", "ஹ": "h"}
TS = {"ா": "aa", "ி": "i", "ீ": "ee", "ு": "u", "ூ": "oo", "ெ": "e", "ே": "ae", "ை": "ai", "ொ": "o", "ோ": "o", "ௌ": "au"}


def tam_roman(s) -> str:
    s = str(s or ""); o = []; i = 0
    while i < len(s):
        ch = s[i]
        if ch in TV: o.append(TV[ch])
        elif ch in TC:
            n = s[i + 1] if i + 1 < len(s) else ""
            if n == "்": o.append(TC[ch]); i += 1
            elif n in TS: o.append(TC[ch] + TS[n]); i += 1
            else: o.append(TC[ch] + "a")
        elif ch == "்" or ch in TS: pass
        else: o.append(ch)
        i += 1
    return "".join(o)


def phon(s) -> list:
    s = tam_roman(s).lower().replace("(demo)", " "); out = []
    for w in re.split(r"[^a-z0-9]+", s):
        if not w: continue
        w = w.replace("zh", "l"); w = re.sub(r"(th|dh)", "t", w); w = w.replace("ph", "p"); w = re.sub(r"(kh|gh)", "k", w); w = re.sub(r"(sh|ch)", "s", w); w = w.replace("ng", "n")
        w = w.replace("d", "t").replace("g", "k").replace("b", "p"); w = re.sub(r"[jz]", "s", w); w = w.replace("w", "v").replace("q", "k").replace("x", "ks").replace("h", "")
        w = re.sub(r"ae|ai|ei", "e", w); w = re.sub(r"(ee|ii|y)", "i", w); w = re.sub(r"(oo|uu)", "u", w); w = w.replace("aa", "a"); w = re.sub(r"(.)\1+", r"\1", w); w = re.sub(r"[aeiou]$", "", w)
        if w: out.append(w)
    return out


def lev(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 1: return 9
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        p, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            t = d[j]; d[j] = min(d[j] + 1, d[j - 1] + 1, p + (a[i - 1] != b[j - 1])); p = t
    return d[len(b)]


def _tok(q, words): return any(w.startswith(q) or (q.startswith(w) and len(w) >= 4) or (len(q) >= 4 and lev(q, w) <= 1) for w in words)


def hs_matches(h: dict, query: str) -> bool:
    q = phon(query)
    if not q: return False
    hay = phon(" ".join(str(h.get(k) or "") for k in ("name", "alias", "ta", "father")))
    plain = " ".join(str(h.get(k) or "") for k in ("hsno", "phone", "address")).lower(); ql = str(query).lower().strip()
    return all(_tok(t, hay) or t in plain for t in q) or ql in plain
