"""雙人模式（整棟 1F–6F），兩種玩法：

【躲貓貓】偷卷室友 vs 抓人的
· 室友（真人）今天的穿著隨機，每層樓都有幾個同學穿得一模一樣。室友一開始坐在 2F–6F 隨便一層，
  要混在他們裡面偷卷：每層有一份考古題藏在某排書櫃（一格格翻，找到要答對題目），拿到 3 份再從出口溜出去就贏（出口每局隨機在 1F–6F 某處，做完才知道在哪）；
  撐到閉館也算贏。每完成一個任務，抓人的會知道是哪一層。路人也會到任務點前面站一下，當室友的掩護。
· 抓人的從 1F 大門進來，前 10 秒閉眼，之後要一層一層找出「動作怪怪的」真人，靠近按 E 抓住他。抓錯 2 次就輸（抓錯後 5 秒不能再抓）。
· 道具（兩格，1、2 鍵使用）：飲水機裝水倒在地上讓對方滑倒、桌上的腎上腺素加速、書櫃拿書丟人（對方滿畫面都是書）。
  抓人的另外有一次「問館員」（開局 50 秒後才能用）：告訴你室友在哪一層，小地圖標出大概哪一帶。NPC 不會跑、不會丟書，用道具就等於露餡。

【巡館】抓人的 vs 館員
· 室友是 AI，坐在 2F–6F 其中一層讀書；旁邊坐著穿得很像的同學。抓人的照線索一層層找、抓到就贏，但要裝成普通同學。
· 館員（真人）要從人群裡找出抓人的，E 盤查。盤查錯 3 次就輸；閉館前沒被找到，抓人的也沒抓到室友，館員贏。
· 館員可以到 1F 監控室看全館監視器（每層兩支，A/D 切換，E 離開），看的時候本人站在監控室不能動。
· 抓人的可以去廁所換衣服（每層都有廁所，每局 2 次，要 4 秒）；館員如果正在看監視器，會知道有人進了哪層的廁所。

連線分工：開房間的那台（host）負責算路人怎麼走和倒數計時：只算兩個人正在看的那一兩層，
把對方那層的路人每秒傳 10 次過去；兩邊各自傳自己的位置和樓層（每秒 20 次），對方的身體在畫面上平滑地跟過去。
地圖和路人的長相用同一個亂數種子，兩台蓋出來一模一樣。
"""
import math
import random
import time as _clock

from ursina import Entity, Text, Vec3, camera, color, destroy, held_keys, scene, time

import fastops
from crowd import BAGS, HATS, JACKETS, NPC, Crowd, dress_outfit, path_to, random_outfit
from net import Net, Scanner, host_name, local_ip
from quiz import pick as pick_quiz
from npc import to_cell
from world import BUMP, CELL, cell_pos

FLOORS = ["1F", "2F", "3F", "4F", "5F", "6F"]
UPPER = FLOORS[1:]
MODES = {"hide": ("roommate", "catcher"), "patrol": ("catcher", "librarian")}
MODE_NAME = {"hide": "躲貓貓：偷卷室友 vs 抓人的", "patrol": "巡館：抓人的 vs 館員"}
ROUND = {"hide": 300, "patrol": 420}     # 使用者：室友十幾把沒贏過 → 躲貓貓 6 分鐘改 5 分鐘
HEADSTART = 10         # 躲貓貓：抓人的先閉眼幾秒
ASK_UNLOCK = 50        # 使用者（12/3）：問館員開局 50 秒後才能用，讓室友先分散
COVER_SEEN = 5.0       # 同學罩我：抓人的準確位置標幾秒
COVER_SPRINT, COVER_FAST = 3.0, 1.5   # 同學罩我：衝刺幾秒、幾倍速（跑步沒聲音、結束不喘；跟腎上腺素不疊加）
WARN_LIMIT = 3
HIDE_WARN_LIMIT = 2    # 平衡：躲貓貓每層只有 3–4 個穿一樣的人，抓錯 3 次等於全部猜一輪 → 改 2 次
WRONG_CD = 5.0         # 平衡：抓錯之後同學跟你理論，5 秒內不能再抓
CROWD = {"1F": (5, 8), "2F": (4, 6), "3F": (4, 6), "4F": (5, 10), "5F": (5, 10), "6F": (5, 10)}   # 每層（走動、坐著）
LOOK_READERS, LOOK_WALKERS = 2, 1     # 躲貓貓：每層跟室友穿一樣的同學（坐著的、走動的）
LOOK_PER_MATE = (1, 1)   # 使用者 12/16：多人時每多一個室友，每層再多幾個穿一樣的（坐、走）；1v2 = 5 個
ROLE_NAME = {"catcher": "抓人的", "roommate": "偷卷室友", "librarian": "館員"}
ITEM_NAME = {"water": "一瓶水", "boost": "腎上腺素", "book": "一本書", "ask": "問館員", "cover": "同學罩我"}
TOILET_USES = 2
# 躲貓貓的偷卷任務：每層一個，室友做完 NEED 個再從出口溜出去就贏（使用者：改室友的獲勝機制，每層放任務）
# 使用者：任務不要做成站點（太像第五人格）→ 改成「翻書櫃找考古題」：每層只知道大概哪一排，要一格一格翻
# 使用者（12/2）：第一次玩的看不懂「找錯格」→ 改回站點：驚嘆號那格書櫃按 E 翻 4 秒，直接答題
TASKS = {"1F": "別人忘在閱覽桌上的普物考古題", "2F": "夾在期刊裡的考古題", "3F": "離散數學的考古題",
         "4F": "老師指定參考書裡的筆記", "5F": "微積分解答本", "6F": "原文書裡的期末重點"}
NEED = 3               # 平衡：原本 4 份，室友太難贏
# 多人（使用者 12/13：雙人改多人，自己決定幾隻鬼、幾個室友、幾個任務）：(抓人的, 室友) 人數
COMBOS = [(1, 1), (1, 2), (1, 3), (2, 2)]
NEED_CHOICES = (2, 3, 4, 5)
ALERT_DELAY = 6.0      # 平衡：室友翻到考古題後，過幾秒抓人的才收到通報（只說哪層，不標位置）
# 躲貓貓的角色：連線後在選角大廳選，Q 放技能（使用者：可以加各種角色，每個角色有技能）
# 技能平衡（使用者：所有技能平衡一下，不要有些太強）。一局 6 分鐘，冷卻 60 秒大約能用 5–6 次。
# 原則：資訊類技能給「大概」不給精確；位移類不能跟腎上腺素疊；每個技能對方都有辦法應對。
CHARS = {
    "catcher": {"senior": ("學長", "探查", "顯示室友在哪一層、大概哪一帶（範圍很大，3 秒）。室友會察覺被探查。被騙子學弟騙到時會出現「訊號異常」。", 45),
                "athlete": ("體保生", "全力衝刺", "全場最快的腿、最靈的耳朵：平常就比別人快 10%，跑步聲 30 公尺外就聽得到（別人 22），6 公尺內連走路聲都聽得到。按 Q 全力衝刺 10 秒，跑速 ×1.6，冷卻只要 35 秒（衝完喘 1 秒）", 35),
                "guard": ("糾察隊長", "封鎖樓梯", "把你這層的樓梯、電梯鎖住 20 秒，馬上知道室友在不在這層（沒人冷卻退一半）。"
                          "前 10 秒室友不能開始翻考古題，他去按樓梯電梯會響警鈴；你在這層跑步變 3.4。"
                          "同一層解封後 30 秒內不能再鎖。", 50),
                # 使用者（12/3）新版埋伏者：充能制
                "stalker": ("埋伏者", "埋伏", "在腳下藏感應器：最多存 2 顆（每 18 秒回 1 顆），場上最多 4 顆，每顆 75 秒（放下 2 秒後隱形）。"
                            "室友走進 3.5 公尺：你收到通報、他的輪廓穿牆亮 3 秒、他變慢 2.5 秒。", 0)},
    "roommate": {"dresser": ("變裝達人", "快速換裝", "當場換成這層最近一個路人的外套帽子書包 30 秒，不用去廁所（坐著也能用）。"
                             "換裝瞬間抓人的小地圖上標你的驚嘆號全部消失，你還會快 30% 跑 2 秒。", 45),
                 "faker": ("騙子學弟", "栽贓", "天生會說謊：被學長探查、被問館員時，對方拿到的是假樓層（騙過一次後 35 秒內騙不了）。先按 Q 再去翻書：你下一次拿到考古題時，抓人的收到的通報會同時出現兩個樓層，一真一假，讓他自己猜（最多存一次）。", 45),
                 "nerd": ("書呆子", "學霸模式", "最會裝路人：坐著時埋頭苦讀，頭不會跟著你的視線轉，看起來跟路人一模一樣。翻書櫃 3 秒（別人 4 秒），答錯直接換一題；拿到考古題時，抓人的晚 4 秒才收到通報。別人答錯會讓抓人的馬上知道是哪層，你不會。按 Q 學霸模式：下一份只要 2 秒，題目剩 2 選 1；這樣還答錯，冷卻全部退回（一局最多 2 次）。", 30),
                 "shy": ("社恐", "隱身", "6 秒內抓人的看不到你，也聽不到你的腳步聲（坐著、做任務時不能用）。", 50),
                 # 使用者（12/3）：不用走樓梯就能上下樓，防抓人的守樓梯口
                 # 使用者（12/3）：影分身——被追的時候讓鬼猜錯人；抓到分身不算抓錯，只會愣住
                 "twin": ("影分身", "分頭行動", "原地冒煙，你跟這層隨便一個穿一樣的路人互換位置（他坐著你就坐他的位子），原地再變出 2 個分身。"
                          "走路時開：分身像路人一樣走 14 秒；跑步時開：分身往兩邊狂奔 6 秒。"
                          "抓人的抓到分身不算抓錯，但會愣住 3 秒，分身全部散掉。", 45),
                 "worker": ("工讀生", "運書電梯", "按 Q 後站著不動 5 秒（跳兩層 8 秒），用 W／S 選往上或往下（最多兩層），時間到就到那層差不多同一個位置"
                            "（樓梯被封鎖時 10 秒／12 秒）。", 60)},
}
# 使用者 12/16（新手引導）：選角大廳每個角色一句話定位，不用看細節也能選
TAGS = {"senior": "全圖探查・找人核心", "athlete": "聽聲辨位・直線硬追", "guard": "封鎖樓層・關門抓人",
        "stalker": "佈置陷阱・守住動線", "dresser": "消除標記・混入人群", "faker": "假情報・騙過探查",
        "nerd": "極速偷卷・答錯不通報", "shy": "瞬間隱身・新手友善", "twin": "換位分身・甩掉追兵",
        "worker": "跨樓層移動・甩開守門"}
STEPS = {"roommate": ("用走的裝路人（跑步有聲音）",
                      "找「！」書櫃，答對拿考古題",
                      "拿齊後衝去出口（綠光）"),
         "catcher": ("聽腳步、看通報找樓層",
                     "動作怪的人，靠近按 E 抓",
                     "抓錯 2 次就輸！")}
DISGUISE = 30.0         # 使用者 12/16：15 秒太短 → 30 秒（冷卻 45）
DRESS_EXTRA = 5         # 躲貓貓：每層另外幾個路人穿成套的外套帽子書包（變裝達人照最近的那個換）
DRESS_FAST, DRESS_RUN = 1.3, 2.0   # 使用者 12/16：變裝缺逃跑能力 → 換裝時小地圖標記清掉 + 2 秒 ×1.3
LIFT_TIME, LIFT_LOCKED = 5.0, 10.0
LIFT_MAX = 2          # 使用者 12/16：運書電梯可以上下兩層（只能一層太好猜）
LIFT_EXTRA = {False: 3.0, True: 2.0}   # 跳兩層多等幾秒（平常 5→8、封鎖時 10→12）
CAR_PER_FLOOR, CAR_DOORS = 1.0, 2.0   # 共用電梯：每過一層 1 秒、開關門 2 秒   # 工讀生的運書電梯要等幾秒（樓梯被封鎖時比較久）
DASH, DASH_TIRED = 10.0, 1.0   # 使用者（12/9）：體保生、書呆子出場率太低 → 加強
ATHLETE_FAST = 1.1             # 體保生平常的跑速倍數（被動）
LOCK_TIME = 20
LOCK_NOTASK = 10      # 使用者 12/16：封鎖的前幾秒不能翻考古題（樓梯照樣鎖 20 秒）
RELOCK = 30.0          # 使用者 12/16：同一層封鎖結束後幾秒內不能再鎖（不然室友一直被鎖在同一層，沒辦法做考古題）
LOCK_FAST = 3.4 / 3.2   # 使用者（12/3）：糾察隊長在自己封鎖的樓層跑步 3.4（不跟腎上腺素、暴衝疊加）
TRAP_TIME = 75.0
TRAP_MAX_CHARGE, TRAP_RECHARGE, TRAP_MAX_ON = 2, 18.0, 4   # 使用者 12/16：場上 3→4 顆   # 存幾顆、幾秒回一顆、場上最多幾顆
# 多人平衡（使用者 12/15：少人的一方要加強；同晚：太強了 → 減半）：少 2 人以上抓錯上限 +1；技能冷卻乘這個
UNDERDOG_CD = {0: 1.0, 1: 1.0, 2: 0.75}   # 使用者 12/16：1 鬼對 2 人鬼勝率 100% → 1v2 不再減冷卻
TRAP_RADIUS, TRAP_HIDE = 3.5, 2.0                          # 感應半徑、放下後幾秒隱形（也是幾秒後才開始感應）
TRAP_OUTLINE, TRAP_SLOW, TRAP_SLOW_TIME = 3.0, 0.75, 2.5   # 室友輪廓亮幾秒、減速成幾倍、減速幾秒
SPEEDREAD = 12.0
CLOAK = 6.0          # 使用者 12/10：社恐太弱 → 4 秒拉長到 6 秒（隱身時本來就沒有腳步聲）
# 影分身（使用者 12/16）：開技當下在走路 → 分身像路人走 14 秒；在跑 → 分身狂奔 6 秒。抓到分身愣 3 秒
CLONE_STUN = 3.0
CLONE_MODES = {"walk": (14.0, 1.25, (7.0, 13.0)), "run": (6.0, 3.2, (12.0, 20.0))}   # 秒數、速度、目的地距離
CLONE_SWAP = (4.0,)   # 跟同層穿一樣衣服的路人互換位置（整層隨機挑，太近的不算）
LIE_CD = 35.0         # 騙子學弟被動：騙過一次後幾秒內被查到是真的位置（使用者 12/16）
LAG_WARN = 250        # 延遲超過幾毫秒就提醒
GRAB_OK = 3.6         # 鬼送來的抓人位置離我真正的位置多近才算數（按 E 的距離 2.4 + 延遲容錯）
PROBE_FUZZ = 7.0      # 探查標出來的位置最多差幾公尺
MAX_SPEEDUP = 1.8     # 腎上腺素、暴衝加起來最多快幾倍
TASK_TIME = 4.0        # 翻書櫃要幾秒（站點版）
NERD_TASK_TIME = 2.0   # 書呆子刪去法準備好時，翻書只要幾秒
NERD_BASE_TIME = 3.0   # 書呆子平常翻書要幾秒（被動）
NERD_REFUNDS = 2       # 使用者 12/9：答錯退冷卻要有上限 → 一局最多 2 次
NERD_ALERT = 10.0      # 書呆子翻到考古題後，過幾秒抓人的才收到通報（一般 6 秒）
SEARCH_SPOTS = 1
QUIZ_KIND = {"1F": "physics", "2F": "nthu", "3F": "discrete", "4F": "riddle", "5F": "calc", "6F": "prog"}   # 找到後要答的題目       # 每層的考古題藏在哪幾格裡（只給這一帶，要一格一格翻）
BLOCKED = {("1F", "down"): "B1 密集書庫：館員專用。", ("6F", "up"): "7F 是行政中心，不對外開放。"}

HELP = {
    "hide": ("2–4 台電腦連同一個 Wi-Fi 或手機熱點。一台選模式按「開房間」（選幾鬼對幾室友、幾份考古題），\n"
             "其他台按「加入」或輸入對方的 IP。人到齊就進選角大廳。多人時考古題全隊共用，被抓的人改當觀戰。\n\n"
             "偷卷室友：每層都有同學跟你穿得一模一樣。每層有一份考古題藏在\n"
             "　驚嘆號那格書櫃，按 E 翻 4 秒，找到要答對上面的題目（答錯要再翻一次）；\n"
             "　拿到 3 份從出口溜出去就贏（出口每局隨機在 1F–6F，做完才會標出來）；撐到 22:00（5 分鐘）沒被抓算和局。\n"
             "抓人的：前 10 秒閉眼，之後一層層找出動作怪怪的人按 E 抓。抓錯 2 次輸（抓錯後 5 秒不能再抓）。\n"
             "道具（1、2 鍵）：水倒地上讓人滑倒、腎上腺素加速、丟書擋視線。"),
    "patrol": ("兩台電腦連同一個 Wi-Fi 或手機熱點。一台選模式按「開房間」，\n"
               "另一台按「自動找房間」或輸入對方的 IP。整棟 1F–6F 都能跑。\n\n"
               "抓人的：AI 室友在 2F–6F 某一層，照穿著認出他抓住他，但要裝成普通同學。\n"
               "　每層都有廁所可以換衣服（2 次）。抓錯人館員會收到通報。\n"
               "館員：找出混在人群裡的抓人的，E 盤查，錯 3 次輸。\n"
               "　1F 監控室可以看全館監視器；撐到閉館（7 分鐘）也算贏。"),
}


def angle_lerp(a, b, t):
    d = (b - a + 180) % 360 - 180
    return a + d * t


def wear(outfit):
    jacket, hat, bag = outfit
    return f"{jacket}外套、{hat}、{bag}書包"


class _Far:          # 小地圖要一個「館員」：放到很遠的地方就不會畫出來
    class root:
        position = Vec3(99999, 0, 99999)


def spread(cells, n, rng):
    """從 cells 挑 n 個彼此離很遠的格子。"""
    cells = sorted(cells)
    if not cells:
        return []
    out = [rng.choice(cells)]
    while len(out) < n:
        best = max(cells, key=lambda c: min(abs(c[0] - o[0]) + abs(c[1] - o[1]) for o in out))
        out.append(best)
    return out


