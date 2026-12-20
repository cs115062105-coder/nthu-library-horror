"""單人劇情：線索、對話、第二階段讀書、痛扁、結局（從 main.py 拆出來，行為不變）。"""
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
        return (f"室友今天：外套 {got('clue_jacket', jacket)}　帽子 {got('clue_hat', hat)}　"
                f"書包 {got('clue_bag', bag)}")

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
                self.dialog.talk([(n.who, "哈哈，答錯了。再想想，想好再來找我。")])
            self.dialog.talk([(n.who, line) for line in intro], quiz=pick_quiz(kind), on_right=right, on_wrong=wrong,
                             title=QUIZ_NAMES.get(kind))

        if floor == "1F" and not phase2:
            out.append(dict(who="學生", anchor=self.anchor("locker", self.locker_no), label="跟同學說話",
                            action=lambda n: quiz_talk(
                                n, "clue_bag",
                                ["你在找人？剛剛有個人鬼鬼祟祟地在自助取書櫃拿書，還一直回頭看。",
                                 "他背的書包我記得很清楚……想知道？先猜猜我的謎語。"], "riddle",
                                lambda: [f"他背一個{self.outfit[2]}的書包！拿了三本微積分就往樓上衝。"],
                                f"就是那個背{self.outfit[2]}書包的人。加油啊！")))
        elif floor == "2F" and not phase2:
            out.append(dict(who="教授", anchor=self.anchor("lab_pc"), label="跟教授說話",
                            action=lambda n: quiz_talk(
                                n, "prof_hint",
                                ["同學，你也是來找報告文獻的？現在的學生，報告都拖到最後一天。",
                                 "考你一題清華的常識，答對我就告訴你一件事。"], "nthu",
                                lambda: ["不錯！剛剛有個學生在電腦教室最裡面那台電腦，一直在輸入密碼。",
                                         "我瞄到他的密碼：一天的小時數，再接一小時的分鐘數……他說每一分鐘都要拿來讀書。"],
                                "電腦教室最裡面那台，密碼是一天幾小時接一小時幾分鐘。快去吧。")))
        elif floor == "3F" and not phase2:
            out.append(dict(who="市民", anchor=self.anchor("tape"), label="跟阿伯說話",
                            action=lambda n: quiz_talk(
                                n, "clue_jacket",
                                ["少年仔，你在找人喔？剛剛有個同學在那邊聽錄音帶，聽得好認真。",
                                 "阿伯考你一個謎語，猜對我就跟你說他穿什麼。"], "riddle",
                                lambda: [f"他穿一件{self.outfit[0]}的外套，聽完錄音帶就往 4F 跑了。"],
                                f"穿{self.outfit[0]}外套的那個啦，往 4F 去了。")))
        elif floor == "4F" and not phase2:
            out.append(dict(who="學生", anchor=self.world.stairs["down"]["pos"], label="跟同學說話", mark="…",
                            action=lambda n: self.dialog.talk([
                                (n.who, "今天 4F 好多人在讀書，全部都穿得差不多……你在找誰？"),
                                ("你", self.clue_text().replace("室友今天：", "我在找一個人：")),
                                (n.who, "那你要看清楚喔，認錯人館員會過來罵人的。")])))
        elif floor in ("5F", "6F") and phase2:
            out.append(dict(who="學生", anchor=self.world.stairs["down"]["pos"], label="跟同學說話",
                            action=lambda n: quiz_talk(
                                n, f"tip_{floor}",
                                ["……你也是來偷偷讀書的吧？我懂。頭包繃帶那個人一直在找你喔。",
                                 "考你一題，答對我就告訴你考試用書放在哪。"], "prog",
                                lambda: self.book_tip(),
                                "書架那邊有發光的書，就是你要的。小心繃帶男。")))
        return out

    def book_tip(self):
        self.helping = True      # 直接開黃色驚嘆號，標出書的位置
        left = [BOOKS[b][0] for b in self.required if f"book_{b}" not in self.items]
        if not left:
            return ["你書都拿齊了？那就找張桌子坐下來讀吧，記得躲著繃帶男。"]
        return [f"你要的是《{left[0]}》吧？我幫你在地圖上標起來了，跟著黃色驚嘆號走。"]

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
        self.show_hint(f"拿到《{BOOKS[name][0]}》！找張桌子坐下來偷偷讀（按 E）。", 3)

    def unread(self):
        return [b for b in self.required if f"book_{b}" in self.items and b not in self.studied]

    def study(self):
        books = self.unread()
        if not books or self.reading > 0:
            return
        self.reading_book = books[0]
        self.reading = 3.0
        self.player.speed = 0
        self.show_hint(f"你翻開《{BOOKS[books[0]][0]}》，偷偷讀了起來……（別被室友看到）", 3)

    def finish_reading(self):
        name = self.reading_book
        kind = QUIZ_KIND[name]

        def right():
            self.studied.add(name)
            self.play("page")
            if all(b in self.studied for b in self.required):
                self.dialog.talk([("你", f"……讀完了。{len(self.required)} 本都讀完了。"), ("旁白", "期中考當天。")],
                                 on_done=self.ending)
            else:
                self.show_hint(f"讀懂了！（{len(self.studied)}/{len(self.required)}）", 3)

        def wrong():
            self.mistake()
            self.noise = 1.0
            self.show_hint("算錯了！你翻書翻得太用力，整層都聽到了。（再讀一次）", 3)
        self.dialog.talk([("旁白", f"《{BOOKS[name][0]}》的習題：")], quiz=pick_quiz(kind), title=QUIZ_NAMES.get(kind),
                         on_right=right, on_wrong=wrong)

    def grab_wrong(self, npc):
        self.mistake()
        self.show_hint("認錯人了！那位同學嚇了一跳：「你誰啊？」", 3)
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
                why = (f"被室友抓到了！（{self.caught}/{CAUGHT_LIMIT}）書被沒收，"
                       f"現在還要多讀一本《{BOOKS[extra][0]}》（在 {BOOKS[extra][1]}）。")
            else:
                why = f"被室友抓到了！（{self.caught}/{CAUGHT_LIMIT}）"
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
        self.note_text.text = (f"—— GAME OVER ——\n\n你被室友抓到 {self.caught} 次。\n"
                               "他把你的考試用書全部沒收，還在宿舍門口貼了一張「偷卷者」。\n\n"
                               f"{self.difficulty}·第 {self.day} 天·館員警告 {self.total_warnings} 次\n按 Enter 回到大廳")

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
            self.show_hint("（Demo 跳關）" + ("線索都到手了：在 4F 的人群裡認出室友！" if key == "f1"
                                             else "第二階段：在 5F、6F 找發光的考試用書，小心繃帶室友！"), 4)
        self.later(go, 0.05)

    def start_phase2(self):
        def go():
            self.items.add("phase2")
            self.roommate.hide()
            self.cleared = False
            self.player.mouse_sensitivity = Vec2(40, 40)
            self.spawn_roommate()
            self.show_hint("第二階段：上 5F、6F 找 3 本考試用書，坐下偷偷讀。小心頭包繃帶的室友！", 5)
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
                self.new_day(why="你被館員請出了圖書館……")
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
        line = "館內請勿奔跑！" if self.running else "請保持安靜！"
        text = f"館員：「噓——同學，{line}」（警告 {self.warnings}/3）"
        if (self.librarian.root.position - self.player.position).length() < 15:
            self.cut.play("warn", on_done=lambda: self.show_hint(text, 2), line=text)   # 動畫：館員轉過來搖手指
        else:
            self.show_hint(text, 3)

    # ---------- 室友 ----------
    def roommate_spotted(self):
        self.spotted += 1
        self.play("sting", volume=0.35)
        self.show_hint(random.choice(["室友：「！？你怎麼在這？」（抱著書逃走了）",
                                      "室友：「我、我只是來還書的！」（拔腿就跑）",
                                      "室友：「被發現了！」（把書塞進書包逃走）"]), 3)
        self.roommate.flee()

    def catch_roommate(self):
        """抓到了！進入痛扁小遊戲。"""
        if self.fight or self.cleared:
            return
        r = self.roommate
        r.state = "caught"
        r.alarm.enabled = False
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
        self.fight_title.text = "抓到了！狂按 E 或滑鼠左鍵痛扁他！"
        self.fight_line.text = "室友：「等、等一下！我可以解釋！」"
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
            self.fight_line.text = "室友：「" + random.choice(FIGHT_LINES) + "」"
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
        self.fight_title.text = f"狂按 E 或滑鼠左鍵痛扁他！　{max(0, f['time']):.1f} 秒"
        if f["time"] <= 0:   # 打不夠，他掙脫逃走
            self.end_fight_ui()
            self.show_hint("室友掙脫了！「下次再說！」……他又跑了。", 3)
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
                return f"找張桌子坐下，偷偷讀《{BOOKS[self.unread()[0]][0]}》（{len(self.studied)}/{n}）"
            if missing:
                return f"到 {BOOKS[missing[0]][1]} 找《{BOOKS[missing[0]][0]}》（書架上發光的那本，{len(self.studied)}/{n}）"
            return "讀完了！"
        if "trail4" in items:
            if floor != "4F":
                return "室友在 4F 中文書區！從樓梯間上去"
            extra = "" if "notes" in items else "（清華書房的展示櫃好像藏著什麼）"
            return f"從一堆讀書的同學裡認出室友，趁他低頭時靠近按 E 抓住他{extra}"
        if "trail3" in items:
            return "到 3F 視聽區最裡面那台（螢幕亮著）聽錄音帶" if floor == "3F" else "上 3F，找視聽區還在播的那台錄音機"
        if "trail2" in items:
            return ("登入電腦教室最裡面那台電腦（密碼：一天幾小時接一小時幾分鐘）" if floor == "2F"
                    else "上 2F，去室友預約的電腦教室")
        if floor != "1F":
            return "線索在 1F：回去查室友今天預約了什麼"
        if "locker_known" in items:
            return f"到北邊的自助取書區，打開謎語說的那一櫃：「{LOCKER_RIDDLES[self.locker_no]}」"
        return "先到左邊的聯合櫃臺還書，順便查室友的預約"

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
            story = ("成績公布：你 92，他 100。他翻出那本展示櫃裡的筆記：\n「這本來就是要給你的。我怕你被當，才偷偷讀。」\n"
                     "你們決定期末不擺爛了，一起去總圖。\n\n—— 真結局：偷卷聯盟 ——")
        else:
            story = ("成績公布：你 85，他 100。\n兩個人在宿舍對看三秒，同時大喊：「你偷卷！」\n"
                     "擺爛聯盟，正式解散。\n\n—— 結局：大家都在偷卷 ——")
        self.note_text.text = (f"{story}\n{self.difficulty}·第 {self.day} 天·被室友發現 {self.spotted} 次·"
                               f"館員警告 {self.total_warnings} 次\n按 Enter 看評分")
