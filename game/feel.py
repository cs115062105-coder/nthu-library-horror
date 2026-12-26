"""遊戲手感（回饋：跟市面上的遊戲比，缺的是手感）：
· Tension：被館員盯上時畫面泛紅、心跳聲、音樂變快
· Tutorial：開局 5 步的新手教學（邊玩邊教，空白鍵或 Tab 跳過）
· FightFX：痛扁時的爆炸星、畫面震動、最後一拳慢動作、連擊數
· Results：破關後的評分＋本機排行榜（可以輸入名字）
· PauseScreen：暫停選單（跟主選單同一個樣式，右邊看目前線索和下一步）
介面都用 menu.Painter 畫成圖片貼上去。
"""
from lang import EN, L, diff_name, outfit_en
import json
import math
import random
import time as _time
from pathlib import Path

from ursina import Audio, Entity, Text, Texture, Vec3, application, camera, color, mouse, time, window

from ursina.shaders import unlit_shader

from menu import GRY, INK, RED, WHITE, YEL, MAIN_ITEMS, Painter


def tex(img):
    return Texture(img, filtering="bilinear")


def vignette_img(rgb, w=256, h=144, power=1.6):
    from PIL import Image
    img = Image.new("RGBA", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            dx, dy = (x - w / 2) / (w / 2), (y - h / 2) / (h / 2)
            d = min(1.0, math.sqrt(dx * dx * 0.85 + dy * dy * 1.1))
            px[x, y] = rgb + (int(255 * max(0.0, (d - 0.35) / 0.65) ** power),)
    return img


# ---------------------------------------------------------------- 被館員盯上
class Tension:
    def __init__(self, game):
        self.g = game
        self.level = 0.0
        self.spike = 0.0
        self.check_t = 0.0
        self.seen = False
        self.vig = Entity(parent=camera.ui, model="quad", z=0.4, texture=tex(vignette_img((200, 20, 20))),
                          color=color.rgba(1, 1, 1, 0), enabled=False)
        p = Painter(game.font_path, 460 / 720, 2.0)
        p.panel((4, 4, 456, 124), a=205, r=16, col=(30, 4, 4))
        p.text((28, 18), L("！ 被館員盯上了", "! The librarian is onto you"), 40, fill=(255, 90, 80))
        p.text((28, 76), L("快躲起來，或安靜走開", "Hide, or walk away quietly"), 24, fill=WHITE)
        self.banner = Entity(parent=camera.ui, model="quad", z=-0.05, texture=tex(p.img.crop((0, 0, 920, 260))),
                             scale=(460 / 720, 130 / 720), color=color.rgba(1, 1, 1, 0), enabled=False)
        self.beat = None
        try:
            import sfx
            self.beat = Audio(sfx.generate()["heartbeat"], loop=True, autoplay=False, volume=0)
        except Exception:
            pass
        self.beating = False

    def warned(self):
        self.spike = 2.5

    def reset(self):
        self.level = self.spike = 0.0
        self.apply()

    def target(self):
        g = self.g
        lib = g.librarian
        if g.hidden or not lib.root.enabled:
            return 0.0
        d = (lib.root.position - g.player.position).length()
        if lib.lookout is not None and d < 16:
            return 1.0
        if d < g.cfg["sight"]:
            self.check_t -= time.dt
            if self.check_t <= 0:
                self.check_t = 0.25
                self.seen = lib.sees_player()
            return 0.55 if self.seen else 0.0
        self.seen = False
        return 0.0

    def update(self, active):
        t = self.target() if active else 0.0
        if self.spike > 0:
            self.spike -= time.dt
            t = max(t, 1.0)
        k = min(1.0, time.dt * (3.0 if t > self.level else 1.2))
        self.level += (t - self.level) * k
        self.apply()

    def apply(self):
        g, lv = self.g, self.level
        on = lv > 0.02
        self.vig.enabled = on
        if on:
            self.vig.scale = (window.aspect_ratio, 1)
            self.vig.color = color.rgba(1, 1, 1, min(0.85, lv * 0.85) * (0.85 + 0.15 * math.sin(_time.time() * 7)))
        a = max(0.0, min(1.0, (lv - 0.5) * 2.5))
        self.banner.enabled = a > 0.01
        if self.banner.enabled:
            self.banner.color = color.rgba(1, 1, 1, a)
            self.banner.position = (-window.aspect_ratio / 2 + 0.04 + 0.32, 0.12)
        if self.beat:
            if on and not self.beating:
                self.beat.play()
                self.beating = True
            elif not on and self.beating:
                self.beat.stop()
                self.beating = False
            self.beat.volume = lv * 0.8 * getattr(g, "sfx_volume", 1.0)
        if g.bgm:
            try:
                g.bgm.pitch = 1.0 + 0.12 * lv
            except Exception:
                pass


# ---------------------------------------------------------------- 新手教學
STEPS = [
    (L("移動和看四周", "Move and look around"), L("用滑鼠看四周，按 W A S D 走走看", "Look around with the mouse, walk with W A S D"), ["W", "A", "S", "D"], L("走幾步", "Walk a few steps")),
    (L("躡手躡腳地走", "Tiptoe"), L("按住 Ctrl 走路，一點聲音都沒有（館員聽不到）", "Hold Ctrl while walking to make no sound at all (the librarian can't hear you)"), ["Ctrl", "+", "W"], L("躡手躡腳走幾步", "Tiptoe a few steps")),
    (L("小地圖", "Minimap"), L("按 M 放大小地圖，看每一區的名字；再按 M 關掉", "Press M to enlarge the minimap and read each area's name; press M again to close it"), ["M"], L("按一下 M", "Press M once")),
    (L("跟著黃色箭頭", "Follow the yellow arrow"), L("畫面上方的黃色箭頭指向下一步，跟著走到櫃臺", "The yellow arrow at the top points to the next step. Follow it to the counter"), [], L("走到地上的黃圈", "Walk to the yellow circle on the floor")),
    (L("跟人說話", "Talk to people"), L("靠近櫃臺的館員按 E 說話，問室友今天預約了什麼", "Walk up to the librarian at the counter and press E to ask what your roommate reserved today"), ["E"], L("按 E", "Press E")),
]


def ring_img(alpha=1.0):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 248, 248), outline=(255, 206, 64, int(235 * alpha)), width=18)
    d.ellipse((60, 60, 196, 196), fill=(255, 206, 64, int(70 * alpha)))
    return img


