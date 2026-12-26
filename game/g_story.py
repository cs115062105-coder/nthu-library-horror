"""單人劇情：線索、對話、第二階段讀書、痛扁、結局（從 main.py 拆出來，行為不變）。"""
from lang import EN, L, diff_name, outfit_en
from hud import wrap as word_wrap
import math
import random
from minimap import bang_texture
from quiz import LOCKER_RIDDLES, NAMES as QUIZ_NAMES, pick as pick_quiz
from ursina import Entity, Vec2, Vec3, camera, color, raycast, scene, time
from world import cell_pos
from game_data import (BOOKS, CAUGHT_LIMIT, EXTRA_BOOKS, FIGHT_LINES, QUIZ_KIND, TRANSCRIPT)


class StoryMixin:
    """Game 的一部分：單人劇情：線索、對話、第二階段讀書、痛扁、結局。self 就是 Game。"""

    # ---------- 劇情：路人、線索、第二階段 ----------
    def clue_text(self):
        """左上角：目前查到的室友穿著。"""
        jacket, hat, bag = self.outfit
        got = lambda key, v: v if key in self.items else "？"
        return (L(f"室友今天：外套 {got('clue_jacket', jacket)}　帽子 {got('clue_hat', hat)}　"
                f"書包 {got('clue_bag', bag)}", f"Roommate today: jacket {outfit_en(got('clue_jacket', jacket))}   hat {outfit_en(got('clue_hat', hat)).replace('no hat', 'none')}   " f"backpack {outfit_en(got('clue_bag', bag))}"))

    def anchor(self, kind, data=None):
        it = next((t for t in self.world.interactables if t["kind"] == kind and (data is None or t.get("data") == data)), None)
        return it["pos"] if it else self.world.start

    def talkers(self):
        """這層樓會主動找你講話的人：說什麼、出什麼題、答對給什麼。"""
        floor, phase2 = self.world.floor, "phase2" in self.items
        out = []

        def quiz_talk(n, key, intro, kind, reward_lines, done_line):
            if key in self.items:
                self.dialog.talk([(n.who, done_line)])
                return

            def right():
                self.items.add(key)
                n.set_mark("")
                self.play("page")
                self.dialog.talk([(n.who, line) for line in reward_lines()])

            def wrong():
                self.mistake()
                self.dialog.talk([(n.who, L("哈哈，答錯了。再想想，想好再來找我。", "Ha, wrong. Think it over and come back when you've got it."))])
            self.dialog.talk([(n.who, line) for line in intro], quiz=pick_quiz(kind), on_right=right, on_wrong=wrong,
                             title=QUIZ_NAMES.get(kind))

        if floor == "1F" and not phase2:
            out.append(dict(who="學生", anchor=self.anchor("locker", self.locker_no), label=L("跟同學說話", "Talk to the student"),
                            action=lambda n: quiz_talk(
                                n, "clue_bag",
                                [L("你在找人？剛剛有個人鬼鬼祟祟地在自助取書櫃拿書，還一直回頭看。", "Looking for someone? Someone was sneaking around the self-service pickup lockers just now, grabbing books and looking over his shoulder."),
                                 L("他背的書包我記得很清楚……想知道？先猜猜我的謎語。", "I remember his backpack really well... Want to know? Solve my riddle first.")], "riddle",
                                lambda: [L(f"他背一個{self.outfit[2]}的書包！拿了三本微積分就往樓上衝。", f"He had a {outfit_en(self.outfit[2])} backpack! Took three calculus books and rushed upstairs.")],
                                L(f"就是那個背{self.outfit[2]}書包的人。加油啊！", f"The guy with the {outfit_en(self.outfit[2])} backpack. Good luck!"))))
        elif floor == "2F" and not phase2:
            out.append(dict(who="教授", anchor=self.anchor("lab_pc"), label=L("跟教授說話", "Talk to the professor"),
                            action=lambda n: quiz_talk(
                                n, "prof_hint",
                                [L("同學，你也是來找報告文獻的？現在的學生，報告都拖到最後一天。", "Looking for references for your report too? Students these days leave reports to the last day."),
                                 L("考你一題清華的常識，答對我就告訴你一件事。", "Here's a question about Tsinghua. Get it right and I'll tell you something.")], "nthu",
                                lambda: [L("不錯！剛剛有個學生在電腦教室最裡面那台電腦，一直在輸入密碼。", "Not bad! A student was just at the last computer in the computer room, typing in a password again and again."),
                                         L("他一邊看著一本微積分的書背，一邊打密碼……現在的學生，密碼都設這種。", "He kept looking at the spine of a calculus book while typing... students and their passwords these days.")],
                                L("電腦教室最裡面那台，密碼跟他那本微積分有關。快去吧。", "The last computer in the computer room. The password has to do with his calculus book. Go!"))))
        elif floor == "3F" and not phase2:
            out.append(dict(who="市民", anchor=self.anchor("tape"), label=L("跟阿伯說話", "Talk to the old man"),
                            action=lambda n: quiz_talk(
                                n, "clue_jacket",
                                [L("少年仔，你在找人喔？剛剛有個同學在那邊聽錄音帶，聽得好認真。", "Looking for someone, kid? A student was listening to a tape over there, really focused."),
                                 L("阿伯考你一個謎語，猜對我就跟你說他穿什麼。", "Answer this old man's riddle and I'll tell you what he was wearing.")], "riddle",
                                lambda: [L(f"他穿一件{self.outfit[0]}的外套，聽完錄音帶就往 4F 跑了。", f"He had a {outfit_en(self.outfit[0])} jacket. Ran up to 4F after the tape.")],
                                L(f"穿{self.outfit[0]}外套的那個啦，往 4F 去了。", f"The one in the {outfit_en(self.outfit[0])} jacket. Went up to 4F."))))
        elif floor == "4F" and not phase2:
            out.append(dict(who="學生", anchor=self.world.stairs["down"]["pos"], label=L("跟同學說話", "Talk to the student"), mark="…",
                            action=lambda n: self.dialog.talk([
                                (n.who, L("今天 4F 好多人在讀書，全部都穿得差不多……你在找誰？", "So many people studying on 4F today, and they all look the same... who are you looking for?")),
                                ("你", self.clue_text().replace(L("室友今天：", "Roommate today: "), L("我在找一個人：", "I'm looking for someone: "))),
                                (n.who, L("那你要看清楚喔，認錯人館員會過來罵人的。", "Look carefully then. Grab the wrong person and the librarian will come yell at you."))])))
        elif floor in ("5F", "6F") and phase2:
            out.append(dict(who="學生", anchor=self.world.stairs["down"]["pos"], label=L("跟同學說話", "Talk to the student"),
                            action=lambda n: quiz_talk(
                                n, f"tip_{floor}",
                                [L("……你也是來偷偷讀書的吧？我懂。頭包繃帶那個人一直在找你喔。", "...You're here to study in secret too, right? I get it. That guy with the bandaged head keeps looking for you."),
                                 L("考你一題，答對我就告訴你考試用書放在哪。", "Answer this and I'll tell you where the exam books are.")], "prog",
                                lambda: self.book_tip(),
                                L("書架那邊有發光的書，就是你要的。小心繃帶男。", "The glowing books on the shelves are the ones you want. Watch out for bandage guy."))))
        return out

    def book_tip(self):
        self.helping = True      # 直接開黃色驚嘆號，標出書的位置
        left = [BOOKS[b][0] for b in self.required if f"book_{b}" not in self.items]
        if not left:
            return [L("你書都拿齊了？那就找張桌子坐下來讀吧，記得躲著繃帶男。", "Got all your books? Then find a desk and read. Stay away from bandage guy.")]
        return [L(f"你要的是《{left[0]}》吧？我幫你在地圖上標起來了，跟著黃色驚嘆號走。", f"You want \"{left[0]}\", right? I marked it on your map. Follow the yellow exclamation mark.")]

    def place_books(self):
        """第二階段：在 5F、6F 的書架上放發光的考試用書。"""
        if "phase2" not in self.items:
            return
        w = self.world
        placed = {t["data"] for t in w.interactables if t["kind"] == "exam_book"}
        names = [b for b in self.required if BOOKS[b][1] == w.floor and f"book_{b}" not in self.items and b not in placed]
        if not names:
            return
        rng = random.Random(hash((self.code, w.floor)))
        faces = []
        for (c, r) in sorted(w.walkable):
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if w.char(c + dc, r + dr) == "B":
                    faces.append(((c, r), (dc, dr)))
        rng.shuffle(faces)
        chosen = []
        for cell, d in faces:
            if all((cell_pos(*cell) - cell_pos(*o)).length() > 16 for o, _ in chosen):
                chosen.append((cell, d))
            if len(chosen) == len(names):
                break
        for name, (cell, (dc, dr)) in zip(names, chosen):
            p = cell_pos(*cell)
            look = p + Vec3(dc, 0, -dr) * 0.75 + Vec3(0, 1.25, 0)
            book = Entity(model="cube", position=look, scale=(0.08, 0.3, 0.22) if dc else (0.22, 0.3, 0.08),
                          color=color.rgb(0.6, 1.0, 1.6))
            glow = Entity(model="quad", position=look + Vec3(0, 0.45, 0), billboard=True, scale=0.35,
                          texture=bang_texture(), color=color.rgb(1.2, 1.2, 1.2))
            w.owned += [book, glow]
            w.interactables.append(dict(kind="exam_book", pos=p, look=look, data=name, ents=(book, glow)))

    def take_book(self, thing):
        name = thing["data"]
        if f"book_{name}" in self.items:
            return
        self.items.add(f"book_{name}")
        for e in thing["ents"]:
            e.enabled = False
        self.world.interactables.remove(thing)
        self.play("page")
        self.show_hint(L(f"拿到《{BOOKS[name][0]}》！找張桌子坐下來偷偷讀（按 E）。", f"Got \"{BOOKS[name][0]}\"! Find a desk and sit down to read it in secret (press E)."), 3)

    def unread(self):
        return [b for b in self.required if f"book_{b}" in self.items and b not in self.studied]

    def study(self):
        books = self.unread()
        if not books or self.reading > 0:
            return
        self.reading_book = books[0]
        self.reading = 3.0
        self.player.speed = 0
        self.show_hint(L(f"你翻開《{BOOKS[books[0]][0]}》，偷偷讀了起來……（別被室友看到）", f"You open \"{BOOKS[books[0]][0]}\" and start reading in secret... (don't let your roommate see)"), 3)

    def finish_reading(self):
        name = self.reading_book
        kind = QUIZ_KIND[name]

        def right():
            self.studied.add(name)
            self.play("page")
            if all(b in self.studied for b in self.required):
                self.dialog.talk([("你", L(f"……讀完了。{len(self.required)} 本都讀完了。", f"...Done. All {len(self.required)} books read.")), ("旁白", L("期中考當天。", "Exam day."))],
                                 on_done=self.ending)
            else:
                self.show_hint(L(f"讀懂了！（{len(self.studied)}/{len(self.required)}）", f"Got it! ({len(self.studied)}/{len(self.required)})"), 3)

        def wrong():
            self.mistake()
            self.noise = 1.0
            self.show_hint(L("算錯了！你翻書翻得太用力，整層都聽到了。（再讀一次）", "Wrong! You flipped pages so hard the whole floor heard. (Read it again)"), 3)
        self.dialog.talk([("旁白", L(f"《{BOOKS[name][0]}》的習題：", f"An exercise from \"{BOOKS[name][0]}\":"))], quiz=pick_quiz(kind), title=QUIZ_NAMES.get(kind),
                         on_right=right, on_wrong=wrong)

    def grab_wrong(self, npc):
        self.mistake()
        self.show_hint(L("認錯人了！那位同學嚇了一跳：「你誰啊？」", "Wrong person! The student jumps: \"Who are you?!\""), 3)
        npc.mode = "read"
        self.later(lambda: setattr(npc, "mode", "decoy"), 6)
        self.warn()

    def hunter_spotted(self):
        """被繃帶室友抓到：播一小段動畫（他衝過來、把書搶走、把你痛扁一頓），懲罰是多找一本書；抓到 CAUGHT_LIMIT 次就 GAME OVER。"""
        if self.dead:
            return
        self.dead = True
        self.spotted += 1
        self.caught += 1
        self.reading = 0.0
        self.play("sting", volume=0.35)

        def after():
            self.flash.color = color.rgba32(30, 20, 20, 255)
            if self.caught >= CAUGHT_LIMIT:     # 動畫：你被打趴在地上，室友舉著書，GAME OVER
                self.flash_fade()
                self.cut.play("gameover", on_done=self.game_over)
                return
            extra = next((b for b in EXTRA_BOOKS if b not in self.required), None)
            if extra:
                self.required.append(extra)
                why = (L(f"被室友抓到了！（{self.caught}/{CAUGHT_LIMIT}）書被沒收，"
                       f"現在還要多讀一本《{BOOKS[extra][0]}》（在 {BOOKS[extra][1]}）。", f"Caught by your roommate! ({self.caught}/{CAUGHT_LIMIT}) Your book was confiscated, " f"now you also have to read \"{BOOKS[extra][0]}\" (on {BOOKS[extra][1]})."))
            else:
                why = L(f"被室友抓到了！（{self.caught}/{CAUGHT_LIMIT}）", f"Caught by your roommate! ({self.caught}/{CAUGHT_LIMIT})")
            self.dead = False
            self.new_day(why=why)
            self.later(self.flash_fade, 0.4)
        self.cut.play("caught", on_done=after)

    def game_over(self):
        self.update_prompt(off=True)
        self.hide_help()
        self.cleared = True
        self.dead = False
        self.goal_text.text = ""
        self.hunter.hide()
        self.player.enabled = False
        self.flash.color = color.rgba32(20, 10, 10, 120)
        self.note_bg.enabled = True
        self.note_x.enabled = False
        self.note_text.text = (L(f"—— GAME OVER ——\n\n你被室友抓到 {self.caught} 次。\n"
                               "他把你的考試用書全部沒收，還在宿舍門口貼了一張「偷卷者」。\n\n"
                               f"{self.difficulty}·第 {self.day} 天·館員警告 {self.total_warnings} 次\n按 Enter 回到大廳", f"-- GAME OVER --\n\nYour roommate caught you {self.caught} times.\n" "He confiscated all your exam books and stuck a \"CRAMMER\" sign on the dorm door.\n\n" f"{diff_name(self.difficulty)} · Day {self.day} · Librarian warnings {self.total_warnings}\nPress Enter to return to the lobby"))
        if EN:
            self.note_text.text = word_wrap(self.note_text.text, 80)

    def demo_jump(self, key):
        """Demo 快速跳關（使用者 pitch 用）：F1 線索都拿到、直接到 4F 認室友；F2 直接進第二階段的 5F。"""
        if self.dialog.active or self.entry:
            return
        self.items.update({"locker_known", "trail2", "trail3", "trail4", "clue_hat", "clue_bag", "clue_jacket"})
        if key == "f2":
            self.items.add("phase2")
            self.roommate.hide()
            self.player.mouse_sensitivity = Vec2(40, 40)
        target = "4F" if key == "f1" else "5F"
        self.flash.color = color.rgba32(0, 0, 0, 255)

        def go():
            self.load_floor(target, came="up")
            self.enter_floor(quiet=True)
            self.flash_fade()
            self.show_hint(L("（Demo 跳關）", "(Demo skip) ") + (L("線索都到手了：在 4F 的人群裡認出室友！", "You have all the clues: spot your roommate in the 4F crowd!") if key == "f1"
                                             else L("第二階段：在 5F、6F 找發光的考試用書，小心繃帶室友！", "Phase 2: find the glowing exam books on 5F and 6F. Watch out for your bandaged roommate!")), 4)
        self.later(go, 0.05)

    def start_phase2(self):
        r = self.roommate
        r.cower()                          # 旁白說他縮在地上求饒：真的蹲下來抱頭，鏡頭往下看著他
        away = self.player.position - r.position
        away.y = 0
        if away.length() > 1.5:            # 從椅子前面挪出來一點，不要跟椅子疊在一起
            r.root.position += away.normalized() * 0.45
        self.player.camera_pivot.rotation_x = 36

        def go():
            self.items.add("phase2")
            self.roommate.hide()
            self.cleared = False
            self.player.mouse_sensitivity = Vec2(40, 40)
            self.player.camera_pivot.rotation_x = 5
            self.spawn_roommate()
            self.show_hint(L("第二階段：上 5F、6F 找 3 本考試用書，坐下偷偷讀。小心頭包繃帶的室友！", "Phase 2: find 3 exam books on 5F and 6F, then sit down and read them in secret. Watch out for your bandaged roommate!"), 5)
        self.dialog.talk(TRANSCRIPT, on_done=go, lock=1.5)   # 剛痛扁完還在狂按 E，等一下才吃按鍵

    def player_sees(self, target):
        """目標在玩家視野內、而且中間沒有牆或書架擋住。"""
        eye = camera.world_position
        to = target + Vec3(0, 1.6, 0) - eye
        dist = to.length()
        if dist < 0.01:
            return True
        fwd = camera.forward
        if (to.x * fwd.x + to.y * fwd.y + to.z * fwd.z) / dist < math.cos(math.radians(42)):
            return False
        hit = raycast(eye, to.normalized(), distance=dist, ignore=(self.player,), traverse_target=scene)
        return not (hit.hit and hit.entity in self.solids)

    # ---------- 館員 ----------
    def warn(self):
        if self.dead or self.state != "play":
            return
        self.warnings += 1
        self.total_warnings += 1
        self.play("shh")
        self.tension.warned()
        if self.warnings >= 3:      # 動畫：館員在大門口指著外面，你垂頭喪氣走出去
            self.dead = True

            def out():
                self.dead = False
                self.new_day(why=L("你被館員請出了圖書館……", "The librarian escorted you out of the library..."))
                self.later(self.flash_fade, 0.4)

            def go():               # 先黑畫面換到 1F（隔天也從大門口重新進來），在真的出入口演
                if self.world.floor != "1F":
                    self.load_floor("1F", came="start")
                self.arrival, self.arrival_rot = self.world.start, 90
                self.librarian.reset(self.world.monster_start)
                self.spawn_roommate()
                self.flash_fade()
                self.cut.play("expel", on_done=out)
            self.update_prompt(off=True)
            self.hide_help()
            self.flash.color = color.rgba32(0, 0, 0, 255)
            self.later(go, 0.05)
            return
        line = L("館內請勿奔跑！", "No running in the library!") if self.running else L("請保持安靜！", "Please keep quiet!")
        text = L(f"館員：「噓——同學，{line}」（警告 {self.warnings}/3）", f"Librarian: \"Shh, {line}\" (warning {self.warnings}/3)")
        if (self.librarian.root.position - self.player.position).length() < 15:
            self.cut.play("warn", on_done=lambda: self.show_hint(text, 2), line=text)   # 動畫：館員轉過來搖手指
        else:
            self.show_hint(text, 3)

    # ---------- 室友 ----------
    def roommate_spotted(self):
        self.spotted += 1
        self.play("sting", volume=0.35)
        self.show_hint(random.choice([L("室友：「！？你怎麼在這？」（抱著書逃走了）", "Roommate: \"?! What are you doing here?\" (runs off clutching his books)"),
                                      L("室友：「我、我只是來還書的！」（拔腿就跑）", "Roommate: \"I-I'm just returning a book!\" (bolts)"),
                                      L("室友：「被發現了！」（把書塞進書包逃走）", "Roommate: \"Busted!\" (shoves the book in his bag and flees)")]), 3)
        self.roommate.flee()

    def catch_roommate(self):
        """抓到了！進入痛扁小遊戲。"""
        if self.fight or self.cleared:
            return
        r = self.roommate
        r.state = "caught"
        r.alarm.enabled = False
        r.book.enabled = False     # 手上的書放掉，不然痛扁時一塊藍板子卡在腰上、頭上
        r.stand()
        away = self.player.position - r.position
        away.y = 0
        if away.length() < 1.6:   # 退一點，整個人入鏡
            self.player.position = r.position + (away.normalized() if away.length() > 0.01 else Vec3(0, 0, 1)) * 1.6
        r.root.look_at_2d(self.player.position, "y")
        self.player.look_at_2d(r.position, "y")
        self.player.camera_pivot.rotation_x = 8
        self.player.speed = 0
        self.player.mouse_sensitivity = Vec2(0, 0)
        self.hidden = False
        self.fight = dict(hp=self.cfg["hits"], time=self.cfg["fight_time"], shake=0.0, hits=0)
        self.fight_title.text = L("抓到了！狂按 E 或滑鼠左鍵痛扁他！", "Got him! Mash E or left-click to beat him up!")
        self.fight_line.text = L("室友：「等、等一下！我可以解釋！」", "Roommate: \"W-wait! I can explain!\"")
        self.hp_bg.enabled = self.hp_bar.enabled = True
        self.hp_bar.scale_x = 0.6
        self.play("sting", volume=0.4)
        self.fx.begin()

    def hit(self):
        f = self.fight
        f["hp"] -= 1
        f["hits"] += 1
        f["shake"] = 0.15
        self.play("punch")
        self.fx.hit(f["hits"], final=f["hp"] <= 0)
        self.best_combo = max(self.best_combo, f["hits"])
        if f["hits"] % max(1, self.cfg["hits"] // 8) == 0:     # 越打臉上越多傷（瘀青、黑眼圈、腫包）
            self.roommate.add_bruise()
        self.hp_bar.scale_x = 0.6 * max(0, f["hp"]) / self.cfg["hits"]
        if f["hits"] % 4 == 1:
            self.fight_line.text = L("室友：「", "Roommate: \"") + random.choice(FIGHT_LINES) + L("」", "\"")
        if f["hp"] <= 0:
            self.end_fight_ui()
            self.start_phase2()

    def update_fight(self):
        f = self.fight
        f["time"] -= time.dt
        r = self.roommate
        if f["shake"] > 0:
            f["shake"] -= time.dt
            r.torso.rotation_x = -25 * f["shake"] / 0.15
            r.head.rotation_z = random.uniform(-25, 25)
        else:
            r.torso.rotation_x = 0
            r.head.rotation_z = 0
        self.fight_title.text = L(f"狂按 E 或滑鼠左鍵痛扁他！　{max(0, f['time']):.1f} 秒", f"Mash E or left-click to beat him up!   {max(0, f['time']):.1f} s")
        if f["time"] <= 0:   # 打不夠，他掙脫逃走
            self.end_fight_ui()
            self.show_hint(L("室友掙脫了！「下次再說！」……他又跑了。", "Your roommate broke free! \"Some other time!\"... and he's gone again."), 3)
            self.mistake()
            self.spotted += 1
            self.roommate.flee()

    def end_fight_ui(self):
        self.fx.end()
        self.fight = None
        self.fight_title.text = self.fight_line.text = ""
        self.hp_bg.enabled = self.hp_bar.enabled = False
        self.player.mouse_sensitivity = Vec2(40, 40)

    def goal(self):
        """左上角的目標：依樓層和已經查到的線索決定下一步。"""
        floor, items = self.world.floor, self.items
        if "phase2" in items:
            missing = [b for b in self.required if f"book_{b}" not in items]
            n = len(self.required)
            if self.unread():
                return L(f"找張桌子坐下，偷偷讀《{BOOKS[self.unread()[0]][0]}》（{len(self.studied)}/{n}）", f"Find a desk, sit down and secretly read \"{BOOKS[self.unread()[0]][0]}\" ({len(self.studied)}/{n})")
            if missing:
                return L(f"到 {BOOKS[missing[0]][1]} 找《{BOOKS[missing[0]][0]}》（書架上發光的那本，{len(self.studied)}/{n}）", f"Go to {BOOKS[missing[0]][1]} and find \"{BOOKS[missing[0]][0]}\" (the glowing one on the shelf, {len(self.studied)}/{n})")
            return L("讀完了！", "All read!")
        if "trail4" in items:
            if floor != "4F":
                return L("室友在 4F 中文書區！從樓梯間上去", "Your roommate is in the 4F Chinese books area! Take the stairs up")
            extra = "" if "notes" in items else L("（清華書房的展示櫃好像藏著什麼）", " (the Tsinghua Study display case seems to hide something)")
            return L(f"從一堆讀書的同學裡認出室友，趁他低頭時靠近按 E 抓住他{extra}", f"Spot your roommate among the students, walk up while his head is down and press E to grab him{extra}")
        if "trail3" in items:
            return L("到 3F 視聽區最裡面那台（螢幕亮著）聽錄音帶", "Go to the last station in the 3F AV area (screen on) and play the tape") if floor == "3F" else L("上 3F，找視聽區還在播的那台錄音機", "Go up to 3F and find the tape player still playing in the AV area")
        if "trail2" in items:
            return (L("登入電腦教室最裡面那台電腦（密碼跟他預約的書有關）", "Log in to the last computer in the computer room (the password has to do with his reserved book)") if floor == "2F"
                    else L("上 2F，去室友預約的電腦教室", "Go up to 2F, to the computer room your roommate booked"))
        if floor != "1F":
            return L("線索在 1F：回去查室友今天預約了什麼", "The clue is on 1F: go back and check what your roommate reserved today")
        if "locker_known" in items:
            return L(f"到北邊的自助取書區，打開謎語說的那一櫃：「{LOCKER_RIDDLES[self.locker_no]}」", f"Go to the self-service pickup lockers to the north and open the one from the riddle: \"{LOCKER_RIDDLES[self.locker_no]}\"")
        return L("先到左邊的聯合櫃臺還書，順便查室友的預約", "First return your books at the main counter on the left, and check your roommate's reservation")

    def ending(self):
        self.update_prompt(off=True)
        self.hide_help()
        self.cleared = True
        self.won = True
        self.tension.reset()
        self.tutorial.stop()
        self.goal_text.text = ""
        self.roommate.hide()
        self.player.enabled = False
        self.play("page")
        self.note_bg.enabled = True
        self.note_x.enabled = False
        if "notes" in self.items:
            story = (L("成績公布：你 92，他 100。他翻出那本展示櫃裡的筆記：\n「這本來就是要給你的。我怕你被當，才偷偷讀。」\n"
                     "你們決定期末不擺爛了，一起去總圖。\n\n—— 真結局：偷卷聯盟 ——", "Results: you 92, him 100. He pulls out the notebook from the display case:\n\"This was for you all along. I was afraid you'd fail, so I studied in secret.\"\n" "You decide not to slack off for finals. You'll go to the library together.\n\n-- True Ending: The Cramming Club --"))
        else:
            story = (L("成績公布：你 85，他 100。\n兩個人在宿舍對看三秒，同時大喊：「你偷卷！」\n"
                     "擺爛聯盟，正式解散。\n\n—— 結局：大家都在偷卷 ——", "Results: you 85, him 100.\nYou stare at each other in the dorm for three seconds, then both shout: \"YOU CRAMMED!\"\n" "The Slacker Alliance is officially dissolved.\n\n-- Ending: Everyone Was Cramming --"))
        self.note_text.text = (L(f"{story}\n{self.difficulty}·第 {self.day} 天·被室友發現 {self.spotted} 次·"
                               f"館員警告 {self.total_warnings} 次\n按 Enter 看評分", f"{story}\n{diff_name(self.difficulty)} · Day {self.day} · Spotted by roommate {self.spotted} times · " f"Librarian warnings {self.total_warnings}\nPress Enter to see your rating"))
        if EN:
            self.note_text.text = word_wrap(self.note_text.text, 80)
