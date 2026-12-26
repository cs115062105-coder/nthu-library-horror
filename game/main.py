"""痛扁偷卷室友—— 第一人稱 3D 搞笑潛行解謎。

操作：
  WASD 移動、滑鼠看、Shift 跑、Ctrl 躡手躡腳、E 互動／抓人／痛扁、C 躲到桌子底下、ESC 回大廳

玩法：
  說好期中考一起擺爛的室友，被你發現偷偷跑來總圖讀書。
  從 1F 開始照著他留下的線索一層一層往上找，躲開會「噓」你的館員，
  在 4F 找到正在偷卷的他，抓住他、痛扁他。
  22:00 閉館（或被館員警告三次請出去）就是隔天重來，但你會記得找到過的線索。
"""
import math
import os
import random
from pathlib import Path

import sys
import time as _time      # ursina 的 time 是另一個東西
if sys.platform == "win32":      # Windows 螢幕縮放 125%/150%：不設的話視窗會比螢幕大、滑鼠位置對不準
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    # 內顯＋獨顯的筆電：第一次開自動設成用獨顯，然後自己重開一次（gpu.py）
    if __name__ == "__main__":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gpu
        gpu.relaunch_if_needed()

# 開遊戲先選中文／English（使用者 12/20）：所有文字在 import 時就照語言排好，所以要在載入遊戲前問
if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import langpick
    langpick.ask()

from lang import EN, L
from ursina import (Ursina, Entity, Text, scene, Texture, Vec2, Vec3, application, camera, color, destroy,
                    held_keys, invoke, mouse, time, window)

import sfx  # noqa: F401
from events import Scares
from menu import DIFFICULTIES, Lobby
from crowd import Crowd, dress_outfit, random_outfit
from dialog import Dialog
from intro import Intro
from cutscene import Cutscene
from minimap import Minimap, arrow_texture, bang_texture, close_texture, triangle
from npc import Hunter, Librarian, Roommate, to_cell
from player import Player
from versus import DuoPanel
from view3p import ThirdPerson
from hud import Hud, card_tex, read_time, text_w, tex as hud_tex, wrap as hud_wrap
import fastops
import nav
from shading import light_scene, refresh_nodes as refresh_shader_nodes, set_fog, update_camera
from ursina.shaders import unlit_shader
from world import FloorBuilder, World, cell_pos
from g_settings import SettingsMixin
from g_menu_scene import MenuSceneMixin
from g_help import HelpMixin
from g_story import StoryMixin
from g_interact import InteractMixin
from game_data import *  # noqa: F401,F403  測試和其他檔案照舊 main.XXX
from game_data import (CAUGHT_LIMIT, EXAM_BOOKS, FLOOR_LABEL, LOCKS, MENU_LIBRARIAN, MENU_SPOT, QUALITY,
                       RENDER_SCALES, SKY, find_font, load_setting, save_setting, setup_font, wrap)


FLOOR_ORDER = ("1F", "2F", "3F", "4F", "5F", "6F")
PREBUILD_MS = (20, 35)   # 選角大廳站著不動時，每幀花幾毫秒在背景蓋樓（剛停下來、停了 1.5 秒以上）
PREBUILD_STILL = 0.3     # 停下來幾秒才開始蓋（走動、轉頭時完全不蓋，才不會頓）


