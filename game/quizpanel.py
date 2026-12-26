"""答題畫面：畫面中間一張卡片，上面大字題目，下面四個選項一行一個（左邊大大的 1／2／3／4）。

使用者（12/8）：題目原本有點亂（題目和四個選項全擠在對話框的一段文字裡）。
· 按數字鍵 1–4 或用滑鼠點選項作答，滑過去會亮起來
· 程式題：英文、符號用等寬字，選項整塊用深色底，看起來像程式碼
· 作答後選的那個變綠（答對）或變紅（答錯，同時把正確答案標綠）0.8 秒再關掉
整張用 PIL 畫成一張圖再貼到畫面上（跟主選單一樣），字才不會糊、排版才好控制。
"""
from lang import EN, L
import os
import re

INK = (22, 24, 30)
CARD = (250, 247, 240)
TEXT = (36, 36, 40)
SUB = (120, 118, 112)
OPT = (255, 255, 255)
OPT_LINE = (215, 210, 200)
HOVER = (255, 238, 190)
HOVER_LINE = (235, 170, 60)
GOOD = (88, 180, 110)
BAD = (220, 80, 70)
CODE_BG = (38, 42, 52)
CODE_TEXT = (232, 236, 240)
BADGE = (60, 64, 74)

MONO_CANDIDATES = [
    "C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/cour.ttf",
    "/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Monaco.ttf", "/System/Library/Fonts/Courier.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]
MONO = next((p for p in MONO_CANDIDATES if os.path.exists(p)), None)
_FONTS = {}
CODE_RE = re.compile(r"[()\[\]{}=]|\bdef\b|\bprint\b|\bfor\b|\breturn\b|\+\+|::|->|'")
if EN:      # 英文題目裡的 for、return、what's 只是普通句子，要有真的程式符號才算
    CODE_RE = re.compile(r"[\[\]{}=]|\w\(|\bdef \w|\+\+|::|->|'\w+'")


def font(path, size):
    from PIL import ImageFont
    key = (path, size)
    if key not in _FONTS:
        try:
            _FONTS[key] = ImageFont.truetype(path, size)
        except Exception:
            _FONTS[key] = ImageFont.load_default()
    return _FONTS[key]


def is_code(s):
    """看起來像程式碼嗎（有括號、等號、def、print……而且有英文字母）。"""
    return bool(CODE_RE.search(s)) and bool(re.search(r"[A-Za-z]", s))


def all_ascii(s):
    return all(ord(c) < 128 for c in s)


class Rich:
    """一段文字照寬度斷行；code=True 時英文和符號用等寬字，中文用原本的字型。"""

    def __init__(self, text, cjk, size, maxw, code=False):
        self.size = size
        self.f_cjk = font(cjk, size)
        self.f_mono = font(MONO, int(size * 0.92)) if (code and MONO) else self.f_cjk
        self.lines = []           # 每行 = [(字, 字型)]
        for para in text.split("\n"):
            line, w = [], 0.0
            for ch in para:
                f = self.f_mono if ord(ch) < 128 else self.f_cjk
                cw = f.getlength(ch)
                if w + cw > maxw and line:
                    # 英文在空白處斷，不切在字中間
                    cut = max((i for i, (c, _) in enumerate(line) if c == " "), default=-1)
                    if cut > len(line) // 2 and all(ord(c) < 128 for c, _ in line[cut:]):
                        self.lines.append(line[:cut])
                        line = line[cut + 1:]
                    else:
                        self.lines.append(line)
                        line = []
                    w = sum(ff.getlength(c) for c, ff in line)
                line.append((ch, f))
                w += cw
            self.lines.append(line)
        self.lh = int(size * 1.42)
        self.h = self.lh * len(self.lines)
        self.w = max((sum(f.getlength(c) for c, f in ln) for ln in self.lines), default=0)

    def draw(self, d, x, y, fill):
        for i, ln in enumerate(self.lines):
            cx = x
            base = y + i * self.lh + int(self.size * 1.05)
            for ch, f in ln:
                d.text((cx, base), ch, font=f, fill=fill, anchor="ls")
                cx += f.getlength(ch)


def render(cjk, aspect, k, who, who_col, question, options, hover=-1, picked=-1, answer=-1, tag=False, code=None):
    """code：None = 自己猜像不像程式碼；True/False = 程設題才用等寬字（物理題的 g = 10 不要變成程式碼）。"""
    """回傳 (圖, 每個選項的框（720 基準座標）)。picked ≥ 0 時顯示對錯。"""
    from PIL import Image, ImageDraw
    H = 720
    W = int(round(H * aspect))
    img = Image.new("RGBA", (int(W * k), int(H * k)), (0, 0, 0, 0))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    S = lambda *v: [int(round(a * k)) for a in v]

    pw = min(W - 60, 900)
    x0 = (W - pw) / 2
    pad = 40
    inner = pw - pad * 2
    q_code = is_code(question) if code is None else (code and is_code(question))
    q = Rich(question, cjk, int(30 * k), inner * k, code=q_code)
    opt_code = [(is_code(o) or (q_code and all_ascii(o))) and code is not False for o in options]
    badge = 46
    rows = [Rich(o, cjk, int(26 * k), (inner - badge - 44) * k, code=c) for o, c in zip(options, opt_code)]
    row_h = [max(badge + 16, r.h / k + 24) for r in rows]
    head = 54
    total = pad * 0.7 + head + q.h / k + 28 + sum(row_h) + 12 * (len(rows) - 1) + pad * 0.8
    y0 = max(20, (H - total) / 2)

    d = ImageDraw.Draw(lay)
    d.rectangle((0, 0, img.width, img.height), fill=(0, 0, 0, 60))             # 背景只稍微壓暗：答題時還看得到周圍（鬼有沒有來）
    d.rounded_rectangle(S(x0 + 6, y0 + 10, x0 + pw + 6, y0 + total + 10), int(22 * k), fill=(0, 0, 0, 90))   # 陰影
    img.alpha_composite(lay)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(S(x0, y0, x0 + pw, y0 + total), int(22 * k), fill=CARD + (252,))

    # 標題列：誰出的題（彩色小牌子）＋ 右邊的操作提示
    y = y0 + pad * 0.7
    f_tag = font(cjk, int(22 * k))
    tag = who if tag else L(f"{who}出題", f"{who}'s question") if who and who not in ("旁白", "Narrator") else L("答題", "Question")
    tw = f_tag.getlength(tag) / k + 30
    d.rounded_rectangle(S(x0 + pad, y, x0 + pad + tw, y + 38), int(19 * k), fill=who_col)
    d.text(S(x0 + pad + tw / 2, y + 19), tag, font=f_tag, fill=(255, 255, 255), anchor="mm")
    f_tip = font(cjk, int(18 * k))
    tip = L("看完答案…", "Check the answer…") if picked >= 0 else L("按 1–4 或用滑鼠點選項", "Press 1–4 or click an option")
    d.text(S(x0 + pw - pad, y + 19), tip, font=f_tip, fill=SUB, anchor="rm")
    y += head

    # 題目
    if q_code:
        d.rounded_rectangle(S(x0 + pad - 14, y - 8, x0 + pw - pad + 14, y + q.h / k + 8), int(10 * k), fill=CODE_BG)
    q.draw(d, (x0 + pad) * k, y * k, CODE_TEXT if q_code else TEXT)
    y += q.h / k + 28

    # 選項
    boxes = []
    for i, (r, rh) in enumerate(zip(rows, row_h)):
        box = (x0 + pad, y, x0 + pw - pad, y + rh)
        boxes.append(box)
        fill, line, txt, bcol = OPT, OPT_LINE, TEXT, BADGE
        if opt_code[i]:
            fill, line, txt = CODE_BG, (70, 76, 90), CODE_TEXT
        if picked >= 0:
            if i == answer:
                fill, line, txt, bcol = (226, 245, 228), GOOD, TEXT, GOOD
            elif i == picked:
                fill, line, txt, bcol = (252, 226, 222), BAD, TEXT, BAD
        elif i == hover:
            line, bcol = HOVER_LINE, HOVER_LINE
            if not opt_code[i]:
                fill = HOVER
        d.rounded_rectangle(S(*box), int(14 * k), fill=fill, outline=line, width=max(2, int(3 * k)))
        cy = y + rh / 2
        bx = x0 + pad + 14
        d.ellipse(S(bx, cy - badge / 2, bx + badge, cy + badge / 2), fill=bcol)
        d.text(S(bx + badge / 2, cy), str(i + 1), font=font(cjk, int(28 * k)), fill=(255, 255, 255), anchor="mm")
        if picked >= 0 and i in (answer, picked):
            mark = L("答對", "Correct") if i == answer and i == picked else L("正解", "Answer") if i == answer else L("答錯", "Wrong")
            d.text(S(box[2] - 18, cy), mark, font=f_tip, fill=GOOD if i == answer else BAD, anchor="rm")
        r.draw(d, (bx + badge + 22) * k, (cy - r.h / k / 2) * k, txt)
        y += rh + 12
    return img, boxes


def upload(ent, img, holder):
    """把圖寫進同一張 GPU 貼圖（跟 menu.upload 一樣）。"""
    import menu
    menu.upload(ent, img, holder)