def wall_cells(w):
    """靠牆的走道格子，和「往牆的方向」。"""
    out = []
    for c, r in sorted(w.reach()):
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if w.char(c + dc, r + dr) in "#W":
                out.append(((c, r), Vec3(dc, 0, -dr)))
                break
    return out


def combo_name(nc, nr):
    return f"{nc} 鬼對 {nr} 室友" if nc + nr > 2 else "1 對 1"


def roster_roles(host_role, combo, n_players):
    """開房間的人選了哪一邊、幾對幾：照加入順序（編號 0、1、2…）分配角色。"""
    nc, nr = combo
    left = ["catcher"] * nc + ["roommate"] * nr
    left.remove(host_role)
    other = "roommate" if host_role == "catcher" else "catcher"
    left.sort(key=lambda r: r != other)       # 1 對 1 時第一個加入的人就是對手
    return {0: host_role, **{k + 1: left[k] for k in range(n_players - 1)}}


def swap_roster(roster):
    """換邊再來：人數一樣多就全部對調；1 鬼對多人就輪下一個人當鬼。"""
    pids = sorted(roster)
    roles = set(roster.values())
    if len(roles) < 2:
        return dict(roster)
    a, b = sorted(roles)
    na = sum(1 for v in roster.values() if v == a)
    nb = len(pids) - na
    if na == nb:
        return {k: (b if v == a else a) for k, v in roster.items()}
    few = a if na < nb else b
    many = b if few == a else a
    cur = [k for k in pids if roster[k] == few]
    new = {pids[(pids.index(k) + 1) % len(pids)] for k in cur}
    if new == set(cur):
        new = set(pids) - set(cur)
    return {k: (few if k in new else many) for k in pids}


class Peer:
    """另一個玩家（不管是隊友還是對手）：他的角色、最新狀態、在我畫面上的身體。"""

    def __init__(self, pid, role, char=None):
        self.pid, self.role, self.char = pid, role, char
        self.s = None           # 最新狀態（"s" 訊息）
        self.avatar = None
        self.seat = None        # (樓層, 索引)
        self.ready = False
        self.warn = 0           # 抓錯／盤查錯幾次
        self.stats = None
        self.again = None
        self.out = False        # 被抓了（室友）／抓錯太多次出局（抓人的）：觀戰中
        self.left = False       # 離開遊戲了
        self.outline = 0.0      # 踩到感應器：輪廓亮幾秒
        self.n = 1              # 同陣營第幾個（顯示用）