class Game(SettingsMixin, MenuSceneMixin, HelpMixin, StoryMixin, InteractMixin):
    def __init__(self, font_path):
        self.quality = int(load_setting("quality", 2)) % len(QUALITY)    # 蓋第一層之前就要知道畫質
        self.render_scale = int(load_setting("render_scale", 2)) % len(RENDER_SCALES)
        self._fm = None
        self.apply_render_scale()
        set_fog(color.clear, 10, 100)      # 霧和相機位置放在場景根節點，先給預設值
        update_camera()
        self.read_notes = set()      # 跨天保留：讀過的筆記
        self.found = set()           # 跨天保留：已經找到的密碼位數
        self.items = set()           # 跨天保留：查到的線索
        self.locker_no = 1
        self.entry = None            # 輸入密碼的畫面
        self.fight = None            # 痛扁小遊戲
        self.arrival = None
        self.code = "000"
        self.call_no = "0000"        # 2F 電腦教室密碼：室友預約那本書索書號的後四碼
        self.lab_wrong = 0
        self.day = 1
        self.cfg = DIFFICULTIES["普通"]
        self.difficulty = "普通"
        self.state = "menu"
        self.session = 0             # 每開一局加一，舊的延遲事件就不會跑到新的一局
        self.font_path = font_path
        self.world = None
        self.ready_floors = {}    # 選角時在背景先蓋好、還沒用過的樓層（藏著）
        self.still_view, self.still_t = None, 0.0
        self.builder = None       # 正在背景蓋的那層：[樓層名稱, FloorBuilder, 收尾步驟]
        self.ready_quality = None # 上面那些是用哪個畫質蓋的
        self.vs_floors = None     # 現在蓋好的六層是躲貓貓用過的（值是當時的畫質）：下一局可以沿用
        self.floor_cache = {}      # 這一局蓋過的樓層（藏起來，不拆）
        self.prebuild, self.prebuild_wait = [], 0
        # 載入畫面（menu.loading_image 畫的整張圖）：遊戲截圖當背景＋樓層名稱＋小提示＋進度條
        self.loading = Entity(parent=camera.ui, z=-0.9, model="quad", enabled=False)
        self.load_photo, self.load_tip = None, ""
        self.in_safe_zone = False
        self.hidden = False
        self.minimap = Minimap()     # 右上角的小地圖，每換一層重畫
        self.hud = Hud(self)         # 躲貓貓（雙人）的新介面
        from feel import FightFX, Results, Tension, Tutorial
        self.tension = Tension(self)     # 被館員盯上：泛紅、心跳
        self.tutorial = Tutorial(self)   # 開局 5 步新手教學
        self.fx = FightFX(self)          # 痛扁的打擊感
        self.results = Results(self, Path.home() / ".tou_juan_board.json")
        self.load_floor("1F")
        self.player = Player(position=self.world.start, speed=4)
        self.player.cursor.visible = False
        self.player.unstick = self.nearest_open
        self.player.people = self.people_near
        self.librarian = Librarian(self)
        self.roommate = Roommate(self)
        self.setup_audio()
        # 回饋「穿模」：貼牆的海報、公告遠一點就閃 → 深度精度不夠。近平面 0.1→0.15、遠平面 10000→400（霧 110 公尺就看不到了）
        camera.clip_plane_near = 0.15
        camera.clip_plane_far = 400
        self.ui_left = Entity(parent=camera.ui)   # 貼著畫面左緣的介面，螢幕比例不同也不會被切掉
        # 使用者 12/20「優化 UI」：左上從白色半透明條改成跟雙人一樣的深色圓角卡片，字改亮色
        self.hud_bg = Entity(parent=self.ui_left, model="quad", origin=(-0.5, 0.5), position=(0.015, 0.49),
                             scale=(0.82, 0.14), texture=card_tex(0.82, 0.14), z=0.6)
        self.clock_text = Text(parent=self.ui_left, position=(0.035, 0.474), scale=1.25, color=color.white)
        self.goal_text = Text(parent=self.ui_left, position=(0.035, 0.428), scale=L(1.0, 0.9), color=color.rgb32(245, 205, 80))
        self.prompt = Text(position=(0, -0.06), origin=(0, 0), scale=1.1, color=color.white)
        self.prompt_bg = Entity(parent=camera.ui, model="quad", position=(0, -0.06), z=0.6,
                                texture=hud_tex("toast"), enabled=False)
        self.dot = Entity(parent=camera.ui, model="circle", scale=0.006, color=color.rgba32(255, 255, 255, 200),
                          enabled=False)
        self.hint = Text(position=(0, -0.3), origin=(0, 0.5), scale=1.1, color=color.white)
        self.hint_bg = Entity(parent=camera.ui, model="quad", texture=hud_tex("toast"), origin=(0, 0.5),
                              position=(0, -0.288), z=0.6, enabled=False)
        self.hint_bar = Entity(parent=camera.ui, model="quad", origin=(0, 0.5), z=0.59, enabled=False,
                               color=color.rgb32(245, 205, 80))     # 提示左邊的黃色細條（跟雙人訊息一樣）
        self.note_text = Text(position=(-0.58, 0.13), scale=1.3, color=color.rgb32(240, 230, 200))
        self.note_bg = Entity(parent=camera.ui, model="quad", texture=card_tex(1.3, 0.45, (16, 17, 23, 238)),
                              scale=(1.3, 0.45), position=(-0.02, 0.04), z=0.5, enabled=False)
        Entity(parent=self.note_bg, model="quad", color=color.rgb32(245, 205, 80), position=(-0.5 + 0.012 / 1.3, 0),
               scale=(0.008 / 1.3, 0.8), z=-0.01)          # 紙條左邊的黃色細條
        # 回饋：中間的文字框沒有叉叉 → 右上角畫一個（PIL 畫，字型沒有 ✕），按 Enter 或 X 關掉
        self.note_x = Entity(parent=self.note_bg, model="quad", texture=close_texture(), z=-0.01,
                             position=(0.47, 0.42), scale=(0.035 / 1.3, 0.035 / 0.45))
        self.note_x_text = Text(parent=camera.ui, text=L("Enter／X 關閉", "Enter / X to close"), position=(0.6, -0.15), origin=(0.5, 0),
                                scale=0.8, color=color.rgb32(170, 170, 170), z=0.45, enabled=False)
        self.flash = Entity(parent=camera.ui, model="quad", scale=(2, 1), color=color.rgba32(0, 0, 0, 0), z=-1)
        # 回饋：換天的黑畫面沒有字，以為當機 → 黑畫面上寫發生什麼事、第幾天
        self.card_bg = Entity(parent=camera.ui, model="quad", scale=(4, 2), color=color.rgba32(8, 8, 14, 0), z=-1.05)
        self.card_title = Text(parent=camera.ui, origin=(0, 0), position=(0, 0.05), scale=2.0, z=-1.1,
                               color=color.rgba32(235, 228, 210, 0))
        self.card_sub = Text(parent=camera.ui, origin=(0, 0), position=(0, -0.05), scale=1.1, z=-1.1,
                             color=color.rgba32(200, 195, 180, 0))
        self.card_t = 0.0
        self.entry_bg = Entity(parent=camera.ui, model="quad", texture=card_tex(0.8, 0.45, (14, 20, 30, 240)),
                               scale=(0.8, 0.45), z=0.4, enabled=False)
        self.entry_title = Text(position=(0, 0.16), origin=(0, 0), scale=1.2, color=color.rgb32(150, 200, 240))
        self.entry_text = Text(position=(0, -0.01), origin=(0, 0), scale=2.4, color=color.white)
        self.entry_tip = Text(position=(0, -0.15), origin=(0, 0), scale=0.9, color=color.rgb32(160, 170, 185))
        self.fight_title = Text(position=(0, 0.4, -0.05), origin=(0, 0), scale=1.8, color=color.rgb32(255, 206, 64))
        self.fight_line = Text(position=(0, 0.25), origin=(0, 0), scale=1.4, color=color.white)
        self.hp_bg = Entity(parent=camera.ui, model="quad", position=(0, 0.31, -0.03), scale=(0.6, 0.03),
                            color=color.rgba32(0, 0, 0, 160), enabled=False)
        self.hp_bar = Entity(parent=camera.ui, model="quad", origin=(-0.5, 0), position=(-0.3, 0.31), z=-0.04,
                             scale=(0.6, 0.026), color=color.rgb32(230, 60, 40), enabled=False)
        self.dead = False
        self.cleared = False
        self.won = False
        self.menu_people = []        # 大廳背景的路人
        # F3：左上角顯示 FPS（看是電腦慢還是螢幕只有 60Hz）
        self.fps_text = Text(parent=camera.ui, text="", position=(0, 0.493), scale=0.9,
                             origin=(0, 0.5), color=color.rgb32(120, 255, 140), z=-0.9, enabled=False)
        self.fps_avg, self.fps_worst, self.fps_t = 60.0, 0.0, 0.0
        self.fps_bg = Entity(parent=camera.ui, model="quad", origin=(0, 0.5), position=(0, 0.5), z=-0.89,
                             color=color.rgba32(0, 0, 0, 190), enabled=False)
        self.diag = dict(t0=0.0, py=0.0, n=0, n_t=0.0, gpu=None)     # F3 診斷：Python 時間、物件數、顯示卡
        self.menu_bubble = None
        self.play_time = 0.0         # 這一局真的在玩的秒數（結算排行榜用）
        self.best_combo = 0
        self.tape_playing = False
        self.noise = 0.0             # 聲音條：跑步會累積，滿了館員會聽到
        self.warnings = 0            # 今天被館員警告幾次，三次就被請出去
        self.total_warnings = 0
        self.spotted = 0             # 被室友發現（逃跑）幾次
        self.moving = self.running = self.sneaking = False
        self.noise_bg = Entity(parent=self.ui_left, model="quad", origin=(-0.5, 0), position=(0.04, -0.44),
                               scale=(0.3, 0.018), color=color.rgba32(0, 0, 0, 60))
        self.noise_bar = Entity(parent=self.ui_left, model="quad", origin=(-0.5, 0), position=(0.04, -0.44),
                                scale=(0, 0.018), color=color.rgb32(90, 90, 100))
        self.noise_label = Text(parent=self.ui_left, position=(0.04, -0.405), scale=0.8, color=color.white)
        self.noise_card = Entity(parent=self.ui_left, model="quad", origin=(-0.5, 0), position=(0.025, -0.425),
                                 scale=(0.33, 0.065), texture=card_tex(0.33, 0.065), z=0.6, enabled=False)
        self.scares = Scares(self)
        # 卡關提示：同一個步驟待太久、或錯太多次，就在小地圖和場景裡標出下一步要去哪
        self.stage = None
        self.stage_time = 0.0
        self.mistakes = 0
        self.helping = False
        self.bang = Entity(model="quad", texture=bang_texture(), scale=0.7, billboard=True, always_on_top=True,
                           shader=unlit_shader, enabled=False)
        self.edge_bang = Entity(parent=camera.ui, model="quad", texture=bang_texture(), scale=0.07, enabled=False)
        self.edge_arrow = Entity(parent=self.edge_bang, model=triangle(), color=color.rgb32(255, 205, 30), scale=0.6,
                                 double_sided=True)
        self.guide = Entity(parent=camera.ui, model="quad", texture=arrow_texture(), position=(0, 0.3), scale=0.06,
                            enabled=False)
        self.guide_text = Text(parent=camera.ui, position=(0, 0.245), origin=(0, 0), scale=1.0,
                               color=color.rgb32(255, 230, 140), enabled=False)
        self.goal_bang = Entity(parent=self.ui_left, model="quad", texture=bang_texture(), position=(0.022, 0.413),
                                scale=0.03, enabled=False)
        self.dialog = Dialog()        # 跟路人、櫃臺對話和答題
        self.view3p = ThirdPerson(self)   # V：第三人稱
        self.view3p.mode = 2 if int(load_setting("third_person", 0)) else 0
        Entity(update=self.view3p.update)
        self.dialog.font_path = self.font_path
        self.dialog.player = self.player
        self.crowd = Crowd(self)      # 每層樓的路人
        self.hunter = Hunter(self)    # 第二階段在 5F、6F 巡邏的室友
        self.outfit = ("紅色", "黑色棒球帽", "紅色")   # 室友今天的穿著，每局重抽
        self.studied = set()          # 第二階段讀完的書
        self.required = list(EXAM_BOOKS)   # 這局要讀完的書（被抓會多一本）
        self.caught = 0               # 被繃帶室友抓到幾次
        self.reading = 0.0            # 正在偷讀書的倒數
        self.reading_book = None
        self.look_text = Text(parent=self.ui_left, position=(0.04, 0.385), scale=0.85, color=color.rgb32(150, 200, 245))
        self.intro = Intro(self)
        self.cut = Cutscene(self)    # 走樓梯、館員警告／請出去、被繃帶室友抓到的短動畫     # 開場動畫：每次打開遊戲第一次按「開始遊戲」時播
        self.intro_seen = False
        self.bob = 0.0
        self.jump_y = 0.0            # 跳躍（玩家回饋）：只有鏡頭和身體往上，碰撞還是在地板，跳不過書櫃或閘門
        self.jump_v = 0.0
        self._jump_shown = 0.0
        self.step_timer = 0.0
        self.time_left = 0
        self.versus = None            # 雙人模式（versus.py）；單人時是 None
        self.apply_view()

    # ---------- 樓層 ----------
    def load_floor(self, name, came="up", fresh=False):
        """換到另一層。每層是 world.FLOORS 裡的一張格子圖。
        came 是玩家怎麼來的：往上走來的就出現在新樓層的「往下」樓梯口，反之亦然。
        使用者：每上一層樓黑畫面有點久 → 蓋過的樓層不拆，只是藏起來，下次回來直接打開（同一局內）。
        fresh=True（開新的一局）才把全部拆掉重蓋，東西回到原狀。"""
        cache = self.floor_cache
        if fresh:
            for w in cache.values():
                w.unload()
            cache.clear()
            self.world = None
        if self.world:
            self.world.hide()
        w = self.take_ready(name) if fresh else None
        if w is not None:
            cache[name] = w
        built = name not in cache
        if built:
            cache[name] = World(self.font_path, name)
        else:
            cache[name].show()
        self.world = cache[name]
        self.world.set_code(self.code)
        self.notes = self.world.notes
        self.solids = self.world.solids
        stair = self.world.stairs.get("down" if came == "up" else "up")
        if came == "start" or not stair:
            self.arrival, self.arrival_rot = self.world.start, 90
        else:   # 出現在樓梯口，面向室內
            d = stair["pos"] - stair["door"].position
            self.arrival, self.arrival_rot = stair["pos"], math.degrees(math.atan2(d.x, d.z))
        self.refresh_paths()
        self.minimap.load(self.world)
        self.apply_view(built)   # 新蓋的才要套光影 shader

    def people_near(self):
        """玩家附近 2 公尺內走著／站著的人（玩家撞到會停）。坐著的人在椅子上，椅子本身就會擋。"""
        if self.state != "play":
            return []
        crowd = self.versus.crowds.get(self.versus.floor) if self.versus else self.crowd
        npcs = [n.root for n in (crowd.npcs if crowd else [])
                if not n.away and n.mode in ("walk", "to_seat", "talk") and n.root.enabled]
        if not self.versus:
            npcs += [p.root for p in (self.librarian, self.hunter) if p.root.enabled]
        me = self.player.position
        return [e.position for e in npcs if abs(e.x - me.x) < 2 and abs(e.z - me.z) < 2]

    def refresh_paths(self):
        """館員只走得到跟他出發點連在一起的走道（知識集圓形展區裡面那幾格走不進去），也不巡夜讀區。"""
        w = self.world
        if getattr(w, "patrol_cells", None) is not None:      # 這層算過了：走道不會變，直接用（換樓層少停一下）
            self.librarian_walkable = w.patrol_cells
            return
        open_cells = self.world.walkable - self.world.spec["safe"]
        start = to_cell(self.world.monster_start)
        reach, todo = {start}, [start]
        while todo:
            c, r = todo.pop()
            for nxt in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
                if nxt in open_cells and nxt not in reach:
                    reach.add(nxt)
                    todo.append(nxt)
        self.librarian_walkable = w.patrol_cells = reach
        nav.register(reach, self.world.nav)     # 館員也用細格子導航繞開桌椅
        self.world.nav.mask(reach)

    def take_stairs(self, direction):
        """走進樓梯間：畫面全黑、換樓層。"""
        stair = self.world.stairs[direction]
        lock = LOCKS.get((self.world.floor, direction))
        if lock and lock[0] not in self.items:
            self.show_hint(lock[1], 3)
            return
        if not stair["target"]:
            self.show_hint(L("這裡沒有路了。", "There's no way through here."), 2)
            return
        self.dead = True   # 換樓層時暫停館員和時鐘
        self.hide_help()
        self.update_prompt(off=True)
        self.goal_text.text = ""
        self.play("step")
        session = self.session

        def arrive():           # 樓梯動畫播完（畫面已經黑了）才換樓層
            if session != self.session:
                return
            self.flash.color = color.rgba32(0, 0, 0, 255)
            self.load_floor(stair["target"], came=direction)
            self.enter_floor(quiet=True)
            self.flash_fade()
            # 使用者：走到那層時要看到真的樓層畫面 → 從這層真的樓梯門走出來
            self.cut.play("arrive", on_done=self.floor_hint, came=direction)
        self.cut.play("stairs", on_done=arrive, direction=direction, target=stair["target"])


    # ---------- 大廳與開局 ----------
    def start(self, cfg, name, after_intro=False):
        # 使用者：不管選哪個難度，每次開始都要播開場動畫（Esc 可以跳過）。測試腳本把 intro_seen 設成 True 就不播
        if not after_intro and not self.intro_seen:
            self.state = "intro"
            self.intro.play(on_done=lambda: self.start(cfg, name, after_intro=True))
            return
        self.clear_menu_people()
        self.session += 1
        self.cfg, self.difficulty = cfg, name
        self.read_notes.clear()
        self.found.clear()
        self.items.clear()
        self.code = "".join(random.choice("123456789") for _ in range(3))   # 每局密碼都不同
        self.locker_no = random.randint(1, 6)
        self.call_no = str(random.randint(1000, 9999))   # 使用者 12/20：電腦教室密碼改成索書號，每局不同
        self.lab_wrong = 0
        self.outfit = random_outfit(random)
        dress_outfit(self.roommate, self.outfit)
        specs = random.random() < 0.45          # 室友今天有沒有戴眼鏡也是隨機的（路人也有一半戴）
        self.roommate.set_glasses(specs)
        self.hunter.set_glasses(specs)
        self.studied.clear()
        self.required = list(EXAM_BOOKS)
        self.caught = 0
        self.reading = 0.0
        self.stage = None
        self.day = 1
        self.total_warnings = self.spotted = 0
        self.cleared = False
        self.won = False
        self.play_time = 0.0
        self.best_combo = 0
        self.roommate.clear_bruises()
        self.tape_playing = False
        self.vs_floors = None
        self.load_floor("1F", came="start", fresh=True)   # 重蓋一次，東西都回到原狀
        # 使用者：第一次上樓也不要等 → 開局先把 2F–6F 都蓋好藏起來，畫面上顯示進度
        self.prebuild = ["2F", "3F", "4F", "5F", "6F"]
        self.prebuild_wait = 1
        self.state = "loading"
        self.player.enabled = False
        self.show_loading(0, L("準備圖書館中……", "Preparing the library..."))

    def start_versus(self, net, role, seed, mode="hide", char=None, **kw):
        """雙人模式：整棟 1F–6F 都蓋好（跟單人一樣先蓋完藏起來），路人和對方的身體由 versus.py 處理。"""
        from versus import Versus
        self.clear_menu_people()
        self.session += 1
        self.items.clear()
        self.cleared = self.dead = False
        self.fight = None
        self.versus = Versus(self, net, role, seed, mode, char, **kw)
        self.roommate.hide()
        self.hunter.hide()
        self.crowd.clear()
        self.librarian.root.enabled = False
        # 上一局也是躲貓貓、畫質沒改：六層樓都還在（躲貓貓不會動到樓層本身，道具、路人每局另外放）→ 直接用，
        # 再來一局不用再等整棟重蓋。單人會撿走東西，所以玩過單人就一定重蓋（start 會把 vs_floors 清掉）
        keep = self.vs_floors == self.quality and len(self.floor_cache) == 6
        self.load_floor("1F", came="start", fresh=not keep)
        self.prebuild = [f for f in ("2F", "3F", "4F", "5F", "6F") if f not in self.floor_cache]
        self.vs_floors = self.quality
        self.prebuild_wait = 1
        self.state = "loading"
        self.player.enabled = False
        self.show_loading(0, L("雙人模式：準備整棟圖書館", "Multiplayer: preparing the whole library"))

    def show_loading(self, frac, head):
        from menu import TIPS, loading_image
        if frac == 0 or self.load_photo is None:
            photos = sorted((Path(__file__).parent / "photos").glob("load_*.jpg"))
            self.load_photo = random.choice(photos) if photos else None
            self.load_tip = random.choice(TIPS)
        img = loading_image(self.font_path, window.aspect_ratio, self.load_photo, head, self.load_tip, frac)
        self.loading.texture = Texture(img, filtering="bilinear")
        self.loading.scale = (window.aspect_ratio, 1)
        self.loading.enabled = True

    def begin_versus(self):
        self.hide_note()
        self.flash_fade()
        self.state = "play"
        self.noise_bg.enabled = self.noise_card.enabled = False
        self.hud_bg.enabled = True
        self.minimap.show(True)
        self.player.enabled = True
        self.player.mouse_sensitivity = Vec2(40, 40)
        self.versus.build()

    def upload(self, w):
        """趁載入畫面先把這層的模型、貼圖送進顯示卡；不然第一次走到那層的那一幀才送，會卡一下。"""
        win = application.base.win
        gsg = win.getGsg() if win else None
        if gsg:
            for e in w.owned:
                if e and not e.isEmpty() and e.parent is scene:
                    e.prepareScene(gsg)

    def finish_floor(self, w):
        """樓層蓋好之後：套光影、送進顯示卡、藏起來。每個 yield 都可以先停下來。"""
        w.set_code(self.code)
        if self.q["lit"]:
            for k in range(0, len(w.owned), 100):
                light_scene(w.owned[k:k + 100])
                yield
        fastops.unlist_static(w.owned)
        yield
        self.upload(w)
        yield
        w.hide()

    def drop_ready(self):
        """背景先蓋的樓層不要了（改了畫質）。"""
        if self.builder:
            self.builder[1].cancel()
            self.builder = None
        for w in self.ready_floors.values():
            w.unload()
        self.ready_floors = {}

    def prebuild_idle(self):
        """選角大廳裡站著不動時（看角色卡、等對方）先蓋樓，第一局就不用乾等那麼久。
        上一局的樓還能沿用時不用蓋。"""
        p = self.player
        view = (p.x, p.z, p.rotation_y, p.camera_pivot.rotation_x)
        if view != self.still_view:
            self.still_view, self.still_t = view, 0.0
        self.still_t += min(time.dt, 0.1)
        if self.still_t < PREBUILD_STILL:
            return
        if self.vs_floors == self.quality and len(self.floor_cache) == 6:
            return
        if self.ready_quality != self.quality:
            self.drop_ready()
            self.ready_quality = self.quality
        if not self.builder:
            todo = [f for f in FLOOR_ORDER if f not in self.ready_floors]
            if not todo:
                return
            self.builder = [todo[0], FloorBuilder(self.font_path, todo[0]), None]
        self.run_builder(PREBUILD_MS[self.still_t > 1.5])

    def run_builder(self, ms=None):
        """繼續蓋目前這層；ms=None 就一次蓋完。"""
        name, b, tail = self.builder
        end = None if ms is None else _time.perf_counter() + ms / 1000
        if not b.run(ms):
            return
        if tail is None:
            tail = self.builder[2] = self.finish_floor(b.world)
        while end is None or _time.perf_counter() < end:
            if next(tail, "done") == "done":
                self.ready_floors[name] = b.world
                self.builder = None
                return

    def take_ready(self, name):
        """拿背景先蓋好的那層（蓋到一半就把它蓋完）；沒有就回傳 None。"""
        if self.ready_quality != self.quality:
            self.drop_ready()
        if self.builder and self.builder[0] == name:
            self.run_builder()
        return self.ready_floors.pop(name, None)

    def step_prebuild(self):
        """每一幀蓋一層（中間空一幀讓進度字先畫出來），全部蓋完才開始這一局。"""
        if self.prebuild_wait > 0:
            self.prebuild_wait -= 1
            return
        if self.prebuild:
            name = self.prebuild.pop(0)
            if name not in self.floor_cache:
                w = self.take_ready(name)
                if w is None:
                    w = World(self.font_path, name)
                    for _ in self.finish_floor(w):
                        pass
                else:
                    w.set_code(self.code)        # 單人每局的密碼不同
                self.floor_cache[name] = w
            done = 6 - len(self.prebuild)
            nxt = self.prebuild[0] if self.prebuild else ""
            self.show_loading(done / 6, f"{nxt}　{FLOOR_LABEL.get(nxt, '')}" if nxt else L("準備好了！", "Ready!"))
            self.prebuild_wait = 1
            return
        self.loading.enabled = False
        self.apply_fog()
        if self.versus:
            self.begin_versus()
        else:
            self.begin_game()

    def begin_game(self):
        self.hide_note()
        self.flash_fade()
        self.state = "play"
        self.noise_bg.enabled = self.noise_card.enabled = self.hud_bg.enabled = True
        self.minimap.show(True)
        self.player.enabled = True
        self.new_day(first=True)
        if self.tutorial_on:
            self.tutorial.start()

    def open_results(self):
        self.hide_note()
        self.results.open(dict(difficulty=self.difficulty, seconds=self.play_time, day=self.day,
                               warnings=self.total_warnings, combo=self.best_combo,
                               ending="true" if "notes" in self.items else "", day_len=self.cfg["seconds"]))

    def to_lobby(self, keep_net=False):
        self.player.look_locked = False      # 暫停中被結束（例如雙人對方結束這局）時不要把視角鎖著帶到下一局
        if self.versus:
            self.versus.stop(keep_net)
            self.versus = None
        if self.cut.active:          # 動畫播到一半回大廳：直接收掉，不跑播完要做的事
            self.cut.on_done = None
            self.cut.finish()
        if self.builder:             # 選角到一半離開：蓋到一半的那層拆掉（蓋好的留著，下次用）
            self.builder[1].cancel()
            self.builder = None
        self.session += 1
        self.state = "menu"
        self.prebuild = []
        self.tension.reset()
        self.tutorial.stop()
        self.fx.clear()
        self.results.close()
        self.loading.enabled = False
        self.dead = False
        for t in (self.clock_text, self.goal_text, self.hint, self.note_text):
            t.text = ""
        self.hint_bg.enabled = self.hint_bar.enabled = False
        self.note_bg.enabled = False
        self.hide_help()
        self.dialog.reset()
        self.crowd.clear()
        self.hunter.hide()
        self.look_text.text = ""
        self.update_prompt(off=True)
        self.flash_fade()
        self.close_entry()
        self.end_fight_ui()
        self.scares.reset()
        self.noise, self.hidden = 0.0, False
        self.jump_y = self.jump_v = 0.0
        self.noise_bar.scale_x, self.noise_label.text = 0, ""
        self.noise_bg.enabled = self.noise_card.enabled = self.hud_bg.enabled = False
        self.minimap.show(False)
        if self.world.floor != "1F":
            self.load_floor("1F", came="start")
        self.in_safe_zone = False
        self.roommate.hide()
        self.player.position = cell_pos(*MENU_SPOT)
        self.player.enabled = False      # 停用時 Ursina 會把鏡頭交還給場景，滑鼠也會解鎖
        self.librarian.reset(cell_pos(*MENU_LIBRARIAN))
        self.librarian.root.look_at_2d(self.player.position, "y")
        self.spawn_menu_people()
        if getattr(self, "demo", False) and getattr(self, "duo", None):   # Demo：回到躲貓貓開房，不回主選單
            self.duo.pick("hide")
            lobby.show("duo_room")
        else:
            lobby.show()


    def later(self, fn, delay):
        """延遲執行，但如果玩家已經回大廳或重開一局就取消。"""
        session = self.session
        invoke(lambda: fn() if session == self.session else None, delay=delay)


    # ---------- 一天 ----------
    def enter_floor(self, quiet=False):
        """走進一層樓：時間繼續走，只是重設這層的館員和室友。"""
        self.place_player()
        self.librarian.reset(self.world.monster_start)
        self.spawn_roommate()
        self.scares.reset()
        self.dead = False
        if not quiet:
            self.floor_hint()

    def floor_hint(self):
        msg = {"1F": L("1F。入館閘門旁人來人往，櫃臺的館員抬頭看了你一眼。", "1F. People stream past the entrance gates. The librarian at the counter glances up at you."),
               "2F": L("2F。期刊區很安靜，大家都在假裝自己很認真。", "2F. The periodicals area is quiet. Everyone is pretending to be very focused."),
               "3F": L("3F。視聽區傳來線性代數的錄音……這聲音好熟。", "3F. A linear algebra recording drifts out of the AV area... that voice sounds familiar."),
               "4F": L("4F。一整層的中文書。空氣裡有一股「偷卷」的味道。", "4F. A whole floor of Chinese books. The air smells of secret cramming."),
               "5F": L("5F。中文圖書 500–999，研究小間裡每個人都在埋頭苦讀。", "5F. Chinese books 500–999. Everyone in the study carrels has their head down."),
               "6F": L("6F。西文圖書區，安靜到聽得見翻頁聲。", "6F. Western books. So quiet you can hear pages turn."),
               "B1": L("B1。你怎麼進來的？", "B1. How did you get in here?")}.get(self.world.floor, f"{self.world.floor}。")
        if self.world.floor == "4F" and self.roommate.active:
            msg += L("\n這層坐滿了讀書的同學。照線索認出室友，趁他低頭時靠近！", "\nThis floor is full of students studying. Use the clues to spot your roommate, and close in while his head is down!")
        self.show_hint(wrap(msg, 26), 5)

    def new_day(self, first=False, why=""):
        if not first:
            self.day += 1
        self.place_player()
        self.librarian.reset(self.world.monster_start)
        self.time_left = self.cfg["seconds"]
        self.dead = False
        self.warnings = 0
        self.noise, self.hidden = 0.0, False
        self.jump_y = self.jump_v = 0.0
        self.spawn_roommate()
        self.scares.reset()
        self.note_text.text = ""
        if first:
            msg = (L("18:00。你抱著逾期的書走進總圖。\n"
                   "先去左邊的櫃臺還書，順便查查室友在搞什麼。\n頭上有「？」的路人可以問線索。", "18:00. You walk into the main library carrying overdue books. Return them at the counter on the left first, " "and find out what your roommate is up to. People with a \"?\" over their heads have clues."))
        else:
            msg = L(f"{why}\n第 {self.day} 天 18:00，你又來到總圖 {self.world.floor}。查到的線索都還記得。", f"{why}\nDay {self.day}, 18:00. You're back at the main library, {self.world.floor}. You still remember every clue.")
            title = L(f"第 {self.day} 天　18:00", f"Day {self.day}   18:00")
            if self.card_t > 0:          # end_day 已經在黑畫面寫了原因：換成第幾天，原因放下面
                self.show_card(title, why, max(self.card_t, 2.0))
            else:
                self.show_card(title, why, 2.2)
        self.show_hint(wrap(msg, 26), 6)

    def place_player(self):
        self.player.position = self.arrival + Vec3(0, 0.1, 0)
        self.player.rotation_y = self.arrival_rot
        self.player.camera_pivot.rotation_x = 0

    def spawn_roommate(self):
        """室友和這層的路人。第一階段室友坐在 4F（旁邊坐滿長得很像的同學）；第二階段他在 5F、6F 巡邏。"""
        floor, phase2 = self.world.floor, "phase2" in self.items
        taken = []
        self.hunter.hide()
        if floor == "4F" and "trail4" in self.items and not phase2:
            self.roommate.spawn(self.world, self.player.position)
            taken = [self.roommate.spot[0]]
        else:
            self.roommate.hide()
        if phase2 and floor in ("5F", "6F"):
            far = [c for c in self.librarian_walkable if (cell_pos(*c) - self.player.position).length() > 14]
            if far:
                self.hunter.spawn(cell_pos(*random.choice(sorted(far))))
        crowd = {"1F": (9, 9), "2F": (7, 8), "3F": (6, 7), "4F": (6, 4), "5F": (6, 8), "6F": (6, 8)}.get(floor, (0, 0))
        k = 1.0 if floor == "4F" else self.q["crowd"]     # 畫質低：路人少一點（4F 要認人，長得像的同學不減）
        crowd = (round(crowd[0] * k), round(crowd[1] * k))
        self.crowd.spawn(self.world, self.talkers(), walkers=crowd[0], readers=crowd[1], taken=taken)
        if self.roommate.active:
            self.crowd.seat_decoys(self.world, self.roommate, self.outfit)
        self.place_books()

    def end_day(self, why, tint):
        if self.dead:
            return
        self.update_prompt(off=True)
        self.dead = True
        self.hidden = False
        self.flash.color = tint
        self.show_card(why, L("明天 18:00 再來……", "Come back tomorrow at 18:00..."), 4.0)
        self.later(self.flash_fade, 1.8)
        self.later(lambda: self.new_day(why=why), 1.8)

    def show_hint(self, msg, seconds=3, level=None):
        if self.hud.on:              # 躲貓貓的新介面：訊息疊起來、分顏色（level：danger/report/info/good/minor）
            self.hud.push(msg, level, seconds)
            return
        if EN:
            seconds = read_time(msg, seconds)
            msg = hud_wrap(msg, 84)      # 英文提示太長會頂到框的右邊
        self.hint.text = msg
        self.hint_bg.enabled = self.hint_bar.enabled = bool(msg)
        lines = msg.count("\n") + 1
        box = self.hint.getTightBounds(camera.ui) if msg else None      # 量真的字寬：每台電腦字型不一樣，用估的會超出框
        w = box[1][0] - box[0][0] if box else text_w(msg, self.hint.scale_x)
        w, h = min(1.5, w + 0.09), L(lines * 0.042 + 0.024, lines * 0.029 + 0.037)
        self.hint_bg.scale = (w, h)
        self.hint.x = 0.012                      # 左邊留給黃色細條
        self.hint_bar.position, self.hint_bar.scale = (-w / 2 + 0.012, -0.293), (0.007, h - 0.01)

        def clear():
            if self.hint.text == msg:   # 只清掉自己這則，後來的提示不要被提早清掉
                self.hint.text = ""
                self.hint_bg.enabled = self.hint_bar.enabled = False
        invoke(clear, delay=seconds)

    def fit_card(self):
        """左上卡片照真的字寬、字高撐開（每台電腦字型不一樣，用字數估會塞不下；使用者 12/26）。"""
        texts = (self.clock_text, self.goal_text, self.look_text)
        key = tuple(t.text for t in texts)
        if key == getattr(self, "_card_key", None):
            return
        self._card_key = key
        box = self.goal_text.getTightBounds(self.ui_left)
        bottom = min(0.405, box[0][1]) if box else 0.405        # 目標那幾行的底
        self.look_text.y = bottom - 0.02
        boxes = [t.getTightBounds(self.ui_left) for t in texts if t.text]
        right = max([b[1][0] for b in boxes if b] + [0.0])
        low = min([b[0][1] for b in boxes if b] + [bottom])
        w = max(0.82, math.ceil((right + 0.01) / 0.02) * 0.02)
        h = max(0.14, round(0.49 - low + 0.018, 2))
        if (w, h) != getattr(self, "_card_size", None):
            self._card_size = (w, h)
            self.hud_bg.scale = (w, h)
            self.hud_bg.texture = card_tex(w, h)

    def skip_hint(self):
        """單人模式按空白鍵：先收掉下面的提示，再來是教學卡；都沒有才輪到跳（使用者 12/26：空白鍵跳不過提示）。"""
        if self.versus:
            return False
        if self.hint.text:
            self.hint.text = ""
            self.hint_bg.enabled = self.hint_bar.enabled = False
            return True
        if self.tutorial.active:
            self.tutorial.stop()
            return True
        return False

    def flash_fade(self):
        self.flash.color = color.rgba32(0, 0, 0, 0)


    def show_card(self, title, sub="", secs=2.2):
        """黑畫面上的大字（換天、被請出去）。secs 秒後慢慢淡掉。"""
        self.card_title.text = title
        self.card_sub.text = sub
        self.card_t = secs

    def update_card(self):
        if self.card_t <= 0:
            return
        self.card_t -= time.dt
        a = max(0.0, min(1.0, self.card_t / 0.6))
        self.card_bg.color = color.rgba32(8, 8, 14, int(255 * a))
        self.card_title.color = color.rgba32(235, 228, 210, int(255 * a))
        self.card_sub.color = color.rgba32(200, 195, 180, int(255 * a))

    def update(self):
        update_camera()
        self.update_card()
        self.update_fps()
        self.fx.update()
        self.results.update()
        self.tutorial.update()
        playing = self.state == "play" and not self.versus and not self.cleared and not self.dead and not self.fight
        self.tension.update(playing)
        if playing:
            self.play_time += time.dt
        self.ui_left.x = -window.aspect_ratio / 2
        if self.state == "loading":
            self.step_prebuild()
            return
        if self.state == "pickroom":
            self.prebuild_idle()
        if self.versus:
            if self.state in ("play", "loading_vs", "pause"):      # 雙人模式開選單時遊戲照跑（對方沒有停）
                self.versus.update()
            return
        if self.state != "play" or self.cleared or self.dead:
            self.guide.enabled = self.guide_text.enabled = False
            return
        self.minimap.update(self.player, self.librarian)
        if self.fight:
            self.update_prompt(off=True)
            self.update_fight()
            return
        self.sneaking = bool(held_keys["control"] or held_keys["left control"])
        self.moving = any(held_keys[k] for k in "wasd") and not self.hidden and not self.entry
        self.running = self.moving and bool(held_keys["shift"]) and not self.sneaking
        self.player.speed = (0 if self.entry or self.hidden else 6.5 if self.running
                             else 1.8 if self.sneaking else 3.5)
        self.time_left -= time.dt
        total = self.cfg["seconds"]
        minutes = 18 * 60 + int((total - max(0, self.time_left)) / total * 240)
        self.clock_text.text = (L(f"{minutes // 60:02d}:{minutes % 60:02d}　第 {self.day} 天　{self.world.floor}　"
                                f"館員警告 {self.warnings}/3", f"{minutes // 60:02d}:{minutes % 60:02d}   Day {self.day}   {self.world.floor}   " f"Warnings {self.warnings}/3")
                                + (L(f"　被室友抓 {self.caught}/{CAUGHT_LIMIT}", f"   Caught {self.caught}/{CAUGHT_LIMIT}") if "phase2" in self.items else ""))
        goal = L("目標：", "Goal: ") + self.goal()
        # 目標太長就換行，左上的卡片跟著變高、線索往下挪（中文謎語、4F 的目標以前會超出黑框）
        goal = hud_wrap(goal, L(56, 74))
        self.goal_text.text = goal
        self.look_text.text = "" if "phase2" in self.items else self.clue_text()
        self.fit_card()
        self.update_help()
        self.crowd.update()
        quiet = not self.dialog.active          # 對話框打開時，左下聲音條先收起來（不然字會疊在對話框上）
        for e in (self.noise_card, self.noise_bg, self.noise_bar, self.noise_label):
            if e.enabled != quiet:
                e.enabled = quiet
        if self.dialog.active:
            if self.note_bg.enabled:
                self.hide_note()
            self.update_prompt(off=True)
            self.player.speed = 0
            return
        if self.reading > 0:
            self.reading -= time.dt
            self.player.speed = 0
            self.player.camera_pivot.y += (1.1 - self.player.camera_pivot.y) * min(1, time.dt * 8)
            if self.hunter.active:
                self.hunter.update()
            self.librarian.update()
            if self.reading <= 0 and not self.dead:
                self.finish_reading()
            return
        self.update_prompt()
        if self.time_left <= 0:
            self.play("chime")
            self.show_hint(L("（叮咚）22:00，總圖閉館了。請攜帶隨身物品離館。", "(Ding-dong) It's 22:00. The main library is now closed. Please take your belongings and leave."), 3)
            self.end_day(L("又沒抓到他……明天再來。", "Missed him again... try again tomorrow."), color.rgba32(20, 20, 40, 255))
            return
        self.in_safe_zone = to_cell(self.player.position) in self.world.spec["safe"]
        self.update_noise()
        self.librarian.update()
        if self.roommate.active and not self.dead:
            self.roommate.update()
        if self.hunter.active and not self.dead:
            self.hunter.update()
        self.scares.update()
        self.update_body()

    # ---------- 聲音、躲藏 ----------
    def update_noise(self):
        rate = (0.0 if self.sneaking else 0.45 if self.running else 0.03) if self.moving else -0.35
        self.noise = min(1.0, max(0.0, self.noise + rate * time.dt))
        if self.noise >= 1 and not self.in_safe_zone and not self.librarian.lookout:
            self.librarian.investigate(self.player.position)
            self.show_hint(L("館員好像聽到這邊有聲音，往這裡走過來了。", "The librarian seems to have heard something and is walking this way."), 2)
        self.noise_bar.scale_x = 0.3 * self.noise
        self.noise_bar.color = color.rgb32(200, 60, 40) if self.noise > 0.8 else color.rgb32(90, 90, 100)
        self.noise_label.text = L("躲在桌子底下", "Hiding under a table") if self.hidden else L("聲音（Shift 跑步會變大）", "Noise (Shift = louder)")

    def update_body(self):
        if self.moving:
            speed = 1.6 if self.running else 1.0
            self.bob += time.dt * 9 * speed
            self.step_timer -= time.dt * speed
            if self.step_timer <= 0:
                self.step_timer = 0.48
                self.play("step", volume=0.08 if self.sneaking else 0.6 if self.running else 0.35)
        # 回饋：視角太高（1.7→1.6）、走路太抖會暈 → 晃動預設減小，暫停選單可以關掉
        eye = 0.6 if self.hidden else 1.15 if self.sneaking else 1.6
        bob = math.sin(self.bob) * 0.022 if self.head_bob else 0.0
        self.update_jump()
        base = self.player.camera_pivot.y - self._jump_shown
        base += (eye + bob - base) * min(1, time.dt * 10)
        self._jump_shown = self.jump_y
        self.player.camera_pivot.y = base + self.jump_y

    JUMP_V = 3.2       # 起跳速度：最高約 0.5 公尺
    GRAVITY = 10.0

    def jump(self):
        """空白鍵跳（玩家回饋）。對話、答題、躲桌子、坐著、被定住時不能跳。"""
        if self.jump_y > 0 or self.jump_v > 0 or self.hidden or self.reading > 0 or self.player.speed <= 0:
            return
        self.jump_v = self.JUMP_V
        self.jump_y = 1e-4

    def update_jump(self):
        if self.jump_y <= 0 and self.jump_v <= 0:
            return
        self.jump_v -= self.GRAVITY * time.dt
        self.jump_y += self.jump_v * time.dt
        if self.jump_y <= 0:          # 落地：咚一聲，單人模式聲音條也會漲
            self.jump_y = self.jump_v = 0.0
            self.play("step", volume=0.8)
            if not self.versus:
                self.noise = min(1.0, self.noise + 0.3)

    def toggle_hide(self):
        if self.hidden:
            self.hidden = False
            self.show_hint(L("你從桌子底下爬出來。", "You crawl out from under the table."), 2)
            return
        spot = min(self.world.hides, key=lambda p: (p - self.player.position).length(), default=None)
        if spot is None or not self.near(spot, 1.9):
            self.show_hint(L("附近沒有可以躲的桌子。", "No table to hide under nearby."), 2)
            return
        self.hidden = True
        self.show_hint(L("你縮到桌子底下。館員和室友都看不到你。（C 出來）", "You curl up under the table. The librarian and your roommate can't see you. (C to come out)"), 3)