class Tutorial:
    def __init__(self, game):
        self.g = game
        self.active = False
        self.step = 0
        self.card = Entity(parent=camera.ui, model="quad", z=-0.1, enabled=False)
        self.ring = Entity(model="quad", rotation_x=90, texture=tex(ring_img()), enabled=False, double_sided=True,
                           shader=unlit_shader)
        self.ring2 = Entity(model="quad", rotation_x=90, texture=tex(ring_img(0.5)), enabled=False, double_sided=True,
                            shader=unlit_shader)
        self.label = Text(parent=camera.ui, text="", origin=(0, 0), enabled=False, scale=1.0,
                          color=color.rgb32(255, 206, 64))
        self.moved = 0.0
        self.last = None
        self.done_t = 0.0

    def start(self):
        self.active = True
        self.step = 0
        self.moved = 0.0
        self.last = None
        self.done_t = 0.0
        self.render()

    def stop(self):
        self.active = False
        self.card.enabled = self.ring.enabled = self.ring2.enabled = self.label.enabled = False

    def render(self, done=False):
        title, desc, keys, goal = STEPS[self.step]
        p = Painter(self.g.font_path, 560 / 720, 2.0)
        h = 200 if len(p.wrap(desc, 20, 510)) < 2 else 214      # 說明兩行時卡片高一點，按鍵才不會貼到底
        p.panel((4, 4, 556, h - 4), a=235, r=18)
        p.chip((24, 18, 160, 48), L(f"教學 {self.step + 1} / {len(STEPS)}", f"Tutorial {self.step + 1} / {len(STEPS)}"), 18, YEL)
        for k in range(len(STEPS)):
            p.ellipse((460 + k * 16, 28, 470 + k * 16, 38), fill=YEL if k <= self.step else (90, 90, 100))
        p.text((24, 60), (L("好！", "Nice!") if done else "") + title, 28, fill=(120, 230, 140) if done else WHITE)
        lines = p.wrap(desc, 20, 510)[:2]
        for j, ln in enumerate(lines):
            p.text((24, 100 + j * 27), ln, 20, fill=(220, 222, 230))
        x, y = 24, 100 + 27 * len(lines) + 10
        for k in keys:
            if k == "+":
                p.text((x + 4, y + 16), "＋", 20, anchor="lm")
                x += 34
                continue
            w = max(40, p.tw(k, 20) + 24)
            p.rrect((x, y, x + w, y + 32), 7, fill=(245, 245, 245), outline=(120, 120, 130), width=2)
            p.text((x + w / 2, y + 16), k, 20, fill=(30, 30, 30), anchor="mm")
            x += w + 10
        p.text((x + (8 if keys else 0), y + 16), goal, 18, fill=GRY, anchor="lm")
        p.text((540, h - 12), L("空白鍵跳過教學", "Space: skip tutorial"), 15, fill=GRY, anchor="rb")
        self.card.texture = tex(p.img.crop((0, 0, int(560 * 2), int(h * 2))))
        self.card.scale = (560 / 720, h / 720)
        self.card.position = (0, -0.5 + 0.222 + h / 720 / 2)      # 下面留給提示框
        self.card.enabled = True

    def next(self):
        self.g.play("click")
        self.done_t = 0.9
        self.render(done=True)

    def input(self, key):
        if not self.active:
            return False
        if key == "tab":
            self.stop()
            self.g.show_hint(L("跳過教學。卡住的話看上方黃色箭頭，Esc 暫停可以看目前線索。", "Tutorial skipped. If you're stuck, follow the yellow arrow at the top. Press Esc to pause and see your clues."), 3)
            return True
        if self.done_t > 0:
            return False
        if self.step == 2 and key == "m":
            self.next()
        return False

    def update(self):
        if not self.active:
            return
        g = self.g
        if g.state != "play" or g.cleared:
            self.card.enabled = self.ring.enabled = self.ring2.enabled = self.label.enabled = False
            return
        self.card.enabled = True
        if self.done_t > 0:
            self.done_t -= time.dt
            if self.done_t <= 0:
                self.step += 1
                if self.step >= len(STEPS):
                    self.stop()
                    g.show_hint(L("教學完成！接下來照左上角的目標走。", "Tutorial complete! Now follow the goal in the top left."), 3)
                    return
                self.moved = 0.0
                self.render()
            return
        pos = g.player.position
        if self.last is not None:
            d = (pos - self.last)
            d.y = 0
            step = d.length() if d.length() < 1 else 0
        else:
            step = 0
        self.last = Vec3(pos)
        if self.step == 0:
            self.moved += step
            if self.moved > 3:
                self.next()
        elif self.step == 1:
            if g.sneaking:
                self.moved += step
            if self.moved > 1.5:
                self.next()
        tgt = g.help_target() if self.step == 3 else None
        show = tgt is not None and self.step == 3
        self.ring.enabled = self.ring2.enabled = self.label.enabled = show
        if show:
            gp = Vec3(tgt.x, 0.03, tgt.z)
            s = 2.2 + 0.2 * math.sin(_time.time() * 4)
            self.ring.position, self.ring.scale = gp, (s, s, s)
            self.ring2.position, self.ring2.scale = gp + Vec3(0, 0.01, 0), (s * 0.6, s * 0.6, s * 0.6)
            sp = world_to_ui(gp + Vec3(0, 1.4, 0))
            self.label.enabled = sp is not None
            if sp is not None:
                self.label.position = sp
                self.label.text = L("走到這裡", "Walk here")
            if (Vec3(pos.x, 0, pos.z) - Vec3(tgt.x, 0, tgt.z)).length() < 2.6:
                self.next()
        if self.step == 4 and g.dialog.active:
            self.next()


