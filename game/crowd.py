"""每層樓的路人：學生、教授、校外市民。

· 走動的：在走道上慢慢晃，走到你旁邊偶爾會碎念一句
· 看書的：坐在桌子旁低頭讀書
· 找你講話的：頭上有「？」，按 E 對話，常常要先答對一題才肯給你線索（內容由 main 決定）
· 4F 的「同學們」：坐了一排學生，穿著跟室友很像，要靠線索認出真正的室友
"""
import math
import random
from collections import deque

from ursina import Entity, Vec3, color, destroy, time

import body
from lang import EN, L
import fastops
import nav
from npc import Person, bubble, next_step, step_toward, to_cell
from world import cell_pos

JACKETS = {"紅色": (200, 50, 45), "藍色": (50, 90, 170), "綠色": (60, 130, 70), "黃色": (225, 190, 50), "白色": (236, 236, 232)}
HATS = {"黑色棒球帽": ("cap", (30, 30, 34)), "紅色毛帽": ("beanie", (200, 60, 60)), "沒戴帽子": None}
BAGS = {"黑色": (35, 35, 40), "紅色": (170, 50, 45), "藍色": (40, 80, 150)}

LOOKS = {   # 路人的樣子：(外套顏色候選, 褲子, 頭髮, 帽子機率, 書包機率)
    "學生": ([(90, 140, 200), (230, 230, 225), (60, 60, 66), (200, 120, 60), (120, 170, 110), (160, 90, 140)],
             (50, 60, 90), (30, 26, 24), 0.25, 0.8),
    "教授": ([(70, 70, 78), (110, 90, 70), (60, 70, 90)], (50, 50, 56), (150, 150, 150), 0.0, 0.0),
    "市民": ([(170, 120, 90), (120, 140, 160), (200, 180, 140)], (90, 80, 70), (80, 70, 60), 0.2, 0.3),
}

STYLES = {   # 髮型（長髮、包頭、馬尾、鮑伯頭是女生的身材）
    "學生": ["short", "short", "side", "bangs", "bangs", "long", "long", "bun", "ponytail", "bob"],
    "教授": ["short", "side", "side"],
    "市民": ["short", "side", "bob", "long", "bun"],
}
# 12/18 視覺升級：學生多幾種現實裡常見、不那麼鮮豔的顏色（海軍藍、麻灰、卡其、橄欖綠、酒紅、黑、淺丹寧）。
# 刻意避開躲貓貓的 JACKETS 那五色（路人不會撞衫成室友）。用另一個亂數挑，原本那串亂數一個都不動，
# 每個路人的體型、髮型、褲型、高矮都跟原本一模一樣（使用者：體型喜歡原本的），只是有些人換成這些顏色。
MUTED_TOPS = [(38, 48, 78), (150, 150, 156), (196, 182, 156), (104, 110, 78), (118, 46, 54), (34, 34, 38),
              (128, 156, 186)]
MUTED_PANTS = [(58, 82, 120), (112, 112, 118), (96, 120, 150)]
TOPS = {
    "學生": ["hoodie", "hoodie", "jacket", "jacket", "tee"],
    "教授": ["shirt"],
    "市民": ["jacket", "jacket", "shirt", "tee"],
}

BARKS = {
    "學生": ["期中考到底考哪幾章……", "我昨天也說要擺爛，結果讀到三點。", "這層的冷氣好強。", "有人看到我的悠遊卡嗎？",
             "線代好難，我好想回家。", "噓——圖書館不要講話啦。"],
    "教授": ["同學，報告的參考文獻要寫格式喔。", "現在的學生都好認真。", "我的書怎麼又被借走了。"],
    "市民": ["清大圖書館好漂亮。", "這裡可以借書嗎？我是附近的居民。", "年輕人讀書真辛苦。"],
}
BARKS_EN = {
    "學生": ["Which chapters are even on the midterm...", "I said I'd slack off yesterday too, then studied till 3 a.m.",
             "The AC on this floor is freezing.", "Has anyone seen my EasyCard?", "Linear algebra is so hard, I want to go home.",
             "Shh, no talking in the library."],
    "教授": ["Remember to format the references in your report.", "Students these days are so hard-working.",
             "Why is my book checked out again?"],
    "市民": ["The NTHU library is so pretty.", "Can I borrow books here? I live nearby.", "Studying is tough for young people."],
}
KIND_EN = {"學生": "Student", "教授": "Professor", "市民": "Local"}     # 路人種類的 key 不改，英文版只換顯示
if EN:
    BARKS = BARKS_EN


