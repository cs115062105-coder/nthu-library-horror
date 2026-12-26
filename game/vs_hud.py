"""雙人模式：畫面：任務卡、HUD、隊伍、結算（從 versus.py 拆出來，行為不變）。"""
from lang import L
from ursina import Entity, Text, camera, color, time
from vs_common import (ASK_UNLOCK, CHARS, CLOAK, CLONE_STUN, COVER_SPRINT, DASH, DASH_TIRED, DISGUISE, HEADSTART, ITEM_NAME, ROLE_NAME, SHORT, TAGS, TRAP_MAX_CHARGE, TRAP_RECHARGE, TRAP_SLOW_TIME, wear)


class HudMixin:
    """Versus 的一部分：畫面：任務卡、HUD、隊伍、結算。self 就是 Versus。"""

    def show_brief(self):
        """開局任務卡（使用者 12/16 新手引導）：鬼在閉眼的 10 秒看；室友開局坐著（最安全）時看，
        一直留著，按任意鍵或站起來才關（沒位子坐就 10 秒自動關）。"""
        from pickroom import SIDE_COL, card_image
        from ursina import Texture
        multi = len(self.roster) > 2
        if self.role == "catcher":
            title = L("你是抓人的（鬼）", "You are the Catcher")
            lines = [L("目標：在人群裡認出真人室友，靠近按 E 抓住他。", "Goal: spot the real roommate in the crowd, get close and press E to grab."),
                     L(f"小心！抓錯 {self.warn_limit} 次就輸，抓錯後 5 秒不能再抓。", f"Careful! {self.warn_limit} wrong grabs and you lose; after a wrong grab you can't grab for 5 s."),
                     L("線索：跑步聲、右上角的通報、道具 1「問館員」（開局 50 秒後能用）。", "Clues: running steps, alerts (top right), item 1 'Ask Librarian' (usable after 50 s).")]
            if multi:
                lines.append(L("室友有好幾個：全部抓到才贏，任何一個溜出去你就輸。", "There are several roommates: catch them all to win; if any one escapes, you lose."))
        else:
            title = L("你是偷卷室友", "You are the Roommate")
            lines = [L(f"目標：找「！」書櫃翻考古題（答對才拿到），拿齊 {self.need} 份，從出口溜出去。", f"Goal: search the '!' shelves for exams (answer right to get one), collect {self.need}, then sneak out the exit."),
                     L("混在穿一樣的路人裡：用走的，跑步會有腳步聲。", "Blend in with lookalikes: walk, because running makes noise."),
                     L("道具 1「同學罩我」：看到鬼在哪，還能無聲衝刺。", "Item 1 'Cover Me': shows where the catcher is and lets you dash silently.")]
            if multi:
                lines.append(L("考古題全隊共用，一個人溜出去全隊贏；被抓就改當觀戰。", "Exams are shared by the team; one escape wins for everyone. If caught, you spectate."))
        sub = L("躲貓貓", "Hide & Seek")
        if self.char:
            name, skill, _, _ = CHARS[self.role][self.char]
            sub = L(f"{name}｜Q {skill}", name)
            passive, q = SHORT.get(self.char, ("", TAGS.get(self.char, skill)))   # 使用者 12/20：技能說明短且明確
            lines.append(L(f"按 Q {skill}：{q}。", f"Press Q for {skill}: {q}.") + (L(f"被動：{passive}。", f" Passive: {passive}.") if passive else ""))
        names = [CHARS[p.role][p.char][0] for p in self.foes() if p.char in CHARS.get(p.role, {})]
        if names:
            lines.append(L(f"對手是{'、'.join(names)}！", f"Your opponent: {', '.join(names)}!"))
        if self.underdog(self.role):
            lines.append(L(f"你們人比較少：每人可以抓錯 {self.warn_limit} 次，技能冷卻只要 {int(self.cd_mult() * 100)}%。", f"Your side is smaller: each of you gets {self.warn_limit} wrong grabs, and skill cooldowns are only {int(self.cd_mult() * 100)}%."))
        seated = self.role == "roommate" and self.seat is not None
        img = card_image(self.g.font_path, title, sub, lines,
                         L("按任意鍵或站起來就關掉", "Press any key or stand up to close") if seated else L("按任意鍵關掉（10 秒後自動關）", "Press any key to close (closes in 10 s)"),
                         accent=SIDE_COL.get(self.role, (200, 120, 50)))
        w = 1.0 if self.role == "catcher" else 0.9
        h = w * img.size[1] / img.size[0]
        self.brief.texture = Texture(img, filtering="bilinear")
        self.brief.scale = (w, h)
        self.brief.y = -0.1
        self.brief.enabled = True
        self.brief_seated = seated
        self.brief_t = 0.0 if seated else HEADSTART

    def close_brief(self):
        self.brief.enabled = False
        self.brief_t = 0.0

    def update_hud(self):
        g = self.g
        if self.hud.on:
            self.update_new_hud()
            return
        used = self.round - max(0.0, self.time_left)
        minutes = 18 * 60 + int(used / self.round * 240)
        left = max(0, int(self.time_left))
        if self.role == "roommate":
            miss = L(f"抓人的抓錯 {self.foe_warns()}/{self.limit(self.other_role()) * max(1, len(self.foes()))}", f"Catcher wrong grabs {self.foe_warns()}/{self.limit(self.other_role()) * max(1, len(self.foes()))}")
        else:
            miss = L(f"{'抓錯' if self.role == 'catcher' else '盤查錯'} {self.warnings}/{self.warn_limit}", f"{'Wrong grabs' if self.role == 'catcher' else 'Wrong checks'} {self.warnings}/{self.warn_limit}")
        g.clock_text.text = (L(f"{minutes // 60:02d}:{minutes % 60:02d}　{'多人' if len(self.roster) > 2 else '雙人'} {self.floor}　你是{ROLE_NAME[self.role]}　"
                             f"剩 {left // 60}:{left % 60:02d}　{miss}", f"{minutes // 60:02d}:{minutes % 60:02d}   {'Multi' if len(self.roster) > 2 else 'Duo'} {self.floor}   You: {ROLE_NAME[self.role]}   "
                             f"{left // 60}:{left % 60:02d} left   {miss}"))
        if self.mode == "hide":
            n = len(self.done)
            if self.role == "roommate":
                if n >= self.need:
                    g.goal_text.text = L(f"目標：任務完成！去 {self.exit_floor()} 的出口溜出去（驚嘆號）", f"Goal: done! Sneak out the exit on {self.exit_floor()} (the !)")
                else:
                    left = "、".join(t["floor"] for k, t in enumerate(self.tasks) if k not in self.done)
                    g.goal_text.text = L(f"目標：找考古題 {n}/{self.need}（還有：{left}，到驚嘆號那格書櫃按 E），再從出口溜出去", f"Goal: exams {n}/{self.need} (left: {left}; press E at the '!' shelf), then sneak out the exit")
                g.look_text.text = (L(f"你今天穿：{wear(self.outfit)}（每層都有幾個人跟你一樣）　E 坐下假裝讀書", f"Today you wear: {wear(self.outfit)} (a few people on every floor look the same)   E sit and pretend to read")
                                    if self.disguise <= 0 else L(f"變裝中（還有 {int(self.disguise) + 1} 秒）：抓人的認不出你", f"Disguised ({int(self.disguise) + 1} s left): the catcher can't recognise you"))
            else:
                g.goal_text.text = (L(f"目標：室友任務做完了，要從 {self.exit_floor()} 溜出去（出口在那層哪裡不知道），快找到他！", f"Goal: the roommate is done and will escape from {self.exit_floor()} (exact exit unknown). Find them fast!") if n >= self.need else
                                    L(f"目標：室友在偷卷（做完 {self.need} 個任務就會溜走），找出動作怪怪的人按 E 抓住他", f"Goal: the roommate is cramming (escapes after {self.need} tasks). Find whoever acts odd and press E to grab"))
                g.look_text.text = L(f"室友穿：{wear(self.outfit)}（每層都有幾個人穿這樣）", f"Roommate wears: {wear(self.outfit)} (a few people on every floor dress like this)")
        elif self.role == "catcher":
            g.goal_text.text = L("目標：室友在 2F–6F 某一層。認出他抓住他，但別讓館員發現你在找人", "Goal: the roommate is on one of 2F-6F. Grab them, but don't let the librarian see you hunting")
            g.look_text.text = L(f"室友穿：{wear(self.outfit)}（旁邊有人穿得很像）　每層都有廁所可以換衣服", f"Roommate wears: {wear(self.outfit)} (others dress similarly)   every floor has a toilet to change clothes")
        else:
            g.goal_text.text = L("目標：找出混在人群裡的抓人的，靠近按 E 盤查", "Goal: find the catcher hiding in the crowd, get close and press E to question")
            g.look_text.text = L("1F 監控室可以看全館；有人抓錯人會告訴你在哪層", "The 1F CCTV room shows the whole library; wrong grabs tell you the floor")

    def foe_warns(self):
        return sum(p.warn for p in self.foes())

    def spectate_line(self):
        """觀戰中：畫面上說誰還在場上。"""
        mates = [p for p in self.mates() if not p.out]
        if not mates:
            return L("觀戰中", "Spectating")
        where = L("、", ", ").join(L(f"{'隊友' + str(p.n) if len(self.mates()) > 1 else '隊友'}在 {p.s.get('f', '?') if p.s else '?'}", f"{'Teammate ' + str(p.n) if len(self.mates()) > 1 else 'Teammate'} on {p.s.get('f', '?') if p.s else '?'}")
                         for p in mates)
        return L(f"觀戰中：{where}（可以走樓梯去看）", f"Spectating: {where} (take the stairs to watch)")

    def update_new_hud(self):
        """躲貓貓的新介面（hud.py）：把這局的狀態整理好交給它畫。"""
        g = self.g
        for e in (g.hud_bg, g.clock_text, g.goal_text, g.look_text):
            e.enabled = False
        left = max(0, int(self.time_left))
        n = len(self.done)
        nr = self.team("roommate")
        if self.role == "roommate":
            note = L(f"去 {self.exit_floor()} 出口溜出去！", f"Sneak out the exit on {self.exit_floor()}!") if n >= self.need else L("驚嘆號那格書櫃按 E", "Press E at the '!' shelf")
            nf = max(1, len(self.foes()))
            rows = [(L("考古題", "Exams"), n, self.need, "circle", note),
                    (L("對手抓錯", "Foe miss"), self.foe_warns(), self.limit(self.other_role()) * nf, "cross", L(f"{nf} 個鬼", f"{nf} catchers") if nf > 1 else "")]
            if nr > 1:
                rows.append((L("還在場上", "Still free"), self.standing("roommate"), nr, "circle", L("全被抓光就輸", "All caught = lose")))
            look = (L(f"你穿：{wear(self.outfit)}", f"You wear: {wear(self.outfit)}") if self.disguise <= 0 else L("變裝中：抓人的認不出你", "Disguised: the catcher can't tell")) + L("\nE 坐下假裝讀書", "\nE sit and pretend to read")
            marks = {t["floor"]: ("done" if k in self.done else "todo") for k, t in enumerate(self.tasks)}
            if n >= self.need:
                marks = {f: v for f, v in marks.items() if v == "done"}
        else:
            k = self.warn_limit - self.warnings
            rows = [(L("室友進度", "Roommate"), n, self.need, "circle", L(f"他要從 {self.exit_floor()} 溜走，快找！", f"Escaping from {self.exit_floor()}, hurry!") if n >= self.need else ""),
                    (L("抓錯", "Misses"), self.warnings, self.warn_limit, "cross", L(f"再錯 {k} 次就出局", f"{k} more and you're out") if k == 1 else "")]
            if nr > 1:
                rows.append((L("室友剩", "Left"), self.standing("roommate"), nr, "circle", L("抓光才算贏", "Catch all to win")))
            look = L(f"室友穿：{wear(self.outfit)}", f"Roommate wears: {wear(self.outfit)}")
            marks = {}
        role = ROLE_NAME[self.role] + (f"　{CHARS[self.role][self.char][0]}" if self.char else "")
        if self.out:
            look = self.spectate_line()
            role += L("（出局）", " (out)")
        panel = dict(floor=self.floor, time=f"{left // 60}:{left % 60:02d}", secs_left=self.time_left, role=role,
                     rows=rows, look=look)
        slots = []
        for i in range(2):
            kind = self.inv[i] if i < len(self.inv) else None
            if not kind:
                slots.append((None, "", 0, "", False))
                continue
            wait = ASK_UNLOCK - (self.round - self.time_left) if kind == "ask" and self.started else 0
            slots.append((kind, ITEM_NAME[kind], wait / ASK_UNLOCK if wait > 0 else 0,
                          str(int(wait) + 1) if wait > 0 else "", wait <= 0 and self.started))
        if self.char:
            name, skill, _, cd = CHARS[self.role][self.char]
            icon = self.SKILL_ICON.get(self.char, "scan")
            if self.char == "stalker":
                empty = self.charges <= 0
                rest = TRAP_RECHARGE - self.charge_t
                slots.append((icon, f"{skill} {self.charges}/{TRAP_MAX_CHARGE}", rest / TRAP_RECHARGE if empty else 0,
                              str(int(rest) + 1) if empty else "", not empty and self.started))
            else:
                busy = self.skill_cd > 0
                label = skill + (L("（備好）", " (ready)") if self.elim or self.frame else "")
                slots.append((icon, label, self.skill_cd / (cd * self.cd_mult()) if busy and cd else 0,
                              str(int(self.skill_cd) + 1) if busy else "", not busy and self.started))
        else:
            slots.append((None, "", 0, "", False))
        status = None
        for val, full, text, level in (
                (self.stun, CLONE_STUN, L("愣住了", "Stunned"), "danger"),
                (self.slip, 1.6, L("摔倒了", "Slipped"), "danger"),
                (self.trap_slow, TRAP_SLOW_TIME, L("踩到感應器：變慢", "Sensor: slowed"), "danger"),
                (self.blind, 1.3, L("被書砸到", "Hit by a book"), "danger"),
                (-self.boost, DASH_TIRED, L("喘氣：變慢", "Out of breath"), "report"),
                (self.boost, DASH, L("加速中", "Boosted"), "good"),
                (self.sprint, COVER_SPRINT, L("衝刺中（沒聲音）", "Silent dash"), "good"),
                (self.cloak, CLOAK, L("隱身中", "Invisible"), "good"),
                (self.disguise, DISGUISE, L("變裝中", "Disguised"), "good")):
            if val > 0:
                status = (L(f"{text} {val:.1f} 秒", f"{text} {val:.1f} s"), level, val / full)
                break
        self.hud.update(time.dt, panel, slots, self.floor, marks, status)
        self.update_team()

    def update_team(self):
        """多人：左上資訊下面列出隊友（角色、在哪層、存活／觀戰）。使用者 12/16 新手引導。
        跟左上面板同一個底（hud 的 panel 貼圖），放在面板正下方。"""
        from hud import tex as hud_tex, text_w, ui_quad
        h = self.hud
        if getattr(h, "team_t", None) is None:
            h.team_bg = ui_quad(h.left, hud_tex("panel"), origin=(-0.5, 0.5), position=(0.015, 0.27), scale=(0.3, 0.1),
                                z=0.05)
            h.team_t = Text(parent=h.left, position=(0.035, 0.26), scale=0.9, line_height=1.35,
                            color=color.rgb32(200, 235, 205))
        lines = []
        for pr in sorted(self.mates(), key=lambda p: p.n):
            who = CHARS.get(pr.role, {}).get(pr.char, ("?",))[0] if pr.char else "?"
            f = (pr.s or {}).get("f", "?")
            lines.append(L(f"隊友{pr.n}（{who}）{f}｜{'觀戰中' if pr.out else '存活'}", f"Teammate {pr.n} ({who}) {f} | {'spectating' if pr.out else 'free'}"))
        txt = "\n".join(lines)
        if h.team_t.text != txt:
            h.team_t.text = txt
        top = h.panel.y - h.panel.scale_y - 0.012
        h.team_bg.enabled = bool(txt)
        if txt:      # 12/16 使用者：黑框要對齊 → 跟上面面板同寬、上下邊一樣
            pad = 0.016
            h.team_bg.y = top
            h.team_t.y = top - pad
            n = len(lines)        # 最後一行不算行距，不然底下會比上面空
            h.team_bg.scale = (h.panel.scale_x, ((n - 1) * 1.35 + 1) * Text.size * h.team_t.scale_y + pad * 2.2)

    def head_for(self, winner):
        if winner is None:
            return L("—— 連線中斷 ——", "-- Disconnected --")
        if winner == "draw":
            return L("—— 和局 ——", "-- Draw --")
        team = self.team(self.role) > 1
        if winner == self.role:
            return L("—— 你們贏了！ ——", "-- Your team wins! --") if team else L("—— 你贏了！ ——", "-- You win! --")
        return L("—— 你們輸了…… ——", "-- Your team lost... --") if team else L("—— 你輸了…… ——", "-- You lost... --")

    # ---------- 結算畫面、再來一局 ----------
    def my_stats(self):
        return {"role": self.role, "char": self.char, "skills": self.n_skill, "items": self.n_item,
                "tasks": self.n_tasks, "quiz_wrong": self.n_quiz_wrong, "wrong": self.warnings,
                "caught": getattr(self, "n_caught", 0), "out": self.out,
                "time": int(self.round - max(0, self.time_left))}

    def draw_result(self):
        """使用者要結算畫面：雙方角色、考古題、抓錯、技能和道具次數，按 R 再來一局。"""
        from pickroom import result_image, tex
        if not self.over:
            return
        lines = []
        many = len(self.roster) > 2
        who_list = [(L("你", "You"), self.my_stats(), False)]
        for pr in sorted(self.peers.values(), key=lambda p: (p.role != self.role, p.pid)):
            name = L("隊友", "Teammate") if pr.role == self.role else L("對手", "Opponent")
            if many and sum(1 for p in self.peers.values() if p.role == pr.role) > 1:
                name += L("", " ") + str(pr.n)
            who_list.append((name, pr.stats, pr.left))
        for who, st, left in who_list:
            if not st:
                lines.append((who, L("（離開了）", " (left)") if left or self.gone else L("（等資料……）", " (waiting for data...)"), []))
                continue
            role = st.get("role")
            ch = CHARS.get(role, {}).get(st.get("char"))
            title = f"{ROLE_NAME.get(role, role)}" + (L(f"·{ch[0]}", f" · {ch[0]}") if ch else "")
            rows = []
            if role == "roommate" and self.mode == "hide":
                if many:
                    rows += [L(f"考古題 {st['tasks']} 份", f"{st['tasks']} exams"), L(f"答錯 {st['quiz_wrong']} 次", f"{st['quiz_wrong']} wrong answers")]
                else:
                    rows.append(L(f"考古題 {st['tasks']}/{self.need}（答錯 {st['quiz_wrong']} 次）", f"Exams {st['tasks']}/{self.need} ({st['quiz_wrong']} wrong answers)"))
                if st.get("out"):
                    rows.append(L("被抓到了", "Got caught"))
            if role in ("catcher", "librarian"):
                rows.append(L(f"抓錯 {st['wrong']}/{self.limit(role)}", f"Wrong grabs {st['wrong']}/{self.limit(role)}"))
                if many and st.get("caught"):
                    rows.append(L(f"抓到 {st['caught']} 個", f"Caught {st['caught']}"))
            if many:
                rows.append(L(f"技能 {st['skills']}·道具 {st['items']}", f"Skills {st['skills']} · items {st['items']}"))
            else:
                rows.append(L(f"技能 {st['skills']} 次　道具 {st['items']} 次", f"Skills used {st['skills']}   items used {st['items']}"))
            lines.append((who, title, rows))
        t = self.my_stats()["time"]
        # 下面一排按鈕直接點（使用者 12/10：不用再記 R／T）；這行只講現在的狀態
        live = [p for p in self.peers.values() if not p.left]
        wants = [p.again for p in live]
        them = wants[0] if wants and all(w == wants[0] for w in wants) else None
        if self.gone or not live:
            foot = L("對方已經離開了。", "The other player has left.") if not many else L("大家都離開了。", "Everyone has left.")
        elif any(p.left for p in self.peers.values()):
            foot = L("有人離開了，人數不夠再來一局。", "Someone left; not enough players for another round.")
        elif self.again_me and all(w == self.again_me for w in wants):
            foot = (L("大家都要換邊！", "Everyone wants to swap sides! ") if self.again_me == "swap" else L("大家都要再來一局！", "Everyone wants another round! ")) + L("回選角大廳中……", "Back to the character lobby...")
        elif them and self.again_me:
            want = L("換邊", "swap sides and play") if them == "swap" else L("同一邊", "play the same sides")
            foot = L(f"其他人想{want}再來，跟你選的不一樣：點「{want}再來」跟大家一樣", f"The others want to {want} again, unlike you: click that button to match them")
        elif self.again_me:
            n = sum(1 for w in wants if w == self.again_me)
            foot = L(f"你選了{'換邊' if self.again_me == 'swap' else '同一邊'}再來，等其他人（{n}/{len(wants)}）……", f"You chose {'swap sides' if self.again_me == 'swap' else 'same sides'}, waiting for the others ({n}/{len(wants)})...")
        elif any(wants):
            k = next(w for w in wants if w)
            foot = L(f"有人想{'換邊' if k == 'swap' else '同一邊'}再來一局！", f"Someone wants a rematch with {'sides swapped' if k == 'swap' else 'the same sides'}!")
        else:
            foot = L("再來一局不用重連，換邊就能換你當另一方", "Rematch without reconnecting; swap sides to play the other role")
        img = result_image(self.g.font_path, self.head.strip("— "), self.why, L(f"這局玩了 {t // 60}:{t % 60:02d}", f"Round time {t // 60}:{t % 60:02d}"),
                           lines, foot, win=self.head.find(L("贏", "win")) >= 0, h=720 if len(lines) <= 2 else 820)
        if self.result is None:
            self.result = Entity(parent=camera.ui, model="quad", z=-0.8, scale=(1.2, 0.72))
        self.result.scale_y = 1.2 * img.size[1] / img.size[0]
        self.result.texture = tex(img)
        self.result.enabled = True
        self.result_buttons()

    def result_buttons(self):
        """結算畫面最下面三顆按鈕：同一邊再來、換邊再來、回主選單（鍵盤 R／T／Enter 一樣能用）。"""
        from ursina import Button
        g = self.g
        g.dialog.release_mouse()          # 游標放出來才點得到
        if getattr(self, "btns", None) is None:
            self.btns = []
            specs = [(L("同一邊再來", "Same sides again"), "R", lambda: self.want_again(False)),
                     (L("換邊再來", "Swap sides"), "T", lambda: self.want_again(True)),
                     (L("回主選單", "Main menu"), "Enter", g.to_lobby)]
            for i, (label, key, fn) in enumerate(specs):
                b = Button(parent=camera.ui, text=f"{label}　{key}", scale=(0.3, 0.065), position=(-0.36 + i * 0.36, -0.3),
                           z=-0.85, radius=0.3, color=color.rgb32(52, 54, 64), highlight_color=color.rgb32(80, 84, 98),
                           pressed_color=color.rgb32(40, 42, 50), on_click=fn)
                b.text_entity.scale *= 0.85
                b.kind = ("same", "swap", None)[i]
                self.btns.append(b)
        left = any(p.left for p in self.peers.values())
        for b in self.btns:
            b.y = -self.result.scale_y / 2 + 0.065        # 多人的結算圖比較高：按鈕跟著往下，不蓋到說明文字
            chosen = b.kind is not None and self.again_me == b.kind
            asked = b.kind is not None and any(p.again == b.kind for p in self.peers.values()) and not chosen
            off = b.kind is not None and (self.gone or self.handed or left)
            b.enabled = not off
            b.color = (color.rgb32(220, 170, 50) if chosen else color.rgb32(70, 130, 90) if asked else
                       color.rgb32(52, 54, 64))
            b.text_color = color.rgb32(20, 20, 24) if chosen else color.white