def world_to_ui(p):
    """世界座標 → camera.ui 座標（在鏡頭後面回傳 None）。"""
    base = application.base
    rel = base.cam.getRelativePoint(base.render, p)
    if rel[1] <= 0.1:
        return None
    lens = camera.lens
    from panda3d.core import Point2, Point3
    p2 = Point2()
    if not lens.project(Point3(rel[0], rel[1], rel[2]), p2):
        return None
    return (p2[0] * window.aspect_ratio / 2, p2[1] / 2)


# ---------------------------------------------------------------- 痛扁打擊感
def burst_img(word, font_path):
    from PIL import Image, ImageDraw
    from textures import _font
    s = 360
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = s / 2
    rng = random.Random(word)
    for k in range(26):
        a = k / 26 * 2 * math.pi + rng.uniform(-.06, .06)
        r1, r2 = rng.uniform(60, 80), rng.uniform(140, 178)
        d.polygon([(c + math.cos(a) * r1, c + math.sin(a) * r1), (c + math.cos(a + .05) * r2, c + math.sin(a + .05) * r2),
                   (c + math.cos(a - .05) * r2, c + math.sin(a - .05) * r2)], fill=(255, 255, 255, 170))
    star = []
    for k in range(16):
        a = k / 16 * 2 * math.pi
        r = 92 if k % 2 == 0 else 50
        star.append((c + math.cos(a) * r, c + math.sin(a) * r))
    d.polygon(star, fill=(255, 225, 80, 245))
    f = _font(font_path, 64)
    d.text((c, c), word, font=f, fill=(200, 30, 20), anchor="mm", stroke_width=4, stroke_fill=(255, 255, 255))
    return img


