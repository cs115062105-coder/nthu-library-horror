"""雙人模式共用的常數、角色資料和小工具（從 versus.py 拆出來）。"""
from ursina import Vec3

from lang import EN, L

FLOORS = ["1F", "2F", "3F", "4F", "5F", "6F"]
UPPER = FLOORS[1:]
MODES = {"hide": ("roommate", "catcher"), "patrol": ("catcher", "librarian")}
MODE_NAME = {"hide": L("躲貓貓：偷卷室友 vs 抓人的", "Hide & Seek: Sneaky Roommate vs Catcher"),
             "patrol": L("巡館：抓人的 vs 館員", "Patrol: Catcher vs Librarian")}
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
ROLE_NAME = {"catcher": L("抓人的", "Catcher"), "roommate": L("偷卷室友", "Roommate"), "librarian": L("館員", "Librarian")}
ITEM_NAME = {"water": L("一瓶水", "Water Bottle"), "boost": L("腎上腺素", "Adrenaline"), "book": L("一本書", "Book"),
             "ask": L("問館員", "Ask Librarian"), "cover": L("同學罩我", "Cover Me")}
TOILET_USES = 2
# 躲貓貓的偷卷任務：每層一個，室友做完 NEED 個再從出口溜出去就贏（使用者：改室友的獲勝機制，每層放任務）
# 使用者：任務不要做成站點（太像第五人格）→ 改成「翻書櫃找考古題」：每層只知道大概哪一排，要一格一格翻
# 使用者（12/2）：第一次玩的看不懂「找錯格」→ 改回站點：驚嘆號那格書櫃按 E 翻 4 秒，直接答題
TASKS = {"1F": L("別人忘在閱覽桌上的普物考古題", "physics past exam left on a reading desk"),
         "2F": L("夾在期刊裡的考古題", "past exam tucked in a journal"),
         "3F": L("離散數學的考古題", "discrete math past exam"),
         "4F": L("老師指定參考書裡的筆記", "notes in the course reserve book"),
         "5F": L("微積分解答本", "calculus solution manual"), "6F": L("原文書裡的期末重點", "final exam notes in a textbook")}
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
# 使用者 12/20：技能說明改短且明確（新手看不完）→ 選角卡只放這兩行：被動一句、Q 一句；CHARS 裡的長說明變成卡片下方的小字「詳細」
SHORT = {
    "senior": ("", "看室友在哪層、大概哪一帶"),
    "athlete": ("跑得快、耳朵靈", "10 秒跑超快"),
    "guard": ("", "鎖住這層樓梯電梯，還知道室友在不在"),
    "stalker": ("", "藏感應器，室友踩到會通報你、他還會變慢"),
    "dresser": ("", "變成旁邊路人的穿著"),
    "faker": ("被探查時給假樓層", "下次通報多一個假樓層"),
    "nerd": ("翻書快、坐著超像路人", "下一題只剩 2 選 1"),
    "shy": ("", "6 秒內鬼看不到、聽不到你"),
    "twin": ("", "跟路人換位置，再變出 2 個分身"),
    "worker": ("", "站著 5 秒，直接傳到上下層"),
}


SHORT_EN = {
    "senior": ("", "See which floor the roommate is on, roughly where"),
    "athlete": ("Fast legs, sharp ears", "Sprint super fast for 10 s"),
    "guard": ("", "Lock this floor's stairs and lift, and learn if the roommate is here"),
    "stalker": ("", "Hide a sensor: it alerts you and slows the roommate"),
    "dresser": ("", "Copy the outfit of the nearest student"),
    "faker": ("Scans on you show a fake floor", "Your next alert shows an extra fake floor"),
    "nerd": ("Searches fast, looks just like a reader", "Next question has only 2 choices"),
    "shy": ("", "Invisible and silent to the catcher for 6 s"),
    "twin": ("", "Swap places with a lookalike and spawn 2 clones"),
    "worker": ("", "Stand still 5 s, then appear on another floor"),
}
def short_lines(key, skill):
    passive, q = SHORT.get(key, ("", ""))
    return ([L(f"被動：{passive}", f"Passive: {passive}")] if passive else []) + ([f"Q {skill}{L('：', ': ')}{q}"] if q else [])


