"""畫面下方的對話框：誰在說話、說什麼，可以接一題選擇題。

talk(lines, quiz=None, on_right=None, on_wrong=None, on_done=None)
· lines：[(說話的人, 台詞), ...]，空白鍵／E／Enter／點一下 下一句
· quiz：(題目, [選項], 正確索引)，最後一句講完出題，按 1–4 作答
"""
from ursina import Entity, Text, application, camera, color, mouse, time, window

from lang import EN, L
import quizpanel
from hud import card_tex

COLORS = {"你": (230, 120, 30), "室友": (70, 120, 200), "館員": (40, 130, 90), "旁白": (120, 120, 128),
          "教授": (130, 80, 160), "學生": (60, 140, 160), "市民": (160, 110, 60), "櫃臺館員": (40, 130, 90)}
# 英文版的說話人名字（lang.L）用同樣的顏色
COLORS.update({"You": COLORS["你"], "Roommate": COLORS["室友"], "Librarian": COLORS["館員"], "Narrator": COLORS["旁白"],
               "Professor": COLORS["教授"], "Student": COLORS["學生"], "Citizen": COLORS["市民"],
               "Counter Librarian": COLORS["櫃臺館員"]})
# 說話人的名字在程式裡用中文當 key（路人種類、劇情台詞），英文版顯示時換成英文
SPEAKER_EN = {"你": "You", "室友": "Roommate", "館員": "Librarian", "旁白": "Narrator", "教授": "Professor",
              "學生": "Student", "市民": "Local", "櫃臺館員": "Counter Librarian"}


def speaker(who):
    return SPEAKER_EN.get(who, who) if EN else who


def text_width(s):
    """畫面上大概佔幾個半形字寬（中文算 2）。"""
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in s)


def wrap(s, width=L(64, 84)):
    """照畫面寬度換行（中文算 2 格）；英文程式碼盡量在空白處斷，不切在字中間。"""
    out = []
    for line in s.split("\n"):
        cur = ""
        for ch in line:
            if text_width(cur + ch) > width:
                cut = cur.rfind(" ")
                if cut > len(cur) // 2 and all(ord(c) < 0x2E80 for c in cur[cut:]):
                    out.append(cur[:cut])
                    cur = cur[cut + 1:]
                else:
                    out.append(cur)
                    cur = ""
            cur += ch
        out.append(cur)
    return "\n".join(out)


