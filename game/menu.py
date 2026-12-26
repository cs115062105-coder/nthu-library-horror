"""開始畫面：標題 → 主選單 → 選難度／雙人連線／說明（分頁）／設定，還有載入畫面。

背景是真的遊戲場景：鏡頭在 1F 大廳裡慢慢晃，遠處站著巡館的館員。
介面用 PIL 畫成整張圖疊上去（字清楚、樣式跟示意圖一樣）。
"""
from lang import EN, L, tokens
import math
import re

from ursina import Button, Entity, Slider, Text, camera, color, time, window


def load_vsync():
    """垂直同步設定（存在跟 main 同一個設定檔）：Windows 預設關、其他預設開。"""
    import json
    import sys
    from pathlib import Path
    try:
        return json.loads((Path.home() / ".tou_juan_settings.json").read_text()).get("vsync", sys.platform != "win32")
    except Exception:
        return sys.platform != "win32"


def save_vsync(value):
    import json
    from pathlib import Path
    f = Path.home() / ".tou_juan_settings.json"
    try:
        data = json.loads(f.read_text()) if f.exists() else {}
        data["vsync"] = bool(value)
        f.write_text(json.dumps(data))
    except Exception:
        pass

# 使用者 12/20：一天要做完 1F–4F 再加第二階段 5F/6F，原本的時間太短 → 全部 ×1.5
DIFFICULTIES = {
    "簡單": dict(help_after=60, speed=1.6, seconds=480, sight=9, flee=4.6, hits=18, fight_time=7.0,
               desc=L("館員走得慢、看不遠，一天有 8 分鐘。\n室友逃得慢，一下就打趴。", "The librarian is slow and can't see far. 8 minutes per day.\nYour roommate runs slowly and goes down fast."),
               points=[L("館員走得慢、看不遠", "Librarian is slow"), L("一天有 8 分鐘", "8 minutes per day"), L("卡住 60 秒就給提示", "Hint after 60 s stuck"), L("室友一下就打趴", "Roommate is weak")]),
    "普通": dict(help_after=90, speed=2.0, seconds=360, sight=12, flee=5.2, hits=25, fight_time=7.0,
               desc=L("原本設計的體驗。\n一天 6 分鐘（18:00–22:00）。", "The original experience.\n6 minutes per day (18:00–22:00)."),
               points=[L("推薦第一次玩", "Best for first time"), L("一天 6 分鐘", "6 minutes per day"), L("卡住 90 秒給提示", "Hint after 90 s stuck"), L("館員正常巡邏", "Normal patrols")]),
    "困難": dict(help_after=120, speed=2.6, seconds=270, sight=15, flee=5.8, hits=32, fight_time=6.5,
               desc=L("館員眼睛很利，室友跑很快。\n手要按得夠快。", "Sharp-eyed librarian, fast roommate.\nYou need quick fingers."),
               points=[L("館員眼睛很利", "Sharp-eyed librarian"), L("一天只有 4 分半", "Only 4.5 min per day"), L("卡住 120 秒才給提示", "Hint after 120 s stuck"), L("室友跑很快", "Roommate runs fast")]),
}

STORY = L("""期中考週。你和室友立下「擺爛聯盟」：這次期中考，誰都不准讀書。

隔天你睡到下午五點，室友早就出門了，你連他今天穿什麼都不知道。
報告明天要交、書也逾期了，只好去總圖——
結果室友的 IG 限動，背景就是總圖的落地窗。

說好一起擺爛，結果你偷卷？

一邊還書找文獻，一邊向路人打聽：他今天穿什麼外套、戴什麼帽子、背什麼書包。
在 4F 一整排讀書的學生裡認出他、抓住他、痛扁他。
然後……你撿到了他的成績單。""", """Midterm week. You and your roommate formed the "Slacker Alliance": this midterm, nobody studies.

The next day you sleep until 5 p.m. Your roommate is long gone, and you don't even know what he's wearing today.
Your report is due tomorrow and your books are overdue, so you head to the main library...
and your roommate's IG story has the library's big windows in the background.

We agreed to slack off together, and you're secretly cramming?

Return your books, find your references, and ask around: what jacket, what hat, what backpack is he wearing today?
Spot him in a whole row of students on 4F, grab him, and beat him up.
And then... you find his transcript.""")

GOAL = L("""第一階段：抓到偷卷的室友
1F　櫃臺還書，答對館規題查到室友的預約；取書櫃號碼是一個謎語
　　問取書櫃旁的同學（猜謎）→ 室友的書包顏色
2F　問教授（清大常識題）→ 電腦密碼提示；登入電腦 → 室友戴的帽子
3F　聽錄音帶（嗶幾聲是展示櫃第一碼）；問阿伯（猜謎）→ 室友的外套顏色
4F　一堆同學在讀書：照三個線索認出室友，趁他低頭時靠近按 E，狂按 E 痛扁他
　　（認錯人會被館員警告）

第二階段：換你偷卷
5F、6F 的書架上有 3 本發光的考試用書，拿到後坐到桌子旁偷偷讀，讀完要答一題。
頭包繃帶的室友會在樓上巡邏，被他看到你在讀書就要隔天重來。

隱藏：湊齊三碼打開 4F 清華書房的展示櫃，結局會不一樣
會讓你重來：被館員警告三次、22:00 閉館、被室友抓包。線索和讀過的書都會記得。""", """Phase 1: Catch your cramming roommate
1F　Return books at the counter; answer a library-rules question to find his reservation. The locker number is a riddle.
　　Ask the student by the lockers (riddle) → his backpack colour
2F　Ask the professor (NTHU trivia) → computer password hint; log in → his hat
3F　Play the tape (number of beeps = first digit of the display case); ask the old man (riddle) → his jacket colour
4F　Lots of students studying: use the three clues to spot him, walk up while his head is down, then mash E
　　(grabbing the wrong person gets you a warning from the librarian)

Phase 2: Your turn to cram
On 5F and 6F, 3 glowing exam books sit on the shelves. Take one, sit at a table to read it in secret, then answer a question.
Your bandaged roommate patrols upstairs. If he sees you studying, you start over the next day.

Hidden: collect the three digits to open the display case in the 4F Tsinghua Study for a different ending
You start over if: the librarian warns you 3 times, the library closes at 22:00, or your roommate catches you. Clues and books you read are remembered.""")

CONTROLS = L("""WASD　　移動
滑鼠　　　看
V／F5　　 看後面（從前面看自己）／切回第一人稱
Shift　　跑（館員看到會警告，室友聽到會逃）
空白鍵　跳（落地有聲音；雙人模式路人不會跳，跳了容易被認出來）
Ctrl　　 躡手躡腳地走（不會發出聲音）
C　　　　躲到旁邊的桌子底下／出來
E　　　　互動、上下樓、抓室友、痛扁（狂按）
M　　　　小地圖：小 → 放大 → 關
Enter／X　關掉中間的紙條、筆記
- / =　　 背景音樂音量（主選單「設定」也能調）
ESC　　　暫停（看目前線索、下一步，也能開設定）
空白鍵／Tab　跳過開局的新手教學

小提示
· 館員頭上冒「噓！」就是被警告了，一天三次就出局
· 左下角的聲音條滿了，館員會走過來看
· 掉書、手機響會把館員引開，趁機溜過去
· 畫面上方的黃色箭頭指向下一步要去的地方（在別層就指樓梯）
· 右上角小地圖：館員走近時會出現紅點
· 室友抬頭張望時會看到你；低頭讀書時只聽得到跑步聲
· 他逃跑時追上去碰到他也算抓到""", """WASD　Move
Mouse　Look
V / F5　Look behind (see yourself from the front) / back to first person
Shift　Run (the librarian warns you if spotted; your roommate flees if he hears it)
Space　Jump (landing makes noise; in multiplayer NPCs never jump, so jumping gives you away)
Ctrl　Tiptoe (no noise at all)
C　Hide under a nearby table / come out
E　Interact, use stairs, grab your roommate, beat him up (mash it)
M　Minimap: small → large → off
Enter / X　Close the note in the middle
- / =　Music volume (also in Settings on the main menu)
ESC　Pause (see current clues and next step, open settings)
Space / Tab　Skip the opening tutorial

Tips
· "Shh!" over the librarian's head means you got a warning. Three in one day and you're out
· When the noise bar at the bottom left fills up, the librarian comes to look
· A dropped book or a ringing phone lures the librarian away, so slip past
· The yellow arrow at the top points to your next goal (on another floor it points to the stairs)
· Top-right minimap: a red dot appears when the librarian is near
· Your roommate sees you when he looks up; when he's reading he only hears running
· Catching up and touching him while he runs away also counts""")

ACCENT = color.rgb32(200, 90, 20)
IDLE = color.rgba32(25, 25, 28, 230)


def _button(parent, text, y, on_click, x=0.34, width=0.36):
    b = Button(parent=parent, text=text, position=(x, y), scale=(width, 0.065),
               color=IDLE, highlight_color=color.rgba32(140, 70, 20, 240),
               pressed_color=ACCENT, radius=0.1)
    b.text_entity.scale *= 0.9
    b.on_click = on_click
    return b


# ---------- 全畫面 PIL 介面 ----------
YEL = (255, 206, 64)
RED = (232, 70, 60)
BLU = (90, 160, 255)
GRY = (165, 170, 185)
WHITE = (238, 238, 242)
INK = (14, 16, 24)