def path_to(walkable, start, goal, rng=None):
    """回傳整條路（轉折點）。路人每換一次目的地才算一次，不用每一幀都算。
    有細格子導航（nav）就用它繞開桌椅；沒有才退回走道格子的 BFS。"""
    nv = nav.lookup(walkable)
    if nv is not None:
        return nv.path(start, goal, walkable, rng)
    s, g = to_cell(start), to_cell(goal)
    if g not in walkable:
        return []
    prev = {s: None}
    queue = deque([s])
    while queue:
        cur = queue.popleft()
        if cur == g:
            break
        c, r = cur
        for nxt in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
            if nxt in walkable and nxt not in prev:
                prev[nxt] = cur
                queue.append(nxt)
    if g not in prev:
        return []
    out, cell = [], g
    while cell is not None and cell != s:
        out.append(cell_pos(*cell))
        cell = prev[cell]
    return out[::-1]


def clear_line(walkable, a, b, half=0.35):
    """a 到 b 這條直線（加上身體寬度）都踩在走道格子上嗎？"""
    d = b - a
    d.y = 0
    n = max(1, int(d.length() / 0.3))
    side = Vec3(-d.z, 0, d.x).normalized() * half if d.length() > 0.01 else Vec3(0, 0, 0)
    for i in range(n + 1):
        p = a + d * (i / n)
        for q in (p, p + side, p - side):
            if to_cell(q) not in walkable:
                return False
    return True


def smooth_path(walkable, start, cells, rng):
    """使用者：路人走路要斜斜的，不要直角轉彎。
    BFS 給的是一格一格直角的路 → 能直線走到的就跳過中間點（斜著走），每個轉折點再隨機偏一點，每次走的線都不一樣。"""
    if not cells:
        return cells
    out, cur, i = [], Vec3(start.x, 0, start.z), 0
    while i < len(cells):
        j = len(cells) - 1
        while j > i and not clear_line(walkable, cur, cells[j]):
            j -= 1
        nxt = cells[j]
        if j < len(cells) - 1:          # 中途的轉折點：隨機偏一點（偏了走不過去就不偏）
            for _ in range(3):
                cand = nxt + Vec3(rng.uniform(-0.6, 0.6), 0, rng.uniform(-0.6, 0.6))
                if clear_line(walkable, cur, cand) and clear_line(walkable, cand, cells[min(j + 1, len(cells) - 1)]):
                    nxt = cand
                    break
        out.append(nxt)
        cur, i = nxt, j + 1
    return out


def random_outfit(rng, avoid=None):
    """隨機一套「外套／帽子／書包」，不會跟 avoid（室友今天的穿著）一模一樣。"""
    while True:
        o = (rng.choice(list(JACKETS)), rng.choice(list(HATS)), rng.choice(list(BAGS)))
        if o != avoid:
            return o


def dress_outfit(person, outfit):
    jacket, hat, bag = outfit
    person.dress(jacket=JACKETS[jacket], hat=HATS[hat], bag=BAGS[bag])


