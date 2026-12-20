"""雙人模式：道具：撿、用、水、書（從 versus.py 拆出來，行為不變）。"""
from lang import L
import fastops
import math
from npc import to_cell
from ursina import Entity, Vec3, camera, color
from vs_common import (ASK_UNLOCK, COVER_SPRINT, HEADSTART, ITEM_NAME)


class ItemMixin:
    """Versus 的一部分：道具：撿、用、水、書。self 就是 Versus。"""

    # ---------- 道具 ----------
    def pick(self, k):
        pk = self.pickups[self.floor][k]
        if pk["cd"] > 0 or None not in self.inv:
            return
        self.inv[self.inv.index(None)] = pk["kind"]
        self.g.play("page")
        if pk["kind"] == "boost":
            self.take_pickup(self.floor, k)
            self.net.send({"t": "pick", "f": self.floor, "i": k})
        elif pk["kind"] == "water":
            pk["cd"] = 3
        else:
            pk["cd"] = 1
        self.g.show_hint(L(f"拿到{ITEM_NAME[pk['kind']]}（按 {self.inv.index(pk['kind']) + 1} 使用）", f"Got {ITEM_NAME[pk['kind']]} (press {self.inv.index(pk['kind']) + 1} to use)"), 2, level="minor")

    def take_pickup(self, f, k):
        pk = self.pickups[f][k]
        pk["cd"] = 40
        if pk["ent"]:
            pk["ent"].enabled = False

    def use(self, slot):
        kind = self.inv[slot]
        if not kind or self.over or not self.started or self.cctv is not None or self.out:
            return
        if self.seat is not None and kind != "cover":     # 同學罩我坐著也能用（傳訊息而已）
            return
        if kind == "ask" and self.round - self.time_left < ASK_UNLOCK:
            self.g.show_hint(L(f"館員還在忙，開局 {ASK_UNLOCK} 秒後才能問（再 {int(ASK_UNLOCK - (self.round - self.time_left)) + 1} 秒）。", f"The librarian is busy; you can ask {ASK_UNLOCK} s after the start ({int(ASK_UNLOCK - (self.round - self.time_left)) + 1} s more)."), 2, level="info")
            return
        g, p = self.g, self.g.player
        if self.role == "catcher" and self.mode == "hide" and self.time_left > self.round - HEADSTART:
            return
        self.inv[slot] = None
        self.n_item += 1
        if kind == "water":
            pos = p.position + p.forward * 0.8
            self.fx_id += 1
            pid = f"p{self.me}-{self.fx_id}"
            self.add_puddle(pid, self.floor, pos.x, pos.z, mine=True)
            self.net.send({"t": "fx", "k": "puddle", "id": pid, "f": self.floor,
                           "x": round(pos.x, 2), "z": round(pos.z, 2)})
            g.show_hint(L("你把水倒在地上。（自己踩到不會滑）", "You pour water on the floor. (You won't slip on your own)"), 2, level="minor")
        elif kind == "boost":
            self.boost = 5.0
            g.play("sting", volume=0.3)
            g.show_hint(L("腎上腺素！5 秒內跑超快。", "Adrenaline! Super fast for 5 s."), 2, level="good")
        elif kind == "book":
            eye = camera.world_position
            d = camera.forward
            self.throw(self.floor, eye, d, mine=True)
            self.net.send({"t": "fx", "k": "book", "f": self.floor,
                           "x": round(eye.x, 2), "y": round(eye.y, 2), "z": round(eye.z, 2),
                           "dx": round(d.x, 3), "dy": round(d.y, 3), "dz": round(d.z, 3)})
        elif kind == "ask":
            self.net.send({"t": "ask"})
            g.show_hint(L("你去問櫃臺的館員……", "You go ask the librarian at the counter..."), 2, level="minor")
        elif kind == "cover":
            self.net.send({"t": "cover"})
            self.sprint = COVER_SPRINT
            g.show_hint(L(f"同學：「我幫你擋一下，快走！」（{int(COVER_SPRINT)} 秒內跑很快、腳步沒聲音）", f"Classmate: \"I'll cover you, go!\" (fast and silent for {int(COVER_SPRINT)} s)"), 2.5, level="good")

    def add_puddle(self, pid, f, x, z, mine):
        e = Entity(model="circle", position=(x, 0.03, z), rotation_x=90, scale=1.6,
                   color=color.rgba32(150, 200, 255, 120))
        e.mine, e.life, e.floor = mine, 25.0, f
        e.enabled = f == self.view
        self.puddles[pid] = e

    def throw(self, f, eye, d, mine):
        b = Entity(model="cube", position=eye + d * 0.5, scale=(0.18, 0.04, 0.25), color=color.rgb32(170, 60, 50))
        b.vel, b.life, b.mine, b.floor = Vec3(d) * 15, 1.4, mine, f
        b.enabled = f == self.view
        self.books.append(b)

    def update_items(self, dt):
        g, p = self.g, self.g.player
        for f, pks in self.pickups.items():
            for pk in pks:
                if pk["cd"] > 0:
                    pk["cd"] -= dt
                    if pk["cd"] <= 0 and pk["ent"]:
                        pk["ent"].enabled = True
        for pid, e in list(self.puddles.items()):
            e.life -= dt
            gone = e.life <= 0
            if not gone and not e.mine and e.floor == self.floor and self.slip <= 0 and self.seat is None and not self.out:
                d = Vec3(e.x - p.x, 0, e.z - p.z)
                if d.length() < 0.85 and g.moving:
                    self.slip = 1.6
                    self.doing = None
                    g.play("thud")
                    g.show_hint(L("腳一滑，摔了一跤！", "You slip and fall!"), 2, level="danger")
                    gone = True
                    self.net.send({"t": "fx", "k": "dry", "id": pid})
            if gone:
                fastops.bulk_destroy([e])
                del self.puddles[pid]
        foes = [(pr.pid, pr.avatar.root.position) for pr in self.foe_here()]
        for b in list(self.books):
            b.life -= dt
            b.vel.y -= 4 * dt
            b.rotation_y += 720 * dt
            steps = max(1, int(b.vel.length() * dt / 0.25) + 1)     # 一幀飛很遠時分小步檢查，才不會穿過去
            for _ in range(steps):
                b.position += b.vel * (dt / steps)
                hit = next((pid for pid, a in foes if b.mine and (b.position - (a + Vec3(0, 1.3, 0))).length() < 0.75), None)
                npc = None if hit else self.book_blocker(b)
                if hit is not None or npc is not None:
                    break
            if hit is not None:
                self.net.send({"t": "hit", "to": hit})
                g.show_hint(L("丟中了！", "Hit!"), 1.5, level="good")
            # 使用者：書會穿過路人 → 撞到路人或牆就掉下來（兩台各自算，結果一樣）
            if b.mine and npc is not None and npc is not True:
                g.play("thud")
                g.show_hint(L("砸到路人了！同學瞪了你一眼……", "You hit a bystander! They glare at you..."), 2, level="info")
            if hit is not None or npc is not None or b.life <= 0 or b.y < 0.05:
                fastops.bulk_destroy([b])
                self.books.remove(b)
        if self.sprint > 0:
            self.sprint -= dt
        if self.boost > 0:
            self.boost -= dt
            if self.boost <= 0:
                self.boost = -2.0
                g.show_hint(L("呼……呼……喘不過氣，腳變慢了。", "Huff... huff... out of breath, legs slowing."), 2, level="info")
        elif self.boost < 0:
            self.boost = min(0.0, self.boost + dt)
        if self.blind > 0:
            self.blind -= dt
        self.book_screen.enabled = self.blind > 0
        if self.pings:
            for pg in self.pings:
                pg[2] -= dt
            self.pings = [pg for pg in self.pings if pg[2] > 0]
            here = [pg[1] for pg in self.pings if pg[0] == self.view]
            g.minimap.mark(here[-1] if here else None)
            g.minimap.mark_more(here[:-1])
        for i, (bg, t) in enumerate(self.slots):
            on = self.mode == "hide" and not self.hud.on
            bg.enabled = t.enabled = on
            wait = ASK_UNLOCK - (self.round - self.time_left) if self.inv[i] == "ask" and self.started else 0
            t.text = (f"[{i + 1}] {ITEM_NAME[self.inv[i]]}" + (L(f"（{int(wait) + 1} 秒）", f" ({int(wait) + 1} s)") if wait > 0 else "")) \
                if self.inv[i] else L(f"[{i + 1}] （空）", f"[{i + 1}] (empty)")

    def book_blocker(self, b):
        """飛行中的書撞到什麼：路人（回傳 NPC）、牆（True），沒撞到回傳 None。"""
        crowd = self.crowds.get(b.floor)
        for n in crowd.npcs if crowd else ():
            d = b.position - n.root.position
            if abs(d.y - 0.9) < 0.9 and math.hypot(d.x, d.z) < 0.4:
                return n
        w = self.world_of(b.floor)
        if w.char(*to_cell(b.position)) in "#W":
            return True
        return None

    def ping(self, f, pos, seconds=6):
        """在小地圖上標驚嘆號（只有看著那一層時才畫出來）。"""
        self.pings.append([f, Vec3(pos), seconds])
