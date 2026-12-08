"""用 PIL 程式產生所有材質，不需要任何圖檔。

低解析度＋最近點取樣，做出 PS1 風格。之後組員拍了總圖的實景照片，
只要把對應的函式換成讀照片（Image.open）就好，其他程式不用改。
"""
import math
import random

from PIL import Image, ImageDraw, ImageEnhance, ImageFont


def _noise(img, amount, rng):
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, *a = px[x, y]
            n = rng.randint(-amount, amount)
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)), *a)
    return img


def carpet():
    """總圖閱覽區的深藍灰地毯，帶一點菱形織紋。"""
    rng = random.Random(1)
    img = Image.new("RGB", (64, 64), (52, 58, 72))
    d = ImageDraw.Draw(img)
    for i in range(0, 64, 8):
        d.line([(i, 0), (i + 64, 64)], fill=(47, 52, 66))
        d.line([(i, 64), (i + 64, 0)], fill=(47, 52, 66))
    for _ in range(25):   # 咖啡漬、磨損
        x, y = rng.randrange(64), rng.randrange(64)
        d.ellipse([x, y, x + rng.randint(2, 5), y + rng.randint(2, 4)], fill=(44, 46, 55))
    return _noise(img, 6, rng)


def stone():
    """大廳磨石子地板。"""
    rng = random.Random(2)
    img = Image.new("RGB", (64, 64), (150, 146, 138))
    d = ImageDraw.Draw(img)
    for _ in range(140):
        x, y = rng.randrange(64), rng.randrange(64)
        c = rng.choice([(110, 106, 100), (180, 176, 168), (125, 118, 105), (90, 88, 86)])
        d.rectangle([x, y, x + rng.randint(0, 1), y + rng.randint(0, 1)], fill=c)
    d.line([(0, 63), (63, 63)], fill=(120, 116, 110))
    d.line([(63, 0), (63, 63)], fill=(120, 116, 110))
    return _noise(img, 4, rng)


def ceiling():
    """60 公分見方的礦纖天花板。"""
    rng = random.Random(3)
    img = Image.new("RGB", (64, 64), (168, 168, 160))
    d = ImageDraw.Draw(img)
    for _ in range(90):
        x, y = rng.randrange(64), rng.randrange(64)
        d.point((x, y), fill=(140, 140, 134))
    d.rectangle([0, 0, 63, 63], outline=(110, 110, 105))
    if rng.random() < 1:   # 一塊漏水的黃漬
        d.ellipse([30, 34, 50, 50], fill=(160, 150, 120))
    return _noise(img, 5, rng)


def wall():
    """米白色牆面，下面有踢腳板和髒污。"""
    rng = random.Random(4)
    w, h = 64, 96
    img = Image.new("RGB", (w, h), (196, 190, 176))
    px = img.load()
    for y in range(h):
        grime = max(0, (y - 60) / 36) * 30
        for x in range(w):
            r, g, b = px[x, y]
            px[x, y] = (int(r - grime), int(g - grime), int(b - grime * 1.1))
    d = ImageDraw.Draw(img)
    d.rectangle([0, h - 6, w, h], fill=(70, 66, 62))   # 踢腳板
    return _noise(img, 5, rng)


def wood():
    rng = random.Random(5)
    img = Image.new("RGB", (64, 64), (138, 98, 62))
    d = ImageDraw.Draw(img)
    for y in range(0, 64, 2):
        off = int(3 * math.sin(y * 0.4))
        d.line([(0, y + off % 2), (63, y)], fill=(rng.randint(115, 130), rng.randint(80, 90), 52))
    return _noise(img, 6, rng)


def metal():
    rng = random.Random(6)
    img = Image.new("RGB", (32, 32), (128, 132, 134))
    d = ImageDraw.Draw(img)
    for x in range(0, 32, 3):
        d.line([(x, 0), (x, 31)], fill=(120, 124, 127))
    return _noise(img, 4, rng)


BOOK_COLORS = [(110, 32, 30), (34, 52, 92), (40, 76, 52), (150, 128, 70), (88, 60, 40),
               (60, 60, 64), (170, 160, 140), (120, 70, 90), (30, 30, 34), (96, 104, 60)]


def books(seed):
    """一整面書架正面：五層鐵架，每層塞滿高高低低的書，部分書背有索書號貼紙。"""
    rng = random.Random(100 + seed)
    w, h = 128, 128
    img = Image.new("RGB", (w, h), (26, 24, 22))
    d = ImageDraw.Draw(img)
    shelf_h = h // 5
    for s in range(5):
        top, bottom = s * shelf_h, (s + 1) * shelf_h - 3
        x = 1
        while x < w - 2:
            bw = rng.randint(3, 7)
            if rng.random() < 0.06:   # 空位
                x += bw + 2
                continue
            bh = rng.randint(int(shelf_h * 0.55), shelf_h - 5)
            c = rng.choice(BOOK_COLORS)
            c = tuple(max(0, min(255, v + rng.randint(-15, 15))) for v in c)
            d.rectangle([x, bottom - bh, x + bw - 1, bottom], fill=c)
            d.line([(x, bottom - bh), (x, bottom)], fill=tuple(int(v * 0.7) for v in c))
            if bh > 12 and rng.random() < 0.7:
                d.rectangle([x, bottom - 5, x + bw - 2, bottom - 3], fill=(225, 222, 210))
            if rng.random() < 0.3:
                d.line([(x + 1, bottom - bh + 3), (x + bw - 2, bottom - bh + 3)], fill=(200, 180, 90))
            x += bw
        d.rectangle([0, bottom + 1, w, bottom + 3], fill=(140, 144, 146))   # 鐵製層板
    d.rectangle([0, 0, 1, h], fill=(140, 144, 146))
    d.rectangle([w - 2, 0, w, h], fill=(140, 144, 146))
    return _noise(img, 5, rng)


