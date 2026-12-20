"""雙人模式：抓人：目標、抓、出局、觀戰（從 versus.py 拆出來，行為不變）。"""
from lang import L
from ursina import Vec3
from world import cell_pos
from vs_common import (CLONE_STUN, HEADSTART, WRONG_CD)


class CatchMixin:
    """Versus 的一部分：抓人：目標、抓、出局、觀戰。self 就是 Versus。"""

    # ---------- 按 E ----------
    def targets(self):
        out = []
        g = self.g
        if self.over or not self.started or self.changing > 0 or self.slip > 0 or g.dialog.active:
            return out
        if self.cctv is not None:
            return out
        if self.out:              # 觀戰中：只能走樓梯換樓層看
            for direction, stair in g.world.stairs.items():
                out.append((stair["door"].position, stair["pos"], L("上樓", "Go up") if direction == "up" else L("下樓", "Go down"),
                            lambda d=direction: self.take_stairs(d)))
            return out
        if self.role == "catcher" and self.mode == "hide" and self.time_left > self.round - HEADSTART:
            return out
        foes = self.foe_here()
        npcs = self.crowds[self.floor].npcs
        if self.role == "catcher":
            for i, n in enumerate(npcs):
                if n.root.enabled:          # 進樓梯間／電梯的路人抓不到
                    out.append((n.position + Vec3(0, 1.0, 0), n.position, L("抓住他！", "Grab them!"), lambda i=i: self.grab(i)))
            if self.mode == "hide":
                for pr in foes:
                    a = pr.avatar.root.position
                    out.append((a + Vec3(0, 1.0, 0), a, L("抓住他！", "Grab them!"), lambda pid=pr.pid: self.grab(None, pid)))
            for c in self.clones:
                if c["f"] == self.floor:
                    cp = c["n"].root.position
                    out.append((cp + Vec3(0, 1.0, 0), Vec3(cp), L("抓住他！", "Grab them!"), lambda o=c.get("owner"): self.grab_clone(o)))
            t = self.toilets.get(self.floor)
            if t and self.toilet_left > 0:
                out.append((t["look"], cell_pos(*t["cell"]), L(f"進廁所換衣服（剩 {self.toilet_left} 次）", f"Change clothes in the toilet ({self.toilet_left} left)"), self.enter_toilet))
        elif self.role == "librarian":
            for i, n in enumerate(npcs):
                if n.root.enabled:
                    out.append((n.position + Vec3(0, 1.2, 0), n.position, L("盤查這位同學", "Question this student"), lambda i=i: self.check(i)))
            for pr in foes:
                a = pr.avatar.root.position
                out.append((a + Vec3(0, 1.2, 0), a, L("盤查這位同學", "Question this student"), lambda: self.check(None)))
            if self.desk and self.floor == "1F":
                out.append((self.desk["look"], cell_pos(*self.desk["cell"]), L("看全館監視器", "Watch the CCTV"), self.open_cctv))
        door = self.car_door(self.floor) if self.ride is None and self.seat is None else None
        if door and self.doing is None:
            out.append((door[1] + Vec3(0, 1.2, 0), door[0], L(f"搭電梯（現在停在 {self.car}）", f"Take the lift (now at {self.car})"), self.open_car))
        if self.role == "roommate" and self.seat is not None:
            p = g.player.position
            out.append((p + g.player.forward, p, L("站起來", "Stand up"), self.stand_up))
            return out
        if self.doing is not None:
            p = g.player.position
            return [(p + g.player.forward, p, L("先不偷卷了", "Stop searching"), self.stop_task)]
        if self.role == "roommate":
            task_looks = []
            for k, t in enumerate(self.tasks):
                if t["floor"] == self.floor and k not in self.done:
                    for j, (stand, look) in enumerate(t["spots"]):
                        if j not in t["searched"]:
                            task_looks.append(look)
                            sec = L(f"{self.task_need():g} 秒", f"{self.task_need():g} s")
                            label = L(f"翻桌上的考古題（{sec}）", f"Search the exam on the desk ({sec})") if self.floor == "1F" else L(f"翻書櫃找考古題（{sec}）", f"Search the shelf for the exam ({sec})")
                            out.append((look, stand, label, lambda k=k, j=j: self.start_task(k, j)))
            if len(self.done) >= self.need and self.floor == self.exit_floor():
                p = cell_pos(*self.exit_spot())
                out.append((p + Vec3(0, 1.0, 0), p, L("從出口溜出去！", "Sneak out the exit!"), self.escape))
            for i in self.free_seats():
                s = self.spots[self.floor][i]
                # 使用者：1F 考古題在閱覽桌上，旁邊的「坐下」會搶走 E → 站點那張桌子旁的位子先不給坐
                if any((Vec3(s[0].x, 0, s[0].z) - Vec3(lk.x, 0, lk.z)).length() < 2.2 for lk in task_looks):
                    continue
                out.append((s[0] + Vec3(0, 0.8, 0), cell_pos(*s[1]), L("坐下來假裝讀書", "Sit and pretend to read"), lambda i=i: self.sit(i)))
        if None in self.inv:
            for k, pk in enumerate(self.pickups.get(self.floor, [])):
                if pk["cd"] > 0:
                    continue
                label = {"water": L("在飲水機裝一瓶水", "Fill a bottle at the water fountain"), "boost": L("拿起腎上腺素", "Take the adrenaline"), "book": L("從書櫃拿一本書", "Take a book from the shelf")}[pk["kind"]]
                out.append((pk["look"], pk["pos"], label, lambda k=k: self.pick(k)))
        for direction, stair in g.world.stairs.items():
            out.append((stair["door"].position, stair["pos"], L("上樓", "Go up") if direction == "up" else L("下樓", "Go down"),
                        lambda d=direction: self.take_stairs(d)))
        return out

    def grab(self, i, pid=None):
        """抓人的按 E：i 是這層路人的編號，None 是玩家（躲貓貓的室友，pid 是他的編號）。"""
        g = self.g
        if self.grab_cd > 0 or self.over or self.out:
            return
        self.grab_cd = 1.2
        if self.mode == "patrol" and i is not None and (self.floor, i) == self.target:
            g.play("punch")
            self.finish("catcher", L("抓到了！就是他，在偷卷！", "Got them! That's the roommate, caught cramming!"))
            return
        if i is None:
            # 使用者 12/18：影分身換位傳走了還被算抓到 → 鬼這台看到的位置可能是舊的，
            # 改成送「我在這裡抓你」給被抓的那台，由他用自己真正的位置判定（grab_try → caught / grab_miss）
            g.play("punch")
            p = g.player.position
            self.net.send({"t": "grab_try", "to": pid, "f": self.floor, "x": round(p.x, 2), "z": round(p.z, 2)})
            return
        self.warnings += 1
        self.grab_cd = WRONG_CD
        g.play("shh")
        pos = self.crowds[self.floor].npcs[i].root.position
        self.net.send({"t": "warn", "n": self.warnings, "f": self.floor, "x": round(pos.x, 1), "z": round(pos.z, 1)})
        if self.warnings >= self.warn_limit:
            self.out = True
            self.after_out()
            if not self.over:
                self.become_spectator(L(f"抓錯 {self.warn_limit} 次，被請出圖書館了。你出局了，改當觀戰：可以自由走動、走樓梯，"
                                      "隊友抓光室友你們就贏。", f"{self.warn_limit} wrong grabs: you're thrown out of the library. You're out and now spectate: walk freely and take the stairs; "
                                      "if your teammates catch every roommate, you win."))
            return
        left = self.warn_limit - self.warnings
        g.show_hint(L(f"抓錯人了！同學拉著你理論了 5 秒……（抓錯 {self.warnings}/{self.warn_limit}）", f"Wrong person! The student argues with you for 5 s... (wrong grabs {self.warnings}/{self.warn_limit})") +
                    (L(f"\n小心！再抓錯 {left} 次你就輸了！", f"\nCareful! {left} more wrong grab{'s' if left > 1 else ''} and you lose!") if left == 1 else ""), 4 if left == 1 else 3, level="danger")

    def after_out(self):
        """有人被抓／出局之後：看哪一邊全滅了就結束。"""
        if self.over or self.mode != "hide":
            if self.mode != "hide" and self.out:
                self.finish(self.other_role(), L(f"{'抓錯' if self.role == 'catcher' else '盤查錯'} {self.warn_limit} 次，", f"{'Wrong grabs' if self.role == 'catcher' else 'Wrong checks'}: {self.warn_limit}, ")
                            + (L("被請出圖書館了。", "thrown out of the library.") if self.role == "catcher" else L("被投訴了。抓人的贏！", "complaint filed. The catcher wins!")))
            return
        nr, nc = self.standing("roommate"), self.standing("catcher")
        if nr == 0:
            many = self.team("roommate") > 1
            self.finish("catcher", L("室友全部被抓到了！偷卷聯盟解散。", "Every roommate is caught! The cramming club is disbanded.") if many else L("抓到了！就是他，在偷卷！", "Got them! That's the roommate, caught cramming!"))
        elif nc == 0:
            many = self.team("catcher") > 1
            self.finish("roommate", L(f"抓人的{'全部' if many else ''}抓錯 {self.limit('catcher')} 次，被請出圖書館了。室友贏！", f"The catcher{'s' if many else ''} made {self.limit('catcher')} wrong grabs and got thrown out. The roommate wins!"))

    def become_spectator(self, why):
        """被抓了／出局了：不能再碰任何東西，別人看不到你，可以自由走動（也能走樓梯）看隊友。"""
        g = self.g
        self.out = True
        self.doing = None
        self.lift = None
        self.ride = None
        self.picking_floor = False
        g.dialog.reset()
        if self.seat is not None:
            self.stand_up()
        if any(c.get("owner") == self.me for c in self.clones):
            self.clear_clones(self.me)
            self.net.send({"t": "clones_gone", "owner": self.me})
        g.show_hint(why, 5, level="danger")

    def grab_clone(self, owner=None):
        """抓到影分身：不算抓錯，愣住一下，那個人的分身全部散掉（每台一起）。"""
        g = self.g
        if self.grab_cd > 0 or self.over:
            return
        self.grab_cd = CLONE_STUN
        self.stun = CLONE_STUN
        for c in self.clones:
            if c.get("owner") == owner:
                self.puff(c["f"], c["n"].root.position)
        self.clear_clones(owner)
        self.net.send({"t": "clones_gone", "owner": owner})
        g.play("shh")
        g.show_hint(L("抓到的是一團煙！是分身……你愣住了一下。（不算抓錯）", "You grabbed a puff of smoke! A clone... you freeze for a moment. (not a wrong grab)"), 2.5, level="info")

    def check(self, i):
        """館員按 E 盤查：i 是路人編號，None 是對方玩家。"""
        g = self.g
        if self.grab_cd > 0 or self.over:
            return
        self.grab_cd = 1.2
        if i is None:
            g.play("shh")
            self.finish("librarian", L("「同學，你一直盯著別人看，請出示學生證。」——抓到你了！", "\"Excuse me, you keep staring at people. Student ID, please.\" Caught you!"))
            return
        self.warnings += 1
        g.play("shh")
        self.net.send({"t": "warn", "n": self.warnings})
        if self.warnings >= self.warn_limit:
            self.finish("catcher", L(f"館員盤查錯 {self.warn_limit} 次，被投訴了。抓人的贏！", f"The librarian questioned the wrong person {self.warn_limit} times and got a complaint. The catcher wins!"))
            return
        g.show_hint(L(f"這位只是普通同學……（盤查錯 {self.warnings}/{self.warn_limit}）", f"Just an ordinary student... (wrong checks {self.warnings}/{self.warn_limit})"), 3, level="danger")
