"""互動：看得到哪些東西、按 E、密碼輸入、紙條（從 main.py 拆出來，行為不變）。"""
from lang import EN, L, outfit_en
from quiz import LOCKER_RIDDLES, NAMES as QUIZ_NAMES, pick as pick_quiz
from ursina import Vec2, Vec3, camera
from world import cell_pos
from game_data import (CLUES, NOTES, READABLE, wrap)


class InteractMixin:
    """Game 的一部分：互動：看得到哪些東西、按 E、密碼輸入、紙條。self 就是 Game。"""

    # ---------- 互動 ----------
    def show_note(self, text):
        self.play("page")
        if EN:              # 英文紙條：照卡片寬度換行
            from hud import wrap
            text = wrap(text, 80)
        self.note_text.text = text
        self.note_bg.enabled = True
        self.note_x.enabled = self.note_x_text.enabled = True
        self.later(self.hide_note, 8)

    def near(self, pos, dist):
        d = pos - self.player.position
        d.y = 0
        return d.length() < dist

    def code_hint(self):
        return " ".join(self.code[i] if i in self.found else "_" for i in range(3))

    def targets(self):
        """附近所有可以按 E 的東西：(看的位置, 要站的位置, 提示文字, 動作)。"""
        if self.versus:
            return self.versus.targets()
        out = []
        r = self.roommate
        if r.active and r.state in ("study", "look"):
            out.append((r.position + Vec3(0, 1.0, 0), r.position, L("抓住他！", "Grab him!"), self.catch_roommate))
        for key, note in self.notes.items():
            out.append((note.position, note.position, L("看紙條", "Read the note"), lambda k=key: self.read_note(k)))
        for name, pos in self.world.clues.items():
            label = L("看白板", "Read the whiteboard") if name == "whiteboard" else L("抽出那本凸出來的書", "Pull out the book that sticks out")
            look = self.world.whiteboard.position if name == "whiteboard" and self.world.whiteboard else pos
            out.append((look, pos, label, lambda n=name: self.read_clue(n)))
        for thing in self.world.interactables:
            out.append((thing.get("look", thing["pos"]), thing["pos"], self.label(thing), lambda t=thing: self.use(t)))
        out += self.crowd.targets()
        if "phase2" in self.items and self.unread() and self.world.floor in ("5F", "6F"):
            for p in self.world.hides:
                out.append((p + Vec3(0, 0.8, 0), p, L("坐下來偷偷讀書", "Sit down and study in secret"), self.study))
        for direction, stair in self.world.stairs.items():
            out.append((stair["door"].position, stair["pos"], L("上樓", "Go up") if direction == "up" else L("下樓", "Go down"),
                        lambda d=direction: self.take_stairs(d)))
        return out

    def focus(self):
        """玩家「正在看」的那個東西：要站得夠近，然後挑最接近視線正中央的。"""
        fwd = camera.forward
        fwd = Vec3(fwd.x, 0, fwd.z).normalized()
        best, best_score = None, None
        for look, stand, label, action in self.targets():
            to = look - self.player.position
            to.y = 0
            dist = to.length()
            if not (self.near(stand, 1.8) or dist < 2.4):
                continue
            facing = to.normalized().dot(fwd) if dist > 0.3 else 1.0
            if facing < 0.35 and dist > 1.2:   # 背對著的東西不算
                continue
            score = (1 - facing) * 3 + dist * 0.4
            if best_score is None or score < best_score:
                best, best_score = (label, action), score
        return best

    def interact(self):
        target = self.focus()
        if target:
            target[1]()
            return
        bank, aisle = self.world.bank_at(self.player.position)
        if bank and bank["aisle"] != aisle:
            self.world.open_aisle(bank, aisle)
            self.refresh_paths()
            self.play("rumble")

    def read_note(self, key):
        self.read_notes.add(key)
        self.show_note(wrap(NOTES[key], 24))

    def read_clue(self, name):
        index, text = CLUES[name]
        self.found.add(index)
        self.show_note(text.format(d=self.code[index]))

    @staticmethod
    def label(thing):
        kind = thing["kind"]
        if kind == "locker":
            return L(f"打開 A{thing['data']:02d} 櫃", f"Open locker A{thing['data']:02d}")
        return {"read": L("閱讀", "Read"), "counter_pc": L("到櫃臺還書", "Return books at the counter"), "lab_pc": L("使用電腦", "Use the computer"), "tape": L("聽錄音帶", "Play the tape"),
                "case": L("打開展示櫃", "Open the display case"), "exam_book": L("拿這本書", "Take this book")}.get(kind, L("查看", "Look"))

    def update_prompt(self, off=False):
        """準心下方顯示現在按 E 會做什麼。"""
        target = None if off or self.entry or self.hidden else self.focus()
        show = target and not self.note_bg.enabled      # 紙條開著時不要疊在字上面
        self.prompt.text = f"[E] {target[0]}" if show else ""
        self.prompt_bg.enabled = bool(show)
        if target:
            self.prompt_bg.scale = (len(self.prompt.text) * 0.022 + 0.04, 0.045)
        self.dot.enabled = not off

    def nearest_open(self, pos):
        """卡住時要回到的位置：離 pos 最近、而且站得下去的地方（不是原地）。"""
        return self.safe_spot(pos, avoid=pos)

    def safe_spot(self, pos, avoid=None):
        """離 pos 最近、真的站得下去的位置。走道格子的正中間有時候剛好壓到桌角、櫃子或玻璃
        （使用者 12/12：工讀生運書電梯傳下來卡進碰撞箱，完全動不了），所以每個格子試中間和前後左右，
        四周要有身體的空間、而且至少有一個方向走得動才算。"""
        import player as _pl
        p = self.player
        cells = sorted(self.world.reach(), key=lambda c: (cell_pos(*c) - Vec3(pos.x, 0, pos.z)).length())[:80]
        if not cells:
            return Vec3(pos.x, 0, pos.z)
        keep = Vec3(p.position)
        dirs = (Vec3(1, 0, 0), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 0, -1))
        try:
            for c in cells:
                base = cell_pos(*c)
                for ox, oz in ((0, 0), (0.4, 0), (-0.4, 0), (0, 0.4), (0, -0.4)):
                    q = Vec3(base.x + ox, 0, base.z + oz)
                    if avoid is not None and (q - Vec3(avoid.x, 0, avoid.z)).length() < 0.3:
                        continue
                    p.position = q
                    if p.clearance(q) >= _pl.RADIUS * 0.9 and not all(p.blocked(d, 0.05) for d in dirs):
                        return q
        finally:
            p.position = keep
        return cell_pos(*cells[0])

    def use(self, thing):
        """各樓層設施的互動：讀東西、查電腦、開取書櫃、登入電腦教室、聽錄音帶、開展示櫃。"""
        kind, data = thing["kind"], thing.get("data")
        if kind == "read":
            text = data.split(":", 1)[1] if data.startswith("history:") else READABLE[data]
            self.show_note(text)
        elif kind == "counter_pc":
            if "locker_known" in self.items:
                self.show_note(self.reservation())
                return

            def right():
                self.items.add("locker_known")
                self.show_note(self.reservation())

            def wrong():
                self.mistake()
                self.dialog.talk([("櫃臺館員", L("……同學，你真的有來過圖書館嗎？再想想看。", "...Have you ever actually been to a library? Think again."))])
            self.dialog.talk([("你", L("還書。這三本……逾期了一點點。（為了報告借的參考文獻）", "Returning these. Three books... a tiny bit overdue. (References borrowed for my report.)")),
                              ("櫃臺館員", L("逾期三天喔。好，已經還了。還有什麼事嗎？", "Three days overdue. OK, they're returned. Anything else?")),
                              ("你", L("那個……可以幫我查我室友今天預約了什麼書嗎？我要找他。", "Um... could you check what books my roommate reserved today? I'm looking for him.")),
                              ("櫃臺館員", L("查別人的預約？不行喔……除非你先答對這題館規，證明你是好讀者。", "Look up someone else's reservations? No... unless you answer this library-rules question first and prove you're a good reader."))],
                             quiz=pick_quiz("rule"), on_right=right, on_wrong=wrong, title=QUIZ_NAMES["rule"])
        elif kind == "exam_book":
            self.take_book(thing)
        elif kind == "locker":
            if data != self.locker_no:
                self.show_hint(L(f"A{data:02d}：別人的書，不要亂開。", f"A{data:02d}: someone else's books. Leave them alone."), 2)
                self.mistake()
            elif "trail2" in self.items:
                self.show_hint(L("你已經翻過這個櫃子了。", "You already searched this locker."), 2)
            else:
                self.items.add("trail2")
                self.play("page")
                self.show_note(L(f"櫃子裡：《微積分 精選 500 題》《線性代數 一次搞懂》《期中考 必勝寶典》\n"
                               f"微積分的書背貼著索書號：314.1 {self.call_no}\n"
                               "還夾著一張「2F 電腦教室」的座位預約單，時間就是今天。", f"In the locker: \"Calculus: 500 Best Problems\", \"Linear Algebra Made Easy\", \"Midterm Survival Guide\"\n" f"The calculus book's spine has a call number: 314.1 {self.call_no}\n" "Also tucked inside: a seat booking for the \"2F computer room\", for today."))
        elif kind == "lab_pc":
            if "trail3" in self.items:
                self.show_note(L("瀏覽紀錄還開著：「3F 視聽區 線代錄音」", "The browser history is still open: \"3F AV area linear algebra recording\""))
            elif "trail2" not in self.items:
                self.show_hint(L("一台上鎖的電腦。（先去 1F 查查室友今天預約了什麼）", "A locked computer. (Check on 1F what your roommate reserved today first.)"), 3)
                self.mistake()
            else:
                self.open_entry(L("電腦教室　登入", "Computer Room · Log In"), L("密碼提示：我今天預約的那本微積分，索書號的最後四碼", "Password hint: the last 4 digits of the call number of the calculus book I reserved today"), 4, self.lab_login)
        elif kind == "tape":
            if "trail3" not in self.items:
                self.show_hint(L("一台還在播的錄音機。這是誰的？", "A tape player, still playing. Whose is this?"), 2)
                self.mistake()
            else:
                self.play_tape()
        elif kind == "case":
            if "notes" in self.items:
                self.show_note(L("展示櫃已經空了。筆記在你書包裡。", "The display case is empty. The notes are in your backpack."))
            else:
                self.open_entry(L("清華書房　展示櫃", "Tsinghua Study · Display Case"), L(f"三碼密碼鎖　你記得的：{self.code_hint()}", f"3-digit lock   What you remember: {self.code_hint()}"), 3, self.case_open)

    def reservation(self):
        return (L(f"預約取書紀錄\n讀者：陳○○（你的室友）\n書名：《微積分　精選 500 題》（索書號 314.1 {self.call_no}）等 3 本\n"
                f"取書櫃：A0?　櫃號提示：{LOCKER_RIDDLES[self.locker_no]}\n……說好的擺爛呢？", f"Book pickup record\nReader: Chen ○○ (your roommate)\nTitle: \"Calculus: 500 Best Problems\" (call no. 314.1 {self.call_no}) and 2 more\n" f"Locker: A0?\nLocker hint: {LOCKER_RIDDLES[self.locker_no]}\n...So much for slacking off together?"))

    # 使用者 12/20：建校年 1956 大家可能不知道 → 改成 1F 預約紀錄上那本書的索書號（每局不同，Demo 時看過的人也不能直接報答案）
    def lab_login(self, code):
        if code != self.call_no:
            self.lab_wrong += 1
            self.mistake()          # 先算錯誤（可能跳出卡關提示），再顯示密碼錯誤，才不會被蓋掉
            self.show_hint(L("密碼錯誤。", "Wrong password.") if self.lab_wrong < 2 else
                           L("密碼錯誤。\n（忘了索書號？取書櫃裡的書背有貼，1F 櫃臺電腦也能再查一次預約紀錄）", "Wrong password.\n(Forgot the call number? It's on the spine of the book in the pickup locker, or check the reservation again at the 1F counter computer.)"), 4)
            return
        self.items.add("trail3")
        self.items.add("clue_hat")
        self.show_note(L("登入成功。室友的搜尋紀錄：\n「怎麼偷讀書不被室友發現」「3F 視聽區 線代錄音」\n"
                       f"雲端相簿最新一張：今天的自拍，戴著{self.outfit[1]}（臉用貼圖遮住了）", "Logged in. Your roommate's search history:\n\"how to study secretly without roommate noticing\" \"3F AV area linear algebra recording\"\n" f"Newest photo in the cloud album: a selfie from today, wearing {outfit_en(self.outfit[1]) if self.outfit[1] == '沒戴帽子' else 'a ' + outfit_en(self.outfit[1])} (face covered with a sticker)"))

    def play_tape(self):
        """3F 視聽座位的錄音帶：嗶幾聲就是第一碼。"""
        if self.tape_playing:
            return
        self.tape_playing = True
        n = int(self.code[0])
        self.show_hint(L("（喀。錄音帶開始轉）", "(Click. The tape starts turning.)"), 1.2)
        for i in range(n):
            self.later(lambda k=i + 1: (self.play("beep"), self.show_hint(L("嗶 ", "Beep ") * k, 1.5)), 1.5 + i * 0.6)

        def done():
            self.tape_playing = False
            self.found.add(0)
            self.items.add("trail4")
            self.show_note(L("錄音帶是室友自己錄的線代重點，最後他小聲說：\n「……錄到這裡，我上 4F 中文書區繼續讀，讀到閉館。\n絕對不能讓他知道。」\n（剛剛嗶了幾聲？記下來）", "The tape is your roommate's own linear algebra notes. At the end he whispers:\n\"...That's it for this one. I'm going up to the 4F Chinese books area to study until closing.\nHe must never find out.\"\n(How many beeps were there? Remember that.)"))
        self.later(done, 2.5 + n * 0.6)

    def case_open(self, code):
        if code != self.code:
            self.show_hint(L("鎖沒有開。", "The lock didn't open."), 2)
            return
        self.items.add("notes")
        self.play("page")
        self.show_note(L("展示櫃裡是一本手寫筆記，封面寫著：\n「給那個說要擺爛的傢伙　期中考重點」\n……你默默把它收進書包。", "Inside the case is a handwritten notebook. The cover says:\n\"For the guy who said he'd slack off: midterm notes\"\n...You quietly put it in your backpack."))

    # ---------- 輸入密碼的畫面 ----------
    def open_entry(self, title, hint, length, on_submit):
        self.entry = dict(buf="", length=length, on_submit=on_submit)
        self.hide_note()
        self.entry_bg.enabled = True
        if EN:              # 英文提示比較長：照框的寬度換行
            from hud import wrap
            hint = wrap(hint, 66)
        self.entry_title.text = f"{title}\n{hint}"
        extra = hint.count("\n") * 0.035                      # 提示比較長（推理題）時框往上長
        self.entry_bg.scale_y = 0.45 + extra
        self.entry_bg.y = extra / 2
        self.entry_title.y = 0.16 + extra / 2
        self.player.mouse_sensitivity = Vec2(0, 0)
        self.refresh_entry()

    def refresh_entry(self):
        e = self.entry
        shown = " ".join(e["buf"].ljust(e["length"], "_"))
        self.entry_text.text = shown
        self.entry_tip.text = L("數字鍵輸入　Enter 確定　Esc 取消", "Type digits   Enter Confirm   Esc Cancel")

    def entry_key(self, key):
        e = self.entry
        if key in "0123456789" and len(key) == 1 and len(e["buf"]) < e["length"]:
            e["buf"] += key
        elif key == "backspace":
            e["buf"] = e["buf"][:-1]
        elif key == "enter":
            buf, fn = e["buf"], e["on_submit"]
            self.close_entry()
            fn(buf)
            return
        elif key == "escape":
            self.close_entry()
            return
        self.refresh_entry()

    def close_entry(self):
        self.entry = None
        self.entry_bg.enabled = False
        self.entry_title.text = ""
        self.entry_text.text = self.entry_tip.text = ""
        self.player.mouse_sensitivity = Vec2(40, 40)

    def hide_note(self):
        self.note_text.text = ""
        self.note_bg.enabled = False
        self.note_x_text.enabled = False
