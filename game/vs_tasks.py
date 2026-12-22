"""雙人模式：考古題任務、出口（從 versus.py 拆出來，行為不變）。"""
from lang import L
import math
import random
from quiz import pick as pick_quiz
from ursina import Entity, Vec3, color, time
from world import CELL, cell_pos
from vs_common import (FLOORS, LOCK_NOTASK, LOCK_TIME, NERD_ALERT, NERD_BASE_TIME, NERD_REFUNDS, NERD_TASK_TIME, QUIZ_KIND, SEARCH_SPOTS, TASKS, TASK_TIME)


class TaskMixin:
    """Versus 的一部分：考古題任務、出口。self 就是 Versus。"""

    def make_tasks(self):
        """每層挑一排書櫃（1F 沒有書櫃就挑幾張閱覽桌），考古題藏在其中一格。兩台用同一個種子，挑出來一樣。"""
        rng = random.Random(self.seed + 21)
        for f in FLOORS:
            w = self.world_of(f)
            reach = w.reach()
            groups = []
            for run in sorted(w.shelf_runs.values()):
                row = []
                for c, r in run:
                    for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if (c + dc, r + dr) in reach:
                            row.append((cell_pos(c + dc, r + dr), Vec3(c * CELL, 1.2, -r * CELL)))
                            break
                if len(row) >= 3:
                    groups.append(row)
            if not groups:
                tables = sorted(w.hides, key=lambda p: (p.x, p.z))
                if tables:
                    first = rng.choice(tables)
                    near = sorted(tables, key=lambda p: (p - first).length())[:SEARCH_SPOTS]
                    groups.append([(cell_pos(*min(reach, key=lambda k: (cell_pos(*k) - p).length())),
                                    Vec3(p.x, 0.9, p.z)) for p in near])
            if not groups:
                continue
            row = rng.choice(groups)
            i0 = rng.randrange(0, max(1, len(row) - SEARCH_SPOTS + 1))
            spots = row[i0:i0 + SEARCH_SPOTS]
            mid = sum((sp[0] for sp in spots), Vec3(0, 0, 0)) / len(spots)
            self.tasks.append(dict(floor=f, label=TASKS[f], spots=spots, hidden=rng.randrange(len(spots)),
                                   searched=set(), pos=min((sp[0] for sp in spots), key=lambda q: (q - mid).length()),
                                   look=spots[0][1]))

    def start_task(self, k, j):
        left = self.locks.get(self.floor, 0) - (LOCK_TIME - LOCK_NOTASK)
        if left > 0:      # 使用者：封鎖的前 10 秒不能開始翻（已經在翻的不中斷）
            self.g.show_hint(L(f"糾察隊長在這層巡邏，現在翻考古題太明顯了。（還有 {int(left) + 1} 秒）", f"The Hall Monitor is patrolling this floor; searching now is too obvious. ({int(left) + 1} s)"), 2, level="danger")
            return
        stand, look = self.tasks[k]["spots"][j]
        self.doing, self.do_t = (k, j), 0.0
        self.g.player.look_at_2d(Vec3(look.x, 0, look.z), "y")
        self.g.play("page")

    def task_need(self):
        """翻一次要幾秒：書呆子的刪去法準備好時只要 NERD_TASK_TIME 秒（使用者 12/3 加強）。"""
        if self.char == "nerd":
            return NERD_TASK_TIME if self.elim else NERD_BASE_TIME
        return TASK_TIME

    def stop_task(self):
        self.doing = None

    def finish_task(self):
        (k, j), self.doing = self.doing, None
        t = self.tasks[k]
        t["searched"].add(j)
        if j != t["hidden"]:
            left = len(t["spots"]) - len(t["searched"])
            self.g.show_hint(L(f"這格沒有……（還有 {left} 格沒翻）", f"Not here... ({left} spots left)"), 2, level="info")
            return
        # 使用者：A+C → 找到考古題之後還要答對上面的一題；答錯就看不懂，塞回去後換到別格
        self.g.play("page")
        self.g.dialog.talk([(L("旁白", "Narrator"), L(f"找到{t['label']}了！上面寫著一題：", f"Found the {t['label']}! There's a question on it:"))],
                           quiz=self.quiz_for(t["floor"]), title=f"{t['floor']} {t['label']}",
                           on_right=lambda: self.complete_task(k), on_wrong=lambda: self.wrong_answer(k, j))

    def quiz_for(self, floor):
        q, opts, right = pick_quiz(QUIZ_KIND.get(floor, "calc"))
        self.elim_q = bool(self.elim and len(opts) > 2)     # 這題有用學霸模式（答錯要退冷卻）
        if self.elim and len(opts) > 2:       # 刪去法：只留正確答案和一個錯的
            self.elim = False
            wrong = random.choice([i for i in range(len(opts)) if i != right])
            keep = sorted([right, wrong])
            opts, right = [opts[i] for i in keep], keep.index(right)
            q = q + L("（學霸模式：剩兩個選項）", " (Study Mode: two choices left)")
        return q, opts, right

    def wrong_answer(self, k, j):
        self.n_quiz_wrong += 1
        if self.char == "nerd" and not self.over:     # 書呆子被動：答錯不用重翻，馬上換一題
            t = self.tasks[k]
            self.g.play("shh")
            line = L("答錯了……不過你翻到下一頁，還有一題：", "Wrong... but you flip to the next page, there's another question:")
            if getattr(self, "elim_q", False) and self.refunds < NERD_REFUNDS:   # 使用者 12/9：用了學霸模式還答錯 → 冷卻退回（一局最多 2 次）
                self.elim_q = False
                self.refunds += 1
                self.skill_cd = 0.0
                line = L(f"答錯了……學霸模式的冷卻退回了（退還 {self.refunds}/{NERD_REFUNDS}，下一份可以馬上再用）。翻到下一頁，還有一題：", f"Wrong... Study Mode cooldown refunded ({self.refunds}/{NERD_REFUNDS}, use it again right away). Next page, another question:")
            self.g.dialog.talk([(L("旁白", "Narrator"), line)],
                               quiz=self.quiz_for(t["floor"]), title=f"{t['floor']} {t['label']}",
                               on_right=lambda: self.complete_task(k), on_wrong=lambda: self.wrong_answer(k, j))
            return
        if not self.over:      # 使用者 12/16：答錯要有代價 → 抓人的馬上知道哪層有人翻錯（書呆子例外）
            self.net.send({"t": "misread", "f": self.tasks[k]["floor"]})
        self.tasks[k]["searched"].discard(j)     # 站點版：答錯就要重翻一次（再花 4 秒）
        self.g.play("shh")
        self.g.show_hint(L("答錯了……書櫃被你翻得亂七八糟，抓人的知道這層有人了！再按 E 翻一次（4 秒），換一題。", "Wrong... you made a mess of the shelf, and the catcher knows someone is on this floor! Press E to search again (4 s) for a new question."), 3, level="danger")

    def complete_task(self, k):
        if self.over:
            return
        t = self.tasks[k]
        self.done.add(k)
        self.n_tasks += 1
        n = len(self.done)
        self.g.play("chime")
        msg = {"t": "task", "i": k, "n": n}
        if self.char == "nerd":
            msg["d"] = NERD_ALERT       # 書呆子被動：讀得快、溜得也快，通報晚一點
        if self.frame and n >= self.need:
            self.frame = False             # 最後一份不用栽贓（反正抓人的會知道你要出館）
        if self.frame and n < self.need:
            self.frame = False
            others = [i for i, o in enumerate(self.tasks) if o["floor"] != t["floor"]]
            if others:
                msg["as"] = random.choice(others)
        self.net.send(msg)
        if n >= self.need:
            self.g.show_hint(L(f"答對了！考古題都到手了，快去 {self.exit_floor()} 的出口溜出去！抓人的知道出口在幾樓，但不知道在哪裡。", f"Correct! You have all the exams. Sneak out the exit on {self.exit_floor()}! The catcher knows the floor but not the spot."), 4,
                             level="good")
        else:
            if "as" in msg:
                self.g.show_hint(L(f"答對了，{t['label']}到手！（{n}/{self.need}）栽贓成功：抓人的會看到 {t['floor']} 和 "
                                 f"{self.tasks[msg['as']]['floor']} 兩個樓層，猜不出是哪一層。", f"Correct, got the {t['label']}! ({n}/{self.need}) Frame worked: the catcher sees both {t['floor']} and "
                                 f"{self.tasks[msg['as']]['floor']} and can't tell which is real."), 4, level="good")
            else:
                self.g.show_hint(L(f"答對了，{t['label']}到手！（{n}/{self.need}）抓人的會知道這層有人在偷卷，快離開。", f"Correct, got the {t['label']}! ({n}/{self.need}) The catcher will know someone is cramming on this floor. Leave fast."), 3, level="good")

    def escape(self):
        self.finish("roommate", L(f"室友抱著考古題從 {self.exit_floor()} 的出口溜出去了，偷卷成功！", f"The roommate slipped out the exit on {self.exit_floor()} with the exams. Cramming success!"))

    # 使用者：出口固定在 1F 閘門，鬼（抓人的）可以直接守門 → 每局隨機一層、一個離樓梯電梯遠的角落。
    # 兩台用同一個 seed 算，結果一樣，不用另外同步。
    def exit_floor(self):
        return self._exit()[0]

    def exit_spot(self):
        return self._exit()[1]

    def _exit(self):
        if getattr(self, "_exit_at", None) is None:
            rng = random.Random(self.seed + 31)
            f = rng.choice(FLOORS)
            w = self.world_of(f)
            cells = sorted(w.reach())
            away = [st["pos"] for st in (w.stairs or {}).values()]
            door = self.car_door(f)
            if door:
                away.append(door[0])
            if f == "1F":
                away.append(w.start)            # 不要又是原本的閘門
            far = lambda k: min(((cell_pos(*k) - p).length() for p in away), default=99)
            walled = lambda k: any(w.char(k[0] + dc, k[1] + dr) in "#W" for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            pick = [k for k in cells if far(k) >= 14 and walled(k)] or [k for k in cells if far(k) >= 10] or cells
            self._exit_at = (f, rng.choice(pick))
        return self._exit_at

    def mark_task(self):
        """室友自己看得到：這層還沒做的任務（場景裡的驚嘆號＋小地圖）；做完了就標出口（這局隨機的那層）。"""
        g = self.g
        spot = None
        if len(self.done) >= self.need:
            if self.view == self.exit_floor():
                spot = cell_pos(*self.exit_spot())
        else:
            todo = [t for k, t in enumerate(self.tasks) if k not in self.done and t["floor"] == self.view]
            if todo:
                spot = todo[0]["pos"]
        g.bang.enabled = spot is not None and self.cctv is None
        exit_on = spot is not None and len(self.done) >= self.need and self.cctv is None
        if exit_on and self.beam is None:      # 出口光柱（使用者 12/16 新手引導）：大老遠就看得到出口在哪
            self.beam = Entity(model="cube", scale=(0.7, 14, 0.7), color=color.rgba32(90, 255, 140, 70),
                               unlit=True, double_sided=True)
            self.beam.setLightOff()
        if self.beam is not None:
            self.beam.enabled = exit_on
            if exit_on:
                self.beam.position = Vec3(spot.x, 7, spot.z)
        if spot is not None:
            g.bang.position = spot + Vec3(0, 2.3 + 0.12 * math.sin(time.time() * 3), 0)
            to = spot - g.player.position
            to.y = 0
            g.fade_bang(to.length(), hide=self.doing is not None)   # 靠近淡掉，翻書時藏起來（看得到鬼有沒有來）
        if any(pg[0] == self.view for pg in self.pings):
            return              # 同學罩我的標記正在顯示，小地圖先讓給它
        g.minimap.mark(spot)