class Versus:
    def __init__(self, game, net, role, seed, mode="hide", char=None, roster=None, chars=None, need=NEED):
        self.g, self.net, self.role, self.seed, self.mode = game, net, role, seed, mode
        self.me = getattr(net, "pid", 0)
        if not roster:
            other_pid = 1 if self.me == 0 else 0
            a, b = MODES[mode]
            roster = {self.me: role, other_pid: b if role == a else a}
        self.roster = {int(k): v for k, v in roster.items()}
        chars = {int(k): v for k, v in (chars or {}).items()}
        self.peers = {}
        count = {}
        for pid in sorted(self.roster):
            rl = self.roster[pid]
            count[rl] = count.get(rl, 0) + 1
            if pid != self.me:
                self.peers[pid] = Peer(pid, rl, chars.get(pid))
                self.peers[pid].n = count[rl]
        self.need = need if mode == "hide" else NEED
        self.out = False            # 我被抓了／出局了：觀戰
        self.n_tasks = 0            # 我自己拿到幾份（結算畫面用；考古題進度是全隊共用的）
        self.lock_answers = None    # 封鎖：[樓層, 回答了幾個人, 有沒有人在]
        self.char = char if char in CHARS.get(role, {}) else None
        self.skill_cd = 0.0
        self.dash = 0.0
        self.dress_run = 0.0        # 變裝達人換裝後的短暫加速
        self.lie_cd = 0.0           # 騙子學弟被動說謊的冷卻
        self.disguise = 0.0
        self.speedread = 0.0
        self.elim = False          # 書呆子的刪去法：下一題刪掉兩個錯的
        self.refunds = 0           # 書呆子學霸模式答錯退冷卻：一局用了幾次（上限 NERD_REFUNDS）
        self.frame = False         # 騙子學弟的栽贓：下一次通報報成別層
        self.car = "1F"            # 共用電梯停在幾樓（兩台同步；門口樓層燈顯示，看得出上一個人去哪）
        self.car_busy = 0.0        # 對方正在搭：幾秒後才空出來
        self.ride = None           # 我正在搭：{"t": 剩幾秒, "to": 去幾樓}
        self.picking_floor = False # 在電梯前按了 E，等按 1–6 選樓層
        self.dings = []            # [還有幾秒, 樓層]：對方搭的電梯到站時，同一層聽得到「叮」
        self.lift = None           # 工讀生的運書電梯：{"t": 還要等幾秒, "dir": "up"/"down"/None}
        self.cloak = 0.0
        self.clones = []            # 影分身：[{"n": NPC, "f": 樓層, "path": 轉折點, "t": 剩幾秒, "hear": 下一聲腳步}]
        self.puffs = []             # 冒煙特效
        self.stun = 0.0             # 抓到分身：愣住幾秒
        self.locks = {}             # 樓層 → 樓梯還鎖幾秒（糾察隊長）
        self.my_lock = None         # 糾察隊長自己：[樓層, 還鎖幾秒]
        self.relock = {}            # 抓人方：樓層 → 還要幾秒才能再鎖（封鎖時間 + RELOCK）
        self.alarm_cd = 0.0         # 室友這台：關門警鈴多久才能再響一次
        self.traps = []             # 埋伏者的感應器（兩台都有）：{"id", "f", "pos", "t" 剩幾秒, "age", "ent"}
        self.charges = TRAP_MAX_CHARGE if char == "stalker" else 0
        self.charge_t = 0.0
        self.trap_id = 0
        self.outline = 0.0          # 抓人的：室友輪廓穿牆亮幾秒
        self.trap_slow = 0.0        # 室友：踩到感應器變慢幾秒
        self.host = net.is_host
        self.outfit = random_outfit(random.Random(seed))
        self.cur_outfit = self.outfit      # 現在穿的（快速換裝時不一樣）：影分身照這套穿
        self.built = False
        self.floor = self.view = "1F"   # 我在哪層；正在看哪層（看監視器時可以不一樣）
        self.crowds = {}            # 樓層 → Crowd
        self.spots = {}             # 樓層 → 椅子
        self.roots = {}             # 樓層 → 這層道具的根節點（換樓層時整個開關）
        self.seat = None            # 我（室友）坐在哪個位子（這層 spots 的索引）
        self.npc_rows = {}          # 樓層 → 路人位置
        self.ready_me = False
        self.started = False
        self.over = False
        self.winner = None
        self.round = ROUND[mode]
        self.base_warn = HIDE_WARN_LIMIT if mode == "hide" else WARN_LIMIT
        self.warn_limit = self.base_warn          # 我自己的抓錯上限（開局時照人數補，見 go）
        self.time_left = self.round
        self.warnings = 0           # 我抓錯／盤查錯幾次
        self.alerts = []            # [還要等幾秒, 通報文字]
        self.n_skill = self.n_item = self.n_quiz_wrong = 0     # 結算畫面用
        self.again_me = None        # 再來一局：None 還沒按、"same" 同一邊、"swap" 換邊
        self.result = None          # 結算畫面（一張 PIL 畫好的圖）
        self.handed = False         # 再來一局：連線已經交回大廳
        self.hear_t = 0.0           # 方向性腳步聲：下一聲還要等多久
        self.ears = {}
        self.clone_ears = []
        try:
            import sfx
            from ursina import Audio
            paths = {k: v[0] for k, v in sfx.variants().items()}
            self.ears = {k: Audio(paths[k], autoplay=False, volume=0) for k in ("step", "page")}
            self.clone_ears = [Audio(paths["step"], autoplay=False, volume=0) for _ in range(2)]   # 分身也有腳步聲
        except Exception as e:      # 沒有音效卡也能玩
            print("腳步聲載入失敗：", e)
        self.grab_cd = 0.0
        self.send_t = self.npc_t = 0.0
        self.rng = random.Random()
        # 道具
        self.inv = [None, None]
        self.pickups = {}           # 樓層 → [dict]
        self.puddles = {}           # id → Entity
        self.books = []             # 飛行中的書
        self.boost = 0.0            # >0 加速中；<0 喘氣變慢
        self.sprint = 0.0           # 同學罩我的衝刺：>0 加速、跑步沒聲音
        self.slip = 0.0
        self.blind = 0.0
        self.pings = []             # [[樓層, 位置, 剩幾秒], ...]：多人時好幾個標記可以同時在（不會互蓋）
        self.probe_hits = []        # 這次探查收到的樓層（多個室友各回一次）
        self.fx_id = 0
        # 巡館
        self.target = None          # AI 室友：(樓層, 第幾個路人)
        self.cctv = None            # 正在看第幾支監視器
        self.cams = []              # (樓層, 位置, (pitch, yaw))
        self.desk = None
        self.toilets = {}
        self.changing = 0.0
        self.toilet_left = TOILET_USES
        self.props = []
        # 偷卷任務
        self.tasks = []
        self.done = set()
        self.doing = None           # 正在做第幾個任務
        self.do_t = 0.0
        self.lure_cd = 4.0
        self.task_bg = Entity(parent=camera.ui, model="quad", position=(0, -0.2), scale=(0.5, 0.032), z=0.4,
                              color=color.rgba32(0, 0, 0, 160), enabled=False)
        self.task_bar = Entity(parent=camera.ui, model="quad", origin=(-0.5, 0), position=(-0.245, -0.2), z=0.39,
                               scale=(0, 0.024), color=color.rgb32(255, 205, 30), enabled=False)
        self.task_text = Text(parent=camera.ui, position=(0, -0.16), origin=(0, 0), scale=1.0, color=color.white,
                              enabled=False)
        self.cover = Entity(parent=camera.ui, model="quad", scale=(4, 2), z=-1.5,
                            color=color.rgba32(8, 8, 12, 255), enabled=False)
        self.cover_text = Text(parent=camera.ui, z=-1.6, origin=(0, 0), scale=1.6, color=color.rgb32(235, 228, 210),
                               enabled=False)
        self.book_screen = Entity(parent=camera.ui, model="quad", scale=(2.2, 1.2), z=-1.2, enabled=False)
        self.brief = Entity(parent=camera.ui, model="quad", z=-1.7, enabled=False)   # 開局任務卡（新手引導）
        self.brief_t = 0.0
        self.run_tip = False      # 室友第一次跑步提示過了沒
        self.beam = None          # 出口光柱（只有室友看得到）
        self.cctv_tint = Entity(parent=camera.ui, model="quad", scale=(4, 2), z=-1.1,
                                color=color.rgba32(20, 60, 30, 90), enabled=False)
        self.cctv_text = Text(parent=camera.ui, z=-1.15, position=(-0.6, 0.44), scale=1.4,
                              color=color.rgb32(190, 255, 190), enabled=False)
        self.skill_text = Text(parent=camera.ui, position=(0.42, -0.43), origin=(0, 0), scale=0.95,
                               color=color.rgb32(255, 220, 120), enabled=False)
        self.skill_bg = Entity(parent=camera.ui, model="quad", position=(0.42, -0.43), scale=(0.34, 0.06),
                               color=color.rgba32(0, 0, 0, 150), z=0.5, enabled=False)
        self.slots = []
        for i in range(2):
            bg = Entity(parent=camera.ui, model="quad", position=(-0.12 + i * 0.24, -0.43), scale=(0.22, 0.06),
                        color=color.rgba32(0, 0, 0, 150), z=0.5, enabled=False)
            t = Text(parent=camera.ui, position=(-0.12 + i * 0.24, -0.43), origin=(0, 0), scale=0.95,
                     color=color.white, enabled=False)
            self.slots.append((bg, t))
        self.hud = game.hud
        self.hud.show(mode == "hide")

    # ---------- 小工具 ----------
    @property
    def crowd(self):
        """我正在看的那層的路人。"""
        return self.crowds[self.view]

    def world_of(self, f):
        return self.g.floor_cache[f]

    # ---------- 開局 ----------
    def build(self):
        """六層都蓋好之後：每層放路人（兩台一模一樣）、道具、對方的身體、自己的位置。"""
        g = self.g
        g.crowd.clear()
        layout = random.Random(self.seed + 3)
        mate_floor = random.Random(self.seed + 11).choice(UPPER)
        for k, f in enumerate(FLOORS):
            w = self.world_of(f)
            self.roots[f] = Entity()
            self.spots[f] = g.roommate.find_spots(w)
            crowd = Crowd(g)
            crowd.world = w
            crowd.rng = random.Random(self.seed + 100 + k)
            walkers, readers = CROWD[f]
            crowd.spawn(w, (), walkers=walkers, readers=min(readers, max(0, len(self.spots[f]) - 3)))
            self.crowds[f] = crowd
            sitting = [n for n in crowd.npcs if n.mode == "read"]
            walking = [n for n in crowd.npcs if n.mode == "walk"]
            if self.mode == "hide":
                more = max(0, self.team("roommate") - 1)
                for n in sitting[:LOOK_READERS + more * LOOK_PER_MATE[0]] + walking[:LOOK_WALKERS + more * LOOK_PER_MATE[1]]:
                    dress_outfit(n, self.outfit)
                    n.twin = True
                    n.outfit = tuple(self.outfit)
                dr = random.Random(self.seed + 51 + k)          # 兩台一樣
                rest = [n for n in crowd.npcs if not getattr(n, "twin", False) and n.who == "學生"]
                for n in dr.sample(rest, min(DRESS_EXTRA, len(rest))):
                    n.outfit = random_outfit(dr, avoid=tuple(self.outfit))
                    dress_outfit(n, n.outfit)
            elif f == mate_floor and sitting:   # 巡館：這層第一個坐著的就是 AI 室友，旁邊幾個穿得很像
                mate = sitting[0]
                dress_outfit(mate, self.outfit)
                mate.timer = None
                self.target = (f, crowd.npcs.index(mate))
                for n in sitting[1:7]:
                    o = random_outfit(layout, avoid=self.outfit)
                    j = layout.randrange(3)
                    o = tuple(self.outfit[i] if i == j else o[i] for i in range(3))
                    if o == self.outfit:
                        o = random_outfit(layout, avoid=self.outfit)
                    dress_outfit(n, o)
                    n.timer = None
            self.place_props(f, w, layout)
        if self.mode != "hide" and self.target is None:      # 抽到的那層沒有人坐著：改放在第一個有人坐的樓層
            for f in UPPER:
                sitting = [n for n in self.crowds[f].npcs if n.mode == "read"]
                if sitting:
                    dress_outfit(sitting[0], self.outfit)
                    sitting[0].timer = None
                    self.target = (f, self.crowds[f].npcs.index(sitting[0]))
                    break
        if self.mode == "hide":
            self.make_tasks()
        self.make_car_signs()
        for pr in self.peers.values():
            av_rng = self.body_rng(pr.pid)
            if pr.role == "librarian":       # 對方是館員：用館員的模型
                pr.avatar = g.librarian
                pr.avatar.shh.enabled = False
            elif pr.role == "roommate":      # 室友：長得跟那些同學一樣
                pr.avatar = NPC("學生", av_rng, g.font_path, outfit=self.outfit)
            else:
                pr.avatar = NPC("學生", av_rng, g.font_path)
            pr.avatar.root.enabled = False
            pr.avatar.net_pose = None
            if pr.role == self.role:         # 隊友頭上一個小牌子（只有自己這邊看得到）
                Text(parent=pr.avatar.root, text=f"隊友{pr.n}" if len(self.mates()) > 1 else "隊友",
                     y=2.15, origin=(0, 0), scale=8, billboard=True, color=color.rgb32(120, 230, 140))
        g.place_player()
        if self.role == "roommate":     # 室友一開始就坐在 2F–6F 某一層的空位
            f = self.start_floor()
            self.go_to(f, "up")
            where = self.start_spot(f, self.free_seats())
            if where and where[0] == "seat":
                self.sit(where[1])
            elif where:
                g.player.position = where[1] + Vec3(0, 0.1, 0)
        elif self.role == "librarian" and self.desk:
            g.player.position = g.safe_spot(cell_pos(*self.desk["cell"])) + Vec3(0, 0.1, 0)
        self.set_view(self.floor)
        if self.mode == "hide" and self.role == "catcher":
            self.inv[0] = "ask"
        elif self.mode == "hide" and self.role == "roommate":    # 使用者：室友沒有東西對標問館員 → 同學罩我
            self.inv[0] = "cover"
        self.built = True
        self.ready_me = True
        self.net.send({"t": "ready"})
        self.cover.enabled = self.cover_text.enabled = True
        self.cover_text.text = "等大家準備好……"
        self.check_go()

    def other_role(self):
        a, b = MODES[self.mode]
        return b if self.role == a else a

    # ---------- 多人：誰是誰 ----------
    def body_rng(self, pid):
        """這個玩家身體的亂數種子（每台算出來一樣：他的分身也用這個，才會一模一樣）。"""
        return random.Random(self.seed + 7 + 101 * pid)

    def underdog(self, role):
        """這一邊比對面少幾個人（1 對 3 的那一個人 → 2）；只有躲貓貓多人有。"""
        if self.mode != "hide":
            return 0
        a, b = MODES[self.mode]
        return max(0, self.team(b if role == a else a) - self.team(role))

    def limit(self, role):
        """這一邊每個人可以抓錯幾次（1 對 3 那一個人多 1 次）。"""
        return self.base_warn + max(0, self.underdog(role) - 1)

    def cd_mult(self):
        return UNDERDOG_CD.get(self.underdog(self.role), 0.75)

    def foes(self, alive=False):
        return [p for p in self.peers.values() if p.role != self.role and not p.left and not (alive and p.out)]

    def mates(self, alive=False):
        return [p for p in self.peers.values() if p.role == self.role and not p.left and not (alive and p.out)]

    def standing(self, role):
        """這一邊還有幾個人在場上（沒被抓、沒出局、沒離開）。"""
        n = sum(1 for p in self.peers.values() if p.role == role and not p.out and not p.left)
        return n + (1 if self.role == role and not self.out else 0)

    def team(self, role):
        return sum(1 for p in self.peers.values() if p.role == role) + (1 if self.role == role else 0)

    def foe_here(self):
        """在我正在看的這層、看得到的對手（抓得到、丟得中的那些人）。"""
        return [p for p in self.foes(alive=True) if p.avatar is not None and p.avatar.root.enabled]

    def prop(self, f, **kw):
        e = Entity(parent=self.roots[f], **kw)
        return e

    def place_props(self, f, w, rng):
        walls = wall_cells(w)
        wall_of = dict(walls)
        pickups = self.pickups[f] = []
        if self.mode == "hide":
            for cell in spread([c for c, _ in walls], 1, rng):        # 飲水機：每層一台
                d = wall_of[cell]
                base = cell_pos(*cell) + d * (CELL / 2 - 0.3)
                body = self.prop(f, model="cube", position=base + Vec3(0, 0.65, 0), scale=(0.45, 1.3, 0.45),
                                 color=color.rgb32(28, 28, 30))
                Entity(parent=body, model="cube", position=(0, 0.25, 0), scale=(1.02, 0.08, 1.02),
                       color=color.rgb(0.3, 1.2, 1.5))
                pickups.append(dict(kind="water", pos=cell_pos(*cell), look=base + Vec3(0, 0.9, 0), ent=None, cd=0))
            tables = sorted(w.hides, key=lambda p: (p.x, p.z))
            for p in rng.sample(tables, min(2, len(tables))):          # 腎上腺素：每層兩張桌子上
                can = self.prop(f, model="cube", scale=(0.09, 0.2, 0.09), color=color.rgb32(220, 40, 50),
                                position=p + Vec3(rng.uniform(-0.3, 0.3), 0.86, rng.uniform(-0.15, 0.15)))
                Entity(parent=can, model="cube", y=0.55, scale=(1.05, 0.1, 1.05), color=color.rgb32(240, 240, 240))
                pickups.append(dict(kind="boost", pos=p, look=can.position, ent=can, cd=0))
            for run in w.shelf_runs.values():                         # 每排書櫃都可以拿書
                for c, r in run[::2]:
                    p = cell_pos(c, r)
                    pickups.append(dict(kind="book", pos=p, look=p + Vec3(0, 1.2, 0), ent=None, cd=0, shelf=True))
            self.book_screen.texture = w.book_tex[0]
            return
        up = w.stairs.get("up") or w.stairs.get("down")
        start = to_cell(up["pos"]) if up else sorted(w.reach())[0]
        cells = [c for c, _ in walls]
        dist = lambda c: abs(c[0] - start[0]) + abs(c[1] - start[1])
        far = max(cells, key=dist)
        todo = [(far, "toilet")]
        if f == "1F":       # 監控室在 1F 樓梯口旁邊
            near = sorted(cells, key=dist)
            todo.append((next((c for c in near if dist(c) >= 3), near[0]), "desk"))
        for cell, kind in todo:
            d = wall_of[cell]
            base = cell_pos(*cell) + d * (CELL / 2 - 0.35)
            yaw = math.degrees(math.atan2(-d.x, -d.z))
            if kind == "desk":     # 監控室：桌子加四個小螢幕
                root = self.prop(f, position=base, rotation_y=yaw)
                Entity(parent=root, model="cube", y=0.38, scale=(1.4, 0.76, 0.6), color=color.rgb32(80, 70, 60))
                for i in range(4):
                    Entity(parent=root, model="cube", position=(-0.48 + i * 0.32, 1.0, 0.1), scale=(0.3, 0.22, 0.04),
                           color=color.rgb(0.25, 0.9, 0.45))
                self.desk = dict(cell=cell, look=base + Vec3(0, 1.0, 0))
            else:                  # 廁所門：灰色的門加 WC 標誌
                root = self.prop(f, position=base + d * 0.3, rotation_y=yaw)
                Entity(parent=root, model="cube", y=1.05, scale=(1.0, 2.1, 0.06), color=color.rgb32(150, 155, 160))
                Entity(parent=root, model="cube", position=(0, 1.75, -0.05), scale=(0.5, 0.25, 0.02),
                       color=color.rgb32(40, 90, 170))
                Text(parent=root, text="WC 廁所", position=(0, 1.75, -0.07), origin=(0, 0), scale=6,
                     color=color.white, billboard=False)
                self.toilets[f] = dict(cell=cell, look=base + Vec3(0, 1.2, 0))
        # 監視器：每層兩支，裝在靠牆的天花板角落，朝整層的中心往下看
        mid = sum((cell_pos(*c) for c in w.reach()), Vec3(0, 0, 0)) / max(1, len(w.reach()))
        for c in spread(cells, 2, random.Random(self.seed + 5 + FLOORS.index(f))):
            pos = cell_pos(*c) + wall_of[c] * 0.6 + Vec3(0, 3.2, 0)
            d = Vec3(mid.x - pos.x, 0, mid.z - pos.z)
            yaw = math.degrees(math.atan2(d.x, d.z))
            pitch = max(12.0, min(30.0, math.degrees(math.atan2(3.2, max(1.0, d.length() * 0.5)))))
            self.cams.append((f, pos, (pitch, yaw)))

    # ---------- 共用電梯（使用者：大家都能搭，但門口看得到上一個人去哪層） ----------
    def car_door(self, f):
        """那層電梯門前站的位置、門的中間（看的地方）；沒有電梯回傳 None。（每層算一次就記住：以前每幀重算，很吃 CPU）"""
        cache = self.__dict__.setdefault("_car_doors", {})
        if f not in cache:
            cache[f] = self._car_door(f)
        return cache[f]

    def _car_door(self, f):
        w = self.world_of(f)
        cells = w.spec.get("lift_doors")
        if not cells:
            return None
        (c0, r0), (c1, r1) = cells[0], cells[-1]
        mid = (cell_pos(c0, r0) + cell_pos(c1, r1)) / 2
        face = mid + Vec3(0, 0, -(CELL / 2 + 0.02) + BUMP)
        stand = min(w.reach(), key=lambda k: (cell_pos(*k) - (mid + Vec3(0, 0, -CELL))).length())
        return cell_pos(*stand), face

    def car_sign_tex(self, f):
        from PIL import Image, ImageDraw
        import textures as tx
        key = ("car", f)
        if key not in self.__dict__.setdefault("_tex", {}):
            img = Image.new("RGB", (256, 128), (12, 12, 14))
            d = ImageDraw.Draw(img)
            font = tx._font(self.g.font_path, 84)
            d.text(((256 - d.textlength(f, font=font)) / 2, 12), f, font=font, fill=(255, 70, 50))
            from ursina import Texture
            self._tex[key] = Texture(img, filtering="bilinear")
        return self._tex[key]

    def make_car_signs(self):
        self.car_signs = {}
        for f in FLOORS:
            door = self.car_door(f)
            if not door:
                continue
            self.car_signs[f] = Entity(parent=self.roots[f], model="quad", position=door[1] + Vec3(0, 2.62, -0.05),
                                       scale=(0.6, 0.3), texture=self.car_sign_tex(self.car), unlit=True)

    def set_car(self, f):
        self.car = f
        for e in getattr(self, "car_signs", {}).values():
            e.texture = self.car_sign_tex(f)

    def car_time(self, here, to):
        i = FLOORS.index
        return CAR_DOORS + CAR_PER_FLOOR * (abs(i(self.car) - i(here)) + abs(i(to) - i(here)))

    def open_car(self):
        if self.car_busy > 0:
            self.g.show_hint("電梯使用中，等一下再按。", 2, level="info")
            return
        if self.locks.get(self.floor, 0) > 0:
            self.g.show_hint("這層被糾察隊長封鎖了，電梯也停了。警鈴響了……", 2, level="danger")
            self.lock_alarm()
            return
        self.picking_floor = True
        self.g.show_hint(f"電梯停在 {self.car}。按 1–6 選要去幾樓（Esc 不搭）。每層 1 秒，加開關門 2 秒。", 4, level="info")

    def add_trap(self, tid, f, x, z):
        """兩台都放一個感應器：前 2 秒看得到（紅燈閃），之後隱形；抓人的自己一直看得到淡淡的圈。"""
        while len(self.traps) >= TRAP_MAX_ON:
            self.remove_trap(self.traps[0]["id"])
        pos = Vec3(x, 0, z)
        ent = Entity(position=pos + Vec3(0, 0.04, 0))
        Entity(parent=ent, model="cube", scale=(0.18, 0.08, 0.18), y=0.04, color=color.rgb32(40, 40, 45))
        Entity(parent=ent, model="sphere", scale=0.07, y=0.1, color=color.rgb32(255, 40, 40))
        ring = Entity(parent=ent, model="circle", rotation_x=90, scale=TRAP_RADIUS * 2,
                      color=color.rgba32(255, 80, 60, 40), enabled=self.role == "catcher")
        ent.ring = ring
        ent.enabled = f == self.view
        self.traps.append({"id": tid, "f": f, "pos": pos, "t": TRAP_TIME, "age": 0.0, "ent": ent})

    def remove_trap(self, tid):
        for tr in list(self.traps):
            if tr["id"] == tid:
                fastops.bulk_destroy(fastops._descendants(tr["ent"]) + [tr["ent"]])
                self.traps.remove(tr)

    def update_traps(self, dt):
        if self.char == "stalker" and self.charges < TRAP_MAX_CHARGE:
            self.charge_t += dt / self.cd_mult()      # 少人那邊感應器也回得快
            if self.charge_t >= TRAP_RECHARGE:
                self.charge_t = 0.0
                self.charges += 1
        self.outline = max(0.0, self.outline - dt)
        self.trap_slow = max(0.0, self.trap_slow - dt)
        for pr in self.foes():
            pr.outline = max(0.0, pr.outline - dt)
            av = pr.avatar
            if av is None or self.role != "catcher":
                continue
            lit = pr.outline > 0 and not pr.out
            if getattr(av, "lit", False) != lit:      # 輪廓穿牆亮：一圈黃色光暈，不吃深度（隔著牆也看得到）
                av.lit = lit
                halo = getattr(av, "halo", None)
                if halo is None:
                    halo = Entity(parent=av.root, model="sphere", y=0.9, scale=(0.75, 2.0, 0.75),
                                  color=color.rgba32(255, 215, 60, 110), always_on_top=True, unlit=True)
                    av.halo = halo
                halo.enabled = lit
        p = self.g.player.position
        for tr in list(self.traps):
            tr["t"] -= dt
            tr["age"] += dt
            ent = tr["ent"]
            ent.enabled = tr["f"] == self.view
            seen = self.role == "catcher" or tr["age"] < TRAP_HIDE
            for c in ent.children:
                if c is not ent.ring:
                    c.enabled = seen and (tr["age"] > TRAP_HIDE or int(tr["age"] * 4) % 2 == 0 or self.role == "catcher")
            if tr["t"] <= 0:
                self.remove_trap(tr["id"])
                continue
            if self.role != "roommate" or tr["age"] < TRAP_HIDE or self.over or self.out:
                continue
            # 室友這台判定：自己（隱身中只給通報）、或自己的影分身（只給通報）
            who = None
            if tr["f"] == self.floor and not self.in_car() and (Vec3(tr["pos"].x - p.x, 0, tr["pos"].z - p.z)).length() < TRAP_RADIUS:
                who = ("me", p) if self.cloak <= 0 else ("weak", p)
            else:
                for c in self.clones:
                    if c.get("owner") != self.me:
                        continue
                    cp = c["n"].root.position
                    if c["f"] == tr["f"] and (Vec3(tr["pos"].x - cp.x, 0, tr["pos"].z - cp.z)).length() < TRAP_RADIUS:
                        who = ("weak", cp)
                        break
            if who:
                kind, at = who
                self.remove_trap(tr["id"])
                self.net.send({"t": "tripped", "id": tr["id"], "f": tr["f"], "x": round(at.x, 1), "z": round(at.z, 1),
                               "full": kind == "me"})
                if kind == "me":
                    self.trap_slow = TRAP_SLOW_TIME
                    self.g.play("shh")
                    self.g.show_hint("嗶——踩到感應器了！腳步一軟（變慢 2.5 秒），抓人的看得到你的輪廓！", 3, level="danger")

    def lock_alarm(self):
        """室友在被封鎖的樓層去按樓梯或電梯：抓人的收到警鈴（只說哪層，不標位置）。"""
        if self.role == "roommate" and self.alarm_cd <= 0 and not self.out:
            self.alarm_cd = 5.0
            self.net.send({"t": "lock_alarm", "f": self.floor})

    def in_car(self):
        """已經進電梯（對方看不到、抓不到）；等電梯來的那段還站在門口，不算。"""
        r = self.ride
        return r is not None and r["t"] <= r["full"] - r.get("wait", 0)

    def cancel_ride(self, why):
        """還在門口等電梯時取消（電梯照樣開過來，樓層燈不變）。"""
        if self.ride is not None and not self.in_car():
            self.ride = None
            self.g.show_hint(why, 2, level="info")

    def near_car(self):
        door = self.car_door(self.floor)
        p = self.g.player.position
        return door is not None and (Vec3(p.x, 0, p.z) - Vec3(door[0].x, 0, door[0].z)).length() < 3

    def call_car(self, to):
        self.picking_floor = False
        if self.car_busy > 0:
            self.g.show_hint("電梯被別人搭走了，等一下再按。", 2, level="info")
            return
        if not self.near_car():
            return
        if to == self.floor:
            self.g.show_hint("你已經在這層了。", 1.5, level="minor")
            return
        if self.locks.get(to, 0) > 0:
            self.g.show_hint(f"{to} 被糾察隊長封鎖了，電梯不停那層。", 2, level="info")
            return
        secs = self.car_time(self.floor, to)
        # 使用者（12/3）：等電梯來的時候還站在門口（看得到、抓得到），開門進去之後才消失
        wait = CAR_PER_FLOOR * abs(FLOORS.index(self.car) - FLOORS.index(self.floor)) + CAR_DOORS / 2
        self.ride = {"t": secs, "to": to, "full": secs, "wait": wait}
        self.net.send({"t": "car", "to": to, "s": round(secs, 1)})
        self.set_car(to)
        self.g.play("page")

    def update_car(self, dt):
        self.car_busy = max(0.0, self.car_busy - dt)
        if self.picking_floor and (self.car_busy > 0 or not self.near_car()):
            self.picking_floor = False           # 走開了、或電梯被對方搭走了：取消選樓層
        for d in list(self.dings):
            d[0] -= dt
            if d[0] <= 0:
                self.dings.remove(d)
                if d[1] == self.floor:
                    self.g.play("chime", volume=0.5)
        r = self.ride
        if r is None:
            return
        r["t"] -= dt
        if r["t"] > 0:
            return
        self.ride = None
        g = self.g
        came = "up" if FLOORS.index(r["to"]) > FLOORS.index(self.floor) else "down"
        g.flash.color = color.rgba32(0, 0, 0, 255)
        self.go_to(r["to"], came)
        door = self.car_door(r["to"])
        if door:
            g.player.position = door[0] + Vec3(0, 0.1, 0)
            g.player.rotation_y = 180
        g.flash_fade()
        g.play("chime", volume=0.5)
        g.show_hint(f"叮！電梯到 {self.floor} 了。", 2, level="minor")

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
            self.g.show_hint(f"糾察隊長在這層巡邏，現在翻考古題太明顯了。（還有 {int(left) + 1} 秒）", 2, level="danger")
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
            self.g.show_hint(f"這格沒有……（還有 {left} 格沒翻）", 2, level="info")
            return
        # 使用者：A+C → 找到考古題之後還要答對上面的一題；答錯就看不懂，塞回去後換到別格
        self.g.play("page")
        self.g.dialog.talk([("旁白", f"找到{t['label']}了！上面寫著一題：")],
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
            q = q + "（學霸模式：剩兩個選項）"
        return q, opts, right

    def wrong_answer(self, k, j):
        self.n_quiz_wrong += 1
        if self.char == "nerd" and not self.over:     # 書呆子被動：答錯不用重翻，馬上換一題
            t = self.tasks[k]
            self.g.play("shh")
            line = "答錯了……不過你翻到下一頁，還有一題："
            if getattr(self, "elim_q", False) and self.refunds < NERD_REFUNDS:   # 使用者 12/9：用了學霸模式還答錯 → 冷卻退回（一局最多 2 次）
                self.elim_q = False
                self.refunds += 1
                self.skill_cd = 0.0
                line = f"答錯了……學霸模式的冷卻退回了（退還 {self.refunds}/{NERD_REFUNDS}，下一份可以馬上再用）。翻到下一頁，還有一題："
            self.g.dialog.talk([("旁白", line)],
                               quiz=self.quiz_for(t["floor"]), title=f"{t['floor']} {t['label']}",
                               on_right=lambda: self.complete_task(k), on_wrong=lambda: self.wrong_answer(k, j))
            return
        if not self.over:      # 使用者 12/16：答錯要有代價 → 抓人的馬上知道哪層有人翻錯（書呆子例外）
            self.net.send({"t": "misread", "f": self.tasks[k]["floor"]})
        self.tasks[k]["searched"].discard(j)     # 站點版：答錯就要重翻一次（再花 4 秒）
        self.g.play("shh")
        self.g.show_hint("答錯了……書櫃被你翻得亂七八糟，抓人的知道這層有人了！再按 E 翻一次（4 秒），換一題。", 3, level="danger")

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
            self.g.show_hint(f"答對了！考古題都到手了，快去 {self.exit_floor()} 的出口溜出去！抓人的知道出口在幾樓，但不知道在哪裡。", 4,
                             level="good")
        else:
            if "as" in msg:
                self.g.show_hint(f"答對了，{t['label']}到手！（{n}/{self.need}）栽贓成功：抓人的會看到 {t['floor']} 和 "
                                 f"{self.tasks[msg['as']]['floor']} 兩個樓層，猜不出是哪一層。", 4, level="good")
            else:
                self.g.show_hint(f"答對了，{t['label']}到手！（{n}/{self.need}）抓人的會知道這層有人在偷卷，快離開。", 3, level="good")

    def escape(self):
        self.finish("roommate", f"室友抱著考古題從 {self.exit_floor()} 的出口溜出去了，偷卷成功！")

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

    def lure_npcs(self, dt):
        """開房間那台：路人偶爾走去任務點前面站一下，室友在那邊做任務才不會太明顯。"""
        floors = self.watched()
        for t in self.tasks:
            if t["floor"] not in floors:
                continue
            for n in self.crowds[t["floor"]].npcs:
                n.task_t = getattr(n, "task_t", 0.0) - dt
                if n.mode != "walk" or n.task_t > 0:
                    continue
                for stand, look in t["spots"]:        # 路人走到那排書櫃前也會停下來翻一翻
                    if (n.root.position - stand).length() < 0.7:
                        n.pause = self.rng.uniform(3, 8)
                        n.task_t = 30
                        n.root.look_at_2d(Vec3(look.x, 0, look.z), "y")
                        break
        self.lure_cd -= dt
        if self.lure_cd > 0:
            return
        self.lure_cd = self.rng.uniform(6, 12)
        here = [t for t in self.tasks if t["floor"] in floors]
        if not here:
            return
        t = self.rng.choice(here)
        crowd = self.crowds[t["floor"]]
        walkers = [n for n in crowd.npcs if n.mode == "walk" and n.pause <= 0 and n.exit is None]
        if walkers:
            n = min(walkers, key=lambda n: (n.root.position - t["pos"]).length() + self.rng.uniform(0, 12))
            path = path_to(crowd.world.reach(), n.root.position, t["pos"])
            if path:
                n.goal, n.path = t["pos"], path

    # ---------- 路人換樓層 ----------
    # 使用者（12/6）：路人要會走樓梯、搭電梯，但每層人數要平均 → 一次配一對：A 層一個人走去樓梯（或電梯），
    # 同時 B 層一個人也走去，兩個都進去之後交換樓層。每層人數永遠不變，跟室友穿一樣的人只跟一樣的人換。
    # 電梯門上的樓層燈不跟著路人動（那是給玩家看的線索）。
    def npc_exit_spot(self, f, via):
        w = self.world_of(f)
        if via == "lift":
            door = self.car_door(f)
            if door:
                return door[0]
        pts = [st["pos"] for st in w.stairs.values()] if w.stairs else []
        if not pts:
            return None
        p = self.rng.choice(pts)
        return cell_pos(*min(w.reach(), key=lambda k: (cell_pos(*k) - p).length()))

    def npc_trips(self, dt):
        if not self.started or self.over:
            return
        active = self.watched()
        trip = getattr(self, "trip", None)
        if trip is None:
            self.trip_cd = getattr(self, "trip_cd", self.rng.uniform(8, 20)) - dt
            if self.trip_cd > 0:
                return
            self.trip_cd = self.rng.uniform(12, 30)
            fa, fb = self.rng.sample(FLOORS, 2)
            via = "lift" if self.car_door(fa) and self.car_door(fb) and self.rng.random() < 0.4 else "stairs"
            ok = lambda n, f: (n.mode == "walk" and n.seat is None and n.exit is None and not n.away
                               and (f, self.crowds[f].npcs.index(n)) != self.target)
            pa = [n for n in self.crowds[fa].npcs if ok(n, fa)]
            if not pa:
                return
            a = self.rng.choice(pa)
            pb = [n for n in self.crowds[fb].npcs if ok(n, fb) and n.twin == a.twin]
            if not pb:
                return
            b = self.rng.choice(pb)
            ea, eb = self.npc_exit_spot(fa, via), self.npc_exit_spot(fb, via)
            if ea is None or eb is None:
                return
            for n, f, e in ((a, fa, ea), (b, fb, eb)):
                n.exit, n.at_exit, n.goal = e, False, e
                n.path = n.route(self.crowds[f].world.reach(), e) or [e]
                n.pause = 0
            self.trip = trip = dict(a=(fa, a, ea), b=(fb, b, eb), via=via, t=60.0, wait={})
        trip["t"] -= dt
        done = 0
        for key in ("a", "b"):
            f, n, e = trip[key]
            if n.away:
                done += 1
                continue
            if f not in active:                 # 沒人在看那層：直接當作走到了
                n.at_exit = True
            if n.at_exit:
                if trip["via"] == "lift" and f in active:      # 在電梯門口站著等一下才進去
                    w = trip["wait"].setdefault(key, self.rng.uniform(1.5, 4.5))
                    trip["wait"][key] = w - dt
                    if w > 0:
                        continue
                n.away = True
                n.root.enabled = False
                done += 1
        if done == 2:
            (fa, a, ea), (fb, b, eb) = trip["a"], trip["b"]
            ia, ib = self.crowds[fa].npcs.index(a), self.crowds[fb].npcs.index(b)
            self.swap_npcs(fa, ia, fb, ib, ea, eb)
            self.net.send({"t": "npcswap", "fa": fa, "ia": ia, "fb": fb, "ib": ib,
                           "ea": [round(ea.x, 2), round(ea.z, 2)], "eb": [round(eb.x, 2), round(eb.z, 2)]})
            self.trip = None
        elif trip["t"] <= 0:                    # 卡住走不到：取消，大家照常走
            for key in ("a", "b"):
                f, n, e = trip[key]
                n.exit, n.at_exit, n.goal, n.path = None, False, None, []
                n.away = False
                n.root.enabled = f == self.view
            self.trip = None

    def swap_npcs(self, fa, ia, fb, ib, ea=None, eb=None):
        """A 層第 ia 個和 B 層第 ib 個交換樓層（兩台做一樣的事，路人編號才對得上）。"""
        la, lb = self.crowds[fa].npcs, self.crowds[fb].npcs
        a, b = la[ia], lb[ib]
        la[ia], lb[ib] = b, a
        ea = ea or Vec3(a.root.x, 0, a.root.z)
        eb = eb or Vec3(b.root.x, 0, b.root.z)
        for n, f, at in ((a, fb, eb), (b, fa, ea)):      # 從另一層的樓梯口／電梯門口走出來
            n.root.position = Vec3(at.x, 0, at.z)
            n.exit, n.at_exit, n.away = None, False, False
            n.goal, n.path, n.trips = None, [], n.rng.randint(1, 3)
            n.pause = n.rng.uniform(0.3, 1.5)
            n.root.enabled = f == self.view
            n.stand()

    def watched(self):
        """有人正在看的樓層（開房間那台只算這幾層的路人）。"""
        out = {self.view}
        for pr in self.peers.values():
            if pr.s and not pr.left:
                out.add(pr.s.get("v", "1F"))
        return out

    def check_go(self):
        live = [p for p in self.peers.values() if not p.left]
        if self.host and self.ready_me and all(p.ready for p in live) and not self.started:
            self.net.send({"t": "go"})
            self.go()

    def go(self):
        self.started = True
        self.warn_limit = self.limit(self.role)
        msg = {"roommate": f"你在 {self.floor}。先找張椅子坐下，裝成在讀書的樣子。",
               "catcher": "閉眼 10 秒，室友正在躲……" if self.mode == "hide" else "室友在 2F–6F 某一層。裝成普通同學，去認出他！",
               "librarian": "開館了。注意哪個同學怪怪的；監控室就在你旁邊。"}[self.role]
        if self.char:
            name, skill, desc, _ = CHARS[self.role][self.char]
            msg += f"\n你是{name}：按 Q {skill}。"
            names = [CHARS[p.role][p.char][0] for p in self.foes() if p.char in CHARS.get(p.role, {})]
            if names:
                msg += f"\n對手是{'、'.join(names)}！"
        if len(self.roster) > 2:
            nr, nc = self.team("roommate"), self.team("catcher")
            msg += (f"\n{nc} 鬼對 {nr} 室友：考古題全隊共用 {self.need} 份，任何一個室友溜出去就贏；"
                    f"{'抓光所有室友' if nr > 1 else '抓到室友'}鬼才贏。被抓的人改當觀戰。")
            k = self.underdog(self.role)
            if k and self.cd_mult() < 1:     # 1v2 不補（使用者 12/16），只有 1v3 有
                msg += f"\n你們人比較少：每人可以抓錯 {self.warn_limit} 次，技能冷卻只要 {int(self.cd_mult() * 100)}%。"
        if self.mode == "hide":
            self.show_brief()            # 任務卡已經寫了這些，不用再跳一大段提示
            self.g.show_hint("開始！", 2, level="info")
        else:
            self.g.show_hint("開始！" + msg, 5, level="info")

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
            lines.append(f"你的技能：{TAGS.get(self.char, skill)}。")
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

    # ---------- 換樓層 ----------
    def set_view(self, f):
        """畫面上顯示哪一層：那層的地圖、路人、道具打開，其他層的關掉。"""
        if self.g.world is not self.world_of(f):
            self.g.load_floor(f, came="up")
        self.view = f
        for k, crowd in self.crowds.items():
            for n in crowd.npcs:
                n.root.enabled = k == f and not n.away
        for k, root in self.roots.items():
            root.enabled = k == f
        for e in self.puddles.values():
            e.enabled = e.floor == f
        for b in self.books:
            b.enabled = b.floor == f

    def go_to(self, f, came):
        """真的走到另一層（從樓梯口出來）。"""
        g = self.g
        g.load_floor(f, came=came)
        self.floor = f
        self.set_view(f)
        g.place_player()

    def take_stairs(self, direction):
        g = self.g
        stair = g.world.stairs[direction]
        if self.locks.get(self.floor, 0) > 0:
            g.show_hint(f"樓梯門被糾察隊長鎖住了！警鈴響了……（還有 {int(self.locks[self.floor]) + 1} 秒）", 2, level="danger")
            self.lock_alarm()
            return
        blocked = BLOCKED.get((self.floor, direction))
        if blocked or not stair.get("target"):
            g.show_hint(blocked or "這裡沒有路了。", 2, level="minor")
            return
        g.play("step")
        g.flash.color = color.rgba32(0, 0, 0, 255)
        self.go_to(stair["target"], direction)
        g.flash_fade()
        g.show_hint(f"{self.floor}", 1.5, level="minor")

    # ---------- 座位 ----------
    # 使用者（12/16）：室友不能出生在同一個地方；樓層越高（離出口越遠）坐得離那層考古題越近，越低越遠
    # 使用者 12/17：「沒有越高樓層離考古題越近」→ 以前照每層空位的「遠近排名」挑，各層座位分布差很多
    # （3F 最近的位子也要走 70 公尺，2F 最遠才 44），結果 2F 反而比 6F 近。改成照實際走路距離挑：
    START_WALK = {"2F": 60.0, "3F": 48.0, "4F": 36.0, "5F": 24.0, "6F": 14.0}   # 開局離這層考古題大約走幾公尺
    START_SEAT_SLACK = 8.0      # 有位子在目標 ±8 公尺內就坐著開局，不然站在那個距離的走道上

    def start_floor(self):
        """每個室友分到不同樓層：兩台用同一個種子洗牌，照編號順序拿（不用另外同步）。"""
        floors = [f for f in UPPER if self.spots[f]] or list(UPPER)
        random.Random(self.seed + 41).shuffle(floors)
        mates = sorted(pid for pid, rl in self.roster.items() if rl == "roommate")
        return floors[mates.index(self.me) % len(floors)] if self.me in mates else floors[0]

    def walk_map(self, f, pos):
        """這層每個走得到的格子，從 pos 走過去要幾公尺（照格子走，不穿牆）。"""
        from collections import deque
        reach = self.world_of(f).reach()
        start = min(reach, key=lambda k: (cell_pos(*k) - pos).length())
        dist = {start: 0.0}
        q = deque([start])
        while q:
            c = q.popleft()
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + dc, c[1] + dr)
                if n in reach and n not in dist:
                    dist[n] = dist[c] + CELL
                    q.append(n)
        return dist

    def start_spot(self, f, free):
        """開局在哪：("seat", 位子編號) 或 ("stand", 位置)。越高樓層離考古題越近（照走路距離）。"""
        task = next((t for t in self.tasks if t["floor"] == f), None)
        if task is None:
            return ("seat", random.choice(free)) if free else None
        dist = self.walk_map(f, task["pos"])
        want = self.START_WALK.get(f, 36.0) + random.uniform(-4, 4)

        def walk(p):
            c = (round(p.x / CELL), round(-p.z / CELL))
            near = [dist[k] for k in ((c[0] + a, c[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)) if k in dist]
            return min(near) if near else 999.0

        seats = [i for i in free if abs(walk(self.spots[f][i][0]) - want) <= self.START_SEAT_SLACK]
        if seats:
            return "seat", min(seats, key=lambda i: abs(walk(self.spots[f][i][0]) - want))
        cells = sorted(dist, key=lambda k: abs(dist[k] - want))[:6]
        return "stand", self.g.safe_spot(cell_pos(*random.choice(cells)))

    def free_seats(self):
        """空位子（每 0.25 秒算一次就好：按 E 的提示每幀都會問，以前每幀把每張椅子對每個路人比一遍）。"""
        c = getattr(self, "_seat_cache", None)
        now = _clock.monotonic()
        if c and c[0] == self.floor and now - c[1] < 0.25:
            return c[2]
        out = self._free_seats()
        self._seat_cache = (self.floor, now, out)
        return out

    def _free_seats(self):
        npcs = [n.root.position for n in self.crowds[self.floor].npcs]
        npcs += [n.seat[0] for n in self.crowds[self.floor].npcs if n.mode == "to_seat" and n.seat]   # 路人要去坐的位子
        taken = {p.seat[1] for p in self.peers.values() if p.seat and p.seat[0] == self.floor}
        out = []
        for i, s in enumerate(self.spots[self.floor]):
            if i in taken:
                continue
            if all((s[0] - p).length() > 0.6 for p in npcs):
                out.append(i)
        return out

    def take_seat(self, seat, taken):
        """開房間那台的路人要知道哪個位子被真人坐走了，才不會坐到他身上。seat = (樓層, 索引)。"""
        if not self.host or seat is None:
            return
        f, i = seat
        if f not in self.crowds or not 0 <= i < len(self.spots[f]):
            return
        crowd, spot = self.crowds[f], self.spots[f][i]
        if taken:
            crowd.free = [s for s in crowd.free if (s[0] - spot[0]).length() > 0.5]
            for n in crowd.npcs:          # 已經在走過去的路人換別的地方走，不然會坐到真人身上
                if n.mode == "to_seat" and n.seat and (n.seat[0] - spot[0]).length() < 0.5:
                    n.seat, n.mode, n.goal, n.path = None, "walk", None, []
        elif all((s[0] - spot[0]).length() > 0.5 for s in crowd.free):
            crowd.free.append(spot)

    def sit(self, i):
        p = self.g.player
        spot = self.spots[self.floor][i]
        self.seat = i
        self._seat_cache = None
        p.rotation_y = spot[2]
        p.position = Vec3(spot[0].x, 0.1, spot[0].z) - p.forward * 0.15
        p.camera_pivot.rotation_x = 20
        self.take_seat((self.floor, i), True)

    def stand_up(self):
        if self.seat is None:
            return
        spot = self.spots[self.floor][self.seat]
        self.take_seat((self.floor, self.seat), False)
        self.seat = None
        self._seat_cache = None
        self.g.player.position = self.g.safe_spot(cell_pos(*spot[1])) + Vec3(0, 0.1, 0)

    # ---------- 按 E ----------
    def targets(self):
        out = []
        g = self.g
        if self.over or not self.started or self.changing > 0 or self.slip > 0 or g.dialog.active:
            return out
        if self.cctv is not None:
            return out
        if self.out:              # 觀戰中：只能走樓梯換樓層看
            for direction, stair in g.world.stairs.items():
                out.append((stair["door"].position, stair["pos"], "上樓" if direction == "up" else "下樓",
                            lambda d=direction: self.take_stairs(d)))
            return out
        if self.role == "catcher" and self.mode == "hide" and self.time_left > self.round - HEADSTART:
            return out
        foes = self.foe_here()
        npcs = self.crowds[self.floor].npcs
        if self.role == "catcher":
            for i, n in enumerate(npcs):
                if n.root.enabled:          # 進樓梯間／電梯的路人抓不到
                    out.append((n.position + Vec3(0, 1.0, 0), n.position, "抓住他！", lambda i=i: self.grab(i)))
            if self.mode == "hide":
                for pr in foes:
                    a = pr.avatar.root.position
                    out.append((a + Vec3(0, 1.0, 0), a, "抓住他！", lambda pid=pr.pid: self.grab(None, pid)))
            for c in self.clones:
                if c["f"] == self.floor:
                    cp = c["n"].root.position
                    out.append((cp + Vec3(0, 1.0, 0), Vec3(cp), "抓住他！", lambda o=c.get("owner"): self.grab_clone(o)))
            t = self.toilets.get(self.floor)
            if t and self.toilet_left > 0:
                out.append((t["look"], cell_pos(*t["cell"]), f"進廁所換衣服（剩 {self.toilet_left} 次）", self.enter_toilet))
        elif self.role == "librarian":
            for i, n in enumerate(npcs):
                if n.root.enabled:
                    out.append((n.position + Vec3(0, 1.2, 0), n.position, "盤查這位同學", lambda i=i: self.check(i)))
            for pr in foes:
                a = pr.avatar.root.position
                out.append((a + Vec3(0, 1.2, 0), a, "盤查這位同學", lambda: self.check(None)))
            if self.desk and self.floor == "1F":
                out.append((self.desk["look"], cell_pos(*self.desk["cell"]), "看全館監視器", self.open_cctv))
        door = self.car_door(self.floor) if self.ride is None and self.seat is None else None
        if door and self.doing is None:
            out.append((door[1] + Vec3(0, 1.2, 0), door[0], f"搭電梯（現在停在 {self.car}）", self.open_car))
        if self.role == "roommate" and self.seat is not None:
            p = g.player.position
            out.append((p + g.player.forward, p, "站起來", self.stand_up))
            return out
        if self.doing is not None:
            p = g.player.position
            return [(p + g.player.forward, p, "先不偷卷了", self.stop_task)]
        if self.role == "roommate":
            task_looks = []
            for k, t in enumerate(self.tasks):
                if t["floor"] == self.floor and k not in self.done:
                    for j, (stand, look) in enumerate(t["spots"]):
                        if j not in t["searched"]:
                            task_looks.append(look)
                            sec = f"{self.task_need():g} 秒"
                            label = f"翻桌上的考古題（{sec}）" if self.floor == "1F" else f"翻書櫃找考古題（{sec}）"
                            out.append((look, stand, label, lambda k=k, j=j: self.start_task(k, j)))
            if len(self.done) >= self.need and self.floor == self.exit_floor():
                p = cell_pos(*self.exit_spot())
                out.append((p + Vec3(0, 1.0, 0), p, "從出口溜出去！", self.escape))
            for i in self.free_seats():
                s = self.spots[self.floor][i]
                # 使用者：1F 考古題在閱覽桌上，旁邊的「坐下」會搶走 E → 站點那張桌子旁的位子先不給坐
                if any((Vec3(s[0].x, 0, s[0].z) - Vec3(lk.x, 0, lk.z)).length() < 2.2 for lk in task_looks):
                    continue
                out.append((s[0] + Vec3(0, 0.8, 0), cell_pos(*s[1]), "坐下來假裝讀書", lambda i=i: self.sit(i)))
        if None in self.inv:
            for k, pk in enumerate(self.pickups.get(self.floor, [])):
                if pk["cd"] > 0:
                    continue
                label = {"water": "在飲水機裝一瓶水", "boost": "拿起腎上腺素", "book": "從書櫃拿一本書"}[pk["kind"]]
                out.append((pk["look"], pk["pos"], label, lambda k=k: self.pick(k)))
        for direction, stair in g.world.stairs.items():
            out.append((stair["door"].position, stair["pos"], "上樓" if direction == "up" else "下樓",
                        lambda d=direction: self.take_stairs(d)))
        return out

    def grab(self, i, pid=None):
        """抓人的按 E：i 是這層路人的編號，None 是玩家（躲貓貓的室友，pid 是他的編號）。"""
        g = self.g
        if self.grab_cd > 0 or self.over or self.out:
            return
        self.grab_cd = 1.2
        if self.mode == "patrol" and i is not None and (self.floor, i) == self.target:
            g.play("punch")
            self.finish("catcher", "抓到了！就是他，在偷卷！")
            return
        if i is None:
            # 使用者 12/18：影分身換位傳走了還被算抓到 → 鬼這台看到的位置可能是舊的，
            # 改成送「我在這裡抓你」給被抓的那台，由他用自己真正的位置判定（grab_try → caught / grab_miss）
            g.play("punch")
            p = g.player.position
            self.net.send({"t": "grab_try", "to": pid, "f": self.floor, "x": round(p.x, 2), "z": round(p.z, 2)})
            return
        self.warnings += 1
        self.grab_cd = WRONG_CD
        g.play("shh")
        pos = self.crowds[self.floor].npcs[i].root.position
        self.net.send({"t": "warn", "n": self.warnings, "f": self.floor, "x": round(pos.x, 1), "z": round(pos.z, 1)})
        if self.warnings >= self.warn_limit:
            self.out = True
            self.after_out()
            if not self.over:
                self.become_spectator(f"抓錯 {self.warn_limit} 次，被請出圖書館了。你出局了，改當觀戰：可以自由走動、走樓梯，"
                                      "隊友抓光室友你們就贏。")
            return
        left = self.warn_limit - self.warnings
        g.show_hint(f"抓錯人了！同學拉著你理論了 5 秒……（抓錯 {self.warnings}/{self.warn_limit}）" +
                    (f"\n小心！再抓錯 {left} 次你就輸了！" if left == 1 else ""), 4 if left == 1 else 3, level="danger")

    def after_out(self):
        """有人被抓／出局之後：看哪一邊全滅了就結束。"""
        if self.over or self.mode != "hide":
            if self.mode != "hide" and self.out:
                self.finish(self.other_role(), f"{'抓錯' if self.role == 'catcher' else '盤查錯'} {self.warn_limit} 次，"
                            + ("被請出圖書館了。" if self.role == "catcher" else "被投訴了。抓人的贏！"))
            return
        nr, nc = self.standing("roommate"), self.standing("catcher")
        if nr == 0:
            many = self.team("roommate") > 1
            self.finish("catcher", "室友全部被抓到了！偷卷聯盟解散。" if many else "抓到了！就是他，在偷卷！")
        elif nc == 0:
            many = self.team("catcher") > 1
            self.finish("roommate", f"抓人的{'全部' if many else ''}抓錯 {self.limit('catcher')} 次，被請出圖書館了。室友贏！")

    def become_spectator(self, why):
        """被抓了／出局了：不能再碰任何東西，別人看不到你，可以自由走動（也能走樓梯）看隊友。"""
        g = self.g
        self.out = True
        self.doing = None
        self.lift = None
        self.ride = None
        self.picking_floor = False
        g.dialog.reset()
        if self.seat is not None:
            self.stand_up()
        if any(c.get("owner") == self.me for c in self.clones):
            self.clear_clones(self.me)
            self.net.send({"t": "clones_gone", "owner": self.me})
        g.show_hint(why, 5, level="danger")

    def grab_clone(self, owner=None):
        """抓到影分身：不算抓錯，愣住一下，那個人的分身全部散掉（每台一起）。"""
        g = self.g
        if self.grab_cd > 0 or self.over:
            return
        self.grab_cd = CLONE_STUN
        self.stun = CLONE_STUN
        for c in self.clones:
            if c.get("owner") == owner:
                self.puff(c["f"], c["n"].root.position)
        self.clear_clones(owner)
        self.net.send({"t": "clones_gone", "owner": owner})
        g.play("shh")
        g.show_hint("抓到的是一團煙！是分身……你愣住了一下。（不算抓錯）", 2.5, level="info")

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

    def check(self, i):
        """館員按 E 盤查：i 是路人編號，None 是對方玩家。"""
        g = self.g
        if self.grab_cd > 0 or self.over:
            return
        self.grab_cd = 1.2
        if i is None:
            g.play("shh")
            self.finish("librarian", "「同學，你一直盯著別人看，請出示學生證。」——抓到你了！")
            return
        self.warnings += 1
        g.play("shh")
        self.net.send({"t": "warn", "n": self.warnings})
        if self.warnings >= self.warn_limit:
            self.finish("catcher", f"館員盤查錯 {self.warn_limit} 次，被投訴了。抓人的贏！")
            return
        g.show_hint(f"這位只是普通同學……（盤查錯 {self.warnings}/{self.warn_limit}）", 3, level="danger")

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
        self.g.show_hint(f"拿到{ITEM_NAME[pk['kind']]}（按 {self.inv.index(pk['kind']) + 1} 使用）", 2, level="minor")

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
            self.g.show_hint(f"館員還在忙，開局 {ASK_UNLOCK} 秒後才能問（再 {int(ASK_UNLOCK - (self.round - self.time_left)) + 1} 秒）。", 2, level="info")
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
            g.show_hint("你把水倒在地上。（自己踩到不會滑）", 2, level="minor")
        elif kind == "boost":
            self.boost = 5.0
            g.play("sting", volume=0.3)
            g.show_hint("腎上腺素！5 秒內跑超快。", 2, level="good")
        elif kind == "book":
            eye = camera.world_position
            d = camera.forward
            self.throw(self.floor, eye, d, mine=True)
            self.net.send({"t": "fx", "k": "book", "f": self.floor,
                           "x": round(eye.x, 2), "y": round(eye.y, 2), "z": round(eye.z, 2),
                           "dx": round(d.x, 3), "dy": round(d.y, 3), "dz": round(d.z, 3)})
        elif kind == "ask":
            self.net.send({"t": "ask"})
            g.show_hint("你去問櫃臺的館員……", 2, level="minor")
        elif kind == "cover":
            self.net.send({"t": "cover"})
            self.sprint = COVER_SPRINT
            g.show_hint(f"同學：「我幫你擋一下，快走！」（{int(COVER_SPRINT)} 秒內跑很快、腳步沒聲音）", 2.5, level="good")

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
                    g.show_hint("腳一滑，摔了一跤！", 2, level="danger")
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
                g.show_hint("丟中了！", 1.5, level="good")
            # 使用者：書會穿過路人 → 撞到路人或牆就掉下來（兩台各自算，結果一樣）
            if b.mine and npc is not None and npc is not True:
                g.play("thud")
                g.show_hint("砸到路人了！同學瞪了你一眼……", 2, level="info")
            if hit is not None or npc is not None or b.life <= 0 or b.y < 0.05:
                fastops.bulk_destroy([b])
                self.books.remove(b)
        if self.sprint > 0:
            self.sprint -= dt
        if self.boost > 0:
            self.boost -= dt
            if self.boost <= 0:
                self.boost = -2.0
                g.show_hint("呼……呼……喘不過氣，腳變慢了。", 2, level="info")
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
            t.text = (f"[{i + 1}] {ITEM_NAME[self.inv[i]]}" + (f"（{int(wait) + 1} 秒）" if wait > 0 else "")) \
                if self.inv[i] else f"[{i + 1}] （空）"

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

    def ping(self, f, pos, seconds=6):
        """在小地圖上標驚嘆號（只有看著那一層時才畫出來）。"""
        self.pings.append([f, Vec3(pos), seconds])

    # ---------- 巡館：監視器、廁所 ----------
    def open_cctv(self):
        if not self.cams:
            return
        self.cctv = next((i for i, c in enumerate(self.cams) if c[0] == self.floor), 0)
        self.show_cam()
        self.g.show_hint("A／D 切換監視器（每層兩支），E 離開", 3, level="info")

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
        self.g.show_hint(f"換好了：現在穿{wear(o)}。", 3, level="good")

    def swap_with_lookalike(self, p):
        """影分身（使用者 12/16）：跟這層（整層隨便一個）穿一樣衣服的路人互換位置。
        他坐著的話：你坐到他的位子，他站到你原本的地方。找不到人就在煙裡往旁邊閃 1 公尺。"""
        g = self.g
        cur = tuple(self.cur_outfit)
        spots = self.spots.get(self.floor, [])
        cands = []
        for i, n in enumerate(self.crowds[self.floor].npcs):
            if not (getattr(n, "outfit", None) and tuple(n.outfit) == cur and n.root.enabled):
                continue
            if (n.root.position - p).length() < CLONE_SWAP[0]:
                continue
            sitting = n.mode == "read" if self.host else getattr(n, "net_pose", None) == 2
            if self.host and (n.mode not in ("walk", "to_seat", "read") or getattr(n, "away", False)
                              or getattr(n, "exit", None) is not None):
                continue
            seat = None
            if sitting:
                near = [(((sp[0] - n.root.position).length()), k) for k, sp in enumerate(spots)]
                d, k = min(near) if near else (9, None)
                if d > 0.6:
                    continue
                seat = k
            cands.append((i, n, seat))
        if not cands:
            a = random.uniform(0, 360)
            g.player.position = g.safe_spot(p + Vec3(math.sin(math.radians(a)), 0, math.cos(math.radians(a)))) + Vec3(0, 0.1, 0)
            return False
        i, n, seat = random.choice(cands)
        there = Vec3(n.root.x, 0, n.root.z)
        self.move_npc(self.floor, i, p)
        self.net.send({"t": "npcmove", "f": self.floor, "i": i, "x": round(p.x, 2), "z": round(p.z, 2)})
        if seat is not None:
            self.sit(seat)
        else:
            g.player.position = g.safe_spot(there) + Vec3(0, 0.1, 0)
        self.puff(self.floor, there)
        return True

    def move_npc(self, f, i, pos):
        """把某層第 i 個路人搬到 pos（開房間那台算路人，加入的那台跟著它的位置走）。坐著的會站起來，位子讓出來。"""
        if not self.host or not 0 <= i < len(self.crowds[f].npcs):
            return
        n = self.crowds[f].npcs[i]
        if n.mode in ("read", "to_seat"):      # 坐著的位子不放回空位清單：影分身本人馬上坐上去
            if n.mode == "to_seat":
                self.crowds[f].release(n.seat)
            n.seat, n.timer = None, None
            n.mode, n.trips = "walk", n.rng.randint(1, 3)
            n.stand()
        n.root.position = Vec3(pos.x, 0, pos.z)
        n.goal, n.path = None, []
        n.pause = n.rng.uniform(0.3, 1.2)

    def nearest_outfit(self):
        """變裝達人：這層離你最近、穿成套衣服（而且跟你現在不一樣）的路人那一套。"""
        p = self.g.player.position
        cur = tuple(self.cur_outfit)
        best = [n for n in self.crowds[self.floor].npcs
                if getattr(n, "outfit", None) and tuple(n.outfit) != cur and n.root.enabled]
        if not best:
            return random_outfit(random.Random(), avoid=cur)
        return tuple(min(best, key=lambda n: (n.root.position - p).length()).outfit)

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
            g.show_hint("探查中……", 1.5, level="minor")
        elif self.char == "athlete":
            self.dash = DASH
            g.play("sting", volume=0.3)
            g.show_hint(f"全力衝刺！{int(DASH)} 秒內跑超快。", 2, level="good")
        elif self.char == "dresser":       # 使用者：坐在位子上不能開技能 → 換裝坐著也能用
            if self.doing is not None:
                g.show_hint("正在翻書，先按 E 停下來才能換裝。", 2, level="info")
                return
            o = self.nearest_outfit()
            self.disguise = DISGUISE
            self.dress_run = DRESS_RUN
            self.cur_outfit = o
            self.net.send({"t": "outfit", "o": list(o)})
            self.net.send({"t": "unping"})      # 抓人的小地圖上標著你的驚嘆號全部消失
            g.play("page")
            g.show_hint(f"快速換裝：{int(DISGUISE)} 秒內你穿{wear(o)}，抓人的標記也跟丟了，快溜！", 3, level="good")
        elif self.char == "worker":
            if self.seat is not None or self.doing is not None or g.dialog.active:
                g.show_hint("運書電梯要站著才能搭（坐著、翻書、答題時不行）。", 2, level="info")
                return
            locked = self.locks.get(self.floor, 0) > 0
            self.lift = {"t": LIFT_LOCKED if locked else LIFT_TIME, "dir": None, "n": 0, "locked": locked}
            self.lift["full"] = self.lift["t"]
            g.play("page")
            g.show_hint("你偷偷鑽進運書電梯……按 W 往上、S 往下（按兩下跳兩層），站著別動。" +
                        ("（樓梯被封鎖了，要等比較久）" if locked else ""), 3, level="info")
            return                     # 冷卻等真的搭成功才算
        elif self.char == "guard":
            if self.relock.get(self.floor, 0) > 0:     # 不吃冷卻
                g.show_hint(f"{self.floor} 剛解封，室友喘口氣中……{int(self.relock[self.floor]) + 1} 秒後才能再鎖這層（別層可以）。", 2.5, level="info")
                return
            self.relock[self.floor] = LOCK_TIME + RELOCK
            self.net.send({"t": "lock", "f": self.floor, "s": LOCK_TIME})
            self.lock_answers = [self.floor, 0, False]
            self.my_lock = [self.floor, float(LOCK_TIME)]
            g.play("shh")
            g.show_hint(f"{self.floor} 的樓梯、電梯鎖住 {LOCK_TIME} 秒！查看這層有沒有人……", 3, level="good")
        elif self.char == "stalker":
            if self.charges <= 0:
                g.show_hint(f"感應器用完了，{int(TRAP_RECHARGE - self.charge_t) + 1} 秒後回 1 顆。", 2, level="info")
                return
            self.charges -= 1
            p = g.player.position
            self.trap_id += 1
            tid = self.me * 10000 + self.trap_id         # 兩個埋伏者的編號不會撞
            self.add_trap(tid, self.floor, p.x, p.z)
            self.net.send({"t": "trap", "id": tid, "f": self.floor, "x": round(p.x, 1), "z": round(p.z, 1)})
            g.play("page")
            g.show_hint(f"在腳下藏了一個感應器（{int(TRAP_TIME)} 秒，場上最多 {TRAP_MAX_ON} 顆，多的會收回最舊的）。", 3, level="good")
            self.skill_cd = 1.0
            self.n_skill += 1
            return
        elif self.char == "nerd":
            # 使用者：速讀太弱 → 換成刪去法（下一題 2 選 1）。題目已經跳出來就不能按，也不能累積
            if g.dialog.active:
                g.show_hint("題目已經出來了，要在翻書櫃之前先按 Q。", 2, level="info")
                return
            if self.elim:
                g.show_hint("學霸模式已經開了，下一題會刪掉兩個錯的選項。", 2, level="info")
                return
            self.elim = True
            g.play("page")
            g.show_hint("學霸模式！下一次翻考古題只要 2 秒，題目還會刪掉兩個錯的選項。", 2.5, level="good")
        elif self.char == "shy":
            if self.seat is not None or self.doing is not None:
                g.show_hint("隱身要站著才能用（坐著、翻書時不行）。先按 E 站起來。", 2.5, level="info")
                return
            self.cloak = CLOAK
            g.show_hint(f"社恐發作，存在感歸零……（{int(CLOAK)} 秒內抓人的看不到你）", 3, level="good")
        elif self.char == "twin":
            if self.seat is not None or self.doing is not None or g.dialog.active or self.ride is not None:
                g.show_hint("分身要站著才能用（坐著、翻書、答題時不行）。", 2.5, level="info")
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
            g.show_hint(("煙一散，你已經跟這層穿一樣的同學換了位置！" if swapped else "煙霧裡你往旁邊一閃！") +
                        (f"分身往兩邊狂奔（{secs} 秒）。" if mode == "run" else f"分身裝成路人往兩邊走（{secs} 秒）。"),
                        3, level="good")
        elif self.char == "faker":
            # 使用者：假警報新手不懂時機 → 改成「栽贓」：先按好，下一次拿到考古題時通報報成別層
            if g.dialog.active:
                g.show_hint("題目已經出來了，要在翻書櫃之前先按 Q。", 2, level="info")
                return
            if self.frame:
                g.show_hint("栽贓已經準備好了，下一次拿到考古題就會生效。", 2, level="info")
                return
            self.frame = True
            g.show_hint("栽贓準備好了！下一次拿到考古題，抓人的會收到一真一假兩個樓層。", 2.5, level="good")
        self.skill_cd = cd * self.cd_mult()
        self.n_skill += 1

    def update_skill(self, dt):
        if self.skill_cd > 0:
            self.skill_cd -= dt
        if self.dash > 0:
            self.dash -= dt
            if self.dash <= 0 and self.boost <= 0:     # 正在喝腎上腺素就不要蓋掉
                self.boost = -DASH_TIRED
                self.g.show_hint("呼……呼……衝太快，喘不過氣。", 2, level="info")
        if self.disguise > 0:
            self.disguise -= dt
            if self.disguise <= 0:
                self.cur_outfit = self.outfit
                self.net.send({"t": "outfit", "o": list(self.outfit)})
                self.g.show_hint("外套脫掉了，換回原本的穿著。", 2, level="info")
        self.speedread = max(0.0, self.speedread - dt)
        self.dress_run = max(0.0, self.dress_run - dt)
        self.lie_cd = max(0.0, self.lie_cd - dt)
        if self.cloak > 0:
            self.cloak -= dt
            if self.cloak <= 0:
                self.g.show_hint("存在感回來了。", 1.5, level="info")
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
            wait = f"（{int(self.skill_cd) + 1} 秒）" if self.skill_cd > 0 else "（可用）"
            if self.elim:
                wait = "（準備好了：下一題刪 2 個錯的）" + (wait if self.skill_cd > 0 else "")
            if self.char == "nerd":
                wait += f"　退還 {self.refunds}/{NERD_REFUNDS}"
            if self.frame:
                wait = "（準備好了：下一次通報一真一假）" + (wait if self.skill_cd > 0 else "")
            if self.char == "stalker":
                more = f"，{int(TRAP_RECHARGE - self.charge_t) + 1} 秒回 1 顆" if self.charges < TRAP_MAX_CHARGE else ""
                wait = f"（{self.charges}/{TRAP_MAX_CHARGE} 顆{more}；場上 {len(self.traps)}）"
            self.skill_text.text = f"[Q] {skill}{wait}"

    def input(self, key):
        """雙人模式自己處理的按鍵；回傳 True 表示吃掉了。"""
        if self.brief.enabled and not key.endswith(" up"):     # 開局任務卡：按什麼都先關掉（按鍵照常有作用）
            self.close_brief()
        if key in ("tab", "tab up") and self.hud.on:      # 按住 Tab 看事件紀錄
            self.hud.show_log(key == "tab")
            return True
        if self.cctv is not None:
            if key in ("a", "left arrow"):
                self.cctv = (self.cctv - 1) % len(self.cams)
                self.show_cam()
            elif key in ("d", "right arrow"):
                self.cctv = (self.cctv + 1) % len(self.cams)
                self.show_cam()
            elif key in ("e", "escape"):
                self.close_cctv()
            return key in ("a", "d", "left arrow", "right arrow", "e", "escape")
        if self.picking_floor:            # 共用電梯：1–6 選樓層（要在道具鍵之前，不然按 1、2 會用掉道具）
            if key in "123456" and len(key) == 1:
                self.call_car(FLOORS[int(key) - 1])
                return True
            if key in ("escape", "e", "w", "a", "s", "d"):
                self.picking_floor = False
                return key in ("escape", "e")
        if self.ride is not None:
            if not self.in_car() and key in ("e", "w", "a", "s", "d", "escape"):   # 還在門口等：E 或移動就不搭了
                self.cancel_ride("你不等電梯了。")
                return key in ("e", "escape")
            return key in ("1", "2", "q", "e")
        if key in ("1", "2"):
            self.use(int(key) - 1)
            return True
        if self.lift is not None:          # 運書電梯：W／S 選方向，E 或 Q 取消
            if key in ("w", "up arrow", "s", "down arrow"):
                # 使用者 12/16：可以多按一次跳兩層（W 一下上一層、兩下上兩層；反方向按回來）
                n = self.lift.get("n", 0) + (1 if key in ("w", "up arrow") else -1)
                i = FLOORS.index(self.floor) + n
                if abs(n) > LIFT_MAX:
                    self.g.show_hint(f"運書電梯一次最多跑 {LIFT_MAX} 層。", 1.5, level="info")
                elif not 0 <= i < len(FLOORS):
                    self.g.show_hint(BLOCKED.get((FLOORS[0 if i < 0 else -1], "down" if i < 0 else "up"), "沒有那層。"),
                                     2, level="info")
                else:
                    lf = self.lift
                    extra = LIFT_EXTRA[lf.get("locked", False)]
                    was2, now2 = abs(lf.get("n", 0)) >= 2, abs(n) >= 2
                    if now2 != was2:               # 跳兩層要多等幾秒（使用者 12/16：防 3F 直接空降 1F）
                        lf["t"] += extra if now2 else -extra
                        lf["full"] += extra if now2 else -extra
                    lf["n"] = n
                    lf["dir"] = None if n == 0 else "up" if n > 0 else "down"
                return True
            if key in ("e", "q"):
                self.lift = None
                self.skill_cd = 10
                self.g.show_hint("不搭了，從運書電梯爬出來。（10 秒後才能再用）", 2, level="info")
                return True
        if key == "q":
            self.use_skill()
            return True
        return False

    def update_lift(self, dt):
        lf = self.lift
        if lf is None:
            return
        if self.blind > 0 or self.slip > 0 or self.over:
            self.lift = None
            self.skill_cd = 10
            return
        p = self.g.player.position
        near = [pr.s for pr in self.foes(alive=True) if pr.s and pr.s.get("f") == self.floor]
        if any((Vec3(s["x"] - p.x, 0, s["z"] - p.z)).length() < 3 for s in near):
            self.lift = None
            self.skill_cd = 10
            self.g.show_hint("抓人的走過來了，電梯門關不起來！（10 秒後才能再用）", 2.5, level="danger")
            return
        lf["t"] -= dt
        if lf["t"] > 0:
            return
        self.lift = None
        if not lf["dir"]:
            self.skill_cd = 10
            self.g.show_hint("你沒選要上樓還是下樓，電梯沒動。（按 W 上樓、S 下樓）", 2.5, level="info")
            return
        i = FLOORS.index(self.floor) + lf.get("n", 1 if lf["dir"] == "up" else -1)
        if not 0 <= i < len(FLOORS):
            self.skill_cd = 10
            return
        g, old = self.g, Vec3(self.g.player.position)
        g.play("chime", volume=0.4)
        g.flash.color = color.rgba32(0, 0, 0, 255)
        self.go_to(FLOORS[i], lf["dir"])
        g.player.position = g.safe_spot(old) + Vec3(0, 0.1, 0)      # 不會被傳進桌子或櫃子裡
        g.flash_fade()
        g.show_hint(f"叮！運書電梯到 {self.floor} 了。", 2, level="minor")
        self.skill_cd = CHARS[self.role][self.char][3] * self.cd_mult()
        self.n_skill += 1

    # ---------- 每一幀 ----------
    def update(self):
        g = self.g
        msgs = self.net.poll()
        for i, m in enumerate(msgs):
            self.handle(m)
            if self.handed:          # 再來一局：之後的訊息交給選角大廳處理
                for rest in msgs[i + 1:]:
                    self.net.inbox.put(rest)
                return
        if not self.built:         # 還在蓋樓
            return
        self.lag_check = getattr(self, "lag_check", 0.0) - time.dt
        if self.lag_check <= 0 and self.started and not self.over:
            self.lag_check = 2.0
            worst = max(self.net.pings().values(), default=0)
            if worst >= LAG_WARN and _clock.monotonic() - getattr(self, "lag_told", -99) > 30:
                self.lag_told = _clock.monotonic()      # 使用者 12/18：網路延遲監測 → 太慢時提醒（30 秒最多一次）
                g.show_hint(f"網路延遲有點高（{worst} ms），畫面上的人可能慢半拍。按 ` 看連線狀態。", 3, level="info")
        for pr in self.peers.values():
            self.update_avatar(pr)
        self.hear()
        for a in list(self.alerts):
            a[0] -= time.dt
            if a[0] <= 0:
                self.alerts.remove(a)
                if not self.over:
                    g.show_hint(a[1], 4, level="report")
        if self.over:
            return
        dt = time.dt
        self.grab_cd -= dt
        self.update_clones(dt)
        if not self.started:
            g.player.speed = 0
            return
        if self.host:
            self.time_left -= dt
        self.update_items(dt)
        self.update_skill(dt)
        blind = self.role == "catcher" and self.mode == "hide" and self.time_left > self.round - HEADSTART
        if self.changing > 0:
            self.changing -= dt
            if self.changing <= 0:
                self.finish_change()
        covered = blind or self.changing > 0
        if self.doing is not None:
            self.do_t += dt * (2 if self.speedread > 0 else 1)
            if self.do_t >= self.task_need():
                self.finish_task()
        self.update_lift(dt)
        self.update_car(dt)
        doing = self.doing is not None
        self.task_bg.enabled = self.task_bar.enabled = self.task_text.enabled = (doing or self.lift is not None
                                                                                  or self.ride is not None)
        if doing:
            self.task_bar.scale_x = 0.49 * min(1.0, self.do_t / self.task_need())
            self.task_text.text = "翻書找考古題……（E 停下來）"
        elif self.ride is not None:
            self.task_bar.scale_x = 0.49 * min(1.0, 1 - self.ride["t"] / self.ride["full"])
            self.task_text.text = f"搭電梯去 {self.ride['to']}……"
        elif self.lift is not None:
            self.task_bar.scale_x = 0.49 * min(1.0, 1 - self.lift["t"] / self.lift["full"])
            n = self.lift.get("n", 0)
            pick = FLOORS[FLOORS.index(self.floor) + n] if n else "還沒選"
            self.task_text.text = f"搭運書電梯……W 往上／S 往下，最多 {LIFT_MAX} 層（現在：{pick}）　E 取消"
        self.cover.enabled = self.cover_text.enabled = covered
        self.cover_text.y = 0.33 if self.brief.enabled else 0       # 任務卡在下面，倒數字移上去
        if self.brief_t > 0:
            self.brief_t -= min(time.dt, 0.1)     # 開局第一幀常常卡好幾秒（電腦慢），別一下就把任務卡關掉
            if self.brief_t <= 0:
                self.close_brief()
        elif self.brief.enabled and getattr(self, "brief_seated", False) and self.seat is None:
            self.close_brief()                  # 室友站起來了
        if blind:
            self.cover_text.text = f"閉上眼睛數到 10……　{int(self.time_left - (self.round - HEADSTART)) + 1}\n室友正在找地方躲"
        elif self.changing > 0:
            self.cover_text.text = f"在廁所換衣服……　{int(self.changing) + 1}"
        if self.cctv is not None:
            self.cctv_text.text = (f"● REC　{self.cams[self.cctv][0]}　CAM {self.cctv + 1}/{len(self.cams)}"
                                   "　（A／D 切換，E 離開）")
        sitting = self.seat is not None
        if self.stun > 0:
            self.stun -= dt
        frozen = (covered or self.stun > 0 or self.cctv is not None or self.slip > 0 or self.doing is not None or g.dialog.active
                  or self.lift is not None or self.ride is not None or g.state == "pause")
        if self.slip > 0:
            self.slip -= dt
            g.player.camera_pivot.rotation_z = math.sin(self.slip * 6) * 12 if self.slip > 0 else 0
        g.sneaking = bool(held_keys["control"] or held_keys["left control"])
        g.moving = any(held_keys[k] for k in "wasd") and not sitting and not frozen
        g.running = g.moving and bool(held_keys["shift"]) and not g.sneaking
        if g.running and self.role == "roommate" and self.mode == "hide" and not self.run_tip and not self.out:
            self.run_tip = True        # 新手引導：第一次跑步提醒一次
            g.show_hint("提示：跑步會有腳步聲，而且比路人快很多，鬼一看就知道是你！", 3, level="info")
        speed = 3.2 if g.running else 0.9 if g.sneaking else 1.25     # 走路速度跟路人差不多（1.0–1.45），Shift 是快走
        fast = max(1.7 if self.boost > 0 else 1.0, 1.6 if self.dash > 0 else 1.0,
                   ATHLETE_FAST if self.char == "athlete" else 1.0,
                   COVER_FAST if self.sprint > 0 else 1.0,
                   DRESS_FAST if self.dress_run > 0 else 1.0,
                   LOCK_FAST if g.running and self.my_lock and self.my_lock[0] == self.floor else 1.0)    # 不疊加，取比較快的
        slow = min(0.6 if self.boost < 0 else 1.0, TRAP_SLOW if self.trap_slow > 0 else 1.0)    # 喘氣和踩到感應器不疊加
        speed *= min(MAX_SPEEDUP, fast) * slow
        g.player.speed = 0 if (sitting or frozen) else speed
        g.update_body()
        if sitting:
            g.player.camera_pivot.y = 1.15
        g.update_prompt(off=covered or self.cctv is not None or g.dialog.active)
        if self.cctv is None:
            g.minimap.update(g.player, _Far)
        if self.host:               # 只算有人正在看的樓層，其他層的路人先停著
            for f in self.watched():
                if f in self.crowds:
                    self.crowds[f].update()
            if self.tasks:
                self.lure_npcs(dt)
            self.npc_trips(dt)
        if self.role == "roommate" and self.mode == "hide" and not self.out:
            self.mark_task()
        elif self.out:
            g.bang.enabled = False
        self.apply_npcs()          # 加入的那台（不管哪個角色）都要照房主傳來的位置動路人
        self.send_state()
        self.update_hud()
        if self.host and self.time_left <= 0:
            if self.mode == "hide":
                # 使用者（12/3）：撐到閉館算和局（不然室友整局坐著不動就贏，考古題變得可有可無）
                self.finish("draw", f"（叮咚）22:00 閉館了。室友只拿到 {len(self.done)}/{self.need} 份，抓人的也沒抓到人——和局。")
            else:
                self.finish("librarian", "（叮咚）22:00 閉館了，抓人的沒抓到室友，也被館員盯到最後。")

    def send_state(self):
        g, p = self.g, self.g.player
        self.send_t -= time.dt
        if self.send_t <= 0:
            self.send_t = 0.05
            mode = 4 if self.seat is not None else (2 if g.running else 3 if g.sneaking else 1) if g.moving else 0
            hidden = self.changing > 0 or self.cloak > 0 or self.in_car() or self.out
            self.net.send({"t": "s", "x": round(p.x, 2), "z": round(p.z, 2), "y": round(p.rotation_y, 1),
                           "p": round(p.camera_pivot.rotation_x, 1), "m": mode, "h": hidden,
                           "f": self.floor, "v": self.view, "q": self.sprint > 0,
                           "seat": -1 if self.seat is None else self.seat,
                           "d": 1 if self.doing is not None else 0, "j": round(g.jump_y, 2), "o": self.out})
        views = {pr.s.get("v", "1F") for pr in self.peers.values() if pr.s and not pr.left}
        if self.host and views:
            self.npc_t -= time.dt
            if self.npc_t <= 0:
                self.npc_t = 0.05        # 使用者（12/3）：路人跟真人一樣 0.05 秒同步一次，看起來一樣順
                for f in sorted(views):       # 多人：每個有人在看的樓層各傳一份
                    if f not in self.crowds:
                        continue
                    rows = []
                    for n in self.crowds[f].npcs:
                        pose = 3 if n.away else 2 if n.mode == "read" else 0 if n.pause > 0 or n.mode == "talk" or n.at_exit else 1
                        rows.append([round(n.root.x, 2), round(n.root.z, 2), round(n.root.rotation_y), pose])
                    self.net.send({"t": "n", "f": f, "a": rows, "time": round(self.time_left, 1)})

    def apply_npcs(self):
        """加入的那台：路人照開房間那台傳來的位置走（中間平滑補上）。"""
        if self.host or self.view not in self.npc_rows:
            return
        k = min(1.0, time.dt * 12)      # 跟對方玩家（update_avatar）一樣的平滑
        for n, (x, z, yaw, pose) in zip(self.crowds[self.view].npcs, self.npc_rows[self.view]):
            target = Vec3(x, 0, z)
            d = target - n.root.position
            n.root.position = target if d.length() > 3 else n.root.position + d * k
            n.root.rotation_y = angle_lerp(n.root.rotation_y, yaw, min(1.0, time.dt * 6))
            last = getattr(n, "net_pose", None)
            on = pose != 3                      # 走進樓梯間／電梯了
            if n.root.enabled != on:            # 只在有變的時候設（每幀重設很貴）
                n.root.enabled = on
            if pose == 3:
                n.net_pose = pose
                continue
            if pose == 2:
                if last != 2:
                    n.sit()
                n.t += time.dt
                n.update_glance()           # 抬頭張望兩台各自算（身體方向照房主的）
                lift = min(1.0, abs(n.look_yaw) / 30)
                n.torso.rotation_x = 15 - 9 * lift
                n.head.rotation = (22 - 24 * lift + math.sin(n.t * 1.3) * 1.5, n.look_yaw * 0.65, 0)
            elif pose == 1:
                n.walk_anim(6 * n.speed / 1.3)
                n.t += time.dt
                n.update_glance(lo=10, hi=45, every=(3, 12))       # 走路時轉頭看旁邊（兩台各自算）
                n.head.rotation_y = n.look_yaw
            else:
                n.idle()
            n.net_pose = pose

    def update_avatar(self, pr):
        s, a = pr.s, pr.avatar
        if not s or not a:
            return
        here = s.get("f", "1F") == self.view
        was = a.root.enabled
        a.root.enabled = here and not s.get("h") and not pr.out and not pr.left   # 不在這層、換衣服、被抓了都看不到
        if not a.root.enabled:
            return
        k = 1.0 if not was else min(1.0, time.dt * 12)
        spots = self.spots.get(s.get("f", "1F"), [])
        if s["m"] == 4 and 0 <= s["seat"] < len(spots):
            spot = spots[s["seat"]]
            if a.net_pose != 4:
                a.sit()
            a.root.position = spot[0]
            a.root.rotation_y = spot[2]
            if pr.char == "nerd" and hasattr(a, "update_glance"):
                # 書呆子被動（使用者 12/9：還要再強）：坐著埋頭苦讀，頭不跟著真人視線轉，跟路人讀者一模一樣
                a.t += time.dt
                a.update_glance()
                lift = min(1.0, abs(a.look_yaw) / 30)
                a.torso.rotation_x = 15 - 9 * lift
                a.head.rotation = (22 - 24 * lift + math.sin(a.t * 1.3) * 1.5, a.look_yaw * 0.65, 0)
            else:
                look = (s["y"] - spot[2] + 180) % 360 - 180      # 坐著時頭跟著真人的視線轉：這就是破綻
                a.head.rotation = (max(-20, min(35, s["p"] + 10)), max(-70, min(70, look)), 0)
                a.torso.rotation_x = 15 if s["p"] > 5 else 3
        else:
            target = Vec3(s["x"], 0, s["z"])
            d = target - a.root.position
            a.root.position = target if d.length() > 4 else a.root.position + d * k
            a.root.y = s.get("j", 0.0)          # 對方在跳：路人不會跳，看到就知道是真人
            a.root.rotation_y = angle_lerp(a.root.rotation_y, s["y"], k)
            if s["m"] in (1, 2, 3):
                a.walk_anim({1: 6, 2: 11, 3: 4}[s["m"]])
            else:
                a.idle()
            a.head.rotation = (max(-25, min(25, s["p"])), 0, 0)
        a.net_pose = s["m"] if s["m"] in (0, 4) else 1

    def hear(self):
        """方向性聲音（使用者同意做）：同一層的對方在跑步，遠遠就聽得到腳步聲；在翻書櫃，近一點聽得到翻書聲。
        左右聲道照對方在你左邊還右邊，越近越大聲。走路、躡手躡腳不出聲（路人走路也沒聲音，不能變成破綻）。"""
        if self.over or not self.ears:
            return
        self.hear_t -= time.dt
        if self.hear_t > 0:
            return
        ear = self.char == "athlete"                # 體保生被動（使用者 12/9）：腳步聲聽得比較遠，近距離連走路都聽得到
        p = self.g.player
        best = None
        for pr in self.peers.values():              # 多人：聽得到的人裡挑最近的那個
            s = pr.s
            if not s or pr.out or pr.left or s.get("f") != self.floor or s.get("h"):
                continue
            if s.get("m") == 2 and not s.get("q"):      # 同學罩我衝刺中：跑步沒聲音
                kind, reach, gap, loud = "step", 30.0 if ear else 22.0, 0.32, 0.9
            elif ear and s.get("m") == 1:
                kind, reach, gap, loud = "step", 6.0, 0.55, 0.5
            elif s.get("d"):
                kind, reach, gap, loud = "page", 9.0, 1.1, 0.8
            else:
                continue
            to = Vec3(s["x"] - p.x, 0, s["z"] - p.z)
            dist = to.length()
            if dist <= reach and (best is None or dist / reach < best[0]):
                best = (dist / reach, kind, reach, gap, loud, to, dist)
        if best is None:
            self.hear_t = 0.1
            return
        _, kind, reach, gap, loud, to, dist = best
        self.hear_t = gap
        a = self.ears[kind]
        a.volume = (loud * (1 - dist / reach) ** 1.5 + 0.04) * self.g.sfx_volume
        a.balance = max(-0.5, min(0.5, (to.normalized().dot(p.right) if dist > 0.1 else 0) * 0.5))
        a.play()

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

    SKILL_ICON = {"senior": "scan", "athlete": "dash", "guard": "lock", "stalker": "trap", "dresser": "dress",
                  "faker": "frame", "nerd": "elim", "shy": "cloak", "twin": "twin", "worker": "lift"}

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

    # ---------- 收訊息 ----------
    def handle(self, m):
        t = m.get("t")
        g = self.g
        if m.get("to") is not None and m.get("to") != self.me:
            return
        pid = m.get("from")
        pr = self.peers.get(pid)
        if pr is None and t not in ("lost", "bye", "go", "n", "npcswap", "car", "pick", "end"):
            return          # 不認識的人（舊版、或已經不在名單上）
        mate = pr is not None and pr.role == self.role
        if t == "s":
            seat = m.get("seat", -1)
            seat = (m.get("f", "1F"), seat) if seat >= 0 else None
            if seat != pr.seat:
                self.take_seat(pr.seat, False)
                self.take_seat(seat, True)
            pr.seat = seat
            pr.s = m
        elif t == "npcmove":         # 影分身跟路人換位置：開房間那台把路人搬過去
            self.move_npc(m["f"], m["i"], Vec3(m["x"], 0, m["z"]))
        elif t == "npcswap":
            # 房主那邊兩個路人走進樓梯間／電梯、交換了樓層；ia／ib 是交換「前」的編號
            ia = m["ia"]
            ib = m["ib"]
            self.swap_npcs(m["fa"], ia, m["fb"], ib, Vec3(m["ea"][0], 0, m["ea"][1]), Vec3(m["eb"][0], 0, m["eb"][1]))
        elif t == "n":
            self.npc_rows[m.get("f", "1F")] = m["a"]
            self.time_left = m["time"]
        elif t == "ready":
            pr.ready = True
            self.check_go()
        elif t == "go":
            self.go()
        elif t == "warn":
            pr.warn = m["n"]
            f = m.get("f")
            cap = self.limit(pr.role)
            if pr.warn >= cap and self.mode == "hide":
                pr.out = True
            if mate:
                g.show_hint(f"隊友在 {f} 抓錯人了（{pr.warn}/{cap}）" +
                            ("，他出局了！" if pr.out else ""), 2.5, level="report")
            elif self.role == "roommate":
                g.show_hint(f"抓人的在 {f} 抓錯人了！（{pr.warn}/{cap}）" +
                            ("他出局了！" if pr.out else ""), 2.5, level="report")
            elif self.role == "librarian":
                g.show_hint(f"{f} 有同學被騷擾！（抓人的抓錯 {pr.warn}/{cap}）", 3, level="report")
                self.ping(f, Vec3(m.get("x", 0), 0, m.get("z", 0)))
            else:
                g.show_hint(f"館員盤查錯人了。（{pr.warn}/{cap}）", 2.5, level="report")
            if pr.out:
                self.after_out()
        elif t == "grab_try":        # 鬼說他抓到我了：用我自己真正的位置判定（使用者 12/18）
            p = g.player.position
            d = (Vec3(m["x"], 0, m["z"]) - Vec3(p.x, 0, p.z)).length()
            ok = (not self.out and not self.over and self.role == "roommate" and m.get("f") == self.floor
                  and not self.in_car() and d <= GRAB_OK)
            if ok:
                self.net.send({"t": "caught", "who": self.me, "by": pid})
                g.play("punch")
                self.become_spectator("你被抓到了！改當觀戰：可以自由走動、走樓梯（別人看不到你）。"
                                      "隊友任何一個溜出去，全隊就贏！")
                self.after_out()
            else:
                self.net.send({"t": "grab_miss", "to": pid, "who": self.me})
                if not self.out and not self.over:
                    g.show_hint("鬼撲了個空！好險，你剛好不在那裡。", 2.5, level="good")
        elif t == "grab_miss":
            g.show_hint("撲了個空！他剛剛已經不在那裡了（不算抓錯）。", 2.5, level="info")
        elif t == "caught":          # 某個室友被抓了（多人：被抓的改當觀戰）
            who = m.get("who")
            if m.get("by") == self.me and who in self.peers:      # 我抓到的（對方確認過）
                pr = self.peers[who]
                pr.out = True
                if pr.avatar is not None:
                    pr.avatar.root.enabled = False
                self.n_caught = getattr(self, "n_caught", 0) + 1
                self.after_out()
                if not self.over:
                    g.show_hint(f"抓到一個室友！他出局了，還剩 {self.standing('roommate')} 個。", 3, level="good")
                return
            if who == self.me:
                g.play("punch")
                self.become_spectator("你被抓到了！改當觀戰：可以自由走動、走樓梯（別人看不到你）。"
                                      "隊友任何一個溜出去，全隊就贏！")
            elif who in self.peers:
                self.peers[who].out = True
                if self.peers[who].avatar is not None:
                    self.peers[who].avatar.root.enabled = False
                if self.role == "roommate":
                    g.show_hint(f"隊友被抓到了！還剩 {self.standing('roommate')} 個室友在場上。", 3, level="danger")
                else:
                    g.show_hint(f"隊友抓到一個室友！還剩 {self.standing('roommate')} 個。", 3, level="good")
            self.after_out()
        elif t == "fx":
            if m["k"] == "puddle":       # 隊友倒的水自己人踩不會滑
                self.add_puddle(m["id"], m.get("f", "1F"), m["x"], m["z"], mine=mate)
            elif m["k"] == "dry" and m["id"] in self.puddles:
                fastops.bulk_destroy([self.puddles.pop(m["id"])])
            elif m["k"] == "book":
                self.throw(m.get("f", "1F"), Vec3(m["x"], m["y"], m["z"]), Vec3(m["dx"], m["dy"], m["dz"]), mine=False)
        elif t == "lock" and mate:
            self.relock[m["f"]] = m["s"] + RELOCK
            g.show_hint(f"隊友把 {m['f']} 的樓梯、電梯封鎖了 {m['s']} 秒。", 2.5, level="info")
        elif t == "lock":
            self.locks[m["f"]] = m["s"]
            here = m["f"] == self.floor and not self.in_car() and not self.out
            if here and self.ride is not None:      # 還在門口等電梯就被封鎖：電梯不來了
                self.cancel_ride("電梯被糾察隊長封鎖了，不來了！")
            self.net.send({"t": "lock_ans", "f": m["f"], "here": here and not self.out, "to": pid})     # 關門警報：只回答在不在這層
            if here:
                g.show_hint(f"喀嚓——{m['f']} 的樓梯、電梯被鎖住了（{m['s']} 秒）！糾察隊長知道你在這層，{LOCK_NOTASK} 秒內也不能翻考古題。", 4, level="danger")
        elif t == "lock_ans":
            la = self.lock_answers
            if la is None or la[0] != m["f"] or la[2]:
                return
            la[1] += 1
            if m.get("here"):
                la[2] = True
                g.play("sting", volume=0.4)
                g.show_hint(f"！{m['f']} 有人！室友就在這層，{LOCK_TIME} 秒內他跑不掉，前 {LOCK_NOTASK} 秒也不能翻考古題。", 4, level="report")
            elif la[1] < len(self.foes()):      # 多人：等每個室友都回答了才知道是不是空樓層
                return
            else:
                full = CHARS["catcher"]["guard"][3] * self.cd_mult()
                self.skill_cd = min(self.skill_cd, full / 2)     # 使用者 12/16：冷卻 50 秒、空鎖退一半
                g.show_hint(f"{m['f']} 沒人。封鎖空樓層，冷卻退一半。", 3, level="info")
        elif t == "unping" and not mate:      # 變裝達人換裝：之前標的位置作廢
            if self.pings and self.role == "catcher":
                self.pings = []
                g.minimap.mark(None)
                g.minimap.mark_more([])
                g.show_hint("小地圖上的驚嘆號突然不見了……有人換了衣服？", 2.5, level="info")
        elif t == "misread" and not mate:
            g.play("sting", volume=0.35)
            g.show_hint(f"！{m['f']} 有人把書櫃翻得亂七八糟（答錯了），偷卷的就在那層！", 4, level="report")
        elif t == "lock_alarm" and not mate:
            g.play("sting", volume=0.5)
            g.show_hint(f"警鈴！有人想從 {m['f']} 的樓梯或電梯溜走！", 4, level="report")
        elif t == "trap":
            self.add_trap(m.get("id", 0), m["f"], m["x"], m["z"])
        elif t == "tripped":
            self.remove_trap(m.get("id"))
            if self.role == "roommate":
                return
            g.play("sting", volume=0.5)
            if m.get("full"):
                pr.outline = TRAP_OUTLINE
                g.show_hint(f"感應器響了！室友在 {m['f']} 的埋伏點，輪廓亮 {int(TRAP_OUTLINE)} 秒，他也變慢了！", 4, level="report")
            else:
                g.show_hint(f"感應器響了！有人經過 {m['f']} 的埋伏點……", 4, level="report")
            self.ping(m["f"], Vec3(m["x"], 0, m["z"]), 6)
        elif t == "probe":           # 抓人的（學長）探查：回傳自己在哪層、大概哪裡
            if mate or self.out:
                return
            f, p, lied = self.report_spot(PROBE_FUZZ)
            self.net.send({"t": "probed", "f": f, "to": pid, "x": round(p.x, 1), "z": round(p.z, 1), "fake": lied})
            g.show_hint(f"學長在探查你……你扯了個謊，他以為你在 {f}。" if lied else
                        "你覺得背後有人在打量你……（剛騙過人，這次沒騙成）" if self.char == "faker" else "你覺得背後有人在打量你……",
                        2.5, level="good" if lied else "danger")
        elif t == "probed":
            if len(self.foes()) > 1:     # 多人：每個室友各回一次，提示列出全部（之前後到的會蓋掉先到的）
                self.probe_hits.append(m["f"])
                g.show_hint(f"探查：室友在 {'、'.join(self.probe_hits)}！（到那層看小地圖的驚嘆號）", 3, level="report")
            else:
                g.show_hint(f"探查：室友現在在 {m['f']}！（到那層看小地圖的驚嘆號）", 3, level="report")
            self.ping(m["f"], Vec3(m["x"], 0, m["z"]), 3)
            if m.get("fake"):          # 使用者 12/16：被騙子學弟騙到時學長知道這次可能是假的（但不知道真的在哪）
                g.play("beep", volume=0.4)
                g.show_hint(f"探查：{m['f']}……訊號異常！這次的位置可能是假的。", 3.5, level="danger")
        elif t == "task":
            k = m["i"]
            if not m.get("fake"):
                self.done.add(k)
            if mate and 0 <= k < len(self.tasks):       # 隊友拿到了：全隊共用進度
                n = len(self.done)
                if n >= self.need:
                    g.show_hint(f"隊友拿到最後一份考古題！大家快去 {self.exit_floor()} 的出口，任何一個人溜出去就贏。", 5, level="good")
                else:
                    g.show_hint(f"隊友在 {self.tasks[k]['floor']} 拿到{self.tasks[k]['label']}！（{n}/{self.need}）", 3, level="good")
                if self.doing is not None and self.doing[0] == k:
                    self.doing = None
            elif 0 <= k < len(self.tasks):
                tk = self.tasks[m.get("as", k)]          # 栽贓：通報報成別層
                if m.get("n", 0) >= self.need:
                    # 使用者（12/12）：抓人的知道出口確切位置就直接去堵門 → 只說在幾樓，不標位置
                    g.show_hint(f"室友的偷卷任務全做完了！出口在 {self.exit_floor()}，但不知道在那層哪裡，快去把他找出來！", 5,
                                level="danger")
                elif "as" in m:      # 栽贓（使用者 12/10）：一真一假兩個樓層一起報，順序隨機，讓抓人的自己猜
                    pair = [self.tasks[k]["floor"], tk["floor"]]
                    random.shuffle(pair)
                    self.alerts.append([m.get("d", ALERT_DELAY),
                                        f"有人翻到了考古題！通報亂掉了：在 {pair[0]} 或 {pair[1]}，其中一個是假的"])
                else:     # 不說進度：栽贓才騙得到人；晚幾秒、只說哪一層，不在小地圖標位置
                    self.alerts.append([m.get("d", ALERT_DELAY), f"有人在 {tk['floor']} 翻到了{tk['label']}！"])
        elif t == "hit":
            self.blind = 1.3
            self.doing = None
            g.play("thud")
            g.show_hint("一本書砸在你臉上！", 1.5, level="danger")
        elif t == "pick":
            f = m.get("f", "1F")
            if 0 <= m["i"] < len(self.pickups.get(f, [])):
                self.take_pickup(f, m["i"])
        elif t == "ask":             # 對方（抓人的）問館員：室友這台把自己在哪層、大概哪裡傳回去
            if mate or self.out:
                return
            f, p, lied = self.report_spot(5.0)
            self.net.send({"t": "near", "f": f, "to": pid, "x": round(p.x, 1), "z": round(p.z, 1)})
            if lied:
                g.show_hint(f"抓人的去問館員了……館員被你騙過，說你在 {f}。", 2.5, level="good")
            elif self.char == "faker":
                g.show_hint("抓人的去問館員了……剛騙過人，這次館員說了實話！", 2.5, level="danger")
        elif t == "car":             # 對方搭了電梯：樓層燈跳到他去的那層，到站時同層聽得到叮
            self.set_car(m["to"])
            self.car_busy = m.get("s", 3)
            self.dings.append([m.get("s", 3), m["to"]])
        elif t == "cover":           # 對方（室友）同學罩我：抓人的這台把自己在哪層、準確位置傳回去
            if mate or self.out:
                return
            p = g.player.position
            self.net.send({"t": "seen", "f": self.floor, "x": round(p.x, 1), "z": round(p.z, 1), "to": pid})
        elif t == "seen":
            f = m.get("f", "1F")
            g.show_hint(f"同學：「抓人的現在就在 {f} 這裡！」（小地圖驚嘆號，{int(COVER_SEEN)} 秒）", COVER_SEEN, level="report")
            self.ping(f, Vec3(m["x"], 0, m["z"]), COVER_SEEN)
        elif t == "near":
            f = m.get("f", "1F")
            g.show_hint(f"館員：「穿這樣的同學？好像在 {f} 那一帶。」（到 {f} 看小地圖上的驚嘆號）", 5, level="report")
            self.ping(f, Vec3(m["x"], 0, m["z"]), 20)
        elif t == "toilet":
            if self.cctv is not None:
                f = m.get("f", "1F")
                g.show_hint(f"（監視器）有人走進 {f} 的廁所了……", 3, level="report")
                if f in self.toilets:
                    self.ping(f, cell_pos(*self.toilets[f]["cell"]), 6)
        elif t == "clones":         # 對方（影分身）開技：這台也變出兩個分身，照同樣的方向跑
            self.spawn_clones(m["f"], m["x"], m["z"], m["d"], m["o"], owner=pid, mode=m.get("m", "walk"))
        elif t == "clones_gone":    # 抓人的抓到分身：那個人的分身全部散掉
            owner = m.get("owner")
            for c in self.clones:
                if c.get("owner") == owner:
                    self.puff(c["f"], c["n"].root.position)
            self.clear_clones(owner)
            if owner == self.me:
                self.g.show_hint("抓人的撲向分身，愣住了！快走。", 2, level="good")
        elif t == "outfit":
            if pr.avatar is not None and pr.avatar is not g.librarian:
                dress_outfit(pr.avatar, tuple(m["o"]))
        elif t == "end":
            if self.over and not self.host and pid == 0 and m["w"] != self.winner and self.winner is not None:
                # 兩台幾乎同時判定結束、結果不一樣（例如室友剛逃出去、同時被抓到）→ 以房主那台為準
                self.winner = m["w"]
                self.head, self.why = self.head_for(m["w"]), m["why"]
                self.draw_result()
            else:
                self.finish(m["w"], m["why"], send=False)
        elif t == "stats":
            pr.stats = m.get("s")
            self.draw_result()
        elif t == "again":
            pr.again = "swap" if m.get("swap") else "same"
            self.draw_result()
            self.check_again()
        elif t in ("lobby", "start") and self.over:       # 房主說：再來一局
            self.hand_back(m)
        elif t in ("lost", "bye"):
            if pid == 0 or pr is None or (self.host and not self.net.connected):     # 跟房主斷線：整局結束
                if not self.over:
                    self.finish(None, "跟房主斷線了，連線中斷。" if len(self.roster) > 2 else "對方離開了，連線中斷。", send=False)
                else:
                    self.gone = True
                    self.draw_result()
                return
            pr.left = True
            if pr.avatar is not None:
                pr.avatar.root.enabled = False
            if self.over:
                self.draw_result()
                return
            if not self.foes():
                self.finish(None, "對手都離開了，連線中斷。" if len(self.roster) > 2 else "對方離開了，連線中斷。")
                return
            g.show_hint(f"{'隊友' if mate else ROLE_NAME.get(pr.role, '')}離開了遊戲。", 3, level="report")
            pr.out = True
            self.check_go()
            self.after_out()

    def finish(self, winner, why, send=True):
        if self.over:
            return
        self.over = True
        g = self.g
        if self.cctv is not None:
            self.close_cctv()
        if send:
            self.net.send({"t": "end", "w": winner, "why": why})
        self.cover.enabled = self.cover_text.enabled = False
        self.book_screen.enabled = False
        self.close_brief()
        self.doing = None
        g.dialog.reset()
        self.task_bg.enabled = self.task_bar.enabled = self.task_text.enabled = False
        g.bang.enabled = False
        self.skill_text.enabled = self.skill_bg.enabled = False
        self.hud.show(False)
        g.cleared = True
        g.player.speed = 0
        g.player.camera_pivot.rotation_z = 0
        g.update_prompt(off=True)
        self.winner = winner
        head = self.head_for(winner)
        g.play("chime")
        self.head, self.why = head, why
        self.gone = winner is None
        if not self.gone:
            self.net.send({"t": "stats", "s": self.my_stats()})
        self.draw_result()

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

    def want_again(self, swap=False):
        """R：同一邊再來一局；T：換邊再來一局（使用者 12/3）。兩邊選的要一樣才開始，按錯可以再按另一個改。"""
        pick = "swap" if swap else "same"
        if not self.over or self.gone or self.again_me == pick or self.handed or any(p.left for p in self.peers.values()):
            return
        self.again_me = pick
        self.net.send({"t": "again", "swap": swap})
        self.draw_result()
        self.check_again()

    def check_again(self):
        """兩邊都按了 R：房主決定新的種子，叫兩邊回選角大廳（巡館模式直接開始）。"""
        if not (self.again_me and self.host and all(p.again == self.again_me and not p.left for p in self.peers.values())):
            return
        seed = random.randrange(1, 10 ** 9)
        roster = swap_roster(self.roster) if self.again_me == "swap" else dict(self.roster)
        m = {"t": "lobby" if self.mode == "hide" else "start", "seed": seed, "mode": self.mode,
             "roster": {str(k): v for k, v in roster.items()}, "need": self.need}
        for pid in self.peers:
            self.net.send(dict(m, role=roster[pid], to=pid))
        self.hand_back(dict(m, role=roster[self.me]))

    def hand_back(self, m):
        """把連線交還給雙人面板，收掉這局，回選角大廳（或直接開新局）。"""
        duo, net = self.g.duo, self.net
        self.handed = True
        self.g.to_lobby(keep_net=True)
        duo.net = net
        duo.mode = m["mode"]
        duo.roster = {int(k): v for k, v in (m.get("roster") or {}).items()} or None
        duo.need = m.get("need", self.need)
        if m["t"] == "lobby":
            duo.enter_pick(m["role"], m["seed"], m["mode"])
        else:
            duo.begin(m["role"], m["seed"], m["mode"])

    def stop(self, keep_net=False):
        for a in self.ears.values():
            try:
                a.stop(destroy=True)
            except Exception:
                pass
        self.ears = {}
        for a in self.clone_ears:
            try:
                a.stop(destroy=True)
            except Exception:
                pass
        self.clone_ears = []
        self.clear_clones()
        for tr in list(self.traps):
            self.remove_trap(tr["id"])
        fastops.bulk_destroy(self.puffs)
        self.puffs = []
        if not keep_net:
            self.net.close()
        if self.result is not None:
            fastops.bulk_destroy([self.result])
            self.result = None
        for b in getattr(self, "btns", None) or []:
            destroy(b)
        self.btns = None
        if self.cctv is not None:
            self.close_cctv()
        g = self.g
        g.dialog.reset()
        for pr in self.peers.values():
            if pr.avatar and pr.avatar is not g.librarian:
                fastops.bulk_destroy(fastops._descendants(pr.avatar.root) + [pr.avatar.root])
            pr.avatar = None
        for crowd in self.crowds.values():
            crowd.clear()
        self.crowds = {}
        doomed = []
        for e in list(self.roots.values()) + list(self.puddles.values()) + self.books:
            doomed += fastops._descendants(e) + [e]
        fastops.bulk_destroy(doomed)
        self.roots, self.puddles, self.books = {}, {}, []
        if self.beam is not None:
            fastops.bulk_destroy([self.beam])
            self.beam = None
        g.bang.enabled = False
        for e in (self.cover, self.cover_text, self.brief, self.book_screen, self.cctv_tint, self.cctv_text,
                  self.task_bg, self.task_bar, self.task_text, self.skill_text, self.skill_bg):
            e.enabled = False
        for bg, t in self.slots:
            bg.enabled = t.enabled = False
        self.hud.show(False)
        for e in (g.clock_text, g.goal_text, g.look_text):
            e.enabled = True
        g.player.camera_pivot.rotation_z = 0
        g.minimap.mark(None)
        g.minimap.mark_more([])
        self.pings = []
        g.librarian.root.enabled = True
        g.hide_note()


class DuoPanel:
    """連線的流程：選模式 → 開房間（選邊、幾對幾、幾份考古題）／加入（自動找到的房間或輸入 IP）→ 等人到齊 → 選角大廳 → 開始。
    畫面由 menu.Lobby 畫（duo_mode／duo_room／duo_wait），這裡只管連線和狀態。
    多人（使用者 12/13）：躲貓貓最多 4 人（1 對 1、1 鬼對 2／3 室友、2 鬼對 2 室友）；巡館還是 2 人。"""

    def __init__(self, lobby, game):
        self.lobby, self.game = lobby, game
        self.net = None
        self.scanner = None
        self.mode = "hide"
        self.my_role = "catcher"
        self.host_pick = 0           # 開房間時要當哪一邊（MODES[mode] 的第幾個）
        self.combo_i = 0             # COMBOS 的第幾個
        self.need = NEED
        self.roster = None           # 編號 → 角色
        self.joined = []             # 房主：已經加入的人（編號）
        self.size = 2
        self.ip_text = "192.168."
        self.status = ""
        self.waiting = None          # "host"：開好房間等人；"join"：連線中
        self.join_ip = None
        self._ip = None
        self.picking = False
        self.picks = {}              # 編號 → {"c": 角色, "ready", "chosen"}
        self.char = None
        self.ready_me = False
        self.root = Entity(enabled=False)       # 舊程式（測試腳本）會碰到：留一個空的
        from pickroom import PickRoom
        self.room = PickRoom(game)      # 3D 選角大廳（使用者：做成真的大廳，走到角色前按 E）
        self.driver = Entity(update=self.update)

    # 舊名字（選角大廳、測試用）
    @property
    def ready_them(self):
        return bool(self.picks) and all(v["ready"] for v in self.picks.values())

    @property
    def their_chosen(self):
        return bool(self.picks) and all(v["chosen"] for v in self.picks.values())

    @property
    def combo(self):
        return COMBOS[self.combo_i] if self.mode == "hide" else (1, 1)

    def my_ip(self):
        if self._ip is None:
            self._ip = local_ip()
        return self._ip

    def room_list(self):
        if not self.scanner:
            return []
        return [r for r in self.scanner.list() if r[0] != self.my_ip()] or \
            [r for r in self.scanner.list()]

    def type_ip(self, ch):
        if ch is None:
            self.ip_text = self.ip_text[:-1]
        elif len(self.ip_text) < 15:
            self.ip_text += ch
        self.lobby.dirty = True

    def pick(self, mode):
        if self.net and mode != self.mode:      # 換模式：已經開好的房間關掉，重新開
            self.net.close()
            self.net = None
            self.waiting = None
        self.mode = mode
        self.status = ""

    def cycle_combo(self, step):
        self.combo_i = (self.combo_i + step) % len(COMBOS)
        self.lobby.dirty = True

    def cycle_need(self, step):
        k = NEED_CHOICES.index(self.need) if self.need in NEED_CHOICES else 1
        self.need = NEED_CHOICES[(k + step) % len(NEED_CHOICES)]
        self.lobby.dirty = True

    def open(self, status=""):
        """從主選單進來：先選模式。"""
        self.status = status
        self.lobby.sel["duo_mode"] = 0 if self.mode == "hide" else 1
        self.lobby.go("duo_mode")

    def cancel(self):
        if self.net:
            self.net.close()
            self.net = None
        self.waiting = None
        self.picking = False
        self.joined = []
        self.status = ""

    def stop_scan(self):
        if self.scanner:
            self.scanner.close()
            self.scanner = None

    # ---------- 選角大廳 ----------
    def enter_pick(self, role, seed, mode):
        self.picking = True
        self.waiting = None
        self.stop_scan()
        self.pick_role, self.pick_seed, self.pick_mode = role, seed, mode
        self.keys = list(CHARS[role])
        self.char = self.keys[0]
        self.ready_me = False
        me = self.net.pid if self.net else 0
        if not self.roster:
            a, b = MODES[mode]
            self.roster = {me: role, 1 - me if me in (0, 1) else 0: b if role == a else a}
        self.picks = {pid: {"c": None, "ready": False, "chosen": False} for pid in self.roster if pid != me}
        self.lobby.hide()
        self.room.enter(self)
        self.refresh_pick()

    def peer_rows(self):
        """選角大廳上方：其他每個人的狀態 [(名字, 選好了沒, 準備好了沒)]。"""
        me = self.net.pid if self.net else 0
        out = []
        count = {}
        for pid in sorted(self.picks):
            role = self.roster.get(pid, "?")
            count[role] = count.get(role, 0) + 1
            many = sum(1 for k, v in self.roster.items() if v == role and k != me) > 1
            name = ("隊友" if role == self.pick_role else ROLE_NAME.get(role, "對方")) + (str(count[role]) if many else "")
            v = self.picks[pid]
            out.append((name, v["chosen"], v["ready"]))
        return out

    def back_to_room(self, status):
        self.game.to_lobby()
        self.lobby.show("duo_room")
        self.status = status
        self.lobby.dirty = True

    def leave_room(self):
        """在 3D 選角大廳按 Esc：斷線、回到雙人連線的開房／加入畫面。"""
        self.room.exit()
        if self.net:
            self.net.close()
            self.net = None
        self.picking = False
        self.back_to_room("你離開了選角大廳。")

    def refresh_pick(self):
        self.room.refresh()

    def choose(self, i):
        if self.ready_me:
            return
        self.char = self.keys[i]
        self.send_pick()

    def toggle_ready(self):
        self.ready_me = not self.ready_me
        self.send_pick()
        self.check_both()

    def send_pick(self):
        if self.net:
            self.net.send({"t": "char", "c": self.char, "ready": self.ready_me, "chosen": self.room.chosen})
        self.refresh_pick()

    def check_both(self):
        if self.net and self.net.is_host and self.ready_me and self.ready_them:
            chars = {str(k): v["c"] for k, v in self.picks.items()}
            chars[str(self.net.pid)] = self.char
            m = {"t": "start", "seed": self.pick_seed, "mode": self.pick_mode, "need": self.need,
                 "roster": {str(k): v for k, v in self.roster.items()}, "chars": chars}
            for pid in self.picks:
                self.net.send(dict(m, role=self.roster[pid], to=pid))
            self.begin(self.pick_role, self.pick_seed, self.pick_mode, chars)

    def fresh(self):
        if self.net:
            self.net.close()
        self.net = Net()
        return self.net

    def host(self, k):
        role = MODES[self.mode][k]
        self.my_role = role
        self.stop_scan()
        nc, nr = self.combo
        self.size = nc + nr
        self.joined = []
        self.roster = None
        info = {"name": host_name(), "mode": self.mode, "role": role, "size": self.size,
                "combo": [nc, nr], "need": self.need}
        try:
            self.fresh().host(info, max_peers=self.size - 1)
        except OSError as e:
            self.net = None
            self.status = f"開不了房間：{e.strerror or e}"
            self.lobby.dirty = True
            return
        self.waiting = "host"
        self.status = ""
        if self.lobby.root.enabled:
            self.lobby.go("duo_wait")

    def search(self):
        """自動找第一個房間直接加入（測試腳本用；畫面上是列出房間讓人點）。"""
        self.fresh().search()
        self.status = "找房間中……（最多 6 秒）"

    def join(self, ip=None):
        ip = (ip or self.ip_text).strip()
        if ip.count(".") != 3 or not all(p.isdigit() for p in ip.split(".")):
            self.status = "IP 格式不對，例如 192.168.0.12"
            self.lobby.dirty = True
            return
        self.stop_scan()
        self.roster = None
        self.fresh().join(ip)
        self.waiting = "join"
        self.join_ip = ip
        self.status = f"連線到 {ip} 中……"
        if self.lobby.root.enabled:
            self.lobby.go("duo_wait")

    def all_in(self):
        """房主：人到齊了 → 分配角色，大家一起進選角大廳（巡館直接開始）。"""
        net = self.net
        net.seal()
        seed = random.randrange(1, 10 ** 9)
        others = sorted(self.joined)
        base = roster_roles(self.my_role, self.combo, len(others) + 1)
        self.roster = {0: self.my_role, **{pid: base[k + 1] for k, pid in enumerate(others)}}
        m = {"seed": seed, "mode": self.mode, "need": self.need,
             "roster": {str(k): v for k, v in self.roster.items()}}
        if self.mode == "hide":     # 躲貓貓：先進選角大廳
            for pid in others:
                net.send(dict(m, t="lobby", role=self.roster[pid], to=pid))
            self.enter_pick(self.my_role, seed, self.mode)
        else:
            for pid in others:
                net.send(dict(m, t="start", role=self.roster[pid], to=pid))
            self.begin(self.my_role, seed, self.mode)

    def update(self):
        # 停在「開房間／加入」畫面時一直找房間
        on_room = self.lobby.root.enabled and self.lobby.screen == "duo_room"
        if on_room and not self.scanner and not self.net:
            self.scanner = Scanner()
        elif not on_room and self.scanner:
            self.stop_scan()
        if self.scanner and self.scanner.error and not self.status:
            self.status = self.scanner.error
        while self.net:
            try:
                m = self.net.inbox.get_nowait()
            except Exception:
                return
            t = m.get("t")
            src = m.get("from")
            if t == "joined":           # 我是房主：有人進來了
                if src not in self.joined:
                    self.joined.append(src)
                n = len(self.joined) + 1
                self.net.send({"t": "count", "n": n, "size": self.size})
                self.status = f"{n}/{self.size} 人"
                self.lobby.dirty = True
                if n >= self.size:
                    self.all_in()
            elif t == "count":
                self.status = f"連上了！房間 {m['n']}/{m['size']} 人，等其他人加入……"
                self.lobby.dirty = True
            elif t == "welcome":
                self.status = "連上了！等其他人加入……"
                self.lobby.dirty = True
            elif t == "lobby":
                self.roster = {int(k): v for k, v in (m.get("roster") or {}).items()} or None
                self.need = m.get("need", NEED)
                self.enter_pick(m["role"], m["seed"], m["mode"])
            elif t == "char":
                if src in self.picks:
                    self.picks[src] = {"c": m.get("c"), "ready": bool(m.get("ready")), "chosen": bool(m.get("chosen"))}
                if self.picking:
                    self.refresh_pick()
                    self.check_both()
            elif t == "lp":
                self.room.remote(m)
            elif t == "found":
                self.waiting, self.join_ip = "join", m["ip"]
                self.status = f"找到房間 {m['ip']}，連線中……"
            elif t == "connected":
                self.status = "連上了！等房主開始……"
            elif t == "start":
                if m.get("roster"):
                    self.roster = {int(k): v for k, v in m["roster"].items()}
                self.need = m.get("need", self.need)
                self.begin(m["role"], m["seed"], m.get("mode", "hide"), m.get("chars"))
            elif t == "fail":
                self.net.close()
                self.net = None
                self.waiting = None
                if self.lobby.root.enabled and self.lobby.screen == "duo_wait":
                    self.lobby.go("duo_room", sound=False)
                self.status = m["why"]
                self.lobby.dirty = True
            elif t in ("lost", "bye"):
                host_gone = not self.net.is_host and (src in (None, 0) or t == "lost")
                if self.net.is_host and self.waiting == "host" and not self.picking:     # 還在等人：有人走了就少一個
                    if src in self.joined:
                        self.joined.remove(src)
                    n = len(self.joined) + 1
                    self.net.send({"t": "count", "n": n, "size": self.size})
                    self.status = f"{n}/{self.size} 人"
                    self.lobby.dirty = True
                    continue
                if not host_gone and not self.picking:     # 加入的人：等人時別人走了，房主會更新人數
                    continue
                self.net.close()
                self.net = None
                self.waiting = None
                why = "房主離開了。" if host_gone else "有人斷線了，回到開房間畫面。"
                if self.picking:
                    self.picking = False
                    self.room.exit()
                    self.back_to_room(why if len(self.roster or {}) > 2 else "對方斷線了。")
                else:
                    if self.lobby.root.enabled and self.lobby.screen == "duo_wait":
                        self.lobby.go("duo_room", sound=False)
                    self.status = "對方斷線了。" if len(self.roster or {}) <= 2 else why
                    self.lobby.dirty = True

    def begin(self, role, seed, mode, chars=None):
        net, self.net = self.net, None       # 連線交給遊戲，大廳不再收訊息
        char = self.char if self.picking else None
        if chars is None:
            chars = {str(k): v["c"] for k, v in self.picks.items()}
        self.picking = False
        self.room.exit()
        self.waiting = None
        self.stop_scan()
        self.lobby.hide()
        self.game.start_versus(net, role, seed, mode, char, roster=self.roster, chars=chars, need=self.need)