class FightFX:
    WORDS = [L("砰！", "Bam!"), L("啪！", "Smack!"), L("咚！", "Thud!"), L("碰！", "Pow!")]

    def __init__(self, game):
        self.g = game
        self.tex = [tex(burst_img(w, game.font_path)) for w in self.WORDS]
        self.bursts = []
        self.shake = 0.0
        self.slow_until = 0.0
        self.band = Entity(parent=camera.ui, model="quad", z=-0.02, color=color.rgba32(10, 10, 14, 245), enabled=False)
        self.combo_head = Text(parent=camera.ui, text="COMBO", origin=(0, 0), scale=1.4, enabled=False,
                               color=color.rgb32(255, 230, 90))
        self.combo = Text(parent=camera.ui, text="", origin=(0, 0), scale=3.2, enabled=False, color=color.white)
        self.combo_pop = 0.0
        self.best = 0

    def begin(self):
        self.best = 0
        a = window.aspect_ratio
        self.band.scale = (a, 0.24)
        self.band.position = (0, 0.5 - 0.12)
        self.band.enabled = True

    def end(self):
        self.band.enabled = False
        if not self.slow_until:          # 最後一拳的慢動作還在：連擊數留到慢動作結束
            self.combo.enabled = self.combo_head.enabled = False

    def hit(self, n, final=False):
        self.best = max(self.best, n)
        b = Entity(parent=camera.ui, model="quad", z=-0.2, texture=random.choice(self.tex),
                   position=(random.uniform(-0.18, 0.12), random.uniform(-0.02, 0.16)),
                   rotation_z=random.uniform(-25, 25))
        b.t = 0.0
        b.big = 0.55 if final else 0.32
        self.bursts.append(b)
        self.shake = 0.18 if not final else 0.35
        a = window.aspect_ratio
        self.combo_head.position = (a / 2 - 0.22, 0.12)
        self.combo.position = (a / 2 - 0.22, 0.04)
        self.combo.text = f"× {n}"
        self.combo.enabled = self.combo_head.enabled = n >= 2
        self.combo_pop = 0.12
        if final:
            self.slow_until = _time.time() + 0.7
            application.time_scale = 0.25

    def update(self):
        dt = time.dt / max(0.05, application.time_scale)       # 真實時間：慢動作時特效照常
        for b in list(self.bursts):
            b.t += dt
            k = b.t / 0.32
            if k >= 1:
                self.bursts.remove(b)
                from ursina import destroy
                destroy(b)
                continue
            s = b.big * (0.6 + 0.6 * min(1.0, k * 4))
            b.scale = (s, s)
            b.color = color.rgba(1, 1, 1, 1 - max(0.0, k - 0.5) * 2)
        if self.shake > 0:
            self.shake -= dt
            m = max(0.0, self.shake) * 0.25
            camera.position = Vec3(random.uniform(-m, m), random.uniform(-m, m), 0)
            camera.rotation_z = random.uniform(-6, 6) * max(0.0, self.shake)
            if self.shake <= 0:
                camera.position = Vec3(0, 0, 0)
                camera.rotation_z = 0
        if self.combo_pop > 0:
            self.combo_pop -= dt
            self.combo.scale = 3.2 * (1 + 0.5 * max(0.0, self.combo_pop) / 0.12)
        if self.slow_until and _time.time() > self.slow_until:
            self.slow_until = 0.0
            application.time_scale = 1.0
            self.combo.enabled = self.combo_head.enabled = False

    def clear(self):
        from ursina import destroy
        for b in self.bursts:
            destroy(b)
        self.bursts = []
        self.end()
        if self.shake > 0:
            camera.position = Vec3(0, 0, 0)
            camera.rotation_z = 0
        self.shake = 0.0
        self.slow_until = 0.0
        application.time_scale = 1.0