TAGS = {"senior": "全圖探查・找人核心", "athlete": "聽聲辨位・直線硬追", "guard": "封鎖樓層・關門抓人",
        "stalker": "佈置陷阱・守住動線", "dresser": "消除標記・混入人群", "faker": "假情報・騙過探查",
        "nerd": "極速偷卷・答錯不通報", "shy": "瞬間隱身・新手友善", "twin": "換位分身・甩掉追兵",
        "worker": "跨樓層移動・甩開守門"}
TAGS_EN = {"senior": "Map scan · core tracker", "athlete": "Hears steps · raw chaser", "guard": "Lock floors · trap them",
           "stalker": "Set traps · hold routes", "dresser": "Wipe marks · blend in", "faker": "Fake intel · fool scans",
           "nerd": "Fast cramming · silent misses", "shy": "Instant invisibility · beginner friendly",
           "twin": "Swap & clones · lose chasers", "worker": "Change floors · dodge guards"}
CHARS_EN = {
    "catcher": {"senior": ("Senior", "Scan", "Shows which floor the roommate is on and roughly where (a big area, 3 s). The roommate notices the scan. "
                           "If the Fibbing Junior fools you, you see 'signal glitch'.", 45),
                "athlete": ("Athlete", "Full Sprint", "Fastest legs and sharpest ears: always 10% faster, hears running from 30 m (others 22) "
                            "and even walking within 6 m. Press Q to sprint for 10 s at x1.6 run speed, cooldown only 35 s (1 s out of breath after).", 35),
                "guard": ("Hall Monitor", "Lockdown", "Locks this floor's stairs and lift for 20 s and tells you at once if the roommate is here "
                          "(empty floor refunds half the cooldown). For the first 10 s the roommate can't start an exam and the stairs/lift ring an alarm; "
                          "you run at 3.4 on this floor. The same floor can't be locked again for 30 s after it opens.", 50),
                "stalker": ("Ambusher", "Ambush", "Hide sensors at your feet: hold up to 2 (1 back every 18 s), up to 4 placed, each lasts 75 s "
                            "(invisible 2 s after placing). Roommate within 3.5 m: you get an alert, their outline glows through walls for 3 s "
                            "and they slow down for 2.5 s.", 0)},
    "roommate": {"dresser": ("Quick Changer", "Quick Change", "Instantly copy the jacket, hat and backpack of the nearest student on this floor for 30 s, "
                             "no toilet needed (works while seated). The moment you change, every ! marking you on the catcher's map disappears "
                             "and you run 30% faster for 2 s.", 45),
                 "faker": ("Fibbing Junior", "Frame", "A born liar: when the Senior scans you or the Librarian is asked, they get a fake floor "
                           "(after one lie, 35 s before you can lie again). Press Q before searching: your next exam alert shows two floors, "
                           "one real and one fake (stores one use).", 45),
                 "nerd": ("Bookworm", "Study Mode", "Best at blending in: when seated you read with your head down and don't follow anyone's gaze, "
                          "exactly like an NPC. Search a shelf in 3 s (others 4), a wrong answer gives a new question at once, and the catcher "
                          "gets your exam alert 4 s later. Others' wrong answers tell the catcher the floor; yours don't. "
                          "Q Study Mode: next search takes 2 s with only 2 choices; still wrong refunds the whole cooldown (max 2 per round).", 30),
                 "shy": ("Introvert", "Vanish", "For 6 s the catcher can't see you or hear your steps (not while seated or searching).", 50),
                 "twin": ("Doppelganger", "Split Up", "Poof: swap places with a random lookalike on this floor (if they're seated you take their seat), "
                          "and leave 2 clones behind. Used while walking: clones stroll like NPCs for 14 s; while running: they sprint off for 6 s. "
                          "Grabbing a clone is not a wrong grab, but stuns the catcher for 3 s and the clones vanish.", 45),
                 "worker": ("Library Aide", "Book Lift", "Press Q and stand still for 5 s (8 s for two floors), choose up or down with W/S "
                            "(max two floors), and arrive at about the same spot on that floor (10 s / 12 s if the stairs are locked).", 60)},
}
if EN:
    CHARS, SHORT, TAGS = CHARS_EN, SHORT_EN, TAGS_EN