class NPC(Person):
    def __init__(self, who, rng, font_path, outfit=None):
        shirts, pants, hair, hat_p, bag_p = LOOKS[who]
        style = rng.choice(STYLES[who])
        skin = rng.choice([(235, 200, 170), (225, 188, 155), (240, 210, 185), (205, 165, 130)])
        if who == "學生":
            hair = rng.choice([hair, hair, (55, 38, 28), (95, 62, 40), (140, 100, 70)])
            pants = rng.choice([pants, (40, 45, 60), (70, 95, 140), (150, 135, 105), (30, 30, 34)])
        top = rng.choice(TOPS[who])                     # 帽T、拉鍊外套、T 恤、襯衫
        # 抽的順序跟原本一樣（參數由左到右）：衣服顏色、鞋、眼鏡、褲型、袖長、帽子、內搭
        shirt = rng.choice(shirts)
        shoes = rng.choice([(60, 50, 45), (235, 235, 235), (40, 40, 45), (120, 80, 50)])
        glasses = rng.random() < (0.7 if who == "教授" else 0.45)
        fit = "slim" if who == "教授" else rng.choice(["loose", "loose", "jogger", "slim"])
        sleeves = "short" if top == "tee" and rng.random() < 0.5 else "long"
        hood = top == "jacket" and rng.random() < 0.4
        inner = rng.choice([(44, 44, 50), (236, 236, 232), (60, 60, 66), (40, 60, 100)])
        if who == "學生":     # 換色用自己的亂數（種子由抽到的結果算，兩台電腦一樣；不能用 hash()，每次開遊戲不同）
            alt = random.Random(sum(sum(c) * (i + 1) for i, c in enumerate((shirt, pants, hair, skin, shoes, inner)))
                                + sum(map(ord, style + top + fit)))
            if alt.random() < 0.5:
                shirt = alt.choice(MUTED_TOPS)
            if alt.random() < 0.35:
                pants = alt.choice(MUTED_PANTS)
        super().__init__(shirt=color.rgb32(*shirt), pants=pants, hair=hair, skin=skin, style=style,
                         shoes=shoes, glasses=glasses, top=top, fit=fit, sleeves=sleeves, hood=hood, inner=inner,
                         shoe_kind="dress" if who == "教授" else "sneaker")
        self.root.scale = rng.uniform(0.92, 1.05)       # 高矮胖瘦不一樣
        self.who = who
        if outfit:
            dress_outfit(self, outfit)
        else:
            hat = HATS["黑色棒球帽"] if rng.random() < hat_p else None
            bag = rng.choice(list(BAGS.values())) if rng.random() < bag_p else None
            self.dress(hat=hat, bag=bag)
        if who == "教授":     # 教授：領帶和一本厚厚的書
            self._part(self.torso, body.tie_shape((150, 40, 40)))
        else:                 # 走路的小習慣：有人插口袋、抓書包帶、邊走邊滑手機
            self.set_habit(rng.choice([None, None, None, "pockets", "phone"] + (["strap", "strap"] if self.bag else [])))
        self.reads_book = who != "教授" and rng.random() < 0.4      # 坐著時把書捧在胸前
        self.rng = rng
        self.mode = "walk"
        self.goal = None
        self.pause = rng.uniform(0, 3)
        self.bark_cd = rng.uniform(5, 15)
        self.face = 0.0
        self.t = rng.uniform(0, 10)
        self.mark = None
        self.font_path = font_path
        self.seat = None
        self.path = []
        self.timer = None        # 坐著的人：還要讀多久才起來走走（None = 一直坐著）
        self.trips = rng.randint(1, 3)
        # 使用者：NPC 走路和轉頭太快、太固定，真人模仿不來 → 每個人速度不一樣、轉身有慣性、看書時偶爾慢慢抬頭張望
        self.speed = rng.uniform(1.0, 1.45)
        self.turn_rate = rng.uniform(140, 220)       # 每秒最多轉幾度
        self.look_cd = rng.uniform(4, 14)            # 看書的人：多久抬頭看一次
        self.look_yaw = 0.0                          # 現在頭／身體偏了幾度
        self.look_goal = 0.0
        self.look_hold = 0.0
        # 使用者（12/6）：轉頭角度、速度都要隨機，角速度不能是定值 → 每次轉身／張望都重抽最高速度，先加速再減速
        self.turn_v = 0.0                            # 身體現在每秒轉幾度
        self.turn_goal = None
        self.turn_peak, self.turn_acc = self.turn_rate, 400.0
        self.look_v = 0.0
        self.look_peak, self.look_acc = 60.0, 150.0
        self.exit = None                             # 要去樓梯／電梯換樓層：出口位置
        self.at_exit = False
        self.away = False                            # 正在樓梯間／電梯裡（看不到）
        self.twin = False                            # 躲貓貓：跟室友穿一樣（只跟一樣的人換樓層，每層人數才不會變）

    @property
    def position(self):
        return self.root.position

    def set_mark(self, text, fg=(40, 40, 40), bg=(255, 230, 120)):
        if self.mark:
            destroy(self.mark)
            self.mark = None
        if text:
            self.mark = Entity(parent=self.root, model="quad", y=2.3, scale=(0.32, 0.32), billboard=True,
                               texture=bubble(text, self.font_path, fg, bg=bg))

    def sit_at(self, spot):
        self.mode = "read"
        self.seat = spot
        self.root.position = spot[0]
        self.face = spot[2]
        self.root.rotation_y = self.face
        self.sit(book=self.reads_book)

    def stand_at(self, pos, face=0):
        self.mode = "talk"
        self.root.position = pos
        self.root.rotation_y = face
        self.stand()

    def update(self, game, walkable, crowd):
        self.t += time.dt
        if self.mode in ("walk", "to_seat"):
            if self.pause > 0:
                self.pause -= time.dt
                self.idle()
            else:
                if self.goal is None or not self.path:
                    if crowd.routes_left <= 0:               # 這一幀已經有人在找路了：等下一幀，不要一起算（會頓）
                        self.idle()
                        return
                    crowd.routes_left -= 1
                    if self.exit is not None:                # 走到樓梯口／電梯門口：等換樓層
                        self.at_exit = True
                        self.idle()
                        return
                    if self.mode == "to_seat" and self.goal is not None:     # 走到位子旁邊：坐下來讀一陣子
                        self.sit_at(self.seat)
                        self.timer = self.rng.uniform(25, 70)
                        return
                    self.trips -= 1
                    if self.trips <= 0 and self.rng.random() < 0.6:
                        self.seat = crowd.claim(self.root.position)
                        if self.seat:
                            self.mode, self.goal = "to_seat", cell_pos(*self.seat[1])
                            self.path = self.route(walkable, self.goal)
                            if not self.path:      # 走不到那個位子：直接放回去
                                crowd.release(self.seat)
                                self.seat, self.mode, self.goal = None, "walk", None
                            return
                    near = [c for c in crowd.cells if 4 < abs(c[0] - to_cell(self.root.position)[0]) + abs(c[1] - to_cell(self.root.position)[1]) < 18]
                    self.goal = cell_pos(*self.rng.choice(near or crowd.cells))
                    self.path = self.route(walkable, self.goal)
                    self.pause = self.rng.uniform(1.0, 4.0)
                    return
                if self.give_way(game, walkable, crowd):
                    self.idle()
                    return
                if self.walk_to(self.path[0]):
                    self.path.pop(0)
                self.walk_anim(6 * self.speed / 1.3)
                self.update_glance(lo=10, hi=45, every=(3, 12))       # 走路時偶爾轉頭看旁邊
                self.head.rotation_y = self.look_yaw
        elif self.mode == "read" and self.timer is not None:
            self.timer -= time.dt
            if self.timer <= 0:      # 讀累了：起來走一走、去找書、去廁所……
                crowd.release(self.seat)
                self.seat = None
                nv = nav.lookup(walkable)
                if nv is not None:          # 從椅子上站起來：站到旁邊的空地，不要站在桌子裡
                    self.root.position = nv.snap(self.root.position, walkable)
                else:
                    self.root.position = cell_pos(*to_cell(self.root.position)) if to_cell(self.root.position) in walkable \
                        else crowd.near_walk(self.root.position)
                self.mode, self.goal, self.trips, self.path = "walk", None, self.rng.randint(1, 3), []
                self.stand()
                return
        if self.mode in ("read", "decoy"):
            self.update_glance()
            self.root.rotation_y = self.face + self.look_yaw * 0.35          # 身體只轉一點，主要是頭在轉
            lift = min(1.0, abs(self.look_yaw) / 30)                         # 抬頭張望時頭也抬起來
            self.torso.rotation_x = 15 - 9 * lift
            self.head.rotation = (22 - 24 * lift + math.sin(self.t * 1.3) * 1.5, self.look_yaw * 0.65, 0)
        elif self.mode == "talk":
            self.idle()
            d = game.player.position - self.root.position
            d.y = 0
            if d.length() < 4:
                self.root.look_at_2d(game.player.position, "y")
            if self.mark:      # 走到旁邊就收起頭上的「？」，不然會擋住整個畫面
                self.mark.enabled = d.length() > 2.6
            self.head.rotation_y = math.sin(self.t) * 8


    def give_way(self, game, walkable, crowd):
        """使用者（12/8）：NPC 可以穿過任何東西（也會穿過玩家和其他路人）。
        前方 1 公尺內有人：先往右邊閃（靠右走，兩個人迎面走來會各自往右錯開）；閃不了就停下來等，
        等太久就換一條路。回傳 True = 這一幀停著不動。"""
        self.dodge_cd = getattr(self, "dodge_cd", 0.0) - time.dt
        pos = Vec3(self.root.x, 0, self.root.z)
        fwd = self.path[0] - pos
        fwd.y = 0
        if fwd.length() < 0.05:
            return False
        fwd = fwd.normalized()
        others = [q for n, q in crowd.movers() if n is not self]
        if crowd.world is None or crowd.world is game.world:
            others.append(game.player.position)
        ahead = None
        for q in others:
            d = Vec3(q.x - pos.x, 0, q.z - pos.z)
            dist = d.length()
            if 0.01 < dist < 1.0 and (d / dist).dot(fwd) > 0.55:
                ahead = q
                break
        if ahead is None:
            self.wait = 0.0
            return False
        nv = nav.lookup(walkable)
        if self.dodge_cd <= 0 and nv is not None:
            right = Vec3(fwd.z, 0, -fwd.x)
            m = nv.mask(walkable)
            for side in (right, -right):
                cand = pos + side * 0.7 + fwd * 0.5
                if nv.clear((pos.x, pos.z), (cand.x, cand.z), m) and \
                        nv.clear((cand.x, cand.z), (self.path[0].x, self.path[0].z), m):
                    self.path.insert(0, cand)
                    self.dodge_cd = 1.2
                    return False
        self.wait = getattr(self, "wait", 0.0) + time.dt
        if self.wait > 2.5 and self.goal is not None:     # 一直被擋：換一條路（或放棄這個目的地）
            self.wait = 0.0
            self.path = self.route(walkable, self.goal)
            if not self.path:
                self.goal = None
        return True

    def route(self, walkable, goal):
        if nav.lookup(walkable) is not None:     # 細格子導航已經拉直、隨機偏過了
            return path_to(walkable, self.root.position, goal, self.rng)
        return smooth_path(walkable, self.root.position, path_to(walkable, self.root.position, goal), self.rng)

    @staticmethod
    def ease(cur, d, v, peak, acc, dt):
        """角速度不是定值：從 v 加速到 peak，快到時再減速（像真人轉頭）。回傳 (新角度, 新角速度)。"""
        want = min(peak, math.sqrt(2 * acc * abs(d)))          # 剩下的角度夠減速才維持快
        v = min(want, v + acc * dt) if v < want else max(want, v - acc * 2 * dt)
        step = min(abs(d), v * dt)
        return cur + math.copysign(step, d), v

    def turn_to(self, yaw):
        """身體慢慢轉向 yaw：每換一個方向就重抽這次轉多快、加速多猛。"""
        d = (yaw - self.root.rotation_y + 180) % 360 - 180
        if self.turn_goal is None or abs(((yaw - self.turn_goal) + 180) % 360 - 180) > 15:
            self.turn_goal = yaw
            self.turn_peak = self.rng.uniform(70, 260)
            self.turn_acc = self.rng.uniform(180, 700)
            self.turn_v = min(self.turn_v, 30.0)
        self.root.rotation_y, self.turn_v = self.ease(self.root.rotation_y, d, self.turn_v, self.turn_peak,
                                                      self.turn_acc, time.dt)
        return abs(d) <= 2

    def walk_to(self, target):
        """往 target 走，轉彎時先放慢、邊走邊轉，不會原地瞬間轉 90 度。到了回傳 True。"""
        move = target - self.root.position
        move.y = 0
        dist = move.length()
        if dist < 0.05:
            return True
        yaw = math.degrees(math.atan2(move.x, move.z))
        self.turn_to(yaw)
        off = abs((yaw - self.root.rotation_y + 180) % 360 - 180)
        slow = max(0.25, 1 - off / 120)              # 還沒轉過去就走慢一點
        step = self.speed * slow * time.dt * (0.92 + 0.08 * math.sin(self.t * 1.7))
        if dist <= max(step, 0.35):                  # 快到轉角就換下一個點，路線比較圓滑
            if dist <= step:
                self.root.position = Vec3(target.x, 0, target.z)
            return True
        self.root.position += move.normalized() * step
        return False

    def update_glance(self, lo=20, hi=70, every=(5, 18)):
        """偶爾轉頭往旁邊看幾秒，再轉回來。角度、停多久、轉多快、加速多猛每次都重抽。"""
        dt = time.dt
        if self.look_hold > 0:
            self.look_hold -= dt
            if self.look_hold <= 0:
                self.look_goal = 0.0
                self.new_look_speed()
        else:
            self.look_cd -= dt
            if self.look_cd <= 0 and self.look_goal == 0.0:
                if self.rng.random() < 0.3 and abs(self.look_yaw) < 1:   # 有時候連看兩邊
                    self.look_goal = self.rng.choice([-1, 1]) * self.rng.uniform(lo, hi) * 0.6
                else:
                    self.look_goal = self.rng.choice([-1, 1]) * self.rng.uniform(lo, hi)
                self.look_hold = self.rng.uniform(0.6, 3.5)
                self.look_cd = self.rng.uniform(*every)
                self.new_look_speed()
        d = self.look_goal - self.look_yaw
        self.look_yaw, self.look_v = self.ease(self.look_yaw, d, self.look_v, self.look_peak, self.look_acc, dt)

    def new_look_speed(self):
        self.look_peak = self.rng.uniform(25, 140)
        self.look_acc = self.rng.uniform(60, 400)