class Painter:
    """在一張透明圖上畫介面。座標一律用「高 720」的基準，實際依視窗大小放大，字才不會糊。"""

    def __init__(self, font_path, aspect, k):
        from PIL import Image, ImageDraw
        self.font_path, self.k = font_path, k
        self.H = 720
        self.W = int(round(720 * aspect))
        self.img = Image.new("RGBA", (int(self.W * k), int(self.H * k)), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        self.fonts = FONT_CACHE

    def f(self, n):
        from textures import _font
        key = (self.font_path, int(n * self.k))
        if key not in self.fonts:
            self.fonts[key] = _font(self.font_path, key[1])
        return self.fonts[key]

    def _b(self, box):
        return [v * self.k for v in box]

    def layer(self, fn):
        """半透明的東西畫在另一層再疊上去（直接畫會蓋掉底下的透明度）。"""
        from PIL import Image, ImageDraw
        lay = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        fn(ImageDraw.Draw(lay))
        self.img.alpha_composite(lay)
        self.d = ImageDraw.Draw(self.img)

    def panel(self, box, a=200, r=16, col=INK, outline=None, width=2):
        def go(d):
            d.rounded_rectangle(self._b(box), r * self.k, fill=col + (a,),
                                outline=(outline or (255, 255, 255, 40)), width=max(1, int(width * self.k)))
        self.layer(go)

    def rrect(self, box, r, fill=None, outline=None, width=1):
        self.d.rounded_rectangle(self._b(box), r * self.k, fill=fill, outline=outline,
                                 width=max(1, int(width * self.k)))

    def ellipse(self, box, fill):
        self.d.ellipse(self._b(box), fill=fill)

    def poly(self, pts, fill):
        self.d.polygon([(x * self.k, y * self.k) for x, y in pts], fill=fill)

    def text(self, xy, s, n, fill=WHITE, anchor="la", stroke=0, sc=(0, 0, 0)):
        self.d.text((xy[0] * self.k, xy[1] * self.k), s, font=self.f(n), fill=fill, anchor=anchor,
                    stroke_width=int(stroke * self.k), stroke_fill=sc)

    def tw(self, s, n):
        return self.d.textlength(s, font=self.f(n)) / self.k

    def wrap(self, s, n, width):
        out, cur = [], ""
        for ch in tokens(s):          # 英文單字整個一段，不從中間切開
            if self.tw(cur + ch, n) > width and cur and ch not in "，。、！？）」…；：":
                out.append(cur.rstrip())
                ch = ch.lstrip()
                cur = "　" + ch if cur.startswith("　") else ch
            else:
                cur += ch
        out.append(cur)
        return out

    def title(self, xy, n, anchor="la"):
        """大標題（描邊大字很花時間）：第一次畫好存起來，之後直接貼上。"""
        from PIL import ImageDraw
        img, ox, oy = self.title_img(n, anchor)
        self.img.alpha_composite(img, (int(xy[0] * self.k) - ox, int(xy[1] * self.k) - oy))
        self.d = ImageDraw.Draw(self.img)

    def title_img(self, n, anchor="la"):
        """大標題的圖（和貼上去的偏移）。標題畫面用它做進場動畫。"""
        from PIL import Image, ImageDraw
        key = ("title", self.font_path, n, self.k, anchor)
        if key not in TITLE_CACHE:
            big = Painter.__new__(Painter)
            big.font_path, big.k, big.fonts = self.font_path, self.k, FONT_CACHE
            pad = int(n * self.k)
            box = self.d.textbbox((0, 0), L("痛扁偷卷室友", "Caught Cramming!"), font=self.f(n), anchor=anchor, stroke_width=int(4 * self.k))
            ox, oy = -box[0] + pad // 2, -box[1] + pad // 2
            big.img = Image.new("RGBA", (box[2] - box[0] + pad, box[3] - box[1] + pad), (0, 0, 0, 0))
            big.d = ImageDraw.Draw(big.img)
            bx, by = ox / self.k, oy / self.k
            big.text((bx + n * 0.05, by + n * 0.07), L("痛扁偷卷室友", "Caught Cramming!"), n, fill=(0, 0, 0, 200), anchor=anchor, stroke=4)
            big.text((bx, by), L("痛扁偷卷室友", "Caught Cramming!"), n, fill=(255, 236, 200), anchor=anchor, stroke=max(2, n // 28),
                     sc=(150, 30, 30))
            TITLE_CACHE[key] = (big.img, ox, oy)
        return TITLE_CACHE[key]

    def chip(self, box, s, n, col, fg=INK):
        self.rrect(box, (box[3] - box[1]) / 2, fill=col)
        self.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), s, n, fill=fg, anchor="mm")

    def photo(self, path, box, r=12):
        """把一張截圖貼進圓角框（模式卡片的縮圖）。"""
        from PIL import Image, ImageDraw
        try:
            im = Image.open(path).convert("RGBA")
        except Exception:
            return
        w, h = int((box[2] - box[0]) * self.k), int((box[3] - box[1]) * self.k)
        s = max(w / im.width, h / im.height)
        im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1))
        im = im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], int(r * self.k), fill=255)
        self.img.paste(im, (int(box[0] * self.k), int(box[1] * self.k)), m)
        self.d = ImageDraw.Draw(self.img)

    def shade(self, left=0, dim=110, vignette=True, bottom=0, warm=False):
        """壓暗背景：整體一層暖暗色、四周暗角，left>0 時左邊再加一段漸層。"""
        from PIL import Image, ImageDraw, ImageFilter
        w, h = self.img.size
        key = (w, h, left, dim, vignette, bottom, warm)
        if key in SHADE_CACHE:          # 暗角＋暖色每次都一樣：算一次就存起來（重算一次要好幾十毫秒）
            self.img.alpha_composite(SHADE_CACHE[key])
            self.d = ImageDraw.Draw(self.img)
            return
        lay = Image.new("RGBA", (w, h), (24, 14, 30, dim))
        if vignette:
            m = Image.new("L", (w // 8, h // 8), 0)
            md = ImageDraw.Draw(m)
            md.ellipse([-w // 40, -h // 30, w // 8 + w // 40, h // 8 + h // 30], fill=255)
            m = m.filter(ImageFilter.GaussianBlur(w // 70)).resize((w, h))
            dark = Image.new("RGBA", (w, h), (0, 0, 0, 200))
            dark.putalpha(m.point(lambda v: int((255 - v) * 0.8)))
            lay.alpha_composite(dark)
        if warm:      # 閉館前的傍晚：上面偏橘、往下淡掉
            g = Image.new("L", (1, 256))
            g.putdata([int(80 * (1 - y / 255) ** 1.2 + 18) for y in range(256)])
            band = Image.new("RGBA", (w, h), (255, 130, 50, 0))
            band.putalpha(g.resize((w, h)))
            lay.alpha_composite(band)
        if left:
            g = Image.new("L", (256, 1))
            g.putdata([int(225 * max(0.0, 1 - x / 255) ** 0.8) for x in range(256)])
            g = g.resize((int(left * self.k), h))
            band = Image.new("RGBA", g.size, (8, 8, 14, 0))
            band.putalpha(g)
            lay.alpha_composite(band, (0, 0))
        if bottom:
            g = Image.new("L", (1, 256))
            g.putdata([int(240 * min(1.0, y / 200)) for y in range(256)])
            g = g.resize((w, int(bottom * self.k)))
            band = Image.new("RGBA", g.size, (5, 5, 10, 0))
            band.putalpha(g)
            lay.alpha_composite(band, (0, h - g.size[1]))
        SHADE_CACHE[key] = lay
        self.img.alpha_composite(lay)
        self.d = ImageDraw.Draw(self.img)


SHADE_CACHE = {}
TITLE_CACHE = {}
FONT_CACHE = {}


def upload(ent, img, holder):
    """把 PIL 圖直接寫進同一張 GPU 貼圖（不每次 new Texture，省掉格式轉換）。holder 是 dict，記住上一張貼圖。"""
    from panda3d.core import Texture as PTex, SamplerState
    from ursina import Texture
    tex = holder.get("tex")
    if tex is None or holder.get("size") != img.size:
        tex = PTex()
        tex.setup2dTexture(img.width, img.height, PTex.T_unsigned_byte, PTex.F_rgba8)
        tex.setMinfilter(SamplerState.FT_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        holder["tex"], holder["size"] = tex, img.size
        tex.setRamImage(img.tobytes("raw", "BGRA", 0, -1))
        ent.texture = Texture(tex)
    else:
        tex.setRamImage(img.tobytes("raw", "BGRA", 0, -1))


def loading_image(font_path, aspect, photo, head, tip, frac, note=""):
    """載入畫面：一張遊戲裡的截圖當背景，下面是樓層名稱、小提示、進度條。"""
    from PIL import Image
    p = Painter(font_path, aspect, 1.0)
    try:
        bg = Image.open(photo).convert("RGBA")
        bw, bh = bg.size
        s = max(p.W / bw, p.H / bh)
        bg = bg.resize((int(bw * s) + 1, int(bh * s) + 1))
        bg = bg.crop(((bg.width - p.W) // 2, (bg.height - p.H) // 2, (bg.width - p.W) // 2 + p.W,
                      (bg.height - p.H) // 2 + p.H))
        p.img.paste(bg, (0, 0))
    except Exception:
        p.img.paste((20, 18, 28, 255), (0, 0, p.W, p.H))
    p.shade(dim=70, bottom=300)
    p.title((60, 46), 40)
    p.text((80, 540), head, 34, fill=(255, 236, 200), stroke=1)
    p.text((80, 592), L("小提示：", "Tip: ") + tip, 22)
    p.rrect((80, 640, p.W - 80, 650), 5, fill=(70, 70, 80))
    if frac > 0:
        p.rrect((80, 640, 80 + (p.W - 160) * min(1.0, frac), 650), 5, fill=YEL)
    p.text((p.W - 80, 630), note or L(f"載入中 {int(frac * 100)}%", f"Loading {int(frac * 100)}%"), 20, fill=GRY, anchor="rd")
    return p.img


TIPS = [
    L("坐著看書的人不會注意你，但館員會。", "Students reading at their seats ignore you, but the librarian won't."),
    L("跑步會讓左下角的聲音條變滿，館員就會走過來。", "Running fills the noise bar at the bottom left, and the librarian comes over."),
    L("按 Ctrl 躡手躡腳地走，一點聲音都沒有。", "Hold Ctrl to tiptoe without making a sound."),
    L("卡住太久，畫面上方的黃色箭頭會指出下一步。", "Stuck too long? The yellow arrow at the top shows the next step."),
    L("頭上有「？」的同學可以問話。", "Students with a \"?\" over their heads can be talked to."),
    L("室友抬頭張望時會看到你，低頭讀書時只聽得到跑步聲。", "Your roommate sees you when he looks up; reading, he only hears running."),
    L("按 C 可以躲到旁邊的桌子底下。", "Press C to hide under a nearby table."),
    L("M 可以放大小地圖，看清楚每一區的名字。", "M enlarges the minimap so you can read every area's name."),
    L("線索和讀過的書隔天都還記得。", "Clues and books you read are remembered the next day."),
]

MAIN_ITEMS = [
    (L("單人模式", "Single Player"), L("22:00 閉館前，抓到偷卷的室友", "Catch your cramming roommate before 22:00")),
    (L("多人連線", "Multiplayer"), L("2–4 台電腦：躲貓貓或巡館", "2–4 computers: Hide & Seek or Patrol")),
    (L("說明", "Help"), L("怎麼過關、故事、操作", "How to win, story, controls")),
    (L("設定", "Settings"), L("音量、靈敏度、全螢幕", "Volume, sensitivity, fullscreen")),
    (L("排行榜", "Leaderboard"), L("看誰最快抓到室友", "Who caught their roommate fastest")),
    (L("離開", "Quit"), L("記得還書", "Don't forget to return your books")),
]
# 難度名稱是存檔（排行榜）裡的 key，不能改；英文版只換顯示的字
DIFF_NAME = {"簡單": L("簡單", "Easy"), "普通": L("普通", "Normal"), "困難": L("困難", "Hard")}
# 設定列的名字也是程式判斷用的 key；英文版只換顯示的字
SET_NAME_EN = {"音樂音量": "Music volume", "音效音量": "Sound volume", "畫質（下一局生效）": "Graphics (next round)",
               "渲染解析度（卡就調低）": "Render scale (lower if laggy)", "滑鼠靈敏度": "Mouse sensitivity",
               "走路鏡頭晃動": "Head bob", "全螢幕": "Fullscreen", "垂直同步（重開遊戲生效）": "V-sync (needs restart)",
               "顯示提示箭頭": "Show guide arrow", "開局新手教學": "Opening tutorial"}
VERSION = "v1.3"
HELP_TABS = [L("怎麼過關", "How to Win"), L("故事", "Story"), L("操作", "Controls")]


class Lobby:
    """開始畫面：標題 → 主選單 → 選難度／雙人連線／說明／設定。

    每個畫面都用 PIL 畫成一整張透明圖疊在 3D 背景上（1F 大廳慢慢晃的鏡頭）；
    滑鼠用圖上的矩形判斷點到哪裡，鍵盤用方向鍵＋Enter。"""

    def __init__(self, on_start, on_quit, aim_camera, music=0.5, on_music=None, font_path=None):
        from ursina import Texture
        self.on_start, self.on_quit = on_start, on_quit
        self.aim_camera = aim_camera      # 背景鏡頭由遊戲決定要擺在哪
        self.on_music = on_music
        self.font_path = font_path
        self.game = None                  # main 建好之後掛上來（設定頁要改遊戲裡的東西）
        self.duo = None                   # 雙人連線（versus.DuoPanel）
        self.difficulty = "普通"
        self.t = 0.0
        self.screen = "title"
        self.sel = {"main": 0, "diff": 1, "settings": 0, "duo_mode": 0, "duo_room": 0}
        self.tab = 0
        self.help_scroll, self.help_max = 0, 0     # 說明頁太長時往下捲（使用者 12/10）
        self.board_tab = 1
        self.clock_sig = None
        self.hits = []
        self.dirty = True
        self.last_mouse = None
        self.drag = None
        self.fade_t = 0.0
        self.root = Entity(parent=camera.ui, z=-0.5)
        self.canvas = Entity(parent=self.root, model="quad", z=0)
        self.fader = Entity(parent=self.root, model="quad", z=-0.05, scale=(4, 2), color=color.rgba32(0, 0, 0, 0))
        # 閃爍的「按任意鍵開始」、等待房間的轉圈：自己一個小貼圖，不用整張重畫
        self.blink = Entity(parent=self.root, model="quad", z=-0.02, enabled=False)
        self.spinner = Entity(parent=self.root, model="quad", z=-0.02, enabled=False)
        self.blink.texture = Texture(self._chip_img(L("按任意鍵開始", "Press any key to start"), 30), filtering="bilinear")
        self.spinner.texture = Texture(self._spinner_img(), filtering="bilinear")
        self.Texture = Texture
        self._canvas_tex = {}
        self.render_cache = {}
        self.show_gen = 0
        self._clock_tex = {}
        self.clock = Entity(parent=self.root, model="quad", z=-0.02, enabled=False)
        self.logo = Entity(parent=self.root, model="quad", z=-0.03, enabled=False)
        self.logo_sound = False
        self.overlay_back = None          # 遊戲中暫停時開「設定」：關掉後回暫停選單
        self.driver = Entity(update=self.update, ignore_paused=True)

    def show_overlay(self, screen, back):
        self.overlay_back = back
        self.root.enabled = True
        self.driver.enabled = True
        self.screen = screen
        self.sel[screen] = 0
        self.dirty = True

    # ---------- 小貼圖 ----------
    def _chip_img(self, s, n):
        p = Painter(self.font_path, 340 / 720, 2.0)
        p.panel((4, 4, 336, 56), a=130, r=26)
        p.text((170, 30), s, n, fill=YEL, anchor="mm")
        return p.img.crop((0, 0, int(340 * 2), int(60 * 2)))

    def _spinner_img(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for k in range(12):
            a = k / 12 * 2 * math.pi
            cx, cy = 80 + math.cos(a) * 56, 80 + math.sin(a) * 56
            v = 60 + 195 * k / 11
            d.ellipse((cx - 10, cy - 10, cx + 10, cy + 10), fill=(255, 206, 64, int(v)))
        return img

    # ---------- 設定 ----------
    @property
    def settings(self):
        return DIFFICULTIES[self.difficulty]

    def setting_rows(self):
        g = self.game
        rows = [("音樂音量", "slider", (g.bgm_volume if g else 0.5)),
                ("音效音量", "slider", (g.sfx_volume if g else 1.0)),
                ("畫質（下一局生效）", "choice", (g.quality if g else 2)),
                ("渲染解析度（卡就調低）", "choice", (g.render_scale if g else 2)),
                ("滑鼠靈敏度", "slider", (g.mouse_sens if g else 0.5)),
                ("走路鏡頭晃動", "toggle", bool(g and g.head_bob)),
                ("全螢幕", "toggle", bool(window.fullscreen)),
                ("垂直同步（重開遊戲生效）", "toggle", bool(load_vsync())),
                ("顯示提示箭頭", "toggle", bool(g is None or g.show_guide)),
                ("開局新手教學", "toggle", bool(g is None or g.tutorial_on))]
        return rows

    def set_row(self, i, value):
        g = self.game
        name = self.setting_rows()[i][0]
        if name == "音樂音量":
            if self.on_music:
                self.on_music(value)
        elif g and name == "音效音量":
            g.set_sfx_volume(value)
        elif g and name.startswith("畫質"):
            g.set_quality(value)
        elif g and name.startswith("渲染解析度"):
            g.set_render_scale(value)
        elif g and name == "滑鼠靈敏度":
            g.set_mouse_sens(value)
        elif g and name == "走路鏡頭晃動":
            g.set_head_bob(value)
        elif name == "全螢幕":
            if g:
                g.set_fullscreen(value)
            else:
                window.fullscreen = value
        elif name.startswith("垂直同步"):
            save_vsync(value)
        elif g and name == "顯示提示箭頭":
            g.set_show_guide(value)
        elif g and name == "開局新手教學":
            g.set_tutorial(value)
        self.dirty = True

    def nudge(self, i, step):
        kind, v = self.setting_rows()[i][1:]
        if kind == "slider":
            self.set_row(i, max(0.0, min(1.0, round(v + 0.05 * step, 2))))
        elif kind == "choice":
            self.set_row(i, max(0, min(2, v + step)))
        else:
            self.set_row(i, not v)

    # ---------- 換畫面 ----------
    def go(self, screen, sound=True):
        if screen != self.screen:
            self.fade_t = 0.22
        self.screen = screen
        self.dirty = True
        self.drag = None
        if screen == "help":
            self.help_scroll = 0
        if sound:
            self.sound("click")

    def sound(self, name):
        if self.game:
            self.game.play(name)

    def start(self):
        self.hide()
        self.on_start(self.settings, self.difficulty)

    def show(self, screen=None):
        self.root.enabled = True
        self.driver.enabled = True
        self.t = 0.0
        self.show_gen += 1           # 回到大廳（可能剛打完一局，上一局卡片會變）：主選單快取作廢
        if screen:
            self.screen = screen
        elif self.screen not in ("title",):
            self.screen = "main"
        self.dirty = True

    def hide(self):
        self.root.enabled = False
        self.driver.enabled = False

    # 舊的介面（面板）已經拿掉；留著名字，別的地方呼叫也不會出錯
    def hide_panel(self):
        pass

    # ---------- 畫 ----------
    def render(self):
        aspect = window.aspect_ratio
        k = max(1.0, min(2.0, (window.size[1] if window.size else 720) / 720))
        # 主選單：滑鼠滑過去只換選取的那一項 → 每個選取狀態畫一次就存起來，之後直接換貼圖，才會跟手
        key = ("main", self.sel["main"], aspect, k, self.show_gen) if self.screen == "main" else None
        if key and key in self.render_cache:
            img, self.hits, self.W = self.render_cache[key]
        else:
            self.hits = []
            p = Painter(self.font_path, aspect, k)
            self.W = p.W
            getattr(self, "draw_" + self.screen)(p)
            img = p.img
            if key:
                self.render_cache = {kk: v for kk, v in self.render_cache.items() if kk[4] == self.show_gen}
                self.render_cache[key] = (img, self.hits, self.W)
        upload(self.canvas, img, self._canvas_tex)
        self.canvas.scale = (aspect, 1)
        self.dirty = False

    def prewarm_main(self):
        """滑鼠沒在動的時候，每幀先畫好一個還沒畫過的選取狀態（之後滑過去就不用等）。"""
        aspect = window.aspect_ratio
        k = max(1.0, min(2.0, (window.size[1] if window.size else 720) / 720))
        for i in range(len(MAIN_ITEMS)):
            key = ("main", i, aspect, k, self.show_gen)
            if key in self.render_cache:
                continue
            keep, hits, W = self.sel["main"], self.hits, self.W
            self.sel["main"] = i
            self.hits = []
            p = Painter(self.font_path, aspect, k)
            self.W = p.W
            self.draw_main(p)
            self.render_cache[key] = (p.img, self.hits, self.W)
            self.sel["main"], self.hits, self.W = keep, hits, W
            return

    def hit(self, box, fn, key=None):
        self.hits.append((box, fn, key))

    def to_ui(self, x, y):
        return ((x - self.W / 2) / 720, (360 - y) / 720)

    def draw_title(self, p):
        p.shade(dim=120, warm=True)
        self.clock_sig = None        # 右上角倒數是自己一張小貼圖（update 每秒換），不用整張重畫
        cx, cy = self.to_ui(p.W - 177, 64)
        self.clock.position = (cx, cy)
        self.clock.scale = (306 / 720, 80 / 720)
        self.clock_k = p.k
        p.text((p.W / 2, 170), L("清大總圖·閉館前", "NTHU Main Library · Before Closing"), 30, fill=(255, 220, 170), anchor="mm", stroke=2)
        # 遊戲名稱不畫在底圖上：自己一張貼圖，開場「砸」下來再輕輕呼吸（12/18 P2 開場畫面）
        img, ox, oy = p.title_img(120, "mm")
        self.logo_spot = (p.W / 2 - ox / p.k + img.width / (2 * p.k), 290 - oy / p.k + img.height / (2 * p.k),
                          img.width / p.k, img.height / p.k)
        if getattr(self, "_logo_src", None) is not img:
            self._logo_src = img
            self.logo.texture = self.Texture(img, filtering="bilinear")
        p.text((p.W / 2, 405), L("說好一起擺爛，結果你偷卷？", "We agreed to slack off together, and you're secretly cramming?"), 34, anchor="mm", stroke=2)
        p.text((p.W - 30, 676), L("清大程設 Final Project·第 17 組", "NTHU Programming Final Project · Team 17"), 18, fill=GRY, anchor="rd")
        p.text((p.W - 30, 700), VERSION, 16, fill=(130, 132, 145), anchor="rd")
        self.hit((0, 0, p.W, p.H), lambda: self.leave_title())
        bx, by = self.to_ui(p.W / 2, 586)
        self.blink.position = (bx, by)
        self.blink.scale = (340 / 720, 60 / 720)

    def _clock_img(self, left):
        p = Painter(self.font_path, 306 / 720, getattr(self, "clock_k", 1.0))
        p.panel((0, 0, 306, 80), a=170, r=14)
        p.text((24, 10), f"21:{59 - (left - 1) // 60:02d}" if left else "22:00", 34,
               fill=(255, 120, 100) if left < 30 else YEL)
        p.text((24, 52), L(f"離閉館還有 {left // 60} 分 {left % 60:02d} 秒", f"Library closes in {left // 60} min {left % 60:02d} s") if left else L("閉館了！快回家", "Closed! Go home"), 18,
               fill=(230, 230, 235))
        return p.img.crop((0, 0, int(306 * p.k), int(80 * p.k)))

    def update_logo(self):
        """標題進場：0.45 秒後從大大的、歪歪的砸下來（回彈一下），落地時「登登」一聲；之後輕輕呼吸。"""
        on = self.screen == "title" and getattr(self, "logo_spot", None) is not None and self.root.enabled
        self.logo.enabled = on
        if not on:
            return
        x, y, w, h = self.logo_spot
        u = (self.t - 0.45) / 0.55
        if u < 0:
            self.logo.color = color.rgba(1, 1, 1, 0)
            return
        if u < 1:
            v = u - 1
            e = 1 + 2.70158 * v ** 3 + 1.70158 * v ** 2           # ease-out-back：衝過頭一點再回來
            sc, a, rz = 2.4 - 1.4 * e, min(1.0, u * 3), -9 * (1 - e)
        else:
            sc, a, rz = 1 + 0.012 * math.sin((self.t - 1.0) * 2.2), 1.0, 0
            if not self.logo_sound:
                self.logo_sound = True
                self.sound("title")
        self.logo.position = (*self.to_ui(x, y), -0.03)
        self.logo.scale = (w / 720 * sc, h / 720 * sc)
        self.logo.rotation_z = rz
        self.logo.color = color.rgba(1, 1, 1, a)

    def leave_title(self):
        self.sound("page")
        self.go("main", sound=False)
        self.fade_t = 0.3

    def last_game(self):
        """排行榜檔案裡最新的一筆（上一局成績）。"""
        best = None
        data = self.game.results.load() if self.game else {}
        for diff, rows in data.items():
            for r in rows:
                if len(r) > 3 and isinstance(r[3], (int, float)) and (best is None or r[3] > best[1][3]):
                    best = (diff, r)
        return best

    def draw_main(self, p):
        p.shade(left=620, dim=105, warm=True)
        p.title((70, 56), 70)
        p.text((76, 152), L("說好一起擺爛，結果你偷卷？", "We agreed to slack off together, and you're secretly cramming?"), 22, fill=(230, 210, 190))
        sel = self.sel["main"]
        for i, (name, hint) in enumerate(MAIN_ITEMS):
            y = 212 + i * 68
            if i == sel:
                p.rrect((76, y + 6, 84, y + 56), 2, fill=YEL)
                p.text((110, y), name, 36, fill=YEL, stroke=1, sc=(60, 40, 0))
                p.text((112, y + 40), hint, 17, fill=(240, 215, 150))
            else:
                p.text((100, y + 2), name, 32, fill=(225, 225, 230))
                p.text((102, y + 40), hint, 16, fill=(150, 152, 165))
            self.hit((70, y - 6, 440, y + 62), lambda i=i: self.activate_main(i), ("main", i))
        p.text((100, 690), L("↑↓ 選擇　Enter 確定　滑鼠也可以", "↑↓ Select　Enter Confirm　Mouse works too"), 16, fill=GRY)
        x0 = p.W - 420
        p.panel((x0, 560, p.W - 40, 680), a=170)
        last = self.last_game()
        p.text((x0 + 22, 574), L("上一局", "Last game"), 20, fill=GRY)
        if last:
            diff, r = last
            gc = {"S": (255, 120, 220), "A": YEL, "B": (120, 200, 255), "C": (180, 220, 160)}.get(r[2], GRY)
            p.text((x0 + 22, 604), r[2], 52, fill=gc, stroke=2, sc=(40, 30, 0))
            p.text((x0 + 90, 610), f"{DIFF_NAME.get(diff, diff)}·{r[0]}", 20)
            p.text((x0 + 90, 640), L(f"破關時間 {int(r[1]) // 60:02d}:{int(r[1]) % 60:02d}", f"Clear time {int(r[1]) // 60:02d}:{int(r[1]) % 60:02d}"), 20, fill=(220, 222, 230))
        else:
            p.text((x0 + 22, 612), L("還沒有紀錄", "No record yet"), 26)
            p.text((x0 + 22, 648), L("去抓室友吧！", "Go catch your roommate!"), 18, fill=GRY)

    def draw_board(self, p):
        p.shade(dim=150, warm=True)
        p.title((48, 30), 34)
        x0, x1 = p.W / 2 - 380, p.W / 2 + 380
        p.panel((x0, 90, x1, 660), a=220)
        p.text((p.W / 2, 128), L("排行榜", "Leaderboard"), 40, anchor="mm")
        names = list(DIFFICULTIES)
        for i, n in enumerate(names):
            x = p.W / 2 - 240 + i * 170
            if i == self.board_tab:
                p.rrect((x, 160, x + 140, 200), 10, fill=YEL)
                p.text((x + 70, 180), DIFF_NAME[n], 22, fill=INK, anchor="mm")
            else:
                p.text((x + 70, 180), DIFF_NAME[n], 22, fill=(200, 200, 210), anchor="mm")
            self.hit((x, 160, x + 140, 200), lambda i=i: self.set_board(i), ("tab", i))
        data = self.game.results.load() if self.game else {}
        rows = sorted(data.get(names[self.board_tab], []), key=lambda r: r[1])[:8]
        if not rows:
            p.text((p.W / 2, 380), L("還沒有人上榜", "Nobody here yet"), 28, fill=GRY, anchor="mm")
            p.text((p.W / 2, 420), L("破關後輸入名字就會出現在這裡", "Clear the game and enter your name to appear here"), 20, fill=GRY, anchor="mm")
        for k, r in enumerate(rows):
            y = 225 + k * 48
            p.text((x0 + 60, y), f"{k + 1}", 26, fill=YEL if k < 3 else GRY)
            p.text((x0 + 120, y), str(r[0]), 26)
            p.text((x1 - 220, y + 3), r[2], 22, fill=GRY)
            p.text((x1 - 60, y), f"{int(r[1]) // 60:02d}:{int(r[1]) % 60:02d}", 26, anchor="ra")
        p.text((p.W / 2, 632), L("← → 切換難度　Esc 返回", "← → Difficulty　Esc Back"), 18, fill=GRY, anchor="mm")

    def set_board(self, i):
        self.board_tab = i % 3
        self.sound("tick")
        self.dirty = True

    def draw_diff(self, p):
        p.shade(dim=150, warm=True)
        p.title((48, 30), 34)
        p.text((p.W / 2, 120), L("選擇難度", "Choose Difficulty"), 44, anchor="mm", stroke=1)
        names = list(DIFFICULTIES)
        cols = [(90, 190, 120), YEL, RED]
        gap, cw = 30, 320
        x0 = (p.W - (3 * cw + 2 * gap)) / 2
        for i, n in enumerate(names):
            x = x0 + i * (cw + gap)
            sel = i == self.sel["diff"]
            p.panel((x, 200, x + cw, 560), a=210 if sel else 150, r=18,
                    outline=cols[i] + (255,) if sel else None, width=4 if sel else 1)
            p.rrect((x + 30, 240, x + 90, 246), 2, fill=cols[i])
            p.text((x + 30, 262), DIFF_NAME[n], 48, fill=cols[i] if sel else WHITE)
            for k, s in enumerate(DIFFICULTIES[n]["points"]):
                p.text((x + 30, 360 + k * 44), "·" + s, 22)
            self.hit((x, 200, x + cw, 560), lambda i=i: self.pick_diff(i), ("diff", i))
        p.text((p.W / 2, 630), L("← → 選擇　　Enter 開始　　Esc 返回", "← → Select　　Enter Start　　Esc Back"), 22, fill=GRY, anchor="mm")

    def draw_help(self, p):
        p.shade(dim=150, warm=True)
        p.title((48, 30), 34)
        x0, x1 = 80, p.W - 80
        p.panel((x0, 90, x1, 670), a=220)
        for i, t in enumerate(HELP_TABS):
            x = x0 + 40 + i * 190
            if i == self.tab:
                p.rrect((x - 14, 108, x + 150, 156), 10, fill=YEL)
                p.text((x + 68, 132), t, 26, fill=INK, anchor="mm")
            else:
                p.text((x + 68, 132), t, 26, fill=(200, 200, 210), anchor="mm")
            self.hit((x - 14, 108, x + 150, 156), lambda i=i: self.set_tab(i), ("tab", i))
        p.rrect((x0 + 30, 170, x1 - 30, 171), 0, fill=(255, 255, 255, 60))
        if self.tab == 2:
            self.draw_controls(p, x0, x1)
            if self.help_max > 0:     # 右邊的捲軸：看得到現在捲到哪
                top, bottom = 186, 628
                p.rrect((x1 - 22, top, x1 - 16, bottom), 3, fill=(255, 255, 255, 40))
                h = (bottom - top) * (bottom - top) / (bottom - top + self.help_max)
                y = top + (bottom - top - h) * self.help_scroll / self.help_max
                p.rrect((x1 - 22, y, x1 - 16, y + h), 3, fill=YEL)
            p.text((x1 - 30, 650), (L("↑ ↓ 或滾輪往下滑　", "↑ ↓ or scroll wheel　") if self.help_max > 0 else "") + L("← → 切換分頁　Esc 返回", "← → Switch tab　Esc Back"), 18,
                   fill=GRY, anchor="rm")
            return
        text = [GOAL, STORY, CONTROLS][self.tab]
        n, lh = (20, 30) if self.tab != 1 else (23, 36)
        lines = []
        for ln in text.split("\n"):
            lines += p.wrap(ln, n, (x1 - x0 - 120) if self.tab == 1 else (x1 - x0) / 2 - 60) \
                if self.tab != 0 else p.wrap(ln, n, x1 - x0 - 100)
        top, bottom = 190, 625
        if EN:      # 英文比較長：字小一點、整頁一欄；還是放不下才分兩欄（兩欄要照半寬重新換行，不然會疊在一起）
            n, lh = (18, 27) if self.tab != 1 else (21, 32)
            lines = [w for ln in text.split("\n") for w in p.wrap(ln, n, x1 - x0 - 100)]
            if len(lines) > int((bottom - top) // lh):
                lines = self.two_columns(p, text, n, (x1 - x0) / 2 - 70, int((bottom - top) // lh))
        per = int((bottom - top) // lh)
        two = len(lines) > per
        colw = (x1 - x0 - 80) / 2
        for j, ln in enumerate(lines):
            c, r = (j // per, j % per) if two else (0, j)
            head = ln and not ln.startswith(("　", "·", " ")) and ((len(ln) < 14 and not EN) or ln.startswith((L("第", "Phase"), L("隱藏", "Hidden"))))
            col = YEL if head and self.tab != 1 else WHITE
            p.text((x0 + 50 + c * colw, top + r * lh), ln, n, fill=col)
        p.text((x1 - 30, 650), L("← → 切換分頁　Esc 返回", "← → Switch tab　Esc Back"), 18, fill=GRY, anchor="rm")

    def two_columns(self, p, text, n, width, per):
        """英文說明分兩欄：整段一起換到右欄（不會一句話斷在兩欄），接續的行縮排對齊。"""
        paras = []
        for ln in text.split("\n"):
            body = ln.lstrip("　 ")
            lead = "　　" if re.match(r"\dF　", ln) else ln[:len(ln) - len(body)]
            rows = [r.lstrip("　 ") for r in p.wrap(body, n, width - len(lead) * n)]
            first = "" if re.match(r"\dF　", ln) else lead
            paras.append([(first if i == 0 else lead) + r for i, r in enumerate(rows)] or [""])
        left = []
        while paras and len(left) + len(paras[0]) <= per:
            left += paras.pop(0)
        right = [r for q in paras for r in q]
        while right and not right[0]:
            right.pop(0)
        return left + [""] * (per - len(left)) + right

    def draw_controls(self, p, x0, x1):
        """操作頁：左邊按鍵表（按鍵黃色、說明白色），右邊小提示。"""
        keys, tips = CONTROLS.split(L("\n\n小提示\n", "\n\nTips\n"))
        mid = x0 + (x1 - x0) * 0.52
        top, bottom = 186, 628          # 看得到的範圍；超出去的行不畫，用 ↑↓／滾輪捲（使用者 12/10）
        s = self.help_scroll

        def put(xy, text, n, **kw):
            if top - 4 <= xy[1] - s and xy[1] - s + n <= bottom:
                p.text((xy[0], xy[1] - s), text, n, **kw)
        y = 192
        for ln in keys.split("\n"):
            k, _, desc = ln.strip().partition("　")
            desc = desc.strip("　 ")
            put((x0 + 50, y), k.strip(), 20, fill=YEL)
            for j, part in enumerate(p.wrap(desc, 20, mid - x0 - 230)):
                put((x0 + 190, y), part, 20)
                y += 29
            y += 3
        end = y
        put((mid, 192), L("小提示", "Tips"), 22, fill=YEL)
        y = 232
        for ln in tips.split("\n"):
            for j, part in enumerate(p.wrap(ln.lstrip("· "), 19, x1 - mid - 70)):
                put((mid + (0 if j == 0 else 18), y), ("·" if j == 0 else "") + part, 19)
                y += 28
            y += 6
        self.help_max = max(0, int(max(end, y) - bottom + 8))
        self.help_scroll = min(self.help_scroll, self.help_max)

    def draw_settings(self, p):
        p.shade(dim=150, warm=True)
        p.title((48, 30), 34)
        x0, x1 = p.W / 2 - 400, p.W / 2 + 400
        p.panel((x0, 100, x1, 660), a=220)
        p.text((p.W / 2, 145), L("設定", "Settings"), 40, anchor="mm")
        for i, (name, kind, v) in enumerate(self.setting_rows()):
            y = 192 + i * 43
            sel = i == self.sel["settings"]
            if sel:
                p.panel((x0 + 30, y - 14, x1 - 30, y + 40), a=40, r=10, col=(255, 255, 255), outline=(0, 0, 0, 0))
            p.text((x0 + 60, y), SET_NAME_EN.get(name, name) if EN else name, 26, fill=YEL if sel else WHITE)
            if kind == "slider":
                sx0, sx1 = x0 + 380, x0 + 680
                p.rrect((sx0, y + 10, sx1, y + 18), 4, fill=(90, 90, 100))
                p.rrect((sx0, y + 10, sx0 + (sx1 - sx0) * v, y + 18), 4, fill=YEL)
                cx = sx0 + (sx1 - sx0) * v
                p.ellipse((cx - 11, y + 3, cx + 11, y + 25), fill=(255, 255, 255))
                p.text((x1 - 60, y + 14), f"{int(round(v * 100))}", 22, anchor="rm")
                self.hit((x0 + 30, y - 14, x1 - 30, y + 40), lambda: None, ("settings", i))    # 整列先登記，滑桿才點得到
                self.hit((sx0 - 14, y - 10, sx1 + 14, y + 38), lambda i=i, a=sx0, b=sx1: self.start_drag(i, a, b),
                         ("settings", i))
            elif kind == "choice":
                # 整列的點擊區要先登記：點擊時是從最後登記的往前找，按鈕登記在後面才點得到（之前反過來，按鈕點不動）
                self.hit((x0 + 30, y - 14, x1 - 30, y + 40), lambda: None, ("settings", i))
                labels = ("50%", "75%", "100%") if name.startswith("渲染") else (L("低", "Low"), L("中", "Mid"), L("高", "High"))
                for j, qname in enumerate(labels):
                    bx = x0 + 450 + j * 100
                    on = j == v
                    p.rrect((bx, y + 1, bx + 80, y + 31), 14, fill=YEL if on else (70, 72, 84))
                    p.text((bx + 40, y + 16), qname, 20, fill=INK if on else (200, 200, 210), anchor="mm")
                    self.hit((bx, y - 6, bx + 80, y + 38), lambda i=i, j=j: self.set_row(i, j), ("settings", i))
            else:
                bx = x1 - 140
                p.rrect((bx, y + 1, bx + 80, y + 29), 14, fill=(80, 190, 110) if v else (90, 90, 100))
                cx = bx + 66 if v else bx + 14
                p.ellipse((cx - 11, y + 4, cx + 11, y + 26), fill=(255, 255, 255))
                p.text((bx - 14, y + 14), L("開", "On") if v else L("關", "Off"), 22, fill=GRY, anchor="rm")
                self.hit((x0 + 30, y - 14, x1 - 30, y + 40), lambda i=i: self.nudge(i, 1), ("settings", i))
        p.text((p.W / 2, 630), L("↑↓ 選擇　← → 調整　Esc 返回（自動儲存）", "↑↓ Select　← → Adjust　Esc Back (auto-saved)"), 20, fill=GRY, anchor="mm")

    # ---------- 雙人連線 ----------
    def draw_duo_mode(self, p):
        from pathlib import Path
        from versus import MODES, ROLE_NAME, ROUND
        p.shade(dim=150, warm=True)
        p.title((48, 30), 34)
        p.text((p.W / 2, 90), L("多人連線·選模式", "Multiplayer · Choose Mode"), 40, anchor="mm", stroke=1)
        p.text((p.W / 2, 132), L("大家連同一個 Wi-Fi 或手機熱點（躲貓貓最多 4 人）", "Everyone on the same Wi-Fi or phone hotspot (Hide & Seek: up to 4 players)"), 20, fill=GRY, anchor="mm")
        info = {"hide": (L("躲貓貓", "Hide & Seek"), [L("室友混在穿得一樣的同學裡翻考古題，再從出口溜", "Roommates blend in with look-alike students, grab past exams"), L("出去；2–4 人，可以 1 鬼對 3 室友或 2 對 2。", "and sneak out the exit. 2–4 players: 1 catcher vs 3 roommates, or 2 vs 2.")]),
                "patrol": (L("巡館", "Patrol"), [L("抓人的要裝成路人去抓 AI 室友，", "The catcher acts like a passerby to catch the AI roommate;"), L("館員從人群裡找出真人，指認錯 3 次就輸。", "the librarian finds the human in the crowd. 3 wrong calls and you lose.")])}
        cw, gap = 470, 40
        x0 = (p.W - (2 * cw + gap)) / 2
        photos = Path(__file__).parent / "photos"
        for i, mode in enumerate(("hide", "patrol")):
            x = x0 + i * (cw + gap)
            sel = i == self.sel["duo_mode"]
            name, lines = info[mode]
            a, b = MODES[mode]
            p.panel((x, 158, x + cw, 640), a=215 if sel else 150, r=18,
                    outline=YEL + (255,) if sel else None, width=4 if sel else 1)
            p.photo(photos / f"mode_{mode}{'_en' if EN else ''}.jpg", (x + 18, 176, x + cw - 18, 176 + (cw - 36) * 9 / 16), r=12)
            ty = 176 + (cw - 36) * 9 / 16 + 14
            p.text((x + 30, ty), name, 40, fill=YEL if sel else WHITE)
            p.text((x + cw - 30, ty + 18), L(f"一局 {ROUND[mode] // 60} 分鐘", f"{ROUND[mode] // 60} min per round"), 18, fill=GRY, anchor="rm")
            cy = ty + 56
            p.chip((x + 30, cy, x + 160, cy + 34), ROLE_NAME[a], 20, RED if a == "roommate" else BLU, fg=WHITE)
            p.text((x + 186, cy + 17), "vs", 22, anchor="mm")
            p.chip((x + 212, cy, x + 342, cy + 34), ROLE_NAME[b], 20, BLU if b == "catcher" else (150, 110, 220), fg=WHITE)
            if EN:                  # 英文比較長：整段照卡片寬度重新換行
                lines = p.wrap(" ".join(lines), 18, cw - 60)
            for k, ln in enumerate(lines):
                p.text((x + 30, cy + 48 + k * 28), ln, 18, fill=(225, 226, 232))
            self.hit((x, 158, x + cw, 640), lambda i=i: self.pick_duo_mode(i), ("duo_mode", i))
        p.text((p.W / 2, 672), L("← → 選擇　　Enter 下一步　　Esc 返回", "← → Select　　Enter Next　　Esc Back"), 18, fill=GRY, anchor="mm")

    def room_items(self):
        """開房／加入畫面能選的東西（鍵盤上下移動的順序）。"""
        rooms = self.duo.room_list() if self.duo else []
        extra = ["combo", "need"] if self.duo and self.duo.mode == "hide" else []
        return ["role0", "role1"] + extra + ["host"] + [("room", ip) for ip, _ in rooms] + ["ip", "join"]

    def draw_duo_room(self, p):
        from versus import COMBOS, MODE_NAME, MODES, ROLE_NAME, combo_name
        duo = self.duo
        mode = duo.mode
        p.shade(dim=150)
        p.title((48, 30), 34)
        p.text((p.W / 2, 115), MODE_NAME[mode].split(L("：", ":"))[0] + L("·開房間或加入", " · Host or Join"), 40, anchor="mm", stroke=1)
        items = self.room_items()
        cur = items[min(self.sel["duo_room"], len(items) - 1)]
        cw, gap = 510, 40
        lx = (p.W - (2 * cw + gap)) / 2
        rx = lx + cw + gap
        # 左：開房間
        p.panel((lx, 170, lx + cw, 600), a=210, r=18)
        p.text((lx + 35, 195), L("開房間", "Host a Room"), 36, fill=YEL)
        hide = mode == "hide"
        p.text((lx + 35, 248), L("你想當哪一邊？", "Which side do you want?"), 22, fill=GRY)
        half = (cw - 70 - 14) / 2
        for k, role in enumerate(MODES[mode]):     # 兩個選項並排
            x = lx + 35 + k * (half + 14)
            y = 282
            on = duo.host_pick == k
            colr = RED if role == "roommate" else (BLU if role == "catcher" else (150, 110, 220))
            p.panel((x, y, x + half, y + 54), a=60 if on else 25, r=12, col=(255, 255, 255),
                    outline=colr + (255,) if on else (YEL + (255,) if cur == f"role{k}" else (0, 0, 0, 0)),
                    width=3)
            p.ellipse((x + 18, y + 17, x + 38, y + 37), fill=colr)
            t = L("我當", "I'm ") + ROLE_NAME[role]
            p.text((x + 48, y + 27), t, next((n for n in range(24, 14, -1) if p.tw(t, n) <= half - 60), 14), anchor="lm")
            self.hit((x, y, x + half, y + 54), lambda k=k: self.room_pick_role(k), ("duo_room", f"role{k}"))
        if hide:            # 多人（使用者 12/13）：幾對幾、幾份考古題
            nc, nr = COMBOS[duo.combo_i]
            for key, y, label, value, fn in (
                    ("combo", 350, L("人數", "Players"), L(f"{combo_name(nc, nr)}（{nc + nr} 台電腦）", f"{combo_name(nc, nr)} ({nc + nr} computers)"), duo.cycle_combo),
                    ("need", 408, L("考古題", "Exams"), L(f"要拿 {duo.need} 份才能溜", f"Need {duo.need} to escape"), duo.cycle_need)):
                on = cur == key
                p.panel((lx + 35, y, lx + cw - 35, y + 48), a=45 if on else 22, r=12, col=(255, 255, 255),
                        outline=YEL + (255,) if on else (0, 0, 0, 0), width=2)
                p.text((lx + 55, y + 24), label, 22, fill=GRY, anchor="lm")
                p.text((lx + cw / 2 + 20, y + 24), f"←  {value}  →", 22, anchor="mm")
                self.hit((lx + 35, y, lx + 35 + (cw - 70) / 2, y + 48), lambda fn=fn: fn(-1), ("duo_room", key))
                self.hit((lx + 35 + (cw - 70) / 2, y, lx + cw - 35, y + 48), lambda fn=fn: fn(1), ("duo_room", key))
        else:
            p.text((lx + cw / 2, 390), L("巡館固定兩個人：抓人的 vs 館員", "Patrol is always 2 players: Catcher vs Librarian"), 20, fill=GRY, anchor="mm")
        hb = (lx + 35, 470, lx + cw - 35, 525)
        p.chip(hb, L("開房間", "Host"), 28, YEL if cur == "host" else (235, 190, 60))
        if cur == "host":
            p.rrect((hb[0] - 4, hb[1] - 4, hb[2] + 4, hb[3] + 4), 30, outline=WHITE, width=2)
        self.hit(hb, self.room_host, ("duo_room", "host"))
        p.text((lx + cw / 2, 565), L(f"這台電腦的 IP：{duo.my_ip()}", f"This computer's IP: {duo.my_ip()}"), 20, fill=GRY, anchor="mm")
        # 右：加入
        p.panel((rx, 170, rx + cw, 600), a=210, r=18)
        p.text((rx + 35, 195), L("加入", "Join"), 36, fill=YEL)
        rooms = duo.room_list()
        p.text((rx + 35, 252), L("找到的房間", "Rooms found") if rooms else L("找房間中……", "Searching for rooms…"), 22, fill=GRY)
        self.room_spin = None
        if not rooms:            # 空的時候：轉圈＋提示，不要一大片空白
            self.room_spin = self.to_ui(rx + cw / 2, 330)
            p.text((rx + cw / 2, 385), L("確認大家連同一個 Wi-Fi 或手機熱點", "Make sure everyone is on the same Wi-Fi or hotspot"), 19, fill=(225, 226, 232), anchor="mm")
            p.text((rx + cw / 2, 415), L("對方要先按「開房間」", "The other player must press \"Host\" first"), 18, fill=GRY, anchor="mm")
        for k, (ip, info) in enumerate(rooms[:3]):
            y = 290 + k * 74
            on = cur == ("room", ip)
            p.panel((rx + 35, y, rx + cw - 35, y + 62), a=55 if on else 22, r=12, col=(255, 255, 255),
                    outline=YEL + (255,) if on else (0, 0, 0, 0), width=2)
            p.text((rx + 55, y + 7), info.get("name", L("房間", "Room")), 24)
            mn = MODE_NAME.get(info.get("mode"), "").split(L("：", ":"))[0]
            sub = L(f"{mn}·他當{ROLE_NAME.get(info.get('role'), '?')}", f"{mn} · they're {ROLE_NAME.get(info.get('role'), '?')}") if mn else ""
            if info.get("size", 2) > 2 and info.get("combo"):
                sub = L(f"{mn}·{combo_name(*info['combo'])}·{info.get('n', 1)}/{info['size']} 人", f"{mn} · {combo_name(*info['combo'])} · {info.get('n', 1)}/{info['size']} players")
            from net import VERSION
            if info.get("ver") != VERSION:          # 使用者 12/18：版本不同先講，不要連進去才出怪問題
                p.text((rx + 55, y + 37), L("版本不同：兩台都要先 git pull", "Different version: both computers must git pull first"), 18, fill=(240, 110, 90))
            else:
                p.text((rx + 55, y + 37), sub, 18, fill=GRY)
            p.text((rx + cw - 55, y + 31), ip, 18, fill=GRY, anchor="rm")
            self.hit((rx + 35, y, rx + cw - 35, y + 62), lambda ip=ip: self.room_join(ip), ("duo_room", ("room", ip)))
        p.text((rx + 35, 470), L("找不到？直接輸入對方的 IP", "Can't find it? Type their IP"), 20, fill=GRY)
        fb = (rx + 35, 500, rx + cw - 160, 545)
        p.rrect(fb, 8, fill=(35, 38, 48, 255), outline=YEL if cur == "ip" else (90, 90, 100), width=2)
        caret = "｜" if cur == "ip" else ""
        p.text((fb[0] + 16, 522), duo.ip_text + caret, 22, anchor="lm")
        self.hit(fb, lambda: self.room_focus("ip"), ("duo_room", "ip"))
        jb = (rx + cw - 145, 500, rx + cw - 35, 545)
        p.chip(jb, L("加入", "Join"), 22, YEL if cur == "join" else (235, 190, 60))
        self.hit(jb, lambda: self.room_join(None), ("duo_room", "join"))
        if duo.status:
            p.text((p.W / 2, 630), duo.status, 20, fill=(255, 170, 90), anchor="mm")
        p.text((p.W / 2, 670), L("↑↓ 選擇　Enter 確定　直接打數字輸入 IP　Esc 回上一步", "↑↓ Select　Enter Confirm　Type digits for IP　Esc Back"), 18, fill=GRY, anchor="mm")

    def draw_duo_wait(self, p):
        from versus import MODE_NAME, ROLE_NAME
        duo = self.duo
        p.shade(dim=160)
        p.title((48, 30), 34)
        x0, x1 = p.W / 2 - 330, p.W / 2 + 330
        p.panel((x0, 160, x1, 580), a=215, r=20)
        mode = MODE_NAME[duo.mode].split(L("：", ":"))[0]
        if duo.waiting == "host" and duo.size > 2:
            from versus import combo_name
            p.text((p.W / 2, 215), L(f"房間開好了，等大家加入……（{len(duo.joined) + 1}/{duo.size} 人）", f"Room ready, waiting for players… ({len(duo.joined) + 1}/{duo.size})"), 34, anchor="mm")
            p.text((p.W / 2, 400), L("其他人在「加入」會看到這個房間，或輸入", "Others will see this room under \"Join\", or can type"), 22, fill=GRY, anchor="mm")
            p.text((p.W / 2, 452), duo.my_ip(), 48, fill=YEL, anchor="mm")
            p.text((p.W / 2, 510), L(f"{mode}·{combo_name(*duo.combo)}·你當{ROLE_NAME[duo.my_role]}·考古題 {duo.need} 份", f"{mode} · {combo_name(*duo.combo)} · you're {ROLE_NAME[duo.my_role]} · {duo.need} past exams"),
                   22, fill=GRY, anchor="mm")
            p.text((p.W / 2, 548), L("人到齊就自動進選角大廳。Mac 問「允許傳入連線」、Windows 跳防火牆，請按允許", "The lobby opens when everyone's in. If Mac asks about incoming connections or Windows Firewall pops up, click Allow"), 17,
                   fill=GRY, anchor="mm")
        elif duo.waiting == "host":
            p.text((p.W / 2, 215), L("房間開好了，等對方加入……", "Waiting for the other player…"), 34, anchor="mm")
            p.text((p.W / 2, 400), L("對方在「加入」會看到這個房間，或輸入", "They will see this room under \"Join\", or can type"), 22, fill=GRY, anchor="mm")
            p.text((p.W / 2, 452), duo.my_ip(), 48, fill=YEL, anchor="mm")
            p.text((p.W / 2, 510), L(f"{mode}·你當{ROLE_NAME[duo.my_role]}", f"{mode} · you're {ROLE_NAME[duo.my_role]}"), 22, fill=GRY, anchor="mm")
            p.text((p.W / 2, 548), L("Mac 問「允許傳入連線」、Windows 跳防火牆，請按允許", "If Mac asks about incoming connections or Windows Firewall pops up, click Allow"), 17, fill=GRY, anchor="mm")
        else:
            p.text((p.W / 2, 215), L("連線中……", "Connecting…"), 34, anchor="mm")
            p.text((p.W / 2, 452), duo.join_ip or "", 40, fill=YEL, anchor="mm")
            p.text((p.W / 2, 510), duo.status or "", 22, fill=GRY, anchor="mm")
        p.text((p.W / 2, 620), L("Esc 取消", "Esc Cancel"), 20, fill=GRY, anchor="mm")
        bx, by = self.to_ui(p.W / 2, 315)
        self.spinner.position = (bx, by)
        self.spinner.scale = 80 / 720

    # ---------- 動作 ----------
    def activate_main(self, i):
        self.sel["main"] = i
        if i == 0:              # 用順序判斷（英文版名字不一樣）：單人、多人、說明、設定、排行榜、離開
            self.go("diff")
        elif i == 1:
            if self.duo:
                self.duo.open()
        elif i == 2:
            self.go("help")
        elif i == 3:
            self.go("settings")
        elif i == 4:
            self.board_tab = list(DIFFICULTIES).index(self.difficulty)
            self.go("board")
        else:
            self.on_quit()

    def pick_diff(self, i):
        self.sel["diff"] = i
        self.difficulty = list(DIFFICULTIES)[i]
        self.sound("click")
        self.start()

    def set_tab(self, i):
        self.tab = i % len(HELP_TABS)
        self.help_scroll = 0
        self.sound("tick")
        self.dirty = True

    def scroll_help(self, dy):
        v = max(0, min(self.help_max, self.help_scroll + dy))
        if v != self.help_scroll:
            self.help_scroll = v
            self.dirty = True

    def start_drag(self, i, a, b):
        self.drag = (i, a, b)
        self.sel["settings"] = i
        self.dirty = True

    def pick_duo_mode(self, i):
        self.sel["duo_mode"] = i
        self.duo.pick(("hide", "patrol")[i])
        self.go("duo_room")

    def room_pick_role(self, k):
        self.duo.host_pick = k
        self.room_focus(f"role{k}")

    def room_focus(self, item):
        items = self.room_items()
        if item in items:
            self.sel["duo_room"] = items.index(item)
        self.dirty = True

    def room_host(self):
        self.duo.host(self.duo.host_pick)

    def room_join(self, ip):
        self.duo.join(ip)

    # ---------- 輸入 ----------
    def input(self, key):
        if not self.root.enabled:
            return
        sc = self.screen
        if key == "left mouse down":
            pos = self.mouse_base()
            for box, fn, _ in reversed(self.hits):
                if box[0] <= pos[0] <= box[2] and box[1] <= pos[1] <= box[3]:
                    fn()
                    return
            return
        if key == "left mouse up":
            self.drag = None
            return
        if sc == "help" and key in ("scroll up", "scroll down"):      # 滑鼠滾輪捲說明頁
            self.scroll_help(-60 if key == "scroll up" else 60)
            return
        if key.endswith(" up") or key.startswith(("mouse", "scroll")) or key.endswith("hold"):
            return
        up = key in ("up arrow", "w")
        down = key in ("down arrow", "s")
        left = key in ("left arrow", "a")
        right = key in ("right arrow", "d")
        ok = key in ("enter", "space", "e")
        esc = key in ("escape", "backspace") and not (sc == "duo_room" and key == "backspace")
        if sc == "title":
            self.leave_title()
        elif sc == "board":
            if left or right:
                self.set_board(self.board_tab + (-1 if left else 1))
            elif esc or ok:
                self.go("main")
        elif sc == "main":
            if up or down:
                self.move("main", -1 if up else 1, len(MAIN_ITEMS))
            elif ok:
                self.activate_main(self.sel["main"])
            elif esc:
                self.go("title")
        elif sc == "diff":
            if left or right:
                self.move("diff", -1 if left else 1, 3)
            elif ok:
                self.pick_diff(self.sel["diff"])
            elif esc:
                self.go("main")
        elif sc == "help":
            if up or down:
                self.scroll_help(-60 if up else 60)
            elif left or right:
                self.set_tab(self.tab + (-1 if left else 1))
            elif esc or ok:
                self.go("main")
        elif sc == "settings":
            n = len(self.setting_rows())
            if up or down:
                self.move("settings", -1 if up else 1, n)
            elif left or right:
                self.nudge(self.sel["settings"], -1 if left else 1)
            elif ok:
                i = self.sel["settings"]
                if self.setting_rows()[i][1] == "toggle":
                    self.nudge(i, 1)
            elif esc:
                if self.overlay_back:
                    back, self.overlay_back = self.overlay_back, None
                    self.hide()
                    self.screen = "main"
                    back()
                else:
                    self.go("main")
        elif sc == "duo_mode":
            if left or right:
                self.move("duo_mode", -1 if left else 1, 2)
            elif ok:
                self.pick_duo_mode(self.sel["duo_mode"])
            elif esc:
                self.go("main")
        elif sc == "duo_room":
            items = self.room_items()
            cur = items[min(self.sel["duo_room"], len(items) - 1)]
            if key in "0123456789." and len(key) == 1:
                self.duo.type_ip(key)
                self.room_focus("ip")
            elif key == "backspace":
                self.duo.type_ip(None)
                self.room_focus("ip")
            elif up or down or key == "tab":
                self.move("duo_room", -1 if up else 1, len(items))
            elif (left or right) and cur in ("role0", "role1"):
                self.room_pick_role(1 if right else 0)
            elif (left or right) and cur in ("combo", "need"):
                (self.duo.cycle_combo if cur == "combo" else self.duo.cycle_need)(1 if right else -1)
                self.sound("tick")
            elif ok:
                if cur in ("role0", "role1"):
                    self.room_pick_role(int(cur[-1]))
                    self.room_focus("host")
                elif cur in ("combo", "need"):
                    (self.duo.cycle_combo if cur == "combo" else self.duo.cycle_need)(1)
                    self.sound("tick")
                elif cur == "host":
                    self.room_host()
                elif cur in ("ip", "join"):
                    self.room_join(None)
                else:
                    self.room_join(cur[1])
            elif key == "escape":
                self.duo.cancel()
                self.go("duo_mode")
        elif sc == "duo_wait":
            if key == "escape":
                self.duo.cancel()
                self.go("duo_room")

    def move(self, which, step, n):
        self.sel[which] = (self.sel[which] + step) % n
        self.sound("tick")
        self.dirty = True

    def mouse_base(self):
        from ursina import application
        win = application.base.win
        pt = win.get_pointer(0)
        if not pt.in_window or win.getXSize() == 0:
            return self.last_mouse or (-1, -1)
        # 用視窗「真正的」大小換算（Windows 有螢幕縮放時 Ursina 記的 window.size 可能不準，選取會對不到滑鼠）
        fx, fy = pt.get_x() / win.getXSize(), pt.get_y() / win.getYSize()
        real = win.getXSize() / win.getYSize()
        return (((fx - 0.5) * real + window.aspect_ratio / 2) * 720, fy * 720)

    # ---------- 每幀 ----------
    def update(self):
        """背景鏡頭：在走道裡極慢地往前飄，左右輕輕晃。介面有變才重畫。"""
        from ursina import mouse
        self.t += time.dt
        if self.overlay_back is None:
            self.aim_camera(forward=min(self.t * 0.08, 3.0), sway=math.sin(self.t * 0.25) * 6)
        if self.fade_t > 0:
            self.fade_t = max(0.0, self.fade_t - time.dt)
            self.fader.color = color.rgba32(0, 0, 0, int(200 * self.fade_t / 0.22))
        pos = self.mouse_base()
        if self.drag:
            i, a, b = self.drag
            if mouse.left:
                v = round(max(0.0, min(1.0, (pos[0] - a) / (b - a))) * 20) / 20
                if abs(v - self.setting_rows()[i][2]) > 1e-3:
                    self.set_row(i, v)
            else:
                self.drag = None
        prev, self.last_mouse = self.last_mouse, pos
        if prev is not None and abs(pos[0] - prev[0]) + abs(pos[1] - prev[1]) > 1:   # 滑鼠真的動了才換選取
            for box, _, key in reversed(self.hits):
                if key and box[0] <= pos[0] <= box[2] and box[1] <= pos[1] <= box[3]:
                    self.hover(key)
                    break
        if self.screen == "duo_room" and self.duo:
            sig = (tuple(ip for ip, _ in self.duo.room_list()), self.duo.status)
            if sig != getattr(self, "_room_sig", None):
                self._room_sig = sig
                self.dirty = True
        if self.screen == "duo_wait" and self.duo:
            sig = self.duo.status
            if sig != getattr(self, "_wait_sig", None):
                self._wait_sig = sig
                self.dirty = True
        if self.dirty:
            self.render()
        elif self.screen == "main" and pos == prev:
            self.prewarm_main()
        self.clock.enabled = self.screen == "title"
        if self.clock.enabled and self.clock_sig != max(0, 120 - int(self.t)):
            self.clock_sig = max(0, 120 - int(self.t))
            upload(self.clock, self._clock_img(self.clock_sig), self._clock_tex)
        self.update_logo()
        self.blink.enabled = self.screen == "title"
        if self.blink.enabled:
            self.blink.color = color.rgba(1, 1, 1, 0.45 + 0.55 * abs(math.sin(self.t * 2.2)))
        spin_room = self.screen == "duo_room" and getattr(self, "room_spin", None)
        if spin_room:
            self.spinner.position = self.room_spin
            self.spinner.scale = 56 / 720
        self.spinner.enabled = self.screen == "duo_wait" or bool(spin_room)
        if self.spinner.enabled:
            self.spinner.rotation_z = (self.t * 300) // 30 * 30

    def hover(self, key):
        which, i = key
        if which == "tab":
            return
        if which == "duo_room":
            items = self.room_items()
            if i not in items:
                return
            i = items.index(i)
        if self.sel.get(which) != i:
            self.sel[which] = i
            self.sound("tick")
            self.dirty = True