STEPS = {"roommate": (L("用走的裝路人（跑步有聲音）", "Walk like an NPC (running is loud)"),
                      L("找「！」書櫃，答對拿考古題", "Find the ! shelf, answer to get the exam"),
                      L("拿齊後衝去出口（綠光）", "Then rush to the exit (green light)")),
         "catcher": (L("聽腳步、看通報找樓層", "Listen for steps, read alerts"),
                     L("動作怪的人，靠近按 E 抓", "Odd behaviour? Get close, press E"),
                     L("抓錯 2 次就輸！", "2 wrong grabs and you lose!"))}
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
BLOCKED = {("1F", "down"): L("B1 密集書庫：館員專用。", "B1 compact stacks: staff only."),
           ("6F", "up"): L("7F 是行政中心，不對外開放。", "7F is the admin office, closed to the public.")}

KEYS_TIP = {"roommate": L("WASD 走路　Shift 跑（會有腳步聲）　E 翻書櫃／坐下　1 2 道具　Q 技能　M 小地圖",
                         "WASD walk   Shift run (loud)   E search shelf / sit   1 2 items   Q skill   M map"),
            "catcher": L("WASD 走路　Shift 跑　E 抓人　1 2 道具　Q 技能　M 小地圖",
                        "WASD walk   Shift run   E grab   1 2 items   Q skill   M map"),
            "librarian": L("WASD 走路　E 盤查　1 2 道具　Q 技能　M 小地圖",
                          "WASD walk   E question   1 2 items   Q skill   M map")}
KEYS_TIP_TIME = 60
DEMO_AGAIN = 20       # Demo 模式：結算畫面幾秒後自動「同一邊再來」
DEMO_BACK = 8         # Demo 模式：對方斷線時幾秒後回開房畫面      # 開局後幾秒內畫面最下面顯示按鍵說明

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


HELP_EN = {
    "hide": ("2-4 computers on the same Wi-Fi or phone hotspot. One picks the mode and presses Host (catchers vs roommates, "
             "how many exams),\nthe others press Join or type the host's IP. Once everyone is in, you go to the character lobby. "
             "With more players the exams are shared and caught players spectate.\n\n"
             "Roommate: on every floor some students dress exactly like you. Each floor hides one exam in\n"
             "  the shelf with the !, press E to search for 4 s and answer its question (wrong = search again);\n"
             "  get 3 and sneak out the exit to win (the exit is a random floor 1F-6F, shown once you're done); "
             "survive to 22:00 (5 min) uncaught for a draw.\n"
             "Catcher: eyes closed for the first 10 s, then search each floor for anyone acting odd and press E. "
             "2 wrong grabs and you lose (5 s cooldown after a wrong grab).\n"
             "Items (keys 1, 2): spill water to trip people, adrenaline to speed up, throw a book to block sight."),
    "patrol": ("Two computers on the same Wi-Fi or phone hotspot. One picks the mode and presses Host,\n"
               "the other presses Find Rooms or types the host's IP. All floors 1F-6F are open.\n\n"
               "Catcher: the AI roommate is on one of 2F-6F. Spot them by their outfit and grab them, but act like a normal student.\n"
               "  Every floor has a toilet to change clothes (2 times). Grabbing the wrong person alerts the librarian.\n"
               "Librarian: find the catcher hiding in the crowd, E to question, 3 mistakes and you lose.\n"
               "  The 1F CCTV room shows every camera; lasting until closing (7 min) also wins."),
}
if EN:
    HELP = HELP_EN


def angle_lerp(a, b, t):
    d = (b - a + 180) % 360 - 180
    return a + d * t


def wear(outfit):
    jacket, hat, bag = outfit
    if EN:
        from lang import outfit_en
        return f"{outfit_en(jacket)} jacket, {outfit_en(hat)}, {outfit_en(bag)} backpack"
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
    return L(f"{nc} 鬼對 {nr} 室友" if nc + nr > 2 else "1 對 1",
             f"{nc} catcher{'s' if nc > 1 else ''} vs {nr} roommate{'s' if nr > 1 else ''}" if nc + nr > 2 else "1 vs 1")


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