# ---------------------------------------------------------------- 結算＋排行榜
def grade_of(day, warnings, seconds, day_len):
    """評分：天數最重要，其次館員警告，再來是最後一天用了多少時間。"""
    pts = 100 - (day - 1) * 22 - warnings * 7
    pts -= 15 * min(1.0, seconds / max(1.0, day_len * day))
    for g, lim in (("S", 85), ("A", 70), ("B", 52), ("C", 35)):
        if pts >= lim:
            return g
    return "D"


def fmt(t):
    t = int(t)
    return f"{t // 60:02d}:{t % 60:02d}"


class Results:
    def __init__(self, game, board_path):
        self.g = game
        self.path = Path(board_path)
        self.root = Entity(parent=camera.ui, model="quad", z=-0.85, enabled=False)
        self.active = False
        self.name = ""
        self.saved = False

    def load(self):
        try:
            return json.loads(self.path.read_text())
        except Exception:
            return {}

    def open(self, stats):
        """stats: difficulty, seconds, day, warnings, combo, ending"""
        self.stats = stats
        self.grade = grade_of(stats["day"], stats["warnings"], stats["seconds"], stats["day_len"])
        self.name = ""
        self.saved = False
        self.active = True
        self.root.enabled = True
        self.g.play("chime")
        self.render()

    def board(self):
        b = self.load().get(self.stats["difficulty"], [])
        rows = sorted(b, key=lambda r: r[1])
        if not self.saved:
            rows = sorted(rows + [[L("（你）", " (you)"), self.stats["seconds"], self.grade, True]], key=lambda r: r[1])
        return rows

    def save(self):
        if self.saved:
            return
        data = self.load()
        rows = data.get(self.stats["difficulty"], [])
        self.mine = [self.name.strip() or L("無名氏", "Anonymous"), self.stats["seconds"], self.grade, _time.time()]
        rows.append(self.mine)
        data[self.stats["difficulty"]] = sorted(rows, key=lambda r: r[1])[:20]
        try:
            self.path.write_text(json.dumps(data, ensure_ascii=False))
        except Exception:
            pass
        self.saved = True

    def render(self):
        s = self.stats
        p = Painter(self.g.font_path, window.aspect_ratio, 1.5)
        p.img.paste((14, 12, 20, 255), (0, 0) + p.img.size)
        p.shade(dim=0)
        cx = p.W / 2
        p.text((cx, 70), L("抓到偷卷仔了！", "Caught the crammer!") if s.get("ending") != "true" else L("真結局：偷卷聯盟", "True Ending: The Cramming Club"), 46, fill=(255, 236, 200),
               anchor="mm", stroke=2, sc=(150, 30, 30))
        lx, rx = cx - 500, cx + 20
        p.panel((lx, 130, lx + 480, 620), a=230, r=20)
        p.text((lx + 240, 172), L("評分", "Rating"), 26, fill=GRY, anchor="mm")
        gc = {"S": (255, 120, 220), "A": YEL, "B": (120, 200, 255), "C": (180, 220, 160), "D": GRY}[self.grade]
        p.text((lx + 240, 290), self.grade, 170, fill=gc, anchor="mm", stroke=4, sc=(60, 40, 0))
        rows = [(L("破關時間", "Clear time"), fmt(s["seconds"])), (L("用了幾天", "Days used"), L(f"{s['day']} 天", f"{s['day']} day{'s' if s['day'] != 1 else ''}")), (L("館員警告", "Warnings"), L(f"{s['warnings']} 次", f"{s['warnings']}")),
                (L("痛扁連擊", "Beat-up combo"), L(f"{s['combo']} 下", f"{s['combo']} hits")), (L("難度", "Difficulty"), diff_name(s["difficulty"]))]
        for i, (a, b) in enumerate(rows):
            y = 410 + i * 40
            p.text((lx + 50, y), a, 22, fill=GRY)
            p.text((lx + 430, y), b, 24, anchor="ra")
        p.panel((rx, 130, rx + 480, 620), a=230, r=20)
        p.text((rx + 30, 155), L(f"本機排行榜（{s['difficulty']}）", f"Local leaderboard ({diff_name(s['difficulty'])})"), 26, fill=YEL)
        board = self.board()
        mine_i = next((i for i, r in enumerate(board) if (len(r) > 3 and r[3] is True) or
                       (self.saved and r is not None and r[:2] == self.mine[:2])), None)
        show = list(range(min(6, len(board))))
        if mine_i is not None and mine_i >= 6:
            show = show[:5] + [mine_i]
        for k, i in enumerate(show):
            r = board[i]
            y = 212 + k * 56
            me = i == mine_i
            if me:
                p.panel((rx + 18, y - 8, rx + 462, y + 42), a=60, r=10, col=YEL, outline=(0, 0, 0, 0))
            p.text((rx + 40, y), f"{i + 1}", 26, fill=YEL if i < 3 else GRY)
            nm = (self.name + ("｜" if int(_time.time() * 2) % 2 == 0 else "") or L("（輸入名字）", "(enter your name)")) if me and not self.saved else r[0]
            p.text((rx + 90, y), nm, 26, fill=YEL if me else WHITE)
            p.text((rx + 330, y + 4), r[2], 22, fill=GRY)
            p.text((rx + 440, y), fmt(r[1]), 26, anchor="ra")
        if not self.saved:
            p.text((rx + 240, 575), L("打英文或數字輸入名字，Enter 存檔", "Type your name in English letters or digits, Enter to save"), 18, fill=GRY, anchor="mm")
        else:
            p.text((rx + 240, 575), L("已存檔！", "Saved!"), 20, fill=(120, 230, 140), anchor="mm")
        p.text((cx, 670), L("Enter 存檔並回主選單　　Tab 存檔並再玩一次", "Enter Save & main menu　　Tab Save & play again"), 20, fill=GRY, anchor="mm")
        self.root.texture = tex(p.img)
        self.root.scale = (window.aspect_ratio, 1)

    def input(self, key):
        """回傳 'menu'／'again'／None。"""
        if key == "backspace":
            self.name = self.name[:-1]
        elif len(key) == 1 and (key.isalnum() or key in "-_") and len(self.name) < 10:
            self.name += key.upper() if not self.name else key
        elif key in ("enter", "escape"):
            self.save()
            return "menu"
        elif key == "tab":      # 使用者（12/13）：原本是 R，名字裡想打 r 就直接再來一場 → 改 Tab
            self.save()
            return "again"
        else:
            return None
        self.render()
        return None

    def update(self):
        if self.active and not self.saved:
            blink = int(_time.time() * 2) % 2
            if blink != getattr(self, "_blink", None):
                self._blink = blink
                self.render()

    def close(self):
        self.active = False
        self.root.enabled = False