class Crowd:
    def __init__(self, game):
        self.game = game
        self.npcs = []
        self._movers = None
        self.free = []
        self.cells = []
        self.rng = random.Random()
        self.global_cd = 0.0
        self.routes_left = 1    # 每一幀最多幾個路人重新找路
        self.world = None       # 雙人模式每層一個 Crowd，記住自己是哪層；單人模式用 game.world

    def clear(self):
        """拆掉所有路人（連身體各部位一起拆，不然它們會留在場景清單裡每一幀被掃）。"""
        doomed = []
        for n in self.npcs:
            doomed += fastops._descendants(n.root) + [n.root]
        fastops.bulk_destroy(doomed)
        self.npcs = []

    def spawn(self, world, talkers=(), walkers=3, readers=3, taken=()):
        """talkers：[dict(who, anchor(位置), label, action, mark)]，由 main 依劇情決定。"""
        self.clear()
        rng, fp = self.rng, self.game.font_path
        walk = sorted(world.reach())     # 被圍住、走不進去的格子不放人
        self.cells = walk
        if not walk:
            return
        for _ in range(walkers):
            n = NPC(rng.choice(["學生", "學生", "市民", "教授"]), rng, fp)
            n.root.position = world.nav.snap(cell_pos(*rng.choice(walk)), world.reach())
            self.npcs.append(n)
        spots = [s for s in self.game.roommate.find_spots(world) if all((s[0] - t).length() > 0.5 for t in taken)]
        rng.shuffle(spots)
        for spot in spots[:readers]:
            n = NPC(rng.choice(["學生", "學生", "學生", "市民"]), rng, fp)
            n.sit_at(spot)
            n.timer = rng.uniform(8, 60)
            self.npcs.append(n)
        self.free = spots[readers:]
        for spec in talkers:
            n = NPC(spec["who"], rng, fp)
            pos = self.stand_spot(world, spec["anchor"])
            n.stand_at(pos)
            n.spec = spec
            n.set_mark(spec.get("mark", "？"))
            self.npcs.append(n)

    def claim(self, pos):
        """找一個空位子（離 pos 近一點的優先），拿走。"""
        if not self.free:
            return None
        self.free.sort(key=lambda s: (s[0] - pos).length() + self.rng.uniform(0, 10))
        return self.free.pop(0)

    def release(self, spot):
        if spot is not None:
            self.free.append(spot)

    def near_walk(self, pos):
        cells = sorted((self.world or self.game.world).reach(), key=lambda c: (cell_pos(*c) - pos).length())
        return cell_pos(*cells[0]) if cells else pos

    def stand_spot(self, world, anchor, near=3.5):
        """離 anchor 大約 near 公尺、站得到的走道格子。"""
        cells = sorted(world.reach(), key=lambda c: abs((cell_pos(*c) - anchor).length() - near))
        return world.nav.snap(cell_pos(*cells[0]), world.reach()) if cells else anchor

    def seat_decoys(self, world, roommate, outfit, n=7):
        """4F：在室友附近的桌子坐滿學生，穿著跟室友很像但不完全一樣。回傳被坐走的位置。"""
        busy = [n.seat[0] for n in self.npcs if n.seat is not None] + \
               [n.goal for n in self.npcs if n.mode == "to_seat" and n.goal is not None]
        spots = [s for s in roommate.spots if s is not roommate.spot and all((s[0] - b).length() > 1.2 for b in busy)]
        spots.sort(key=lambda s: (s[0] - roommate.position).length())
        used = []
        for spot in spots[:n]:
            if any((spot[0] - u[0]).length() < 1.2 for u in used):
                continue
            o = random_outfit(self.rng, avoid=outfit)
            # 至少跟室友有一樣相同，認人才需要湊齊線索
            k = self.rng.randrange(3)
            o = tuple(outfit[i] if i == k else o[i] for i in range(3))
            if o == outfit:
                o = random_outfit(self.rng, avoid=outfit)
            d = NPC("學生", self.rng, self.game.font_path, outfit=o)
            d.sit_at(spot)
            d.mode = "decoy"
            d.outfit = o
            self.npcs.append(d)
            used.append(spot)
        roommate.spots = [s for s in roommate.spots if s not in used]
        self.free = [s for s in self.free if all((s[0] - u[0]).length() > 1.2 for u in used + [roommate.spot])]
        return used

    def targets(self):
        out = []
        for n in self.npcs:
            if n.mode == "talk":
                out.append((n.position + Vec3(0, 1.4, 0), n.position, n.spec["label"], lambda n=n: n.spec["action"](n)))
            elif n.mode == "decoy":
                out.append((n.position + Vec3(0, 1.0, 0), n.position, L("抓住他！", "Grab him!"), lambda n=n: self.game.grab_wrong(n)))
        return out

    def movers(self):
        """這一幀還在走動／站著聊天的人和位置（讓路時要看；每幀只算一次，不要每個人各掃一遍全部人）。"""
        if self._movers is None:
            self._movers = [(n, n.root.position) for n in self.npcs
                            if not n.away and n.mode in ("walk", "to_seat", "talk")]
        return self._movers

    def update(self):
        g = self.game
        walkable = (self.world or g.world).reach()
        self._movers = None
        self.routes_left = 1
        self.global_cd -= time.dt
        for n in self.npcs:
            n.update(g, walkable, self)
            if n.mode == "walk":
                n.bark_cd -= time.dt
                d = g.player.position - n.position
                d.y = 0
                if d.length() < 2.2 and (self.world is None or self.world is g.world) and n.bark_cd <= 0 and self.global_cd <= 0 and not g.hint.text:
                    g.show_hint(L(f"{n.who}：「{self.rng.choice(BARKS[n.who])}」", f"{KIND_EN.get(n.who, n.who)}: \"{self.rng.choice(BARKS[n.who])}\""), 2.5)
                    n.bark_cd, self.global_cd = 25, 8
