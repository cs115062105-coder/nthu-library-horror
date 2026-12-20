"""雙人模式：運書電梯、陷阱、道具擺放（地圖上的機關）（從 versus.py 拆出來，行為不變）。"""
from lang import L
import fastops
import math
import random
from npc import to_cell
from ursina import Entity, Text, Vec3, color
from world import BUMP, CELL, cell_pos
from vs_common import (CAR_DOORS, CAR_PER_FLOOR, CHARS, FLOORS, TRAP_HIDE, TRAP_MAX_CHARGE, TRAP_MAX_ON, TRAP_RADIUS, TRAP_RECHARGE, TRAP_SLOW_TIME, TRAP_TIME, spread, wall_cells)


class CarMixin:
    """Versus 的一部分：運書電梯、陷阱、道具擺放（地圖上的機關）。self 就是 Versus。"""

    def prop(self, f, **kw):
        e = Entity(parent=self.roots[f], **kw)
        return e

    def place_props(self, f, w, rng):
        walls = wall_cells(w)
        wall_of = dict(walls)
        pickups = self.pickups[f] = []
        if self.mode == "hide":
            for cell in spread([c for c, _ in walls], 1, rng):        # 飲水機：每層一台
                d = wall_of[cell]
                base = cell_pos(*cell) + d * (CELL / 2 - 0.3)
                body = self.prop(f, model="cube", position=base + Vec3(0, 0.65, 0), scale=(0.45, 1.3, 0.45),
                                 color=color.rgb32(28, 28, 30))
                Entity(parent=body, model="cube", position=(0, 0.25, 0), scale=(1.02, 0.08, 1.02),
                       color=color.rgb(0.3, 1.2, 1.5))
                pickups.append(dict(kind="water", pos=cell_pos(*cell), look=base + Vec3(0, 0.9, 0), ent=None, cd=0))
            tables = sorted(w.hides, key=lambda p: (p.x, p.z))
            for p in rng.sample(tables, min(2, len(tables))):          # 腎上腺素：每層兩張桌子上
                can = self.prop(f, model="cube", scale=(0.09, 0.2, 0.09), color=color.rgb32(220, 40, 50),
                                position=p + Vec3(rng.uniform(-0.3, 0.3), 0.86, rng.uniform(-0.15, 0.15)))
                Entity(parent=can, model="cube", y=0.55, scale=(1.05, 0.1, 1.05), color=color.rgb32(240, 240, 240))
                pickups.append(dict(kind="boost", pos=p, look=can.position, ent=can, cd=0))
            for run in w.shelf_runs.values():                         # 每排書櫃都可以拿書
                for c, r in run[::2]:
                    p = cell_pos(c, r)
                    pickups.append(dict(kind="book", pos=p, look=p + Vec3(0, 1.2, 0), ent=None, cd=0, shelf=True))
            self.book_screen.texture = w.book_tex[0]
            return
        up = w.stairs.get("up") or w.stairs.get("down")
        start = to_cell(up["pos"]) if up else sorted(w.reach())[0]
        cells = [c for c, _ in walls]
        dist = lambda c: abs(c[0] - start[0]) + abs(c[1] - start[1])
        far = max(cells, key=dist)
        todo = [(far, "toilet")]
        if f == "1F":       # 監控室在 1F 樓梯口旁邊
            near = sorted(cells, key=dist)
            todo.append((next((c for c in near if dist(c) >= 3), near[0]), "desk"))
        for cell, kind in todo:
            d = wall_of[cell]
            base = cell_pos(*cell) + d * (CELL / 2 - 0.35)
            yaw = math.degrees(math.atan2(-d.x, -d.z))
            if kind == "desk":     # 監控室：桌子加四個小螢幕
                root = self.prop(f, position=base, rotation_y=yaw)
                Entity(parent=root, model="cube", y=0.38, scale=(1.4, 0.76, 0.6), color=color.rgb32(80, 70, 60))
                for i in range(4):
                    Entity(parent=root, model="cube", position=(-0.48 + i * 0.32, 1.0, 0.1), scale=(0.3, 0.22, 0.04),
                           color=color.rgb(0.25, 0.9, 0.45))
                self.desk = dict(cell=cell, look=base + Vec3(0, 1.0, 0))
            else:                  # 廁所門：灰色的門加 WC 標誌
                root = self.prop(f, position=base + d * 0.3, rotation_y=yaw)
                Entity(parent=root, model="cube", y=1.05, scale=(1.0, 2.1, 0.06), color=color.rgb32(150, 155, 160))
                Entity(parent=root, model="cube", position=(0, 1.75, -0.05), scale=(0.5, 0.25, 0.02),
                       color=color.rgb32(40, 90, 170))
                Text(parent=root, text="WC 廁所", position=(0, 1.75, -0.07), origin=(0, 0), scale=6,
                     color=color.white, billboard=False)
                self.toilets[f] = dict(cell=cell, look=base + Vec3(0, 1.2, 0))
        # 監視器：每層兩支，裝在靠牆的天花板角落，朝整層的中心往下看
        mid = sum((cell_pos(*c) for c in w.reach()), Vec3(0, 0, 0)) / max(1, len(w.reach()))
        for c in spread(cells, 2, random.Random(self.seed + 5 + FLOORS.index(f))):
            pos = cell_pos(*c) + wall_of[c] * 0.6 + Vec3(0, 3.2, 0)
            d = Vec3(mid.x - pos.x, 0, mid.z - pos.z)
            yaw = math.degrees(math.atan2(d.x, d.z))
            pitch = max(12.0, min(30.0, math.degrees(math.atan2(3.2, max(1.0, d.length() * 0.5)))))
            self.cams.append((f, pos, (pitch, yaw)))

    # ---------- 共用電梯（使用者：大家都能搭，但門口看得到上一個人去哪層） ----------
    def car_door(self, f):
        """那層電梯門前站的位置、門的中間（看的地方）；沒有電梯回傳 None。（每層算一次就記住：以前每幀重算，很吃 CPU）"""
        cache = self.__dict__.setdefault("_car_doors", {})
        if f not in cache:
            cache[f] = self._car_door(f)
        return cache[f]

    def _car_door(self, f):
        w = self.world_of(f)
        cells = w.spec.get("lift_doors")
        if not cells:
            return None
        (c0, r0), (c1, r1) = cells[0], cells[-1]
        mid = (cell_pos(c0, r0) + cell_pos(c1, r1)) / 2
        face = mid + Vec3(0, 0, -(CELL / 2 + 0.02) + BUMP)
        stand = min(w.reach(), key=lambda k: (cell_pos(*k) - (mid + Vec3(0, 0, -CELL))).length())
        return cell_pos(*stand), face

    def car_sign_tex(self, f):
        from PIL import Image, ImageDraw
        import textures as tx
        key = ("car", f)
        if key not in self.__dict__.setdefault("_tex", {}):
            img = Image.new("RGB", (256, 128), (12, 12, 14))
            d = ImageDraw.Draw(img)
            font = tx._font(self.g.font_path, 84)
            d.text(((256 - d.textlength(f, font=font)) / 2, 12), f, font=font, fill=(255, 70, 50))
            from ursina import Texture
            self._tex[key] = Texture(img, filtering="bilinear")
        return self._tex[key]

    def make_car_signs(self):
        self.car_signs = {}
        for f in FLOORS:
            door = self.car_door(f)
            if not door:
                continue
            self.car_signs[f] = Entity(parent=self.roots[f], model="quad", position=door[1] + Vec3(0, 2.62, -0.05),
                                       scale=(0.6, 0.3), texture=self.car_sign_tex(self.car), unlit=True)

    def set_car(self, f):
        self.car = f
        for e in getattr(self, "car_signs", {}).values():
            e.texture = self.car_sign_tex(f)

    def car_time(self, here, to):
        i = FLOORS.index
        return CAR_DOORS + CAR_PER_FLOOR * (abs(i(self.car) - i(here)) + abs(i(to) - i(here)))

    def open_car(self):
        if self.car_busy > 0:
            self.g.show_hint(L("電梯使用中，等一下再按。", "The lift is busy. Try again in a moment."), 2, level="info")
            return
        if self.locks.get(self.floor, 0) > 0:
            self.g.show_hint(L("這層被糾察隊長封鎖了，電梯也停了。警鈴響了……", "The Hall Monitor locked this floor, so the lift stopped too. The alarm rings..."), 2, level="danger")
            self.lock_alarm()
            return
        self.picking_floor = True
        self.g.show_hint(L(f"電梯停在 {self.car}。按 1–6 選要去幾樓（Esc 不搭）。每層 1 秒，加開關門 2 秒。", f"The lift is at {self.car}. Press 1-6 to choose a floor (Esc to cancel). 1 s per floor plus 2 s for the doors."), 4, level="info")

    def add_trap(self, tid, f, x, z):
        """兩台都放一個感應器：前 2 秒看得到（紅燈閃），之後隱形；抓人的自己一直看得到淡淡的圈。"""
        while len(self.traps) >= TRAP_MAX_ON:
            self.remove_trap(self.traps[0]["id"])
        pos = Vec3(x, 0, z)
        ent = Entity(position=pos + Vec3(0, 0.04, 0))
        Entity(parent=ent, model="cube", scale=(0.18, 0.08, 0.18), y=0.04, color=color.rgb32(40, 40, 45))
        Entity(parent=ent, model="sphere", scale=0.07, y=0.1, color=color.rgb32(255, 40, 40))
        ring = Entity(parent=ent, model="circle", rotation_x=90, scale=TRAP_RADIUS * 2,
                      color=color.rgba32(255, 80, 60, 40), enabled=self.role == "catcher")
        ent.ring = ring
        ent.enabled = f == self.view
        self.traps.append({"id": tid, "f": f, "pos": pos, "t": TRAP_TIME, "age": 0.0, "ent": ent})

    def remove_trap(self, tid):
        for tr in list(self.traps):
            if tr["id"] == tid:
                fastops.bulk_destroy(fastops._descendants(tr["ent"]) + [tr["ent"]])
                self.traps.remove(tr)

    def update_traps(self, dt):
        if self.char == "stalker" and self.charges < TRAP_MAX_CHARGE:
            self.charge_t += dt / self.cd_mult()      # 少人那邊感應器也回得快
            if self.charge_t >= TRAP_RECHARGE:
                self.charge_t = 0.0
                self.charges += 1
        self.outline = max(0.0, self.outline - dt)
        self.trap_slow = max(0.0, self.trap_slow - dt)
        for pr in self.foes():
            pr.outline = max(0.0, pr.outline - dt)
            av = pr.avatar
            if av is None or self.role != "catcher":
                continue
            lit = pr.outline > 0 and not pr.out
            if getattr(av, "lit", False) != lit:      # 輪廓穿牆亮：一圈黃色光暈，不吃深度（隔著牆也看得到）
                av.lit = lit
                halo = getattr(av, "halo", None)
                if halo is None:
                    halo = Entity(parent=av.root, model="sphere", y=0.9, scale=(0.75, 2.0, 0.75),
                                  color=color.rgba32(255, 215, 60, 110), always_on_top=True, unlit=True)
                    av.halo = halo
                halo.enabled = lit
        p = self.g.player.position
        for tr in list(self.traps):
            tr["t"] -= dt
            tr["age"] += dt
            ent = tr["ent"]
            ent.enabled = tr["f"] == self.view
            seen = self.role == "catcher" or tr["age"] < TRAP_HIDE
            for c in ent.children:
                if c is not ent.ring:
                    c.enabled = seen and (tr["age"] > TRAP_HIDE or int(tr["age"] * 4) % 2 == 0 or self.role == "catcher")
            if tr["t"] <= 0:
                self.remove_trap(tr["id"])
                continue
            if self.role != "roommate" or tr["age"] < TRAP_HIDE or self.over or self.out:
                continue
            # 室友這台判定：自己（隱身中只給通報）、或自己的影分身（只給通報）
            who = None
            if tr["f"] == self.floor and not self.in_car() and (Vec3(tr["pos"].x - p.x, 0, tr["pos"].z - p.z)).length() < TRAP_RADIUS:
                who = ("me", p) if self.cloak <= 0 else ("weak", p)
            else:
                for c in self.clones:
                    if c.get("owner") != self.me:
                        continue
                    cp = c["n"].root.position
                    if c["f"] == tr["f"] and (Vec3(tr["pos"].x - cp.x, 0, tr["pos"].z - cp.z)).length() < TRAP_RADIUS:
                        who = ("weak", cp)
                        break
            if who:
                kind, at = who
                self.remove_trap(tr["id"])
                self.net.send({"t": "tripped", "id": tr["id"], "f": tr["f"], "x": round(at.x, 1), "z": round(at.z, 1),
                               "full": kind == "me"})
                if kind == "me":
                    self.trap_slow = TRAP_SLOW_TIME
                    self.g.play("shh")
                    self.g.show_hint(L("嗶——踩到感應器了！腳步一軟（變慢 2.5 秒），抓人的看得到你的輪廓！", "Beep! You stepped on a sensor! Your legs go weak (slowed for 2.5 s) and the catcher sees your outline!"), 3, level="danger")

    def lock_alarm(self):
        """室友在被封鎖的樓層去按樓梯或電梯：抓人的收到警鈴（只說哪層，不標位置）。"""
        if self.role == "roommate" and self.alarm_cd <= 0 and not self.out:
            self.alarm_cd = 5.0
            self.net.send({"t": "lock_alarm", "f": self.floor})

    def in_car(self):
        """已經進電梯（對方看不到、抓不到）；等電梯來的那段還站在門口，不算。"""
        r = self.ride
        return r is not None and r["t"] <= r["full"] - r.get("wait", 0)

    def cancel_ride(self, why):
        """還在門口等電梯時取消（電梯照樣開過來，樓層燈不變）。"""
        if self.ride is not None and not self.in_car():
            self.ride = None
            self.g.show_hint(why, 2, level="info")

    def near_car(self):
        door = self.car_door(self.floor)
        p = self.g.player.position
        return door is not None and (Vec3(p.x, 0, p.z) - Vec3(door[0].x, 0, door[0].z)).length() < 3

    def call_car(self, to):
        self.picking_floor = False
        if self.car_busy > 0:
            self.g.show_hint(L("電梯被別人搭走了，等一下再按。", "Someone else took the lift. Try again in a moment."), 2, level="info")
            return
        if not self.near_car():
            return
        if to == self.floor:
            self.g.show_hint(L("你已經在這層了。", "You're already on this floor."), 1.5, level="minor")
            return
        if self.locks.get(to, 0) > 0:
            self.g.show_hint(L(f"{to} 被糾察隊長封鎖了，電梯不停那層。", f"{to} is locked by the Hall Monitor; the lift won't stop there."), 2, level="info")
            return
        secs = self.car_time(self.floor, to)
        # 使用者（12/3）：等電梯來的時候還站在門口（看得到、抓得到），開門進去之後才消失
        wait = CAR_PER_FLOOR * abs(FLOORS.index(self.car) - FLOORS.index(self.floor)) + CAR_DOORS / 2
        self.ride = {"t": secs, "to": to, "full": secs, "wait": wait}
        self.net.send({"t": "car", "to": to, "s": round(secs, 1)})
        self.set_car(to)
        self.g.play("page")

    def update_car(self, dt):
        self.car_busy = max(0.0, self.car_busy - dt)
        if self.picking_floor and (self.car_busy > 0 or not self.near_car()):
            self.picking_floor = False           # 走開了、或電梯被對方搭走了：取消選樓層
        for d in list(self.dings):
            d[0] -= dt
            if d[0] <= 0:
                self.dings.remove(d)
                if d[1] == self.floor:
                    self.g.play("chime", volume=0.5)
        r = self.ride
        if r is None:
            return
        r["t"] -= dt
        if r["t"] > 0:
            return
        self.ride = None
        g = self.g
        came = "up" if FLOORS.index(r["to"]) > FLOORS.index(self.floor) else "down"
        g.flash.color = color.rgba32(0, 0, 0, 255)
        self.go_to(r["to"], came)
        door = self.car_door(r["to"])
        if door:
            g.player.position = door[0] + Vec3(0, 0.1, 0)
            g.player.rotation_y = 180
        g.flash_fade()
        g.play("chime", volume=0.5)
        g.show_hint(L(f"叮！電梯到 {self.floor} 了。", f"Ding! The lift arrives at {self.floor}."), 2, level="minor")

    def update_lift(self, dt):
        lf = self.lift
        if lf is None:
            return
        if self.blind > 0 or self.slip > 0 or self.over:
            self.lift = None
            self.skill_cd = 10
            return
        p = self.g.player.position
        near = [pr.s for pr in self.foes(alive=True) if pr.s and pr.s.get("f") == self.floor]
        if any((Vec3(s["x"] - p.x, 0, s["z"] - p.z)).length() < 3 for s in near):
            self.lift = None
            self.skill_cd = 10
            self.g.show_hint(L("抓人的走過來了，電梯門關不起來！（10 秒後才能再用）", "The catcher is coming and the doors won't close! (usable again in 10 s)"), 2.5, level="danger")
            return
        lf["t"] -= dt
        if lf["t"] > 0:
            return
        self.lift = None
        if not lf["dir"]:
            self.skill_cd = 10
            self.g.show_hint(L("你沒選要上樓還是下樓，電梯沒動。（按 W 上樓、S 下樓）", "You didn't choose up or down, so the lift didn't move. (W up, S down)"), 2.5, level="info")
            return
        i = FLOORS.index(self.floor) + lf.get("n", 1 if lf["dir"] == "up" else -1)
        if not 0 <= i < len(FLOORS):
            self.skill_cd = 10
            return
        g, old = self.g, Vec3(self.g.player.position)
        g.play("chime", volume=0.4)
        g.flash.color = color.rgba32(0, 0, 0, 255)
        self.go_to(FLOORS[i], lf["dir"])
        g.player.position = g.safe_spot(old) + Vec3(0, 0.1, 0)      # 不會被傳進桌子或櫃子裡
        g.flash_fade()
        g.show_hint(L(f"叮！運書電梯到 {self.floor} 了。", f"Ding! The book lift arrives at {self.floor}."), 2, level="minor")
        self.skill_cd = CHARS[self.role][self.char][3] * self.cd_mult()
        self.n_skill += 1