def window():
    """白天的窗：從室內看出去，外面亮到有點過曝（跟影片裡一樣），只看得到模糊的樹和遠處的系館。
    先畫好再整張模糊，最後才畫清楚的窗框。"""
    from PIL import ImageFilter
    rng = random.Random(7)
    w, h = 256, 384
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(214 + 30 * t), int(228 + 20 * t), int(242 + 10 * t)))
    for _ in range(3):   # 遠處的系館，淡淡的
        x0 = rng.randint(-20, w - 40)
        top = rng.randint(170, 220)
        d.rectangle([x0, top, x0 + rng.randint(50, 110), 300], fill=(212, 210, 204))
        for yy in range(top + 8, 296, 14):
            d.line([(x0 + 4, yy), (x0 + 100, yy)], fill=(186, 196, 206), width=3)
    for _ in range(16):  # 成功湖邊的樹：深淺不一的綠，一團一團
        cx, cy = rng.randint(-20, w + 20), rng.randint(250, 330)
        r = rng.randint(30, 60)
        g = rng.randint(0, 40)
        d.ellipse([cx - r, cy - r, cx + r, cy + r * 2], fill=(110 + g, 150 + g, 104 + g // 2))
    d.rectangle([0, 330, w, h], fill=(150, 158, 140))
    img = img.filter(ImageFilter.GaussianBlur(5))
    d = ImageDraw.Draw(img)
    frame = (168, 170, 174)
    d.rectangle([0, 0, w - 1, h - 1], outline=frame, width=6)
    d.rectangle([w // 2 - 3, 0, w // 2 + 3, h], fill=frame)
    d.rectangle([0, h // 2 - 3, w, h // 2 + 3], fill=frame)
    return img


def light_panel():
    img = Image.new("RGB", (32, 32), (250, 250, 240))
    d = ImageDraw.Draw(img)
    for i in range(0, 32, 4):
        d.line([(i, 0), (i, 31)], fill=(220, 222, 214))
        d.line([(0, i), (31, i)], fill=(220, 222, 214))
    d.rectangle([0, 0, 31, 31], outline=(150, 150, 145), width=2)
    return img


def glow():
    """地上的光暈：中間亮、往外透明。"""
    size = 64
    img = Image.new("RGBA", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            dd = math.hypot(x - size / 2, y - size / 2) / (size / 2)
            a = max(0.0, 1 - dd) ** 2
            px[x, y] = (255, 255, 255, int(255 * a))
    return img


def _font(path, size):
    if path:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def sign(lines, font_path, w=256, h=80, bg=(28, 58, 52), fg=(235, 235, 225), sizes=None):
    """指示牌：第一行中文大字，第二行英文小字。"""
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    sizes = sizes or [int(h * 0.42), int(h * 0.2)]
    y = h * 0.1
    for line, size in zip(lines, sizes):
        f = _font(font_path, size)
        tw = d.textlength(line, font=f)
        d.text(((w - tw) / 2, y), line, font=f, fill=fg)
        y += size * 1.25
    d.rectangle([0, 0, w - 1, h - 1], outline=(200, 200, 190), width=2)
    return img


def end_card(code, call, font_path, blue=(40, 110, 190)):
    """6F 書架側面頂端的藍框牌（影片 663731…_005）：上面白色大字架號，下面藍框夾著兩張白色紙卡，印起訖索書號。"""
    w, h = 240, 150
    img = Image.new("RGB", (w, h), blue)
    d = ImageDraw.Draw(img)
    f = _font(font_path, 40)
    tw = d.textlength(code, font=f)
    d.text(((w - tw) / 2, 2), code, font=f, fill=(250, 252, 255))
    fs = _font(font_path, 13)
    rng = random.Random(hash(code) & 0xffff)
    for k in range(2):
        x0 = 10 + k * 115
        d.rectangle([x0, 56, x0 + 105, h - 10], fill=(250, 250, 246))
        d.rectangle([x0, 56, x0 + 105, 64], fill=(236, 236, 230))
        lines = [call, f"{rng.randint(100, 999)}.{rng.randint(1, 99)}", f"{chr(65 + rng.randint(0, 25))}{rng.randint(10, 99)}"]
        for i, t in enumerate(lines):
            d.text((x0 + 8, 68 + i * 18), t, font=fs, fill=(40, 40, 44))
    return img


def poster_missing(font_path):
    """尋人啟事（你自己貼的）：室友的照片，臉上被畫了鬼臉。"""
    rng = random.Random(9)
    w, h = 120, 170
    img = Image.new("RGB", (w, h), (246, 240, 214))
    d = ImageDraw.Draw(img)
    d.text((22, 6), "通 緝", font=_font(font_path, 30), fill=(190, 40, 30))
    d.rectangle([25, 44, 95, 114], fill=(170, 200, 220))
    d.ellipse([45, 52, 75, 82], fill=(235, 200, 170))
    d.rectangle([38, 82, 82, 114], fill=(60, 90, 140))
    for x in (53, 64):   # 被畫上去的眼鏡
        d.ellipse([x - 4, 62, x + 4, 70], outline=(20, 20, 20), width=2)
    d.arc([52, 70, 68, 78], 0, 180, fill=(20, 20, 20), width=2)
    f = _font(font_path, 11)
    for i, t in enumerate(["罪名：偷卷", "自稱「完全沒讀書」", "抓到請就地痛扁"]):
        d.text((8, 120 + i * 15), t, font=f, fill=(40, 40, 40))
    return _noise(img, 4, rng)


def poster_notice(font_path):
    rng = random.Random(10)
    w, h = 120, 160
    img = Image.new("RGB", (w, h), (222, 226, 236))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 28], fill=(90, 40, 120))
    d.text((10, 4), "清華大學圖書館", font=_font(font_path, 16), fill=(255, 255, 255))
    f = _font(font_path, 12)
    for i, t in enumerate(["期中考週", "館藏區 22:00 閉館", "館內請勿奔跑", "請保持安靜", "", "※ 本館不提供", "  任何考古題"]):
        d.text((8, 36 + i * 17), t, font=f, fill=(30, 30, 40))
    return _noise(img, 4, rng)


LIB_POSTERS = [
    ((36, 72, 128), "期末考週", ["閱覽區延長開放至 22:00", "請保持安靜", "總圖 1F 服務台"], "moon"),
    ((196, 70, 52), "講座｜論文怎麼找", ["資料庫檢索實作", "12/14（三）14:00", "2F 電腦共學區"], "dots"),
    ((48, 128, 96), "清華書房", ["本月推薦閱讀", "《人類大歷史》", "《原子習慣》"], "books"),
    ((230, 170, 40), "請將手機調為靜音", ["Please silence", "your phone"], "phone"),
    ((90, 64, 140), "影展 · 小舞台", ["週五夜晚 19:00", "3F 視聽區", "免費入場"], "film"),
    ((30, 30, 34), "借書證遺失？", ["請洽 1F 讀者諮詢", "失物招領"], "card"),
    ((214, 96, 140), "閱讀馬拉松", ["讀滿 10 本", "兌換清華紀念品"], "dots"),
    ((62, 140, 170), "研究小間 開放預約", ["線上預約系統", "每次限 3 小時"], "door"),
]


def library_poster(font_path, i):
    """牆上的海報：館方公告、講座、推薦書（使用者 12/9：整面白牆什麼都沒有）。"""
    bg, title, lines, art = LIB_POSTERS[i % len(LIB_POSTERS)]
    rng = random.Random(50 + i)
    w, h = 300, 420
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    light = tuple(min(255, c + 70) for c in bg)
    dark = tuple(max(0, c - 40) for c in bg)
    if art == "moon":
        d.ellipse([150, 40, 270, 160], fill=(250, 230, 160)); d.ellipse([125, 30, 245, 150], fill=bg)
    elif art == "dots":
        for _ in range(26):
            x, y, r = rng.randint(0, w), rng.randint(0, 200), rng.randint(6, 26)
            d.ellipse([x - r, y - r, x + r, y + r], fill=light)
    elif art == "books":
        x = 40
        for k in range(7):
            bw = rng.randint(18, 30)
            d.rectangle([x, 190 - rng.randint(70, 130), x + bw, 190], fill=rng.choice([light, dark, (240, 230, 200)]))
            x += bw + 4
    elif art == "phone":
        d.rounded_rectangle([110, 40, 190, 180], 14, fill=(30, 30, 34)); d.rectangle([120, 56, 180, 160], fill=(120, 190, 230))
        d.line([(90, 30), (210, 190)], fill=(200, 40, 40), width=10)
    elif art == "film":
        d.rectangle([30, 60, 270, 170], fill=dark)
        for x in range(36, 270, 22):
            d.rectangle([x, 66, x + 10, 76], fill=light); d.rectangle([x, 154, x + 10, 164], fill=light)
    elif art == "card":
        d.rounded_rectangle([60, 50, 240, 170], 12, fill=(240, 240, 235)); d.rectangle([76, 70, 136, 140], fill=(150, 170, 190))
        for y in (78, 100, 122):
            d.rectangle([150, y, 225, y + 8], fill=(160, 160, 165))
    elif art == "door":
        d.rectangle([100, 40, 200, 190], fill=dark); d.ellipse([180, 110, 190, 120], fill=(250, 220, 120))
    d.text((24, 214), title, font=_font(font_path, 38 if len(title) <= 6 else 30), fill=(255, 255, 255))
    f = _font(font_path, 20)
    for k, t in enumerate(lines):
        d.text((26, 280 + k * 32), t, font=f, fill=(240, 240, 240))
    d.rectangle([0, h - 30, w, h], fill=dark)
    d.text((24, h - 26), "國立清華大學圖書館", font=_font(font_path, 16), fill=(230, 230, 230))
    return _noise(img, 3, rng)


def hose_label(font_path):
    img = Image.new("RGB", (160, 48), (196, 32, 30))
    d = ImageDraw.Draw(img)
    d.text((22, 6), "消防栓", font=_font(font_path, 32), fill=(255, 255, 255))
    return img


def note_paper():
    rng = random.Random(11)
    img = Image.new("RGB", (32, 40), (236, 228, 200))
    d = ImageDraw.Draw(img)
    for y in range(6, 38, 4):
        d.line([(3, y), (rng.randint(14, 29), y)], fill=(60, 60, 90))
    return img


def screen():
    img = Image.new("RGB", (32, 24), (20, 40, 60))
    d = ImageDraw.Draw(img)
    d.rectangle([2, 2, 29, 5], fill=(60, 110, 160))
    for y in range(8, 22, 3):
        d.line([(3, y), (24, y)], fill=(90, 140, 180))
    return img


def whiteboard(digit, font_path):
    """討論室的白板：期中考範圍、亂畫的公式，角落圈著一個數字。"""
    rng = random.Random(12)
    w, h = 300, 190
    img = Image.new("RGB", (w, h), (232, 234, 230))
    d = ImageDraw.Draw(img)
    for _ in range(6):   # 沒擦乾淨的痕跡
        x, y = rng.randrange(w), rng.randrange(h)
        d.ellipse([x, y, x + rng.randint(30, 80), y + rng.randint(8, 20)], fill=(215, 218, 214))
    f = _font(font_path, 16)
    blue, red = (30, 50, 140), (170, 30, 30)
    for i, t in enumerate(["期中考範圍 Ch.1 – Ch.7", "∫ x² dx = x³/3 + C", "BFS → queue", "DP 記得 base case"]):
        d.text((14, 12 + i * 26), t, font=f, fill=blue)
    d.text((14, 130), "別回頭。", font=_font(font_path, 22), fill=red)
    d.ellipse([200, 95, 280, 175], outline=red, width=4)
    d.text((222, 100), str(digit), font=_font(font_path, 56), fill=red)
    d.rectangle([0, 0, w - 1, h - 1], outline=(150, 150, 150), width=4)
    return img


# ---------- 1F 實景：照總圖 1F 的照片做的 ----------
def tile():
    """1F 大廳的深灰色長條地磚，交錯排列，偶爾一條不鏽鋼收邊條。"""
    rng = random.Random(13)
    w, h = 64, 64
    img = Image.new("RGB", (w, h), (64, 64, 66))
    d = ImageDraw.Draw(img)
    for row in range(4):
        y0 = row * 16
        off = 0 if row % 2 == 0 else 16
        for k in range(-1, 3):
            x0 = off + k * 32
            g = rng.randint(70, 86)
            d.rectangle([x0 + 1, y0 + 1, x0 + 31, y0 + 15], fill=(g, g, g + 2))
    d.line([(0, 63), (63, 63)], fill=(150, 152, 156))   # 收邊條
    return _noise(img, 3, rng)


def white_wall():
    """1F 的白牆：乾淨的白色，下面一條深灰踢腳板。"""
    rng = random.Random(14)
    img = Image.new("RGB", (64, 96), (236, 236, 234))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 92, 64, 96], fill=(80, 80, 82))
    return _noise(img, 2, rng)


def plaster():
    """白色平頂天花板，一格一盞圓形嵌燈：細細的銀色外框、整片發亮的燈面。"""
    img = Image.new("RGB", (64, 64), (240, 240, 242))
    d = ImageDraw.Draw(img)
    d.ellipse([25, 25, 38, 38], fill=(190, 192, 198))
    d.ellipse([26, 26, 37, 37], fill=(255, 255, 252))
    return img


def planks():
    """聯合櫃臺上方的木條天花板。"""
    rng = random.Random(15)
    img = Image.new("RGB", (64, 64), (190, 170, 140))
    d = ImageDraw.Draw(img)
    for x in range(0, 64, 8):
        c = rng.randint(170, 205)
        d.rectangle([x, 0, x + 6, 63], fill=(c, c - 22, c - 55))
        d.line([(x + 7, 0), (x + 7, 63)], fill=(110, 95, 75))
    return _noise(img, 6, rng)


def cubbies(seed):
    """自助取書櫃：白色的格子櫃，每格放著幾本預約書，右下角一個紅色感應燈。"""
    rng = random.Random(200 + seed)
    w, h = 64, 96
    img = Image.new("RGB", (w, h), (240, 240, 240))
    d = ImageDraw.Draw(img)
    cw, ch = 16, 16
    for gy in range(0, h, ch):
        for gx in range(0, w, cw):
            d.rectangle([gx + 1, gy + 1, gx + cw - 2, gy + ch - 2], fill=(205, 205, 208))
            x = gx + 3
            for _ in range(rng.randint(0, 4)):
                bw = rng.randint(2, 3)
                bh = rng.randint(7, 12)
                d.rectangle([x, gy + ch - 3 - bh, x + bw - 1, gy + ch - 3], fill=rng.choice(BOOK_COLORS))
                x += bw
            d.point((gx + cw - 4, gy + ch - 4), fill=(210, 40, 40))
        d.line([(0, gy), (w, gy)], fill=(250, 250, 250))
    return _noise(img, 3, rng)


def covers(seed):
    """知識集的木色展示板：上面一條主題展標題，下面三排三列的書封面。"""
    rng = random.Random(300 + seed)
    w, h = 64, 128
    img = Image.new("RGB", (w, h), (214, 190, 150))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 20], fill=(245, 245, 245))
    for i, c in enumerate([(230, 60, 60), (60, 120, 220), (90, 180, 80), (240, 180, 40)]):
        d.rectangle([3 + i * 5, 4, 6 + i * 5, 16], fill=c)
    d.rectangle([26, 7, 58, 12], fill=(70, 120, 190))
    for row in range(3):
        y = 30 + row * 30
        d.line([(2, y + 24), (w - 2, y + 24)], fill=(170, 170, 170))
        for col in range(3):
            x = 6 + col * 20
            c = tuple(rng.randint(40, 230) for _ in range(3))
            d.rectangle([x, y, x + 12, y + 17], fill=c)
            d.rectangle([x + 2, y + 3, x + 10, y + 6], fill=(250, 250, 250))
    return _noise(img, 3, rng)


def grid(back=(52, 52, 55), bars=(118, 118, 122)):
    """鋁格柵天花板：一格一格的方框，透出上面的管線層。1F 是深色的，3F 書架區是白色的。"""
    img = Image.new("RGB", (32, 32), back)
    d = ImageDraw.Draw(img)
    for i in range(0, 32, 4):
        d.line([(i, 0), (i, 31)], fill=bars)
        d.line([(0, i), (31, i)], fill=bars)
    return img


def stripes(base=(128, 130, 134), band=(78, 80, 86), seed=16):
    """條紋地毯：底色上一條條細條紋，偶爾一條比較寬的帶。2F 是淺灰配深灰，3F 深咖啡配淺色，4F 灰褐配深咖啡。"""
    rng = random.Random(seed)
    img = Image.new("RGB", (64, 64), base)
    d = ImageDraw.Draw(img)
    for y in range(0, 64, 4):
        k = rng.randint(-24, -8)
        d.line([(0, y), (63, y)], fill=tuple(max(0, v + k) for v in base))
    d.rectangle([0, 40, 63, 45], fill=band)
    return _noise(img, 4, rng)


def bands(seed=31):
    """3F 的地毯：一公尺寬的深炭灰和淺灰帶子交錯，帶子裡有細細的毛紋。"""
    rng = random.Random(seed)
    img = Image.new("RGB", (64, 64))
    d = ImageDraw.Draw(img)
    for y in range(64):
        base = (70, 70, 72) if y < 32 else (182, 180, 176)
        k = rng.randint(-14, 10)
        d.line([(0, y), (63, y)], fill=tuple(max(0, min(255, v + k)) for v in base))
    for _ in range(90):      # 一小段一小段的毛紋
        x, y = rng.randrange(64), rng.randrange(64)
        c = (95, 95, 98) if y < 32 else (205, 203, 198)
        d.line([(x, y), (min(63, x + rng.randint(3, 10)), y)], fill=c)
    return _noise(img, 4, rng)


def dvds(seed):
    """3F 媒體區的白色架子：五層擺滿 DVD 盒，大多是酒紅、粉色、黑色、白色。"""
    rng = random.Random(500 + seed)
    w, h = 128, 128
    img = Image.new("RGB", (w, h), (232, 232, 230))
    d = ImageDraw.Draw(img)
    cols = [(120, 40, 50), (196, 140, 150), (226, 196, 200), (30, 30, 34), (236, 236, 232), (90, 60, 110), (60, 90, 140)]
    shelf_h = h // 5
    for s in range(5):
        top, bottom = s * shelf_h + 4, (s + 1) * shelf_h - 3
        x = 2
        while x < w - 3:
            if rng.random() < 0.05:
                x += 6
                continue
            c = rng.choice(cols)
            d.rectangle([x, top + 2, x + 1, bottom], fill=c)
            d.point((x, top + 4), fill=(250, 250, 250))
            x += 2
        d.rectangle([0, bottom + 1, w, bottom + 3], fill=(250, 250, 248))   # 白色層板
    d.rectangle([0, 0, 2, h], fill=(250, 250, 248))
    return _noise(img, 3, rng)


def wood_slats():
    """3F 走道旁的淺色木條牆：一條條直的木條，縫是深色的。"""
    rng = random.Random(41)
    img = Image.new("RGB", (64, 64), (90, 62, 38))
    d = ImageDraw.Draw(img)
    for x in range(0, 64, 6):
        c = rng.randint(190, 214)
        d.rectangle([x, 0, x + 4, 63], fill=(c, c * 72 // 100, c * 46 // 100))
        d.line([(x + 1, 0), (x + 1, 63)], fill=(c + 20, (c + 20) * 72 // 100, (c + 20) * 46 // 100))
    return _noise(img, 6, rng)


def timeline(seed, font_path=None):
    """1F 知識集的弧形展牆（影片 0805_028～_036）：米白底，一段一段大大的年份（黃、灰），
    下面幾行小字、一兩張彩色照片、淡黃色的重點框。直式，配合一片牆大約 1.3 m 寬、2 m 高。"""
    import numpy as np
    rng = random.Random(700 + seed)
    w, h = 320, 480
    img = Image.new("RGB", (w, h), (250, 248, 240))
    d = ImageDraw.Draw(img)
    year = 1956 + seed * 11          # 清華在台建校 1956，年份不要超過現在
    y = 18
    while y < h - 60:
        year = min(2025, year + rng.randint(1, 4))
        col = rng.choice([(150, 150, 154), (150, 150, 154), (196, 170, 70)])     # 影片裡年份是小小的灰字，偶爾黃色
        if font_path:
            d.text((18, y), str(year), font=_font(font_path, 24), fill=col)
        else:
            d.rectangle([18, y + 8, 110, y + 40], fill=col)
        y += 32
        n = rng.randint(4, 8)
        for k in range(n):                                          # 小字
            d.line([(18, y + k * 8), (18 + rng.randint(160, 285), y + k * 8)], fill=(130, 130, 134), width=2)
        y += n * 8 + 10
        r = rng.random()
        if r < 0.4 and y < h - 140:                                  # 彩色照片
            pw, ph = rng.randint(120, 200), rng.randint(70, 100)
            x0 = rng.choice([18, w - 18 - pw])
            tint = np.array(rng.choice([(120, 100, 90), (80, 100, 130), (150, 130, 100), (60, 60, 70)]), np.float32)
            nz = _fnoise(rng, pw, ph, ((60, 0.6), (180, 0.4)))
            ph_img = (tint[None, None, :] * (0.8 + nz[..., None] * 0.4)).clip(0, 255).astype("uint8")
            img.paste(Image.fromarray(ph_img), (x0, y))
            y += ph + 16
        elif r < 0.65 and y < h - 100:                               # 淡黃色重點框
            bh = rng.randint(50, 80)
            d.rectangle([14, y, w - 14, y + bh], fill=(250, 238, 170))
            for k in range(bh // 12):
                d.line([(24, y + 10 + k * 11), (24 + rng.randint(120, 250), y + 10 + k * 11)], fill=(120, 110, 80), width=2)
            y += bh + 16
    d.line([(6, 10), (6, h - 10)], fill=(150, 120, 180), width=3)    # 左邊一條細紫線
    return img

def marble(seed=0, w=512, h=512):
    """2F 校史區那道會發光的白色弧牆：白色大理石（影片 7_003～7_008）。淡淡的雲狀灰影，
    加上幾條斜斜、會分岔的細灰紋（用隨機走的折線畫，再稍微糊一點）。"""
    import numpy as np
    from PIL import ImageFilter
    rng = random.Random(1300 + seed)
    cloud = _fnoise(rng, w, h, ((8, 0.6), (24, 0.4)))
    base = (244 - cloud * 14).clip(0, 255)
    layer = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(layer)

    def vein(x, y, ang, length, width, alpha, depth):
        pts = [(x, y)]
        for _ in range(length):
            ang += rng.gauss(0, 0.22)
            x += math.cos(ang) * 6
            y += math.sin(ang) * 6
            pts.append((x, y))
            if depth < 2 and rng.random() < 0.04:       # 分岔
                vein(x, y, ang + rng.choice([-1, 1]) * rng.uniform(0.5, 1.0), length // 3, max(1, width - 1), alpha * 0.7, depth + 1)
        for dx in (-w, 0, w):                           # 左右接得起來
            d.line([(px + dx, py) for px, py in pts], fill=int(alpha), width=width)

    for _ in range(7):
        vein(rng.uniform(-w * 0.3, w), rng.uniform(-h * 0.2, h * 0.4), rng.uniform(0.6, 1.1), rng.randint(60, 120),
             rng.choice([1, 1, 2, 3]), rng.uniform(60, 150), 0)
    for _ in range(18):                                 # 很淡的細紋
        vein(rng.uniform(0, w), rng.uniform(0, h), rng.uniform(0.3, 1.3), rng.randint(10, 40), 1, rng.uniform(25, 60), 2)
    v = np.asarray(layer.filter(ImageFilter.GaussianBlur(1.1)), np.float32) / 255
    g = base - v * 95
    img = np.stack([g, g + 1, g + 3], -1).clip(0, 255).astype("uint8")
    return Image.fromarray(img)

def leaf():
    """地上貼的淡藍綠色葉子貼紙（透明背景）。"""
    w, h = 128, 64
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([4, 8, w - 4, h - 8], fill=(170, 220, 215, 200))
    d.line([(8, h // 2), (w - 8, h // 2)], fill=(235, 250, 248, 220), width=2)
    for x in range(24, w - 20, 16):
        d.line([(x, h // 2), (x + 10, 14)], fill=(235, 250, 248, 200))
        d.line([(x, h // 2), (x + 10, h - 14)], fill=(235, 250, 248, 200))
    return img


def books_light(seed):
    """6F 西文書：白色書架，書背大多是白、米、淺藍、淺灰，高高低低，偶爾一本深色的。"""
    rng = random.Random(900 + seed)
    w, h = 128, 128
    img = Image.new("RGB", (w, h), (226, 228, 230))
    d = ImageDraw.Draw(img)
    cols = [(240, 238, 230), (228, 220, 200), (180, 200, 220), (200, 204, 210), (150, 170, 196),
            (236, 236, 240), (120, 140, 170), (60, 70, 96), (150, 60, 60), (210, 190, 150)]
    weights = [6, 5, 4, 4, 3, 5, 2, 1, 1, 2]
    shelf_h = h // 6
    for s in range(6):
        bottom = (s + 1) * shelf_h - 3
        x = 2
        while x < w - 3:
            bw = rng.randint(2, 5)
            if rng.random() < 0.08:
                x += bw + 3
                continue
            bh = rng.randint(int(shelf_h * 0.5), shelf_h - 5)
            c = rng.choices(cols, weights)[0]
            c = tuple(max(0, min(255, v + rng.randint(-12, 12))) for v in c)
            d.rectangle([x, bottom - bh, x + bw - 1, bottom], fill=c)
            d.line([(x, bottom - bh), (x, bottom)], fill=tuple(int(v * 0.8) for v in c))
            if bh > 10 and rng.random() < 0.6:
                d.rectangle([x, bottom - 5, x + bw - 2, bottom - 3], fill=(250, 250, 250))
            x += bw
        d.rectangle([0, bottom + 1, w, bottom + 3], fill=(248, 248, 248))   # 白色層板
    d.rectangle([0, 0, 2, h], fill=(248, 248, 248))
    return _noise(img, 3, rng)


def photo(seed):
    """6F 藝想空間 II 的攝影展：模糊背景前一朵花或一片葉子的特寫。"""
    rng = random.Random(seed * 17 + 3)
    w, h = 64, 48
    bg = rng.choice([(40, 70, 40), (110, 140, 60), (30, 30, 36), (170, 120, 150), (60, 90, 110)])
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    for _ in range(14):     # 模糊的背景光斑
        x, y, r = rng.randrange(w), rng.randrange(h), rng.randint(4, 12)
        c = tuple(max(0, min(255, v + rng.randint(-30, 40))) for v in bg)
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
    fg = rng.choice([(220, 80, 140), (240, 200, 60), (120, 190, 70), (200, 60, 50), (180, 140, 220)])
    cx, cy = rng.randint(20, 44), rng.randint(14, 34)
    for k in range(6):      # 花瓣
        a = k * math.pi / 3 + rng.random() * 0.3
        px, py = cx + math.cos(a) * 7, cy + math.sin(a) * 7
        d.ellipse([px - 6, py - 4, px + 6, py + 4], fill=fg)
    d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=(250, 230, 120))
    return _noise(img, 6, rng)


def ink(word, font_path):
    """白底上幾道紫色水墨筆刷，中間直排一個大大的書法詞。"""
    rng = random.Random(len(word) * 7 + ord(word[0]))
    w, h = 160, 240
    img = Image.new("RGB", (w, h), (248, 248, 250))
    d = ImageDraw.Draw(img)
    for _ in range(26):       # 淡紫色的暈染
        x, y, r = rng.randrange(w), rng.randrange(h // 2, h), rng.randint(6, 26)
        c = rng.choice([(150, 120, 190), (190, 170, 220), (110, 80, 160), (220, 210, 236)])
        d.ellipse([x - r, y - r // 2, x + r, y + r // 2], fill=c)
    f = _font(font_path, 64)
    for i, ch in enumerate(word):
        d.text((w // 2 - 32, 18 + i * 74), ch, font=f, fill=(34, 30, 44))
    return img


def slats():
    """4F 的深色木條天花板：一條條深咖啡木條，縫裡看得到上面黑黑的管線。"""
    rng = random.Random(17)
    img = Image.new("RGB", (64, 64), (28, 26, 26))
    d = ImageDraw.Draw(img)
    for x in range(0, 64, 8):
        c = rng.randint(92, 118)
        d.rectangle([x, 0, x + 5, 63], fill=(c, c * 6 // 10, c * 4 // 10))
        d.line([(x + 1, 0), (x + 1, 63)], fill=(c + 25, (c + 25) * 6 // 10, (c + 25) * 4 // 10))
    return _noise(img, 5, rng)


def nthu_letters(font_path):
    """4F 清華書房的玻璃牆：銀色格子書架做成的 N T H U 四個大字，背景透明。"""
    w, h = 512, 160
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for x in range(0, w, 64):     # 書架的直隔板
        d.rectangle([x, 0, x + 3, h], fill=(205, 208, 212, 255))
    for y in (6, 52, 98, 150):    # 層板
        d.rectangle([0, y, w, y + 3], fill=(205, 208, 212, 255))
    f = _font(font_path, 150)
    for i, ch in enumerate("NTHU"):
        tw = d.textlength(ch, font=f)
        d.text((i * 128 + (128 - tw) / 2, -18), ch, font=f, fill=(225, 232, 234, 235))
    return img


def magazines(seed):
    """期刊牆：淺木色的斜板，每格立著一本彩色雜誌，下面一條木頭隔板。"""
    rng = random.Random(400 + seed)
    w, h = 64, 96
    img = Image.new("RGB", (w, h), (200, 168, 120))
    d = ImageDraw.Draw(img)
    for row in range(4):
        y = 4 + row * 23
        d.rectangle([0, y + 19, w, y + 22], fill=(150, 118, 80))
        for col in range(3):
            x = 3 + col * 21
            if rng.random() < 0.85:
                c = tuple(rng.randint(40, 235) for _ in range(3))
                d.rectangle([x, y, x + 15, y + 18], fill=c)
                d.rectangle([x + 2, y + 2, x + 13, y + 5], fill=(250, 250, 250))
                d.rectangle([x + 3, y + 8, x + 12, y + 15], fill=tuple(max(0, v - 50) for v in c))
    return _noise(img, 4, rng)


def mag_covers(seed, n=4):
    """2F 期刊牆最上層斜板上立著的雜誌封面（影片 5_012～5_027）：白底或照片底、上面一條刊名、中間一張圖、幾行標題。"""
    import numpy as np
    rng = random.Random(1500 + seed)
    cw, ch = 64, 88
    gap = 10
    img = Image.new("RGB", (n * (cw + gap), ch + 6), (232, 234, 234))
    d = ImageDraw.Draw(img)
    for k in range(n):
        x = gap // 2 + k * (cw + gap)
        if rng.random() < 0.12:
            continue                                    # 空著一格
        photo = rng.random() < 0.55
        muted = [(150, 120, 100), (90, 110, 130), (170, 160, 140), (60, 70, 80), (200, 180, 150), (120, 140, 110), (180, 90, 80)]
        base = rng.choice(muted) if photo else (rng.randint(236, 250),) * 3
        d.rectangle([x, 4, x + cw, 4 + ch], fill=base)
        if photo:                                       # 整張照片：用雜訊畫一張有明暗的圖
            nz = _fnoise(rng, cw, ch, ((40, 0.6), (120, 0.4)))
            tint = np.array(base, np.float32)
            ph = (tint[None, None, :] * (0.7 + nz[..., None] * 0.6)).clip(0, 255).astype("uint8")
            img.paste(Image.fromarray(ph), (x, 4))
        else:
            c = tuple(rng.randint(40, 200) for _ in range(3))
            d.rectangle([x + 6, 30, x + cw - 6, 66], fill=c)
        tc = (250, 250, 250) if photo and sum(base) < 400 else rng.choice([(200, 30, 40), (20, 20, 24), (30, 70, 150)])
        d.rectangle([x + 5, 9, x + cw - 5, 21], fill=tc)              # 刊名
        for j in range(rng.randint(2, 4)):
            d.line([(x + 6, 72 + j * 4), (x + 6 + rng.randint(20, 48), 72 + j * 4)], fill=(60, 60, 64) if not photo else (240, 240, 240))
    return img


def mag_stacks(seed):
    """期刊牆下面幾層：一疊疊平放的過期期刊，側面看是一條條白色、淡色的細線，偶爾一本鮮豔的。"""
    rng = random.Random(1600 + seed)
    w, h = 256, 40
    img = Image.new("RGB", (w, h), (214, 216, 216))
    d = ImageDraw.Draw(img)
    x = 2
    while x < w - 10:
        sw = rng.randint(30, 60)
        top = rng.randint(4, 22)
        y = h - 1
        while y > top:
            t = rng.randint(1, 3)
            c = rng.choice([(246, 246, 244), (236, 236, 230), (250, 248, 240), (220, 222, 226)]) if rng.random() < 0.94 else \
                tuple(rng.randint(120, 210) for _ in range(3))
            d.rectangle([x, y - t, x + sw + rng.randint(-2, 2), y], fill=c)
            y -= t + 1
        x += sw + rng.randint(6, 14)
    return img


def blind():
    """窗邊的捲簾：半透明的米白色，一條條細橫紋。"""
    img = Image.new("RGB", (32, 32), (226, 222, 210))
    d = ImageDraw.Draw(img)
    for y in range(0, 32, 3):
        d.line([(0, y), (31, y)], fill=(208, 204, 192))
    return img


def painting(seed):
    """藝想空間的畫：幾塊色塊和線條的抽象畫，每幅不一樣。"""
    rng = random.Random(seed * 31 + 7)
    palette = [(214, 92, 64), (236, 196, 90), (60, 96, 150), (90, 150, 130), (40, 40, 48), (232, 228, 216), (170, 120, 160)]
    img = Image.new("RGB", (64, 48), rng.choice([(238, 234, 222), (222, 214, 196), (34, 38, 52)]))
    d = ImageDraw.Draw(img)
    for _ in range(rng.randint(3, 6)):
        x, y = rng.randint(-10, 54), rng.randint(-10, 38)
        w, h = rng.randint(10, 34), rng.randint(8, 26)
        c = rng.choice(palette)
        (d.ellipse if rng.random() < 0.4 else d.rectangle)([x, y, x + w, y + h], fill=c)
    for _ in range(rng.randint(1, 3)):
        d.line([(rng.randint(0, 63), rng.randint(0, 47)), (rng.randint(0, 63), rng.randint(0, 47))],
               fill=rng.choice(palette), width=rng.randint(1, 3))
    return _noise(img, 3, rng)


def books_hd(seed, light=True, rows=6, palette=None):
    """高解析度的書架正面（512×512）：每本書有圓弧的明暗、索書號貼紙、書名色帶，
    書後面和上一層層板下面有陰影，偶爾一個白色拱形書擋（照 6F 影片）。先畫兩倍大再縮小，邊緣才平滑。"""
    rng = random.Random(2000 + seed + (0 if light else 500))
    S = 1024
    if light:
        cols = [(238, 236, 228), (226, 218, 198), (176, 196, 218), (198, 202, 208), (146, 166, 194), (236, 236, 240),
                (116, 136, 168), (56, 66, 92), (150, 62, 60), (208, 188, 148), (90, 110, 80),
                (222, 192, 76), (200, 140, 158), (70, 128, 130), (206, 118, 62), (34, 34, 38), (110, 70, 110)]
        weights = [7, 5, 4, 4, 3, 5, 2, 2, 1.5, 2, 1, 1.2, 0.8, 1, 0.8, 1.2, 0.6]   # 影片裡顏色比想像中雜
        back = (214, 214, 212)
    else:
        cols = list(BOOK_COLORS)
        weights = [1] * len(cols)
        back = (40, 38, 36)
    if palette:          # 例如 2F 學位論文：清一色米黃色精裝
        cols, weights = palette
    img = Image.new("RGB", (S, S), back)
    d = ImageDraw.Draw(img)
    rh = S / rows
    for s in range(rows):
        top, bottom = int(s * rh), int((s + 1) * rh - 0.012 * S)
        for y in range(top, bottom):            # 書後面的背板：越上面越暗（上一層層板的影子）
            k = 0.62 + 0.38 * (y - top) / max(1, bottom - top)
            d.line([(0, y), (S, y)], fill=tuple(int(v * k) for v in back))
        x = 4 + rng.randint(0, 20)
        while x < S - 8:
            r = rng.random()
            if r < 0.015:                      # 空位
                x += rng.randint(16, 40)
                continue
            if r < 0.035 and light:             # 白色拱形書擋
                bw = 30
                d.rectangle([x, bottom - rh * 0.62, x + bw, bottom], fill=(242, 242, 240))
                d.rectangle([x + 2, bottom - rh * 0.62, x + 4, bottom], fill=(205, 205, 205))
                ax0, ax1 = x + 8, x + bw - 8
                d.rectangle([ax0, bottom - rh * 0.3, ax1, bottom - 2], fill=(150, 150, 152))
                d.ellipse([ax0, bottom - rh * 0.38, ax1, bottom - rh * 0.22], fill=(150, 150, 152))
                x += bw + 2
                continue
            if r < 0.06 and x > 60:              # 斜斜靠在旁邊的書上（影片裡書沒排滿的地方）
                bw, bh = rng.randint(16, 26), int(rh * rng.uniform(0.6, 0.8))
                c = rng.choices(cols, weights)[0]
                lean = int(bh * rng.uniform(0.25, 0.45))
                d.polygon([(x, bottom), (x + bw, bottom), (x + bw + lean, bottom - bh), (x + lean, bottom - bh)],
                          fill=tuple(int(v * 0.92) for v in c), outline=tuple(int(v * 0.6) for v in c))
                x += bw + lean + rng.randint(4, 30)
                continue
            kind = rng.random()                   # 書的厚薄：薄平裝、一般、厚精裝
            bw = rng.randint(8, 14) if kind < 0.25 else rng.randint(14, 30) if kind < 0.85 else rng.randint(30, 48)
            bh = int(rh * (rng.uniform(0.45, 0.62) if rng.random() < 0.15 else rng.uniform(0.6, 0.92)))
            c = rng.choices(cols, weights)[0]
            j = rng.randint(-16, 16)
            c = tuple(max(0, min(255, v + j)) for v in c)
            y0 = bottom - bh
            for i in range(bw):                 # 書背是圓的：兩邊暗、中間亮
                t = i / max(1, bw - 1)
                k = 0.72 + 0.36 * math.sin(math.pi * t) ** 0.6
                d.line([(x + i, y0), (x + i, bottom)], fill=tuple(min(255, int(v * k)) for v in c))
            d.line([(x, y0), (x + bw - 1, y0)], fill=tuple(int(v * 0.6) for v in c))
            if rng.random() < 0.55:             # 書名色帶 + 細細的字
                band = rng.choice([(30, 30, 34), (240, 236, 220), (170, 140, 60), (120, 30, 30)])
                by = y0 + int(bh * rng.uniform(0.08, 0.2))
                d.rectangle([x + 2, by, x + bw - 3, by + int(bh * 0.1)], fill=band)
            txt = (40, 40, 40) if sum(c) > 450 else (225, 225, 220)
            for k2 in range(rng.randint(2, 5)):
                ty = y0 + int(bh * (0.3 + 0.08 * k2))
                d.line([(x + bw // 2, ty), (x + bw // 2, ty + int(bh * 0.05))], fill=txt, width=2)
            if bh > rh * 0.5 and rng.random() < 0.85:   # 白色索書號貼紙
                ly = bottom - int(rh * 0.2)
                d.rectangle([x + 2, ly, x + bw - 3, ly + int(rh * 0.13)], fill=(246, 246, 240))
                for k2 in range(3):
                    d.line([(x + 4, ly + 6 + k2 * 7), (x + bw - 6, ly + 6 + k2 * 7)], fill=(70, 70, 70), width=2)
            x += bw + rng.choice([0, 0, 0, 1, 2])
        d.rectangle([0, bottom, S, int((s + 1) * rh)], fill=(150, 150, 150))   # 層板（3D 層板會蓋在上面）
    img = img.resize((512, 512), Image.LANCZOS)
    return _noise(img, 3, rng)


def photo_tile(path, size=512):
    """讀一張從影片截下來的材質。"""
    return Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS)


def tile_hd():
    """1F 大廳的地磚（512×512 = 一格 2 m）：灰色石材，一塊 1 m × 0.5 m，對齊排列，
    細細的深色縫，每塊深淺不太一樣、有細小的石材斑點和一點反光（照 1F 影片）。"""
    import numpy as np
    from PIL import ImageFilter
    rng = random.Random(113)
    S = 1024
    nrng = np.random.default_rng(113)
    speck = nrng.normal(0, 7, (S, S))
    cloud = np.asarray(Image.fromarray(np.uint8(np.clip(nrng.normal(128, 40, (64, 64)), 0, 255)))
                       .resize((S, S), Image.BICUBIC).filter(ImageFilter.GaussianBlur(20))).astype(float) - 128
    base = np.zeros((S, S))
    tw, th = S // 2, S // 4          # 一塊 1 m × 0.5 m，影片裡是錯縫排（每排錯開半塊）
    yy, xx = np.mgrid[0:S, 0:S]
    for r in range(4):
        off = (tw // 2) * (r % 2)
        for c in range(-1, 3):
            x0, x1 = max(0, c * tw + off), min(S, (c + 1) * tw + off)
            if x1 <= x0:
                continue
            g = rng.uniform(126, 138)
            k = rng.uniform(0.5, 1.2)
            sl = (slice(r * th, (r + 1) * th), slice(x0, x1))
            base[sl] = g + 4 * np.sin((xx[sl] + yy[sl] * 0.6) / tw * math.pi * k)
    a = base + speck * 0.8 + cloud * 0.2
    for r in range(5):       # 磚縫：細細的、只比磚深一點
        a[max(0, r * th - 2):r * th + 2, :] = 98
    for r in range(4):
        off = (tw // 2) * (r % 2)
        for c in range(0, 3):
            x = c * tw + off
            if 0 <= x <= S:
                a[r * th:(r + 1) * th, max(0, x - 2):x + 2] = 98
    rgb = np.stack([a * 1.01 + 1, a, a * 0.98], -1)     # 偏暖一點的灰
    img = Image.fromarray(np.uint8(np.clip(rgb, 0, 255)))
    return img.resize((512, 512), Image.LANCZOS)


def screen_hd(font_path, kind=0):
    """電腦螢幕畫面（512×320）：館藏查詢系統。藍色標題列、搜尋框、一筆一筆的查詢結果。
    kind 換不同的畫面，免得每台都一樣。"""
    rng = random.Random(300 + kind)
    w, h = 512, 320
    img = Image.new("RGB", (w, h), (246, 247, 249))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 14], fill=(222, 224, 228))                    # 視窗標題列
    for i, c in enumerate([(236, 96, 90), (240, 190, 70), (98, 196, 90)]):
        d.ellipse([6 + i * 14, 3, 14 + i * 14, 11], fill=c)
    d.rectangle([0, 14, w, 58], fill=(36, 74, 140))                     # 網站標題
    f_big, f_mid, f_small = _font(font_path, 20), _font(font_path, 14), _font(font_path, 11)
    d.text((16, 24), "館藏查詢  Library Catalog", font=f_big, fill=(250, 250, 252))
    d.rectangle([16, 70, 400, 96], fill=(255, 255, 255), outline=(170, 176, 186))
    q = rng.choice(["微積分 考古題", "演算法", "線性代數", "期中考 解答", "資料結構"])
    d.text((24, 75), q, font=f_mid, fill=(40, 40, 46))
    d.rectangle([408, 70, 496, 96], fill=(226, 102, 31))
    d.text((430, 75), "搜尋", font=f_mid, fill=(255, 255, 255))
    titles = ["微積分（第十版）", "演算法導論", "線性代數及其應用", "資料結構：使用 C++", "機率與統計",
              "離散數學", "計算機組織", "作業系統概論", "普通物理學", "工程數學"]
    rng.shuffle(titles)
    for i in range(5):
        y = 110 + i * 41
        d.rectangle([16, y, 46, y + 34], fill=rng.choice([(70, 110, 170), (170, 60, 60), (60, 130, 90), (200, 160, 60)]))
        d.text((56, y), titles[i], font=f_mid, fill=(30, 60, 130))
        d.text((56, y + 18), f"QA{rng.randint(100, 999)}.{rng.randint(1, 99)}  ·  {rng.choice(['4F', '5F', '6F'])} 書庫  ·  "
               + rng.choice(["可借閱", "已借出", "可借閱"]), font=f_small, fill=(110, 112, 120))
        d.line([(16, y + 38), (w - 16, y + 38)], fill=(226, 228, 232))
    d.rectangle([0, h - 16, w, h], fill=(30, 32, 38))                   # 工作列
    for i in range(6):
        d.rectangle([180 + i * 26, h - 13, 198 + i * 26, h - 3], fill=rng.choice([(70, 130, 220), (230, 230, 235), (240, 170, 60)]))
    return img


def keyboard():
    """鍵盤上面：深灰底，一排排淺灰鍵帽（256×80）。"""
    w, h = 256, 80
    img = Image.new("RGB", (w, h), (34, 34, 38))
    d = ImageDraw.Draw(img)
    rows = [15, 14, 13, 12]
    for r, n in enumerate(rows):
        kw = (w - 12) / (n + 0.5 * r)
        x = 6 + r * kw * 0.25
        for k in range(n):
            d.rounded_rectangle([x + 1, 5 + r * 15, x + kw - 2, 17 + r * 15], radius=2, fill=(70, 70, 76))
            x += kw
    d.rounded_rectangle([60, 66, 196, 76], radius=2, fill=(70, 70, 76))   # 空白鍵
    return img


def _fnoise(rng, w, h, scales=((8, 0.5), (24, 0.3), (64, 0.2))):
    """平滑的雜訊（雲、草地、樹葉的明暗）：幾種大小的隨機格子放大後疊起來，值在 0～1。"""
    import numpy as np
    out = np.zeros((h, w), np.float32)
    for cells, amp in scales:
        gw, gh = max(2, w * cells // 1024), max(2, h * cells // 1024)
        g = Image.fromarray((np.array([[rng.random() for _ in range(gw)] for _ in range(gh)]) * 255).astype("uint8"))
        out += np.asarray(g.resize((w, h), Image.BICUBIC), np.float32) / 255 * amp
    return out / sum(a for _, a in scales)


def window_panorama(n=12, seed=11):
    """窗外的校園全景（使用者 12/9：窗外太卡通）：切成 n 片，相鄰的窗戶接著同一張大圖。
    天空有柔和的雲、遠山有空氣感、系館有受光面和背光面、窗戶有反光、樹是一叢叢有明暗的葉子、草地有深淺。
    白天從室內看出去有點過曝，最後稍微模糊、淡一點。"""
    import numpy as np
    from PIL import ImageFilter
    rng = random.Random(seed)
    sw, h = 384, 576
    w = sw * n
    H = 576 / 384          # 舊版座標是 384 高，乘這個換成新的
    sky = np.zeros((h, w, 3), np.float32)
    t = (np.arange(h, dtype=np.float32) / h)[:, None]
    sky[..., 0] = 120 + 120 * t
    sky[..., 1] = 168 + 80 * t
    sky[..., 2] = 222 + 30 * t
    cloud = _fnoise(rng, w, h, ((6, 0.5), (18, 0.3), (60, 0.2)))
    cloud = np.clip((cloud - 0.52) * 3.2, 0, 1) * np.clip(1.2 - t * 2.2, 0, 1)      # 雲只在上半部
    shade = np.clip(1 - (cloud - np.roll(cloud, 6, axis=0)) * 1.5, 0.82, 1.0)      # 雲底下比較灰
    for k in range(3):
        sky[..., k] = sky[..., k] * (1 - cloud) + 250 * shade * cloud
    img = Image.fromarray(np.clip(sky, 0, 255).astype("uint8"))
    d = ImageDraw.Draw(img)

    def ridge(base, amp, col, step):
        pts = [(0, h)]
        y = base
        for x in range(0, w + step, step):
            y = max(base - amp, min(base + amp // 3, y + rng.randint(-amp // 4, amp // 4)))
            pts.append((x, y))
        pts.append((w, h))
        d.polygon(pts, fill=col)
    ridge(int(200 * H), int(44 * H), (176, 196, 208), 36)     # 遠山（很淡，有空氣感）
    ridge(int(220 * H), int(28 * H), (150, 176, 170), 26)
    ground = int(258 * H)
    x = rng.randint(0, 60)
    while x < w:            # 系館：受光的正面、背光的側面、屋簷、一格格窗戶（有的反光）
        bw, bh = rng.randint(100, 280), rng.randint(60, 180)
        top = ground - 10 - bh
        brick = rng.random() < 0.55
        wall = (184, 102, 82) if brick else rng.choice([(236, 234, 228), (222, 224, 226), (232, 226, 208)])
        side = tuple(int(c * 0.78) for c in wall)
        sd = rng.randint(14, 30)
        d.polygon([(x + bw, top), (x + bw + sd, top + 8), (x + bw + sd, ground), (x + bw, ground)], fill=side)
        d.rectangle([x, top, x + bw, ground], fill=wall)
        if brick:            # 磚牆的橫紋
            for yy in range(top + 3, ground, 4):
                d.line([(x, yy), (x + bw, yy)], fill=tuple(int(c * 0.93) for c in wall))
        roof = (110, 74, 64) if brick else (180, 182, 188)
        d.rectangle([x - 4, top - 7, x + bw + 4, top], fill=roof)
        floors = max(2, bh // 22)
        for f in range(floors):
            yy = top + 10 + f * (bh - 14) // floors
            d.rectangle([x + 2, yy + 13, x + bw - 2, yy + 15], fill=tuple(int(c * 0.86) for c in wall))   # 樓板線
            for xx in range(x + 8, x + bw - 12, 15):
                refl = rng.random()
                glass = (int(120 + 90 * refl), int(146 + 80 * refl), int(170 + 70 * refl))
                d.rectangle([xx, yy, xx + 9, yy + 11], fill=glass)
                d.line([(xx, yy), (xx + 9, yy)], fill=(70, 80, 90))
        x += bw + sd + rng.randint(20, 160)
    # 草地：有深淺的雜訊
    gn = _fnoise(rng, w, h - ground, ((10, 0.5), (40, 0.3), (160, 0.2)))
    grass = np.zeros((h - ground, w, 3), np.float32)
    for k, (lo, hi) in enumerate(((92, 140), (138, 176), (70, 104))):
        grass[..., k] = lo + (hi - lo) * gn
    img.paste(Image.fromarray(grass.astype("uint8")), (0, ground))
    d = ImageDraw.Draw(img)
    lake0 = rng.randint(0, w // 3)
    for k in range(2):      # 成功湖：水面上淡下深，有一條條反光
        lx = (lake0 + k * w // 2) % w
        lw = rng.randint(sw * 2, sw * 3)
        y0, y1 = int(272 * H), int(330 * H)
        d.ellipse([lx, y0, lx + lw, y1], fill=(128, 160, 172))
        d.ellipse([lx + 30, y0 + 12, lx + lw - 30, y1 - 10], fill=(156, 188, 202))
        for _ in range(30):
            ry = rng.randint(y0 + 14, y1 - 14)
            rx = rng.randint(lx + 60, lx + lw - 120)
            d.line([(rx, ry), (rx + rng.randint(20, 90), ry)], fill=(205, 224, 232), width=2)
    py0, py1 = int(345 * H), int(330 * H)
    d.polygon([(0, py0), (w, py1), (w, py1 + 28), (0, py0 + 30)], fill=(206, 198, 182))   # 小路
    d.line([(0, py0), (w, py1)], fill=(176, 168, 152), width=2)

    def blob_tree(cx, base, r, leaf):
        """一叢叢葉子：很多小圓，左下暗、右上亮。"""
        d.polygon([(cx - 5, base), (cx + 5, base), (cx + 3, base - r * 1.3), (cx - 3, base - r * 1.3)], fill=(88, 70, 54))
        cy = base - r * 1.7
        for k in range(int(r * 2.2)):
            a, rr = rng.uniform(0, math.tau), r * math.sqrt(rng.random())
            ox, oy = math.cos(a) * rr * 1.1, math.sin(a) * rr * 0.8
            light = 0.62 + 0.5 * (ox - oy) / (2 * r) + rng.uniform(-0.08, 0.08)
            col = tuple(int(min(255, c * light)) for c in leaf)
            br = rng.uniform(r * 0.18, r * 0.32)
            d.ellipse([cx + ox - br, cy + oy - br, cx + ox + br, cy + oy + br], fill=col)

    def tree(cx, base, near):
        kind = rng.random()
        g = rng.randint(-18, 22)
        scale = 1.5 if near else 1.0
        if kind < 0.55:
            blob_tree(cx, base, int(rng.randint(28, 52) * scale), (86 + g, 136 + g, 72 + g // 2))
        elif kind < 0.75:       # 松樹：一層層往上變小
            hh = int(rng.randint(70, 120) * scale)
            d.rectangle([cx - 3, base - 16, cx + 3, base], fill=(90, 70, 52))
            for k in range(5):
                y = base - 12 - k * hh / 6
                ww = hh / 4 * (1 - k / 6)
                col = (58 + g + k * 4, 104 + g + k * 5, 68 + g)
                d.polygon([(cx, y - hh / 3), (cx - ww, y), (cx + ww, y)], fill=col)
                d.polygon([(cx, y - hh / 3), (cx, y), (cx + ww, y)], fill=tuple(int(c * 1.12) for c in col))
        elif kind < 0.9:        # 椰子樹
            hh = int(rng.randint(90, 130) * scale)
            d.line([(cx, base), (cx + 7, base - hh)], fill=(136, 114, 84), width=6)
            for a in range(0, 360, 30):
                ex = cx + 7 + 40 * scale * math.cos(math.radians(a))
                ey = base - hh + 18 * scale * math.sin(math.radians(a)) + 10
                d.line([(cx + 7, base - hh), ((cx + 7 + ex) / 2, base - hh - 6), (ex, ey)],
                       fill=(72 + g, 132 + g, 62), width=5, joint="curve")
        else:                    # 開花的樹（粉紅、黃）
            blob_tree(cx, base, int(rng.randint(26, 40) * scale), rng.choice([(236, 170, 190), (240, 210, 96)]))
    for cx in sorted(rng.randint(0, w) for _ in range(n * 6)):
        tree(cx, rng.randint(ground + 4, int(300 * H)), False)
    for _ in range(n * 2):    # 路上的人
        px = rng.randint(0, w)
        py = py0 - (py0 - py1) * px // w + 18
        d.rectangle([px, py - 22, px + 6, py], fill=rng.choice([(60, 60, 70), (200, 60, 50), (40, 90, 160), (230, 200, 60)]))
        d.ellipse([px - 1, py - 30, px + 7, py - 22], fill=(230, 200, 170))
    for cx in sorted(rng.randint(0, w) for _ in range(n * 3)):
        tree(cx, rng.randint(int(320 * H), int(375 * H)), True)     # 比較近的樹，畫在前面
    img = img.filter(ImageFilter.GaussianBlur(1.1))
    img = ImageEnhance.Color(img).enhance(0.75)
    img = Image.blend(img, Image.new("RGB", img.size, (250, 252, 255)), 0.25)    # 從室內看出去有點過曝
    out = []
    for i in range(n):
        piece = img.crop((i * sw, 0, (i + 1) * sw, h))
        pd = ImageDraw.Draw(piece)
        frame = (168, 170, 174)
        pd.rectangle([0, 0, sw - 1, h - 1], outline=frame, width=7)
        pd.rectangle([0, h // 2 - 3, sw, h // 2 + 3], fill=frame)
        out.append(piece)
    return out


def mascot(seed=0):
    """1F 主題展旁邊的吉祥物立牌：灰綠色、大耳朵、白臉的小動物（去背 RGBA）。"""
    w, h = 160, 240
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    body, light, line = (150, 170, 140, 255), (246, 246, 238, 255), (70, 80, 70, 255)
    d.ellipse([18, 6, 66, 96], fill=body, outline=line, width=3)       # 左耳
    d.ellipse([94, 6, 142, 96], fill=body, outline=line, width=3)      # 右耳
    d.ellipse([30, 22, 56, 80], fill=(222, 214, 200, 255))
    d.ellipse([104, 22, 130, 80], fill=(222, 214, 200, 255))
    d.ellipse([22, 50, 138, 150], fill=body, outline=line, width=3)    # 頭
    d.ellipse([40, 78, 120, 146], fill=light)                          # 白臉
    for x in (62, 98):
        d.ellipse([x - 7, 98, x + 7, 114], fill=(30, 30, 34, 255))
        d.ellipse([x - 3, 100, x + 1, 105], fill=(255, 255, 255, 255))
    d.ellipse([75, 116, 85, 123], fill=(200, 120, 120, 255))
    d.rounded_rectangle([44, 140, 116, 222], 28, fill=body, outline=line, width=3)   # 身體
    d.ellipse([58, 152, 102, 206], fill=light)
    if seed % 2:   # 一隻舉手
        d.ellipse([108, 120, 140, 150], fill=body, outline=line, width=3)
    for x in (54, 90):
        d.rounded_rectangle([x, 214, x + 18, 236], 6, fill=body, outline=line, width=3)
    return img


def hss_board(font_path):
    """1F「我的人社超能力」展覽立板：白底、直排書法標題、淡彩色塊。"""
    w, h = 220, 320
    img = Image.new("RGB", (w, h), (250, 250, 248))
    d = ImageDraw.Draw(img)
    rng = random.Random(5)
    for _ in range(9):
        x, y = rng.randrange(90, w - 30), rng.randrange(30, h - 60)
        c = rng.choice([(240, 226, 170), (210, 228, 236), (230, 214, 232), (214, 232, 214)])
        d.polygon([(x, y), (x + 34, y + 10), (x + 22, y + 44), (x - 8, y + 30)], fill=c)
    f = _font(font_path, 40)
    for i, ch in enumerate("我的人社超能力"):
        d.text((26 + (i % 2) * 10, 20 + i * 40), ch, font=f, fill=(40, 40, 46))
    d.text((110, 12), "My HSS Superpower", font=_font(font_path, 13), fill=(90, 120, 150))
    d.ellipse([120, 240, 180, 300], fill=(120, 150, 200))
    d.ellipse([136, 256, 164, 284], fill=(250, 250, 248))
    return img


def ribbon():
    """地上淡淡的彩虹緞帶貼紙（橫向一條條淡彩色）。"""
    w, h = 64, 32
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cols = [(250, 236, 200), (236, 246, 250), (240, 226, 240), (226, 244, 230), (250, 250, 252), (232, 236, 252)]
    for i in range(h):
        c = cols[i * len(cols) // h]
        d.line([(0, i), (w, i)], fill=c + (215,))
    return img


def landscape(seed):
    """2F 校史展區的大展板：上面一排老照片和說明字，下面一大片淡墨山水（湖、山、船）。"""
    rng = random.Random(seed)
    w, h = 256, 300
    img = Image.new("RGB", (w, h), (246, 247, 248))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([12, 14, 110, 30], 6, fill=(150, 196, 220))
    for k in range(rng.randint(3, 5)):     # 老照片
        x = 14 + k * 50
        if x + 42 > w:
            break
        tone = rng.randint(90, 170)
        d.rectangle([x, 44, x + 42, 76], fill=(tone, tone - 6, tone - 18))
        d.rectangle([x + 4, 58, x + 38, 74], fill=(tone - 40, tone - 30, tone - 30))
    for y in range(86, 140, 7):           # 說明字（細線）
        d.line([(14, y), (14 + rng.randint(120, 228), y)], fill=(120, 124, 130))
    for layer, base in enumerate((205, 175, 140)):   # 一層層的淡墨山
        pts, x = [(0, h)], 0
        top = 150 + layer * 28
        while x <= w:
            pts.append((x, top + rng.randint(-22, 22)))
            x += rng.randint(14, 30)
        pts += [(w, h)]
        d.polygon(pts, fill=(base, base + 4, base + 10))
    d.rectangle([0, 250, w, h], fill=(218, 226, 232))   # 湖
    bx = rng.randint(60, 180)
    d.polygon([(bx, 262), (bx + 40, 262), (bx + 32, 270), (bx + 6, 270)], fill=(80, 80, 86))
    return _noise(img, 3, rng)


# 2F 學位論文的書背：清一色米黃／淺黃精裝，偶爾一本白的
THESIS = ([(236, 226, 168), (230, 218, 150), (242, 234, 190), (224, 212, 160), (246, 244, 236)], [6, 5, 4, 3, 1])


def atrium_panorama(n=12, seed=5):
    """2F 校史區弧形玻璃外面：圖書館在旺宏館裡面，看出去是館內的挑高中庭（影片 0:40、0:55）。
    上面是天窗透進來的白光，對面是米色和咖啡色磚的牆、一排排玻璃窗，每層樓有白色樓板和玻璃欄杆，
    中間一道斜斜的樓梯，下面是 1F 的石材地板和走動的人。"""
    from PIL import ImageFilter
    rng = random.Random(seed)
    sw, h = 256, 384
    w = sw * n
    img = Image.new("RGB", (w, h), (236, 236, 232))
    d = ImageDraw.Draw(img)
    for y in range(0, 70):          # 天窗：越上面越白
        t = y / 70
        d.line([(0, y), (w, y)], fill=(int(250 - 18 * t), int(251 - 16 * t), int(252 - 14 * t)))
    for x in range(0, w, 48):       # 天窗的鋼骨
        d.line([(x, 0), (x + 20, 70)], fill=(200, 202, 206), width=3)
    d.rectangle([0, 66, w, 74], fill=(214, 214, 210))
    floors = [74, 168, 262]         # 對面每層樓的頂
    x = 0
    while x < w:                    # 對面的牆：一段米色、一段咖啡磚
        bw = rng.randint(160, 340)
        brick = rng.random() < 0.45
        wall = (168, 120, 92) if brick else rng.choice([(226, 218, 200), (214, 210, 200), (232, 228, 218)])
        d.rectangle([x, 74, x + bw, 330], fill=wall)
        if brick:
            for yy in range(78, 330, 6):
                d.line([(x, yy), (x + bw, yy)], fill=(150, 104, 80))
        for f0 in floors:
            f1 = f0 + 94
            gw = rng.choice([18, 24, 30])
            for xx in range(x + 10, x + bw - gw, gw + 8):   # 一排玻璃窗，白色窗框
                d.rectangle([xx, f0 + 18, xx + gw, f1 - 14], fill=(176, 196, 206))
                d.rectangle([xx, f0 + 18, xx + gw, f0 + 26], fill=(206, 220, 226))
                d.rectangle([xx - 2, f0 + 16, xx + gw + 2, f1 - 12], outline=(244, 244, 242), width=2)
                if rng.random() < 0.25:     # 窗裡的燈和人影
                    d.rectangle([xx + 3, f0 + 34, xx + 9, f0 + 52], fill=(90, 92, 100))
        x += bw
    for f0 in floors[1:]:           # 每層樓板＋玻璃欄杆
        d.rectangle([0, f0 - 6, w, f0 + 4], fill=(246, 246, 244))
        d.rectangle([0, f0 - 24, w, f0 - 6], fill=(214, 226, 230))
        d.line([(0, f0 - 24), (w, f0 - 24)], fill=(180, 184, 188), width=2)
    for k in range(2):              # 斜的樓梯
        sx = rng.randint(k * w // 2, k * w // 2 + w // 3)
        for i in range(14):
            d.rectangle([sx + i * 10, 262 - i * 7, sx + i * 10 + 14, 262 - i * 7 + 4], fill=(240, 240, 238))
        d.line([(sx, 250), (sx + 150, 152)], fill=(170, 176, 180), width=3)
        d.polygon([(sx, 262), (sx + 150, 164), (sx + 150, 172), (sx, 270)], fill=(206, 208, 210))
    d.rectangle([0, 330, w, h], fill=(206, 200, 190))   # 1F 中庭的石材地板
    for xx in range(0, w, 40):
        d.line([(xx, 330), (xx - 30, h)], fill=(190, 184, 174))
    for _ in range(n * 4):          # 樓下走動的人
        px = rng.randint(0, w)
        col = rng.choice([(40, 44, 60), (200, 200, 205), (120, 60, 60), (60, 90, 120), (30, 30, 30)])
        d.ellipse([px - 3, 334, px + 3, 340], fill=(70, 56, 48))
        d.rectangle([px - 4, 340, px + 4, 356], fill=col)
        d.rectangle([px - 3, 356, px + 3, 366], fill=(50, 52, 60))
    for _ in range(n):              # 樓下的盆栽
        px = rng.randint(0, w)
        d.rectangle([px - 8, 352, px + 8, 368], fill=(150, 150, 146))
        d.ellipse([px - 16, 326, px + 16, 356], fill=(84, 130, 80))
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    img = Image.blend(img, Image.new("RGB", img.size, (245, 246, 247)), 0.18)   # 隔著玻璃，有點霧
    return [img.crop((i * sw, 0, (i + 1) * sw, h)) for i in range(n)]


def movie_frame(kind=0):
    """3F 視聽區電視上正在播的影片畫面（256×144）：天空漸層、山、地面、下方一行字幕，kind 換不同的片。"""
    palettes = [((40, 90, 170), (250, 170, 110), (60, 80, 70), (90, 120, 80)),      # 夕陽山景
                ((10, 20, 60), (60, 70, 150), (30, 30, 50), (50, 50, 70)),          # 夜景
                ((110, 180, 230), (210, 235, 250), (70, 120, 90), (120, 160, 90)),   # 白天草原
                ((60, 30, 70), (230, 110, 90), (40, 30, 50), (90, 60, 70))]         # 紫色黃昏
    top, bot, mtn, ground = palettes[kind % len(palettes)]
    w, h = 256, 144
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / (h * 0.62)
        k = min(1.0, k)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(top, bot)))
    rng = random.Random(kind)
    pts = [(0, 100)] + [(x, 60 + rng.randint(0, 40)) for x in range(0, w + 32, 32)] + [(w, 100), (w, h), (0, h)]
    d.polygon(pts, fill=mtn)
    d.rectangle([0, 104, w, h], fill=ground)
    if kind % 2 == 0:
        d.ellipse([170, 34, 196, 60], fill=(255, 236, 190))                # 太陽／月亮
    d.rectangle([60, 124, 196, 132], fill=(240, 240, 240))                  # 字幕
    d.rectangle([0, 0, w - 1, h - 1], outline=(10, 10, 12), width=2)
    return img


def check_cloth():
    """電腦共學區圓桌上的綠白格子桌巾。"""
    img = Image.new("RGB", (128, 128), (244, 246, 240))
    d = ImageDraw.Draw(img)
    for i in range(0, 128, 16):
        d.rectangle([i, 0, i + 7, 127], fill=(150, 196, 140))
        d.rectangle([0, i, 127, i + 7], fill=(150, 196, 140))
    for i in range(0, 128, 16):
        for j in range(0, 128, 16):
            d.rectangle([i, j, i + 7, j + 7], fill=(60, 130, 70))
    return img


def mei_board(font_path):
    """「梅貽琦校長與梅園」展示牆：白底標題、幾張老照片和梅花枝。"""
    rng = random.Random(77)
    w, h = 384, 256
    img = Image.new("RGB", (w, h), (248, 246, 240))
    d = ImageDraw.Draw(img)
    d.text((24, 14), "梅貽琦校長與梅園", font=_font(font_path, 30), fill=(40, 36, 34))
    d.text((26, 52), "President Mei Yi-Chi and Mei Garden", font=_font(font_path, 12), fill=(110, 104, 98))
    for k, (x, y, pw, ph) in enumerate(((24, 82, 110, 140), (148, 82, 96, 64), (148, 156, 96, 66), (258, 82, 100, 90))):
        base = rng.randint(70, 120)
        d.rectangle([x, y, x + pw, y + ph], fill=(base + 40, base + 30, base + 10))
        for _ in range(18):     # 泛黃老照片的模糊色塊
            cx, cy, r = x + rng.randrange(pw), y + rng.randrange(ph), rng.randint(4, 16)
            v = rng.randint(base - 40, base + 80)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(v, int(v * 0.92), int(v * 0.78)))
        d.rectangle([x, y, x + pw, y + ph], outline=(60, 54, 48), width=2)
    for _ in range(4):          # 梅花枝
        x, y = 262 + rng.randrange(90), 190 + rng.randrange(50)
        d.line([x, y, x + rng.randint(-40, 40), y - rng.randint(10, 30)], fill=(70, 50, 40), width=3)
        for _ in range(6):
            px, py = x + rng.randint(-34, 34), y - rng.randint(0, 30)
            d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(232, 150, 170))
    return _noise(img, 4, rng)
