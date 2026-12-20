"""雙人模式：畫面：任務卡、HUD、隊伍、結算（從 versus.py 拆出來，行為不變）。"""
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
            title = "你是抓人的（鬼）"
            lines = ["目標：在人群裡認出真人室友，靠近按 E 抓住他。",
                     f"小心！抓錯 {self.warn_limit} 次就輸，抓錯後 5 秒不能再抓。",
                     "線索：跑步聲、右上角的通報、道具 1「問館員」（開局 50 秒後能用）。"]
            if multi:
                lines.append("室友有好幾個：全部抓到才贏，任何一個溜出去你就輸。")
        else:
            title = "你是偷卷室友"
            lines = [f"目標：找「！」書櫃翻考古題（答對才拿到），拿齊 {self.need} 份，從出口溜出去。",
                     "混在穿一樣的路人裡：用走的，跑步會有腳步聲。",
                     "道具 1「同學罩我」：看到鬼在哪，還能無聲衝刺。"]
            if multi:
                lines.append("考古題全隊共用，一個人溜出去全隊贏；被抓就改當觀戰。")
        sub = "躲貓貓"
        if self.char:
            name, skill, _, _ = CHARS[self.role][self.char]
            sub = f"{name}｜Q {skill}"
            passive, q = SHORT.get(self.char, ("", TAGS.get(self.char, skill)))   # 使用者 12/20：技能說明短且明確
            lines.append(f"按 Q {skill}：{q}。" + (f"被動：{passive}。" if passive else ""))
        names = [CHARS[p.role][p.char][0] for p in self.foes() if p.char in CHARS.get(p.role, {})]
        if names:
            lines.append(f"對手是{'、'.join(names)}！")
        if self.underdog(self.role):
            lines.append(f"你們人比較少：每人可以抓錯 {self.warn_limit} 次，技能冷卻只要 {int(self.cd_mult() * 100)}%。")
        seated = self.role == "roommate" and self.seat is not None
        img = card_image(self.g.font_path, title, sub, lines,
                         "按任意鍵或站起來就關掉" if seated else "按任意鍵關掉（10 秒後自動關）",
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
            miss = f"抓人的抓錯 {self.foe_warns()}/{self.limit(self.other_role()) * max(1, len(self.foes()))}"
        else:
            miss = f"{'抓錯' if self.role == 'catcher' else '盤查錯'} {self.warnings}/{self.warn_limit}"
        g.clock_text.text = (f"{minutes // 60:02d}:{minutes % 60:02d}　{'多人' if len(self.roster) > 2 else '雙人'} {self.floor}　你是{ROLE_NAME[self.role]}　"
                             f"剩 {left // 60}:{left % 60:02d}　{miss}")
        if self.mode == "hide":
            n = len(self.done)
            if self.role == "roommate":
                if n >= self.need:
                    g.goal_text.text = f"目標：任務完成！去 {self.exit_floor()} 的出口溜出去（驚嘆號）"
                else:
                    left = "、".join(t["floor"] for k, t in enumerate(self.tasks) if k not in self.done)
                    g.goal_text.text = f"目標：找考古題 {n}/{self.need}（還有：{left}，到驚嘆號那格書櫃按 E），再從出口溜出去"
                g.look_text.text = (f"你今天穿：{wear(self.outfit)}（每層都有幾個人跟你一樣）　E 坐下假裝讀書"
                                    if self.disguise <= 0 else f"變裝中（還有 {int(self.disguise) + 1} 秒）：抓人的認不出你")
            else:
                g.goal_text.text = (f"目標：室友任務做完了，要從 {self.exit_floor()} 溜出去（出口在那層哪裡不知道），快找到他！" if n >= self.need else
                                    f"目標：室友在偷卷（做完 {self.need} 個任務就會溜走），找出動作怪怪的人按 E 抓住他")
                g.look_text.text = f"室友穿：{wear(self.outfit)}（每層都有幾個人穿這樣）"
        elif self.role == "catcher":
            g.goal_text.text = "目標：室友在 2F–6F 某一層。認出他抓住他，但別讓館員發現你在找人"
            g.look_text.text = f"室友穿：{wear(self.outfit)}（旁邊有人穿得很像）　每層都有廁所可以換衣服"
        else:
            g.goal_text.text = "目標：找出混在人群裡的抓人的，靠近按 E 盤查"
            g.look_text.text = "1F 監控室可以看全館；有人抓錯人會告訴你在哪層"

    def foe_warns(self):
        return sum(p.warn for p in self.foes())

    def spectate_line(self):
        """觀戰中：畫面上說誰還在場上。"""
        mates = [p for p in self.mates() if not p.out]
        if not mates:
            return "觀戰中"
        where = "、".join(f"{'隊友' + str(p.n) if len(self.mates()) > 1 else '隊友'}在 {p.s.get('f', '?') if p.s else '?'}"
                         for p in mates)
        return f"觀戰中：{where}（可以走樓梯去看）"

    def update_new_hud(self):
        """躲貓貓的新介面（hud.py）：把這局的狀態整理好交給它畫。"""
        g = self.g
        for e in (g.hud_bg, g.clock_text, g.goal_text, g.look_text):
            e.enabled = False
        left = max(0, int(self.time_left))
        n = len(self.done)
        nr = self.team("roommate")
        if self.role == "roommate":
            note = f"去 {self.exit_floor()} 出口溜出去！" if n >= self.need else "驚嘆號那格書櫃按 E"
            nf = max(1, len(self.foes()))
            rows = [("考古題", n, self.need, "circle", note),
                    ("對手抓錯", self.foe_warns(), self.limit(self.other_role()) * nf, "cross", f"{nf} 個鬼" if nf > 1 else "")]
            if nr > 1:
                rows.append(("還在場上", self.standing("roommate"), nr, "circle", "全被抓光就輸"))
            look = (f"你穿：{wear(self.outfit)}" if self.disguise <= 0 else "變裝中：抓人的認不出你") + "\nE 坐下假裝讀書"
            marks = {t["floor"]: ("done" if k in self.done else "todo") for k, t in enumerate(self.tasks)}
            if n >= self.need:
                marks = {f: v for f, v in marks.items() if v == "done"}
        else:
            k = self.warn_limit - self.warnings
            rows = [("室友進度", n, self.need, "circle", f"他要從 {self.exit_floor()} 溜走，快找！" if n >= self.need else ""),
                    ("抓錯", self.warnings, self.warn_limit, "cross", f"再錯 {k} 次就出局" if k == 1 else "")]
            if nr > 1:
                rows.append(("室友剩", self.standing("roommate"), nr, "circle", "抓光才算贏"))
            look = f"室友穿：{wear(self.outfit)}"
            marks = {}
        role = ROLE_NAME[self.role] + (f"　{CHARS[self.role][self.char][0]}" if self.char else "")
        if self.out:
            look = self.spectate_line()
            role += "（出局）"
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
                label = skill + ("（備好）" if self.elim or self.frame else "")
                slots.append((icon, label, self.skill_cd / (cd * self.cd_mult()) if busy and cd else 0,
                              str(int(self.skill_cd) + 1) if busy else "", not busy and self.started))
        else:
            slots.append((None, "", 0, "", False))
        status = None
        for val, full, text, level in (
                (self.stun, CLONE_STUN, "愣住了", "danger"),
                (self.slip, 1.6, "摔倒了", "danger"),
                (self.trap_slow, TRAP_SLOW_TIME, "踩到感應器：變慢", "danger"),
                (self.blind, 1.3, "被書砸到", "danger"),
                (-self.boost, DASH_TIRED, "喘氣：變慢", "report"),
                (self.boost, DASH, "加速中", "good"),
                (self.sprint, COVER_SPRINT, "衝刺中（沒聲音）", "good"),
                (self.cloak, CLOAK, "隱身中", "good"),
                (self.disguise, DISGUISE, "變裝中", "good")):
            if val > 0:
                status = (f"{text} {val:.1f} 秒", level, val / full)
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
            lines.append(f"隊友{pr.n}（{who}）{f}｜{'觀戰中' if pr.out else '存活'}")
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
            return "—— 連線中斷 ——"
        if winner == "draw":
            return "—— 和局 ——"
        team = self.team(self.role) > 1
        if winner == self.role:
            return "—— 你們贏了！ ——" if team else "—— 你贏了！ ——"
        return "—— 你們輸了…… ——" if team else "—— 你輸了…… ——"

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
        who_list = [("你", self.my_stats(), False)]
        for pr in sorted(self.peers.values(), key=lambda p: (p.role != self.role, p.pid)):
            name = "隊友" if pr.role == self.role else "對手"
            if many and sum(1 for p in self.peers.values() if p.role == pr.role) > 1:
                name += str(pr.n)
            who_list.append((name, pr.stats, pr.left))
        for who, st, left in who_list:
            if not st:
                lines.append((who, "（離開了）" if left or self.gone else "（等資料……）", []))
                continue
            role = st.get("role")
            ch = CHARS.get(role, {}).get(st.get("char"))
            title = f"{ROLE_NAME.get(role, role)}" + (f"·{ch[0]}" if ch else "")
            rows = []
            if role == "roommate" and self.mode == "hide":
                if many:
                    rows += [f"考古題 {st['tasks']} 份", f"答錯 {st['quiz_wrong']} 次"]
                else:
                    rows.append(f"考古題 {st['tasks']}/{self.need}（答錯 {st['quiz_wrong']} 次）")
                if st.get("out"):
                    rows.append("被抓到了")
            if role in ("catcher", "librarian"):
                rows.append(f"抓錯 {st['wrong']}/{self.limit(role)}")
                if many and st.get("caught"):
                    rows.append(f"抓到 {st['caught']} 個")
            if many:
                rows.append(f"技能 {st['skills']}·道具 {st['items']}")
            else:
                rows.append(f"技能 {st['skills']} 次　道具 {st['items']} 次")
            lines.append((who, title, rows))
        t = self.my_stats()["time"]
        # 下面一排按鈕直接點（使用者 12/10：不用再記 R／T）；這行只講現在的狀態
        live = [p for p in self.peers.values() if not p.left]
        wants = [p.again for p in live]
        them = wants[0] if wants and all(w == wants[0] for w in wants) else None
        if self.gone or not live:
            foot = "對方已經離開了。" if not many else "大家都離開了。"
        elif any(p.left for p in self.peers.values()):
            foot = "有人離開了，人數不夠再來一局。"
        elif self.again_me and all(w == self.again_me for w in wants):
            foot = ("大家都要換邊！" if self.again_me == "swap" else "大家都要再來一局！") + "回選角大廳中……"
        elif them and self.again_me:
            want = "換邊" if them == "swap" else "同一邊"
            foot = f"其他人想{want}再來，跟你選的不一樣：點「{want}再來」跟大家一樣"
        elif self.again_me:
            n = sum(1 for w in wants if w == self.again_me)
            foot = f"你選了{'換邊' if self.again_me == 'swap' else '同一邊'}再來，等其他人（{n}/{len(wants)}）……"
        elif any(wants):
            k = next(w for w in wants if w)
            foot = f"有人想{'換邊' if k == 'swap' else '同一邊'}再來一局！"
        else:
            foot = "再來一局不用重連，換邊就能換你當另一方"
        img = result_image(self.g.font_path, self.head.strip("— "), self.why, f"這局玩了 {t // 60}:{t % 60:02d}",
                           lines, foot, win=self.head.find("贏") >= 0, h=720 if len(lines) <= 2 else 820)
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
            specs = [("同一邊再來", "R", lambda: self.want_again(False)),
                     ("換邊再來", "T", lambda: self.want_again(True)),
                     ("回主選單", "Enter", g.to_lobby)]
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