# 垂直同步（使用者 12/13）：朋友的 Windows 內顯每幀約 18–20 ms，只差一點趕不上 60Hz，開著垂直同步就被卡在 30 幀。
# Windows 預設關（不等螢幕刷新，最多 144 幀免得筆電一直全速跑）；Mac 預設開。設定頁可以改，重開遊戲生效。
VSYNC = bool(load_setting("vsync", sys.platform != "win32"))
if not VSYNC:
    # Ursina 開視窗前會自己寫死 window.vsync = True（不管傳進去的參數）→ 攔下來改成「最多 144 幀」，並關掉 sync-video
    from panda3d.core import loadPrcFileData as _lpd
    _lpd("", "sync-video false")
    _vs = type(window).vsync
    type(window).vsync = property(_vs.fget, lambda self, v: _vs.fset(self, 144 if v is True else v))
import crashguard
crashguard.install_input_guards()     # 按鍵處理出錯不閃退（要在 Ursina() 之前）
app = Ursina(title=L("痛扁偷卷室友", "Caught Cramming!"), borderless=False, development_mode=False)
if not VSYNC:
    from panda3d.core import ClockObject as _CO
    _CO.getGlobalClock().setMode(_CO.MLimited)
    _CO.getGlobalClock().setFrameRate(144)