# ---------------------------------------------------------------- 暫停選單
PAUSE_ITEMS = [L("繼續遊戲", "Resume"), L("設定", "Settings"), L("回主選單", "Main Menu")]


class PauseScreen:
    def __init__(self, game):
        self.g = game
        self.root = Entity(parent=camera.ui, model="quad", z=-0.8, enabled=False, ignore_paused=True)
        self.sel = 0
        self.hits = []
        self.last_mouse = None
        self.driver = Entity(update=self.update, ignore_paused=True)

    @property
    def active(self):
        return self.root.enabled

    def render(self):
        g = self.g
        p = Painter(g.font_path, window.aspect_ratio, max(1.0, min(2.0, window.size[1] / 720)))
        self.W = p.W
        p.img.paste((8, 8, 14, 205), (0, 0) + p.img.size)
        p.shade(left=600, dim=0, vignette=False)
        p.text((70, 60), L("暫停", "Paused"), 64, fill=(255, 236, 200), stroke=2, sc=(150, 30, 30))
        sub = g.clock_text.text.replace("　", "·") if g.clock_text.text else ""
        p.text((76, 150), sub[:L(40, 80)], 20, fill=GRY)
        self.hits = []
        for i, name in enumerate(PAUSE_ITEMS):
            y = 240 + i * 62
            if i == self.sel:
                p.rrect((76, y + 6, 84, y + 42), 2, fill=YEL)
                p.text((110, y), name, 38, fill=YEL, stroke=1, sc=(60, 40, 0))
            else:
                p.text((100, y + 2), name, 34, fill=(225, 225, 230))
            self.hits.append(((70, y - 6, 420, y + 52), i))
        if g.versus:
            p.text((100, 470), L("雙人模式不會真的暫停：對方還在動！", "Multiplayer doesn't really pause: the other side keeps moving!"), 20, fill=(255, 150, 120))
        else:
            x0 = p.W - 500
            p.panel((x0, 150, p.W - 60, 590), a=200)
            p.text((x0 + 26, 172), L("目前線索", "Current Clues"), 26, fill=YEL)
            if "phase2" in g.items:
                rows = [(L("考試用書", "Exam books"), L(f"讀了 {len(g.studied)} / {len(g.required)} 本", f"Read {len(g.studied)} / {len(g.required)}"), True),
                        (L("被室友抓", "Caught by roommate"), L(f"{g.caught} / 3 次", f"{g.caught} / 3 times"), True)]
            else:
                jacket, hat, bag = (outfit_en(v) if EN else v for v in g.outfit)
                rows = [(k, v if key in g.items else "？", key in g.items)
                        for k, v, key in ((L("外套", "Jacket"), jacket, "clue_jacket"), (L("帽子", "Hat"), hat, "clue_hat"), (L("書包", "Backpack"), bag, "clue_bag"))]
            for i, (a, b, ok) in enumerate(rows):
                y = 225 + i * 50
                p.text((x0 + 26, y), a, 22, fill=GRY)
                p.text((x0 + max(130, 46 + p.tw(a, 22)), y), b, 24, fill=WHITE if ok else (120, 120, 130))
            p.text((x0 + 26, 400), L("下一步", "Next step"), 22, fill=YEL)
            goal = g.goal_text.text.replace(L("目標：", "Goal: "), "").replace("\n", L("", " ")) if g.goal_text.text else ""
            for j, ln in enumerate(p.wrap(goal, 20, 410)[:4]):
                p.text((x0 + 26, 435 + j * 30), ln, 20)
            p.text((x0 + 26, 556), L(f"館員警告 {g.warnings} / 3", f"Librarian warnings {g.warnings} / 3"), 20, fill=GRY)
        p.text((100, 660), L("↑↓ 選擇　Enter 確定　Esc 繼續", "↑↓ Select　Enter Confirm　Esc Resume"), 18, fill=GRY)
        self.root.texture = tex(p.img)
        self.root.scale = (window.aspect_ratio, 1)

    def show(self):
        self.map_on = self.g.minimap.root.enabled       # 放大的小地圖會蓋在暫停選單上面：先收起來
        self.g.minimap.root.enabled = False
        self.root.enabled = True
        self.render()

    def hide(self):
        if self.root.enabled and getattr(self, "map_on", False):
            self.g.minimap.root.enabled = True
        self.root.enabled = False

    def mouse_base(self):
        return ((mouse.x + window.aspect_ratio / 2) * 720, (0.5 - mouse.y) * 720)

    def update(self):
        if not self.root.enabled:
            return
        pos = self.mouse_base()
        prev, self.last_mouse = self.last_mouse, pos
        if prev is not None and abs(pos[0] - prev[0]) + abs(pos[1] - prev[1]) > 1:
            for box, i in self.hits:
                if box[0] <= pos[0] <= box[2] and box[1] <= pos[1] <= box[3] and i != self.sel:
                    self.sel = i
                    self.g.play("tick")
                    self.render()

    def input(self, key):
        """回傳要做的事：'resume'／'settings'／'quit'／None。"""
        if key == "left mouse down":
            pos = self.mouse_base()
            for box, i in self.hits:
                if box[0] <= pos[0] <= box[2] and box[1] <= pos[1] <= box[3]:
                    self.sel = i
                    return self.choose()
            return None
        if key in ("up arrow", "w", "down arrow", "s"):
            self.sel = (self.sel + (-1 if key in ("up arrow", "w") else 1)) % len(PAUSE_ITEMS)
            self.g.play("tick")
            self.render()
        elif key in ("enter", "space", "e"):
            return self.choose()
        elif key == "escape":
            return "resume"
        return None

    def choose(self):
        self.g.play("click")
        return ("resume", "settings", "quit")[self.sel]
