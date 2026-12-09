"""中英切換：LANG = "zh" 就照原本中文；"en" 時所有畫到畫面上的字先查 lang_en.EN 再顯示。

做法：install() 把 Ursina Text 的 text 設定和 PIL 畫字／量字的函式包一層 tr()，
所以各檔案的程式碼不用一個一個改；查不到的句子照原本中文顯示。
f-string 組出來的句子用 EN 裡含 {} 的樣板比對（{} 的地方再遞迴翻譯）。"""
import json
import os
import re
from pathlib import Path

SETTINGS = Path.home() / ".tou_juan_settings.json"
LANG = "zh"
_CACHE = {}
MISSES = set()      # 查不到翻譯的句子（測試用：看還漏哪些）
_TEMPLATES = None
_CJK = re.compile(r"[⺀-鿿　-〿＀-￯]")


def saved():
    """上次選的語言；還沒選過回傳 None（第一次開遊戲要先跳選語言畫面）。"""
    try:
        return json.loads(SETTINGS.read_text()).get("lang")
    except Exception:
        return None


def set_lang(code, save=True):
    global LANG
    LANG = code if code in ("zh", "en") else "zh"
    _CACHE.clear()
    if save:
        try:
            data = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
            data["lang"] = LANG
            SETTINGS.write_text(json.dumps(data))
        except Exception:
            pass


def en():
    return LANG == "en"


def _templates():
    global _TEMPLATES
    if _TEMPLATES is None:
        from lang_en import EN
        out = []
        for k, v in EN.items():
            if "{}" not in k:
                continue
            parts = k.split("{}")
            pat = "(.+?)".join(re.escape(p) for p in parts)
            out.append((re.compile("^" + pat + "$", re.S), v, len(k)))
        out.sort(key=lambda t: -t[2])     # 長的樣板先比：比較具體
        _TEMPLATES = [(p, v) for p, v, _ in out]
    return _TEMPLATES


def _one(s):
    from lang_en import EN
    if s in EN:
        return EN[s]
    st = s.strip()
    if st != s and st in EN:
        return s[:len(s) - len(s.lstrip())] + EN[st] + s[len(s.rstrip()):]
    for pat, v in _templates():
        m = pat.match(s)
        if m:
            try:
                return v.format(*[tr(g) for g in m.groups()])
            except (IndexError, KeyError):
                pass
    return None


def tr(s):
    """翻成目前語言；中文模式、不是字串、沒有中文字的都原樣回傳。"""
    if LANG == "zh" or not isinstance(s, str) or not _CJK.search(s):
        return s
    if s in _CACHE:
        return _CACHE[s]
    out = _one(s)
    if out is None and "\n" in s:
        out = "\n".join(tr(line) for line in s.split("\n"))
    if out is None:
        for sep in ("　", "  ", "｜", " | "):
            if sep in s:
                out = sep.join(tr(p) for p in s.split(sep))
                if sep == "　":
                    out = out.replace("　", "   ")
                break
    if out is None:
        m = re.match(r"^([\s·・•\-—*（(]*)(.*?)([\s）)：:]*)$", s, re.S)
        if m and (m.group(1) or m.group(3)) and m.group(2):
            mid = tr(m.group(2))
            if mid != m.group(2):
                out = m.group(1).replace("　", " ") + mid + m.group(3).replace("　", " ")
    if out is None:
        out = s
        if s not in MISSES and os.environ.get("TJ_LANG_MISS"):
            with open(os.environ["TJ_LANG_MISS"], "a", encoding="utf-8") as f:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
        MISSES.add(s)
    if len(_CACHE) > 5000:
        _CACHE.clear()
    _CACHE[s] = out
    return out


def wrap_words(s, cols, measure=len):
    """英文照單字換行：每行不超過 cols（measure 量寬度）；單字比一行還長才硬切。"""
    out = []
    for line in s.split("\n"):
        cur = ""
        for word in line.split(" "):
            cand = word if not cur else cur + " " + word
            if measure(cand) <= cols or not cur:
                cur = cand
            else:
                out.append(cur)
                cur = word
            while measure(cur) > cols and len(cur) > 1:
                cut = len(cur)
                while cut > 1 and measure(cur[:cut]) > cols:
                    cut -= 1
                out.append(cur[:cut])
                cur = cur[cut:]
        out.append(cur)
    return "\n".join(out)


def install():
    """包住 Ursina Text 和 PIL 的畫字函式。可以重複呼叫（只包一次）。"""
    from ursina import Text
    from PIL import ImageDraw, ImageFont
    if getattr(Text, "_lang_wrapped", False):
        return
    Text._lang_wrapped = True
    prop = Text.text
    Text.text = property(prop.fget, lambda self, v: prop.fset(self, tr(v)))

    d = ImageDraw.ImageDraw
    _text, _len, _bbox = d.text, d.textlength, d.textbbox
    d.text = lambda self, xy, text, *a, **k: _text(self, xy, tr(text), *a, **k)
    d.textlength = lambda self, text, *a, **k: _len(self, tr(text), *a, **k)
    d.textbbox = lambda self, xy, text, *a, **k: _bbox(self, xy, tr(text), *a, **k)
    f = ImageFont.FreeTypeFont
    _gl, _gb = f.getlength, f.getbbox
    f.getlength = lambda self, text, *a, **k: _gl(self, tr(text), *a, **k)
    f.getbbox = lambda self, text, *a, **k: _gb(self, tr(text), *a, **k)