fastops.install_fast_mesh()          # 攤平模型的點不用迴圈（結果一樣，載入比較快）
fastops.install_fast_update(app)     # 每幀只檢查真的有 update 的物件（效果一樣、比較快）
fastops.install_text_skip()          # 文字內容沒變就不重排（效果一樣、比較快）
fastops.install_fast_rotation()      # 轉關節直接呼叫 Panda3D（換算一樣、比較快）


def _install_freeze_log():
    """使用者 12/15：連線中「莫名卡住然後斷線」→ 遊戲卡超過 6 秒就把每條執行緒正在跑哪一行寫進 freeze_log.txt
    （遊戲資料夾裡），傳給我們就知道卡在哪。faulthandler 的計時器不用 Python 也能跑，卡死也寫得出來。"""
    import faulthandler
    import time as _t
    try:
        f = open(Path(__file__).resolve().parent.parent / "freeze_log.txt", "a", encoding="utf-8")
    except OSError:
        return
    f.write(f"\n===== 開遊戲 {_t.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    f.flush()
    faulthandler.enable(file=f)          # 整個當掉（不是 Python 的錯）也記下來

    def arm(task):
        faulthandler.cancel_dump_traceback_later()
        g = globals().get("game")
        if g is not None and g.state == "play":         # 只看玩的時候（開遊戲、換樓層蓋場景本來就要等）
            faulthandler.dump_traceback_later(6.0, file=f)
        return task.cont
    app.taskMgr.add(arm, "freeze_log", sort=-200)


_install_freeze_log()
refresh_shader_nodes()     # Mac：啟動時就套上的舊 shader 換成翻譯過的版本
# 開遊戲的頭幾秒（選單、場景還在蓋）先蓋一張全黑，不要露出白底和還沒上色的東西（使用者 12/9）
boot_cover = Entity(parent=camera.ui, model="quad", scale=(4, 2), z=-0.99, color=color.black)
window.color = color.black
for _ in range(2):
    app.step()
font_path = find_font()
setup_font(font_path)
window.color = SKY
game = Game(font_path)
app.taskMgr.add(game.diag_start, "diag_start", sort=-100)    # F3 診斷：量每幀 Python 花多久
app.taskMgr.add(game.diag_end, "diag_end", sort=49)
lobby = Lobby(on_start=game.start, on_quit=application.quit, aim_camera=game.aim_menu_camera,
              music=game.bgm_volume, on_music=game.set_bgm_volume, font_path=font_path)
lobby.game = game
crashguard.on_error = lambda: game.show_hint(L("剛剛有個小錯誤，已記在 crash_log.txt，遊戲繼續。", "A small error happened and was logged to crash_log.txt. The game continues."), 3)
game.lobby = lobby          # 拆檔後 Game 的方法用 self.lobby 找大廳
if load_setting("fullscreen", False):
    window.fullscreen = True
game.to_lobby()
lobby.duo = DuoPanel(lobby, game)
game.duo = lobby.duo
# Demo 專用（12/18 P2）：python3 game/main.py --demo → 跳過標題直接到躲貓貓開房／加入；
# 結算畫面 20 秒沒人按就自動「同一邊再來」，回選角大廳給下一組同學
game.demo = "--demo" in sys.argv
if game.demo:
    lobby.duo.pick("hide")
    lobby.show("duo_room")


class PauseMenu:
    """暫停選單（feel.PauseScreen 畫）：繼續／設定（開主選單的設定頁）／回主選單；右邊看目前線索和下一步。
    單人模式暫停時整個遊戲（館員、時鐘、計時）都停住；雙人模式不能真的暫停。"""

    def __init__(self):
        from feel import PauseScreen
        self.screen = PauseScreen(game)

    @property
    def active(self):
        return self.screen.active or (lobby.root.enabled and lobby.overlay_back is not None)

    def open(self):
        game.state = "pause"
        game.update_prompt(off=True)
        self.screen.sel = 0
        self.screen.show()
        application.paused = not game.versus     # 雙人模式不能真的暫停：只停自己這台會讓兩邊對不上（路人、時間）
        game.player.relative = False
        # 雙人模式不會真的暫停，玩家的 update 還在跑：會一直把游標拉回畫面中間、還會轉視角 → 選單點不到（使用者 12/13）
        self.was_look_locked = game.player.look_locked
        game.player.look_locked = True
        mouse.enabled = True       # 玩家平常把 Ursina 的 mouse 關掉自己算視角，暫停時要打開，不然按鈕點不到
        mouse.locked = False
        mouse.visible = True

    def input(self, key):
        if lobby.root.enabled and lobby.overlay_back is not None:
            lobby.input(key)
            return
        act = self.screen.input(key)
        if act == "resume":
            self.resume()
        elif act == "settings":
            self.screen.hide()
            lobby.show_overlay("settings", self.back_from_settings)
        elif act == "quit":
            self.quit()

    def back_from_settings(self):
        self.screen.show()

    def resume(self):
        self.screen.hide()
        if lobby.overlay_back is not None:
            lobby.overlay_back = None
            lobby.hide()
        application.paused = False
        game.state = "play"
        game.player.look_locked = getattr(self, "was_look_locked", False)
        mouse.locked = True
        if game.player.enabled:
            mouse.enabled = False
            game.player.grab_mouse()

    def quit(self):
        self.resume()
        game.to_lobby()


pause_menu = PauseMenu()
mouse.ignore_paused = True


def handle_input(key):
    if key in ("f3", "`"):          # 任何畫面都能開關 FPS（Mac 的 F3 是「指揮中心」會縮小視窗 → 也可以按 ` 鍵，數字 1 左邊那顆）
        game.toggle_fps()
        return
    if game.state == "pickroom":
        lobby.duo.room.input(key)
        return
    if game.state == "intro":
        game.intro.input(key)
        return
    if game.state == "cutscene":
        game.cut.input(key)
        return
    if game.state == "menu":
        lobby.input(key)
        return
    if game.dialog.active:
        game.dialog.input(key)
        return
    if game.entry:
        game.entry_key(key)
        return
    if game.state == "pause":
        pause_menu.input(key)
        return
    if game.results.active:
        act = game.results.input(key)
        if act == "menu":
            game.to_lobby()
        elif act == "again":
            game.to_lobby()
            lobby.start()
        return
    if game.state == "play" and not game.versus and game.tutorial.input(key):
        return
    if game.won and game.cleared and key == "enter" and not game.results.active:
        game.open_results()
        return
    if key in ("enter", "x", "space") and game.note_bg.enabled and not game.cleared and game.state == "play":
        game.hide_note()
        return
    if key in ("v", "f5") and game.state == "play" and not game.cleared and not game.fight:
        save_setting("third_person", game.view3p.toggle())
        return
    if game.versus and game.state == "play" and not game.cleared and game.versus.input(key):
        return
    if key in ("f1", "f2") and not game.cleared and not game.fight and not game.versus:   # Demo 用：直接跳到 4F 認人／第二階段
        game.demo_jump(key)
        return
    if game.fight and key in ("e", "left mouse down"):
        game.hit()
        return
    if key == "escape" and not game.cleared:
        pause_menu.open()
    elif game.versus and game.cleared and key in ("r", "t"):      # 雙人結算畫面：R 同一邊再來、T 換邊再來
        game.versus.want_again(swap=key == "t")
    elif key == "escape" or (game.cleared and key == "enter"):
        game.to_lobby()
    elif key == "e" and not game.cleared and not game.fight:
        game.interact()
    elif key == "c" and not game.cleared and not game.fight and not game.versus:
        game.toggle_hide()
    elif key == "space" and game.state == "play" and not game.cleared and not game.fight:
        if not game.skip_hint():
            game.jump()
    elif key == "m":
        game.minimap.toggle()
    elif key in ("-", "="):          # 遊戲中調背景音樂音量
        game.set_bgm_volume(game.bgm_volume + (0.1 if key == "=" else -0.1), show=True)


# 用一個空 Entity 掛每幀更新與按鍵處理，不依賴 __main__ 裡的全域函式
driver = Entity(update=game.update, input=handle_input, ignore_paused=True)   # 暫停時還要收得到 Esc


def _boot_fade():
    """選單畫好幾幀之後，黑幕 0.4 秒淡出再拿掉。"""
    _boot_fade.n += 1
    if _boot_fade.n < 4:
        return
    a = boot_cover.color.a - time.dt / 0.4
    if a <= 0:
        destroy(boot_cover)
        destroy(boot_driver)
    else:
        boot_cover.color = color.rgba(0, 0, 0, a)


_boot_fade.n = 0
boot_driver = Entity(update=_boot_fade, ignore_paused=True)


if __name__ == "__main__":
    app.run()
