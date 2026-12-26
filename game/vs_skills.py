"""雙人模式：角色技能（影分身、探查、監視器、廁所換裝……）（從 versus.py 拆出來，行為不變）。"""
from lang import L
import fastops
import math
import random
from crowd import NPC, dress_outfit, path_to, random_outfit
from ursina import Entity, Vec3, camera, color, scene
from world import cell_pos
from vs_common import (CHARS, CLOAK, CLONE_MODES, DASH, DASH_TIRED, DISGUISE, DRESS_RUN, FLOORS, HEADSTART, LIE_CD, LIFT_LOCKED, LIFT_TIME, LOCK_TIME, NERD_REFUNDS, RELOCK, TRAP_MAX_CHARGE, TRAP_MAX_ON, TRAP_RECHARGE, TRAP_TIME, wear)


class SkillMixin:
    """Versus 的一部分：角色技能（影分身、探查、監視器、廁所換裝……）。self 就是 Versus。"""

    # ---------- 影分身 ----------
    def clone_dirs(self, mode="walk"):
        """兩個分身的目的地：一個偏左一個偏右的走道格子（傳 [x, z] 給每一台，各自算同一條路）。"""
        p = self.g.player
        reach = sorted(self.world_of(self.floor).reach())
        fwd = Vec3(math.sin(math.radians(p.rotation_y)), 0, math.cos(math.radians(p.rotation_y)))
        right = Vec3(fwd.z, 0, -fwd.x)
        near = []
        for c in reach:
            q = cell_pos(*c)
            to = Vec3(q.x - p.x, 0, q.z - p.z)
            lo, hi = CLONE_MODES[mode][2]
            if lo <= to.length() <= hi:
                near.append((q, to.normalized()))
        if not near:
            near = [(cell_pos(*c), Vec3(0, 0, 1)) for c in reach]
        out = []
        for side in (1, -1):        # 一個往右前、一個往左前；都不行就挑剩下最遠的
            q, _ = max(near, key=lambda e: e[1].dot(right) * side + 0.4 * e[1].dot(fwd) + random.uniform(0, 0.3))
            out.append([round(q.x, 2), round(q.z, 2)])
        return out

    def spawn_clones(self, f, x, z, dirs, outfit, owner=None, mode="walk"):
        owner = self.me if owner is None else owner
        self.clear_clones(owner)
        start = Vec3(x, 0, z)
        reach = self.world_of(f).reach()
        for tx, tz in dirs:
            # 跟抓人的那台看到的室友身體同一個亂數種子：身高、髮型、褲子、眼鏡都一模一樣
            n = NPC("學生", self.body_rng(owner), self.g.font_path, outfit=self.outfit)
            dress_outfit(n, tuple(outfit))
            n.root.position = start
            n.root.enabled = f == self.view
            goal = Vec3(tx, 0, tz)
            path = [Vec3(q.x, 0, q.z) for q in (path_to(reach, start, goal) or [goal])]
            secs, speed, _ = CLONE_MODES.get(mode, CLONE_MODES["walk"])
            self.clones.append({"n": n, "f": f, "path": path, "t": secs, "speed": speed, "owner": owner, "hear": 0.0})
        self.puff(f, start)

    def clear_clones(self, owner="all"):
        doomed = []
        keep = []
        for c in self.clones:
            if owner != "all" and c.get("owner") != owner:
                keep.append(c)
                continue
            doomed += fastops._descendants(c["n"].root) + [c["n"].root]
        if doomed:
            fastops.bulk_destroy(doomed)
        self.clones = keep

    def puff(self, f, pos):
        if f != self.view:
            return
        for k in range(5):
            off = Vec3(random.uniform(-0.4, 0.4), random.uniform(0.2, 1.4), random.uniform(-0.4, 0.4))
            e = Entity(model="sphere", position=pos + off, scale=0.5, color=color.rgba32(200, 200, 205, 170))
            e.life = 1.0
            self.puffs.append(e)

    def update_clones(self, dt):
        for e in list(self.puffs):
            e.life -= dt
            e.scale = e.scale_x + dt * 1.2
            e.y += dt * 0.4
            e.color = color.rgba32(200, 200, 205, int(170 * max(0.0, e.life)))
            if e.life <= 0:
                self.puffs.remove(e)
                fastops.bulk_destroy([e])
        if not self.clones:
            return
        p = self.g.player
        for c in list(self.clones):
            n = c["n"]
            n.root.enabled = c["f"] == self.view
            c["t"] -= dt
            pos = n.root.position
            step = c["speed"] * dt
            run = c["speed"] > 2
            while c["path"] and step > 0:                 # 跟路人一樣照著走道走、轉彎
                to = c["path"][0] - pos
                to.y = 0
                if to.length() <= step:
                    pos = pos + to
                    step -= to.length()
                    c["path"].pop(0)
                else:
                    pos = pos + to.normalized() * step
                    n.root.rotation_y = math.degrees(math.atan2(to.x, to.z))
                    step = 0
            if c["t"] <= 0 or not c["path"]:              # 時間到、或走到了：冒煙散掉
                self.puff(c["f"], n.root.position)
                fastops.bulk_destroy(fastops._descendants(n.root) + [n.root])
                self.clones.remove(c)
                continue
            n.root.position = pos
            n.walk_anim(11 if run else 6 * c["speed"] / 1.3)   # 狂奔／跟路人一樣的步伐
            c["hear"] -= dt                               # 走路聲：跟玩家走路一樣，近才聽得到（抓人的那台）
            if (self.role == "catcher" and c["hear"] <= 0 and c["f"] == self.floor
                    and self.clone_ears and not self.over):
                c["hear"] = 0.32 if run else 0.5
                to = n.root.position - p.position
                to.y = 0
                dist = to.length()
                far, loud = (22, 0.9) if run else (6, 0.35)     # 跑步聲跟玩家一樣遠；走路只有很近才聽得到
                if dist < far:
                    a = self.clone_ears[self.clones.index(c) % len(self.clone_ears)]
                    a.volume = (loud * (1 - dist / far) ** (1.5 if run else 1) + 0.03) * self.g.sfx_volume
                    a.balance = max(-0.5, min(0.5, (to.normalized().dot(p.right) if dist > 0.1 else 0) * 0.5))
                    a.play()

    # ---------- 巡館：監視器、廁所 ----------
    def open_cctv(self):
        if not self.cams:
            return
        self.cctv = next((i for i, c in enumerate(self.cams) if c[0] == self.floor), 0)
        self.show_cam()
        self.g.show_hint(L("A／D 切換監視器（每層兩支），E 離開", "A/D switch cameras (two per floor), E to leave"), 3, level="info")

    def show_cam(self):
        f, pos, (pitch, yaw) = self.cams[self.cctv]
        if f != self.view:
            self.set_view(f)
        camera.parent = scene
        camera.position = pos
        camera.rotation = (pitch, yaw, 0)
        self.cctv_tint.enabled = self.cctv_text.enabled = True
        g = self.g
        for e in (g.hud_bg, g.clock_text, g.goal_text, g.look_text):
            e.enabled = False

    def close_cctv(self):
        self.cctv = None
        if self.view != self.floor:
            self.set_view(self.floor)
        camera.parent = self.g.player.camera_pivot
        camera.position = (0, 0, 0)
        camera.rotation = (0, 0, 0)
        self.cctv_tint.enabled = self.cctv_text.enabled = False
        g = self.g
        for e in (g.hud_bg, g.clock_text, g.goal_text, g.look_text):
            e.enabled = True

    def enter_toilet(self):
        if self.toilet_left <= 0:
            return
        self.toilet_left -= 1
        self.changing = 4.0
        self.net.send({"t": "toilet", "f": self.floor})

    def finish_change(self):
        rng = random.Random()
        o = random_outfit(rng, avoid=None)
        self.net.send({"t": "outfit", "o": list(o)})
        self.g.show_hint(L(f"換好了：現在穿{wear(o)}。", f"Changed: now wearing {wear(o)}."), 3, level="good")

    def report_spot(self, fuzz):
        """被探查／問館員時回報的位置。騙子學弟被動（使用者 12/16：100%）：一定報成別層的隨機位置。"""
        r = random.Random()
        if self.char == "faker" and self.lie_cd <= 0:
            self.lie_cd = LIE_CD
            f = r.choice([x for x in FLOORS if x != self.floor])
            return f, cell_pos(*r.choice(sorted(self.world_of(f).reach()))), True
        p = self.g.player.position
        return self.floor, Vec3(p.x + r.uniform(-fuzz, fuzz), 0, p.z + r.uniform(-fuzz, fuzz)), False

    # ---------- 角色技能（Q） ----------
    def use_skill(self):
        g = self.g
        if not self.char or self.skill_cd > 0 or self.over or not self.started or self.cctv is not None or self.out:
            return
        if self.role == "catcher" and self.time_left > self.round - HEADSTART:
            return
        name, skill, _, cd = CHARS[self.role][self.char]
        if self.char == "senior":
            self.probe_hits = []
            self.net.send({"t": "probe"})
            g.show_hint(L("探查中……", "Scanning..."), 1.5, level="minor")
        elif self.char == "athlete":
            self.dash = DASH
            g.play("sting", volume=0.3)
            g.show_hint(L(f"全力衝刺！{int(DASH)} 秒內跑超快。", f"Full sprint! Super fast for {int(DASH)} s."), 2, level="good")
        elif self.char == "dresser":       # 使用者：坐在位子上不能開技能 → 換裝坐著也能用
            if self.doing is not None:
                g.show_hint(L("正在翻書，先按 E 停下來才能換裝。", "You're searching a shelf. Press E to stop before changing."), 2, level="info")
                return
            o = self.nearest_outfit()
            self.disguise = DISGUISE
            self.dress_run = DRESS_RUN
            self.cur_outfit = o
            self.net.send({"t": "outfit", "o": list(o)})
            self.net.send({"t": "unping"})      # 抓人的小地圖上標著你的驚嘆號全部消失
            g.play("page")
            g.show_hint(L(f"快速換裝：{int(DISGUISE)} 秒內你穿{wear(o)}，抓人的標記也跟丟了，快溜！", f"Quick change: wearing {wear(o)} for {int(DISGUISE)} s, and the catcher's marks are gone. Run!"), 3, level="good")
        elif self.char == "worker":
            if self.seat is not None or self.doing is not None or g.dialog.active:
                g.show_hint(L("運書電梯要站著才能搭（坐著、翻書、答題時不行）。", "You must be standing to use the book lift (not seated, searching or answering)."), 2, level="info")
                return
            locked = self.locks.get(self.floor, 0) > 0
            self.lift = {"t": LIFT_LOCKED if locked else LIFT_TIME, "dir": None, "n": 0, "locked": locked}
            self.lift["full"] = self.lift["t"]
            g.play("page")
            g.show_hint(L("你偷偷鑽進運書電梯……按 W 往上、S 往下（按兩下跳兩層），站著別動。", "You slip into the book lift... W up, S down (press twice for two floors). Stand still.") +
                        (L("（樓梯被封鎖了，要等比較久）", " (the stairs are locked, it takes longer)") if locked else ""), 3, level="info")
            return                     # 冷卻等真的搭成功才算
        elif self.char == "guard":
            if self.relock.get(self.floor, 0) > 0:     # 不吃冷卻
                g.show_hint(L(f"{self.floor} 剛解封，室友喘口氣中……{int(self.relock[self.floor]) + 1} 秒後才能再鎖這層（別層可以）。", f"{self.floor} was just unlocked; the roommate gets a breather. Can lock this floor again in {int(self.relock[self.floor]) + 1} s (other floors are fine)."), 2.5, level="info")
                return
            self.relock[self.floor] = LOCK_TIME + RELOCK
            self.net.send({"t": "lock", "f": self.floor, "s": LOCK_TIME})
            self.lock_answers = [self.floor, 0, False]
            self.my_lock = [self.floor, float(LOCK_TIME)]
            g.play("shh")
            g.show_hint(L(f"{self.floor} 的樓梯、電梯鎖住 {LOCK_TIME} 秒！查看這層有沒有人……", f"Stairs and lift on {self.floor} locked for {LOCK_TIME} s! Checking if anyone is here..."), 3, level="good")
        elif self.char == "stalker":
            if self.charges <= 0:
                g.show_hint(L(f"感應器用完了，{int(TRAP_RECHARGE - self.charge_t) + 1} 秒後回 1 顆。", f"No sensors left, 1 back in {int(TRAP_RECHARGE - self.charge_t) + 1} s."), 2, level="info")
                return
            self.charges -= 1
            p = g.player.position
            self.trap_id += 1
            tid = self.me * 10000 + self.trap_id         # 兩個埋伏者的編號不會撞
            self.add_trap(tid, self.floor, p.x, p.z)
            self.net.send({"t": "trap", "id": tid, "f": self.floor, "x": round(p.x, 1), "z": round(p.z, 1)})
            g.play("page")
            g.show_hint(L(f"在腳下藏了一個感應器（{int(TRAP_TIME)} 秒，場上最多 {TRAP_MAX_ON} 顆，多的會收回最舊的）。", f"Hid a sensor at your feet ({int(TRAP_TIME)} s, max {TRAP_MAX_ON} placed; extras remove the oldest)."), 3, level="good")
            self.skill_cd = 1.0
            self.n_skill += 1
            return
        elif self.char == "nerd":
            # 使用者：速讀太弱 → 換成刪去法（下一題 2 選 1）。題目已經跳出來就不能按，也不能累積
            if g.dialog.active:
                g.show_hint(L("題目已經出來了，要在翻書櫃之前先按 Q。", "The question is already up. Press Q before searching the shelf."), 2, level="info")
                return
            if self.elim:
                g.show_hint(L("學霸模式已經開了，下一題會刪掉兩個錯的選項。", "Study Mode is already on: the next question drops two wrong choices."), 2, level="info")
                return
            self.elim = True
            g.play("page")
            g.show_hint(L("學霸模式！下一次翻考古題只要 2 秒，題目還會刪掉兩個錯的選項。", "Study Mode! The next exam takes only 2 s to find, and two wrong choices are removed."), 2.5, level="good")
        elif self.char == "shy":
            if self.seat is not None or self.doing is not None:
                g.show_hint(L("隱身要站著才能用（坐著、翻書時不行）。先按 E 站起來。", "You must be standing to vanish (not seated or searching). Press E to stand up first."), 2.5, level="info")
                return
            self.cloak = CLOAK
            g.show_hint(L(f"社恐發作，存在感歸零……（{int(CLOAK)} 秒內抓人的看不到你）", f"Social anxiety kicks in, presence zero... (the catcher can't see you for {int(CLOAK)} s)"), 3, level="good")
        elif self.char == "twin":
            if self.seat is not None or self.doing is not None or g.dialog.active or self.ride is not None:
                g.show_hint(L("分身要站著才能用（坐著、翻書、答題時不行）。", "You must be standing to split (not seated, searching or answering)."), 2.5, level="info")
                return
            mode = "run" if g.running else "walk"
            p = Vec3(g.player.position)
            dirs = self.clone_dirs(mode)
            o = list(self.cur_outfit)
            self.spawn_clones(self.floor, p.x, p.z, dirs, o, mode=mode)
            self.net.send({"t": "clones", "f": self.floor, "x": round(p.x, 2), "z": round(p.z, 2), "d": dirs, "o": o, "m": mode})
            swapped = self.swap_with_lookalike(p)
            g.play("sting", volume=0.3)
            secs = int(CLONE_MODES[mode][0])
            g.show_hint((L("煙一散，你已經跟這層穿一樣的同學換了位置！", "The smoke clears and you've swapped places with a lookalike on this floor! ") if swapped else L("煙霧裡你往旁邊一閃！", "You dodge sideways in the smoke! ")) +
                        (L(f"分身往兩邊狂奔（{secs} 秒）。", f"Clones sprint off both ways ({secs} s).") if mode == "run" else L(f"分身裝成路人往兩邊走（{secs} 秒）。", f"Clones stroll off like NPCs ({secs} s).")),
                        3, level="good")
        elif self.char == "faker":
            # 使用者：假警報新手不懂時機 → 改成「栽贓」：先按好，下一次拿到考古題時通報報成別層
            if g.dialog.active:
                g.show_hint(L("題目已經出來了，要在翻書櫃之前先按 Q。", "The question is already up. Press Q before searching the shelf."), 2, level="info")
                return
            if self.frame:
                g.show_hint(L("栽贓已經準備好了，下一次拿到考古題就會生效。", "The frame is ready and works on your next exam."), 2, level="info")
                return
            self.frame = True
            g.show_hint(L("栽贓準備好了！下一次拿到考古題，抓人的會收到一真一假兩個樓層。", "Frame ready! On your next exam the catcher gets two floors, one real and one fake."), 2.5, level="good")
        self.skill_cd = cd * self.cd_mult()
        self.n_skill += 1

    def update_skill(self, dt):
        if self.skill_cd > 0:
            self.skill_cd -= dt
        if self.dash > 0:
            self.dash -= dt
            if self.dash <= 0 and self.boost <= 0:     # 正在喝腎上腺素就不要蓋掉
                self.boost = -DASH_TIRED
                self.g.show_hint(L("呼……呼……衝太快，喘不過氣。", "Huff... huff... ran too fast, out of breath."), 2, level="info")
        if self.disguise > 0:
            self.disguise -= dt
            if self.disguise <= 0:
                self.cur_outfit = self.outfit
                self.net.send({"t": "outfit", "o": list(self.outfit)})
                self.g.show_hint(L("外套脫掉了，換回原本的穿著。", "Jacket off, back to your own clothes."), 2, level="info")
        self.speedread = max(0.0, self.speedread - dt)
        self.dress_run = max(0.0, self.dress_run - dt)
        self.lie_cd = max(0.0, self.lie_cd - dt)
        if self.cloak > 0:
            self.cloak -= dt
            if self.cloak <= 0:
                self.g.show_hint(L("存在感回來了。", "Your presence is back."), 1.5, level="info")
        self.alarm_cd -= dt
        if self.my_lock:
            self.my_lock[1] -= dt
            if self.my_lock[1] <= 0:
                self.my_lock = None
        for f in list(self.relock):
            self.relock[f] -= dt
            if self.relock[f] <= 0:
                del self.relock[f]
        for f in list(self.locks):
            self.locks[f] -= dt
            if self.locks[f] <= 0:
                del self.locks[f]
        self.update_traps(dt)
        on = self.char is not None and self.started and not self.over
        self.skill_text.enabled = self.skill_bg.enabled = on and not self.hud.on
        if on:
            name, skill, _, _ = CHARS[self.role][self.char]
            wait = L(f"（{int(self.skill_cd) + 1} 秒）", f" ({int(self.skill_cd) + 1} s)") if self.skill_cd > 0 else L("（可用）", " (ready)")
            if self.elim:
                wait = L("（準備好了：下一題刪 2 個錯的）", " (ready: next question drops 2 wrong)") + (wait if self.skill_cd > 0 else "")
            if self.char == "nerd":
                wait += L(f"　退還 {self.refunds}/{NERD_REFUNDS}", f"  refunds {self.refunds}/{NERD_REFUNDS}")
            if self.frame:
                wait = L("（準備好了：下一次通報一真一假）", " (ready: next alert shows a real and a fake floor)") + (wait if self.skill_cd > 0 else "")
            if self.char == "stalker":
                more = L(f"，{int(TRAP_RECHARGE - self.charge_t) + 1} 秒回 1 顆", f", 1 back in {int(TRAP_RECHARGE - self.charge_t) + 1} s") if self.charges < TRAP_MAX_CHARGE else ""
                wait = L(f"（{self.charges}/{TRAP_MAX_CHARGE} 顆{more}；場上 {len(self.traps)}）", f" ({self.charges}/{TRAP_MAX_CHARGE}{more}; placed {len(self.traps)})")
            self.skill_text.text = f"[Q] {skill}{wait}"
