"""單人模式卡關提示和新手導引（從 main.py 拆出來，行為不變）。"""
from lang import L
import math
from ursina import Vec3, camera, color, time, window
from world import ORDER
from game_data import (BOOKS)


class HelpMixin:
    """Game 的一部分：單人模式卡關提示和新手導引。self 就是 Game。"""

    # ---------- 卡關提示 ----------
    def stage_id(self):
        """現在卡在哪一步（跟在哪一層無關，換樓層不會重算時間）。"""
        if "phase2" in self.items:
            picked = sum(f"book_{b}" in self.items for b in self.required)
            return f"phase2-{picked}-{len(self.studied)}"
        for key in ("trail4", "trail3", "trail2", "locker_known"):
            if key in self.items:
                return key
        return "start"

    def mistake(self):
        """做錯一次（開錯櫃子、密碼錯、太早來、被室友掙脫……）。"""
        self.mistakes += 1

    def help_target(self):
        """下一步要去的位置；目標在別層就回傳往那層的樓梯。"""
        items, w = self.items, self.world
        if "phase2" in items:
            want, target = self.phase2_target()
        elif "trail4" in items:
            want = "4F"
            target = self.roommate.position if self.roommate.active else None
        elif "trail3" in items:
            want, target = "3F", next((t["pos"] for t in w.interactables if t["kind"] == "tape"), None)
        elif "trail2" in items:
            want, target = "2F", next((t["pos"] for t in w.interactables if t["kind"] == "lab_pc"), None)
        elif "locker_known" in items:
            want = "1F"
            target = next((t.get("look", t["pos"]) for t in w.interactables
                           if t["kind"] == "locker" and t.get("data") == self.locker_no), None)
        else:
            want, target = "1F", next((t["pos"] for t in w.interactables if t["kind"] == "counter_pc"), None)
        self.help_want = want
        if w.floor != want:
            way = "up" if ORDER.index(want) > ORDER.index(w.floor) else "down"
            stair = w.stairs.get(way)
            return stair["pos"] if stair else None
        return target

    def phase2_target(self):
        """第二階段：還沒拿的書在哪層哪裡；拿了沒讀就去最近的桌子。"""
        w = self.world
        for name in self.required:
            floor = BOOKS[name][1]
            if f"book_{name}" not in self.items:
                if w.floor == floor:
                    return floor, next((t.get("look", t["pos"]) for t in w.interactables
                                        if t["kind"] == "exam_book" and t["data"] == name), None)
                return floor, None
        if w.floor in ("5F", "6F") and w.hides:
            return w.floor, min(w.hides, key=lambda p: (p - self.player.position).length())
        return "5F", None

    def fade_bang(self, dist, hide=False):
        """使用者（12/8）：驚嘆號會擋到視線 → 走到 3 公尺內就淡掉，翻書／答題時整個藏起來。"""
        a = 0.0 if hide or self.dialog.active else max(0.0, min(1.0, (dist - 2.0) / 2.5))
        self.bang.color = color.rgba(1, 1, 1, a)
        self.bang.visible = a > 0.02

    def update_help(self):
        stage = self.stage_id()
        if stage != self.stage:            # 進到下一步：重新計時、錯誤歸零、提示收起來
            self.stage, self.stage_time, self.mistakes = stage, 0.0, 0
            self.helping = False
        self.stage_time += time.dt
        if not self.helping and (self.stage_time > self.cfg.get("help_after", 90) or self.mistakes >= 2):
            self.helping = True
            self.play("chime", volume=0.4)
            if stage == "trail2" and self.world.floor == "2F":   # 卡在電腦教室密碼：直接講索書號在哪查
                self.show_hint(L("卡住了嗎？密碼是室友預約那本微積分「索書號」的最後四碼\n（取書櫃的書背、1F 櫃臺電腦都查得到）。", "Stuck? The password is the last 4 digits of the call number of the calculus book your roommate reserved\n(on the book's spine at the pickup locker, or on the 1F counter computer)."), 6)
            else:
                self.show_hint(L("卡住了嗎？跟著黃色驚嘆號走（小地圖上也有）。", "Stuck? Follow the yellow exclamation mark (it's on the minimap too)."), 4)
        target = self.help_target() if self.helping else None
        self.minimap.mark(target)
        self.goal_bang.enabled = self.helping
        self.bang.enabled = target is not None
        self.edge_bang.enabled = False
        if target is not None:
            self.bang.position = target + Vec3(0, 2.3 + 0.12 * math.sin(time.time() * 3), 0)
            to = target - self.player.position
            to.y = 0
            self.bang.scale = max(0.7, to.length() * 0.05)      # 遠的時候放大一點，才看得到
            self.fade_bang(to.length())
            fwd = camera.forward
            fwd = Vec3(fwd.x, 0, fwd.z).normalized()
            if to.length() > 0.5:
                to = to.normalized()
                ang = math.degrees(math.atan2(fwd.x * to.z - fwd.z * to.x, fwd.dot(to)))   # 正的在左邊
                if abs(ang) > 38:     # 不在畫面裡：在畫面左右邊緣放一個驚嘆號和箭頭
                    side = -1 if ang > 0 else 1
                    self.edge_bang.enabled = True
                    self.edge_bang.position = (side * (window.aspect_ratio / 2 - 0.09), 0.02 * math.sin(time.time() * 5))
                    self.edge_arrow.position = (side * 0.85, 0)
                    self.edge_arrow.rotation_z = 90 * side

        self.update_guide()

    def update_guide(self):
        """回饋：只有小地圖不知道要去哪 → 畫面上方一直有一個指向下一步的箭頭＋距離。
        在 4F 認室友那一步不指（不然直接指出室友是誰）。"""
        target = None
        if self.state == "play" and not self.cleared and not self.fight and not self.dialog.active and not self.dead \
                and self.show_guide and not self.note_bg.enabled and not self.entry:      # 紙條、輸入框開著時不要疊在上面
            target = self.help_target()
            if target is not None and "trail4" in self.items and "phase2" not in self.items and self.world.floor == "4F":
                target = None
        self.guide.enabled = self.guide_text.enabled = target is not None
        if target is None:
            return
        to = target - self.player.position
        to.y = 0
        dist = to.length()
        fwd = camera.forward
        fwd = Vec3(fwd.x, 0, fwd.z).normalized()
        if dist > 0.3:
            n = to.normalized()
            ang = math.degrees(math.atan2(fwd.x * n.z - fwd.z * n.x, fwd.dot(n)))   # 正的在左邊
            self.guide.rotation_z = -ang
        want = getattr(self, "help_want", self.world.floor)
        if want != self.world.floor:
            text = L(f"往 {want}：先去樓梯 {int(dist)} m", f"To {want}: stairs {int(dist)} m")
        else:
            text = L("就在附近", "Right here") if dist < 2.5 else f"{int(dist)} m"
        if text != self.guide_text.text:
            self.guide_text.text = text
            self.guide_text.create_background(padding=0.008, radius=0.006, color=color.rgba32(0, 0, 0, 170))

    def hide_help(self):
        self.guide.enabled = self.guide_text.enabled = False
        self.bang.enabled = self.goal_bang.enabled = self.edge_bang.enabled = False
        self.minimap.mark(None)