class Dialog:
    def __init__(self):
        self.root = Entity(parent=camera.ui, z=-0.65, enabled=False)
        Entity(parent=self.root, model="quad", texture=card_tex(1.5, 0.27, (16, 17, 23, 235)), position=(0, -0.33),
               scale=(1.5, 0.27))     # 使用者 12/20 優化 UI：圓角深色卡片
        self.name_bg = Entity(parent=self.root, model="quad", position=(-0.6, -0.18), scale=(0.2, 0.055), z=-0.01)
        self.name = Text(parent=self.root, position=(-0.6, -0.18), origin=(0, 0), scale=1.2, color=color.white, z=-0.02)
        self.text = Text(parent=self.root, position=(-0.7, -0.235), scale=1.35, color=color.rgb32(240, 236, 226),
                         line_height=1.25, z=-0.02)
        self.tip = Text(parent=self.root, position=(0.72, -0.45), origin=(0.5, 0), scale=0.75, z=-0.02,
                        color=color.rgb32(170, 170, 170))
        self.lines, self.i, self.shown = [], 0, 0.0
        self.quiz = None
        self.asking = False
        self.lock = 0.0
        self.cb = {}
        self.box = [e for e in self.root.children]          # 下方對話框（答題時藏起來）
        self.panel = Entity(parent=camera.ui, model="quad", z=-0.7, enabled=False)   # 答題卡（quizpanel 畫的圖）
        self.holder = {}
        self.font_path = None   # main 設定
        self.player = None      # main 設定：答題時放開滑鼠、答完再鎖回去
        self.title = None
        self.hover = -1
        self.picked = -1
        self.result = 0.0
        self.boxes = []
        Entity(parent=self.root, update=self.update)

    @property
    def active(self):
        return self.root.enabled

    def talk(self, lines, quiz=None, on_right=None, on_wrong=None, on_done=None, lock=0.6, title=None):
        self.title = title       # 答題卡左上角：科目（例：普通物理、離散數學的考古題）
        self.lines, self.i, self.shown = list(lines), 0, 0.0
        self.quiz, self.asking = quiz, False
        self.cb = dict(right=on_right, wrong=on_wrong, done=on_done)
        self.lock = lock         # 剛打開的一下子不吃按鍵：狂按 E 痛扁時不會不小心跳過對話
        self.root.enabled = True
        self.show_line()

    def show_line(self):
        who, _ = self.lines[self.i]
        self.name.text = speaker(who)
        self.name_bg.color = color.rgb32(*COLORS.get(who, (90, 90, 96)))
        self.name_bg.scale_x = 0.05 + sum(0.045 if ord(ch) > 0x2E80 else 0.024 for ch in speaker(who))
        self.name_bg.texture = card_tex(self.name_bg.scale_x, 0.055, (255, 255, 255, 255), None, r=0.014)
        self.tip.text = L("空白鍵／E：下一句", "Space / E: next")
        self.shown = 0.0

    def ask(self):
        """出題：藏起下方對話框，畫面中間換成答題卡（使用者 12/8：題目原本擠成一坨，看不清楚）。"""
        self.asking = True
        self.shown = 999
        self.hover = self.picked = -1
        self.result = 0.0
        for e in self.box:
            e.enabled = False
        self.who = self.lines[-1][0] if self.lines else ""
        self.release_mouse()
        self.panel.enabled = True
        self.draw_panel()

    def draw_panel(self):
        q, options, right = self.quiz
        k = max(1.0, min(2.0, window.size[1] / 720)) if window.size else 1.0
        who = self.title or speaker(self.who)
        col = (60, 110, 170) if self.title else COLORS.get(self.who, (90, 90, 96))
        img, self.boxes = quizpanel.render(self.font_path, window.aspect_ratio, k, who, col, q, options,
                                           hover=self.hover, picked=self.picked, answer=right,
                                           tag=bool(self.title),
                                           code=None if not self.title else ("程式" in self.title or "Programming" in self.title))
        self.panel.scale = (window.aspect_ratio, 1)
        quizpanel.upload(self.panel, img, self.holder)

    def release_mouse(self):
        if self.player is not None:
            self.player.look_locked = True
            self.player.relative = False
        mouse.enabled = True
        mouse.locked = False
        mouse.visible = True

    def grab_mouse(self):
        if self.player is not None:
            self.player.look_locked = False
            if self.player.enabled and not application.paused:
                mouse.locked = True
                mouse.enabled = False
                self.player.grab_mouse()

    def mouse_pos(self):
        """滑鼠在 720 基準座標的位置（跟 quizpanel 的框同一套）。"""
        win = application.base.win if application.base else None
        if not win or win.getXSize() == 0:
            return None
        pt = win.get_pointer(0)
        if not pt.in_window:
            return None
        fx, fy = pt.get_x() / win.getXSize(), pt.get_y() / win.getYSize()
        return fx * 720 * window.aspect_ratio, fy * 720

    def option_at(self, pos):
        if pos is None:
            return -1
        return next((i for i, b in enumerate(self.boxes) if b[0] <= pos[0] <= b[2] and b[1] <= pos[1] <= b[3]), -1)

    def answer(self, k):
        """選了第 k 個：先亮綠／紅 0.8 秒再關。"""
        self.picked = k
        self.result = 0.8
        self.draw_panel()

    def reset(self):
        """回合被打斷（被抓、斷線、回大廳）：直接收掉對話框和答題卡，不跑任何答題結果。"""
        self.root.enabled = False
        self.panel.enabled = False
        for e in self.box:
            e.enabled = True
        self.asking = False
        self.picked = -1
        self.result = 0.0
        self.cb = {}
        self.quiz = None
        if self.player is not None:
            self.player.look_locked = False

    def close(self, which):
        self.root.enabled = False
        if self.panel.enabled:
            self.panel.enabled = False
            for e in self.box:
                e.enabled = True
            self.grab_mouse()
        self.asking = False
        fn = self.cb.get(which)
        done = self.cb.get("done")
        self.cb = {}
        if fn:
            fn()
        if done and which != "done":
            done()
        elif done and which == "done":
            pass

    def input(self, key):
        if self.lock > 0:
            return
        if self.asking:
            if self.picked >= 0:
                return
            if key in "1234" and len(key) == 1:
                k = int(key) - 1
                if k < len(self.quiz[1]):
                    self.answer(k)
            elif key == "left mouse down":
                k = self.option_at(self.mouse_pos())
                if k >= 0:
                    self.answer(k)
            return
        if key not in ("space", "enter", "e", "left mouse down"):
            return
        words = self.lines[self.i][1]
        if self.shown < len(words):
            self.shown = len(words)
            return
        self.i += 1
        if self.i < len(self.lines):
            self.show_line()
        elif self.quiz:
            self.ask()
        else:
            self.close("done")

    def update(self):
        self.lock -= time.dt
        if self.asking:
            if self.picked >= 0:
                self.result -= time.dt
                if self.result <= 0:
                    self.close("right" if self.picked == self.quiz[2] else "wrong")
                return
            h = self.option_at(self.mouse_pos())
            if h != self.hover:
                self.hover = h
                self.draw_panel()
            return
        if not self.lines:
            return
        words = self.lines[self.i][1]
        self.shown = min(len(words), self.shown + time.dt * L(30, 60))      # 英文字母多，打字快一點
        if EN:                 # 先排好整句再一個一個出現，不然打到一半的單字會跳到下一行
            self.text.text = wrap(words)[:int(self.shown)]
        else:
            self.text.text = wrap(words[:int(self.shown)])
