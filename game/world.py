"""把格子地圖蓋成 3D 的清大總圖。

樓層照總圖官網的樓層導覽（https://www.lib.nthu.edu.tw/library/libtour.html）：
1F 借還書、自助取書、閱報區、清沙龍；2F 期刊、學位論文、校史展示、電腦教室；
3F 視聽、語言學習、小舞台、發呆區；4F 中文圖書 000–499、清華書房、清華故事牆；
5F 中文圖書 500–999；6F 西文圖書；B1 密集書庫。每層是 FLOORS 裡的一張格子圖。
"""
import os
import math
from pathlib import Path
import random
import time as _time

from PIL import Image
from ursina import Entity, Mesh, Texture, Vec3, color, destroy, scene
from ursina.models.procedural.cone import Cone
from ursina.models.procedural.cylinder import Cylinder

import body
import fastops
import nav
from shading import lit_shader, person_shader
import textures as tx

PHOTOS = Path(__file__).parent / "photos"     # 從組員拍的影片截下來的材質

CELL = 2.0
WALL_H = 3.2
SHADE = 0.95    # 白天的圖書館：燈全開，只稍微壓一點亮度避免過曝

# #  牆          W  窗（看得到外面的月光）  B  開架書架    K  密集書庫
# T  閱覽桌      C  自習座位               S  總服務台    O  柱子
# G  玻璃隔間    R  感應閘門（可通過）      ,  大廳磨石子  .  地毯
# P  起點        M  館員起點               1–6 筆記       U/D 樓梯間往上／往下的門
# k  可移動的密集書架（由 banks 決定哪一道走道是開的）  x  斜面落地窗外面（只有看不見的碰撞，外觀由 curves 的玻璃牆負責）
# N  報紙／期刊架  E  展覽看板  Y  沙發  L  自助取書櫃  H  校史展板  Q  電腦桌  q  還開著的那台電腦
# V  視聽座位  v  還在播的那台  Z  小舞台  X  清華書房展示櫃  t  圓桌（輕學區）  h  一排排的椅子（清沙龍）
# k  白色電腦桌（電腦共學區）  m  整面期刊架  d  窗邊閱覽桌  c  白色圓沙發  J  影印機  w  深色木框玻璃櫃  g  電子看板
ORDER = ["B1", "1F", "2F", "3F", "4F", "5F", "6F"]

# 各層格子圖照圖書館官網的樓層平面圖排：西南邊是弧形落地窗，北邊一整排是公務區，樓梯間在北邊中間、電梯右邊（每層同一個位置）。
# 1F：照官網平面圖的像素座標換算（38.4 px = 1 格）：西南斜面是入口，左邊聯合櫃臺、北邊自助取書區、
#     中間圓形的知識集展區、東邊輕學區、南邊清沙龍和逗留點，樓梯間和電梯在北邊中間（自助借書機旁邊）。
LEVEL_1F = [
    "########UD################",
    "#...QQ.....LLLLLLLL.######",
    "#...................######",
    "#.S.................######",
    "#.S....N............######",
    "#.S.......QQQQ......######",
    "#.S..O....O....O....O....W",
    "#.S...............JJ...t.W",
    "#.S......M...............W",
    "#..g..................t..W",
    "x..N.....................W",
    "xx...O....O.........O..t.W",
    "xxx............E.........W",
    "xxxx...................1.W",
    "xxxx..................t..W",
    "xxxxx..P.................W",
    "xxxxxx....O....O....O..t.W",
    "xxxxxx...................W",
    "xxxxxxx.....Y...hhhh.t...W",
    "xxxxxxxx.....Y..hhhh.....W",
    "xxxxxxxx.................W",
    "xxxxxxxxx.O....O....######",
    "xxxxxxxxxx..........######",
    "xxxxxxxxxx################",
]
# 2F：照官網平面圖換算（32 px = 1 格，柱距 160 px = 5 格）：西北電腦教室和電腦共學區，西南一條弧形的校史展示區，
#     中間資訊島，北邊熱門書刊，東邊現期期刊和窗邊閱覽桌，南邊學位論文書架，樓梯間在北邊中間、電梯右邊（每層同一個位置）。
LEVEL_2F = [
    "########################################",
    "######.......###########################",
    "######.QQQQQq###########################",
    "######.......###########################",
    "######.QQQQQQ###########################",
    "######.......###########################",
    "#######.###.############################",
    "####.........#GGGG######################",
    "####.........#GT.G######################",
    "####.kkk.kkk.#G..G######################",
    "####.........#GGGG######################",
    "####....O....########UD#################",
    "####.........#..........mmmmmmmmmmmmll.W",
    "####.kkk.kkk..................c........W",
    "####.....................N.N.N.N.....d.W",
    "####.........#.......c.............c...W",
    "##############....O....O....O....O....OW",
    "######.............BBB..........BBB....W",
    "######....................c...c....c.d.W",
    "####xxxx......H.2...BBB......BBB.....d.W",
    "####xxxxxx...............M.............W",
    "####xxxxxxx....H..O....O....O....O....OW",
    "####xxxxxxxxx........c.............c...W",
    "####xxxxxxxxxx...H........c...c......d.W",
    "####xxxxxxxxxxx........BBB......BBB..d.W",
    "####xxxxxxxxxxxx.......................W",
    "####xxxxxxxxxxxxx.O....O....O....O....OW",
    "####xxxxxxxxxxxxxx........BBBBBB.......W",
    "####xxxxxxxxxxxxxx...H....BBBBBB.....d.W",
    "####xxxxxxxxxxxxxxx.......BBBBBB.P.....W",
    "####xxxxxxxxxxxxxxxx......BBBBBB.......W",
    "########################################",
]
# 3F：視聽媒體與聆賞、語言學習區、簡報練習室、討論室、小舞台、發呆區
LEVEL_3F = [
    "############################################",
    "###########....#.###########################",
    "###########....#.###########################",
    "###########.T....###########################",
    "###########....#.###########################",
    "###########....#.###########################",
    "################.###########################",
    "########....####.###########################",
    "########....####.###########################",
    "########....####.###########################",
    "########....####.########UD#################",
    "##########.#####.#####.....#################",
    "#..........................wwwwwwwwwwwwwwwwW",
    "#.............................S............W",
    "#.u.u..u..u.u..u..............S............W",
    "#.............................S........e...W",
    "#CCC5CCC.C..O....O....O....O....O....O.....W",
    "###########..............M...BBBBB.BBBBB.e.W",
    "#xxxxxxxxxx..................BBBBB.BBBBB...W",
    "#xxxxxxxxxxx.................BBBBB.BBBBB.e.W",
    "#xxxxxxxxxxxxx...............BBBBB.BBBBB...W",
    "#xxxxxxxxxxxxxxx.O....O....O....O....O.....W",
    "#xxxxxxxxxxxxxxxx............BBBBB.BBBBB.e.W",
    "#xxxxxxxxxxxxxxxxx...........BBBBB.BBBBB...W",
    "#xxxxxxxxxxxxxxxxxx..........BBBBB.BBBBB.e.W",
    "#xxxxxxxxxxxxxxxxxxx.........BBBBB.BBBBB...W",
    "#xxxxxxxxxxxxxxxxxxxx.O....O....O....O..e..W",
    "#xxxxxxxxxxxxxxxxxxxxx.....................W",
    "#xxxxxxxxxxxxxxxxxxxxx...................e.W",
    "#xxxxxxxxxxxxxxxxxxxxxx............O.......W",
    "#xxxxxxxxxxxxxxxxxxxxxxx............P......W",
    "############################################",
]
# 4F：中文圖書 000–499、閱覽區、討論室、清華書房、清華故事牆
LEVEL_4F = [
    "############################################",
    "#..#########################################",
    "#T.#########################################",
    "#..#########################################",
    "#.##########################################",
    "#.##########################################",
    "#.##########################################",
    "#.######.................###################",
    "#.######...n...n...n.....###################",
    "#.######.................###################",
    "#.######...n...n...n.....###################",
    "W.######....O....O....O##UD#################",
    "W.........6..................H.H.H.H...H...W",
    "W...n...n...n...n..........................W",
    "Wp.......................r........a.....a..W",
    "W...n...n...n...n.........................pW",
    "W.O....O....O....O....O....O....O....O.....W",
    "###########.................a..............W",
    "#xxxxxxxxxx...n..................BBBB.BBBB.W",
    "#xxxxxxxxxxx.....n.......M...n.............W",
    "#xxxxxxxxxxxxx...................BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxx.O....O....O....O....O.....W",
    "#xxxxxxxxxxxxxxxx.n.......a................W",
    "#xxxxxxxxxxxxxxxxx...............BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxxxxx..n.......n.............W",
    "#xxxxxxxxxxxxxxxxxxx.............BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxxxxxxx.O....O....O....O.....W",
    "#xxxxxxxxxxxxxxxxxxxxxn....................W",
    "#xxxxxxxxxxxxxxxxxxxxx......BBBB.BBBB...a.pW",
    "#xxxxxxxxxxxxxxxxxxxxxx.............P......W",
    "#xxxxxxxxxxxxxxxxxxxxxxx...................W",
    "#xxxxxxxxxxxxxxxxxxxxxxx...O....O....#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxx............#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxx...BBBB.BBBB#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxxx...........#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxxx...........#######",
    "###########################GGGGGGGGG.#######",
    "###########################................#",
    "###########################..............Y.#",
    "###########################..X.X..X....X...#",
    "###########################..............Y.#",
    "###########################................#",
    "############################################",
]
# 5F：中文圖書 500–999、閱覽區、資訊島、研究小間、討論室、影印室、藝想空間 I
# 6F：西文圖書、中文期刊合訂本、安靜閱覽區、研究小間、討論室、影印室、藝想空間 II
# 5F、6F 跟 4F 同一棟：外框、弧形落地窗、樓梯間都一樣。北邊不再是公務區，換成一大片閱覽區，
# 北牆和南邊是一間間研究小間，中間樓梯電梯核的西側是電梯廳（照 6F 實拍影片：黑色亮面牆、兩部電梯）。
LEVEL_5F = [
    "###########WWWWWWWWWWWWWWW##################",
    "#..#######..d.d.d.d.d.d.d.#T#T#T#T#T#T#T#T##",
    "#T.#######................GGGGGGGGGGGGGGGGG#",
    "##.#######..n..n..n..n..n.........BBB.BBBB.#",
    "#..#######..................n..n...........#",
    "#T.#######........................BBB.BBBB.#",
    "##.#######..O....O....###########....O.....#",
    "#..#####..............###########..........#",
    "##.#####..BB.BBBB.BBB...#########.BBB.BBBB.#",
    "#..#####................#########..........#",
    "##.#####..BB.BBBB.BBB...#########.BBB.BBBB.#",
    "W......O....O....O....###UD######....O.....#",
    "W..........................................W",
    "W...n...n...n..n...........................W",
    "Wp........................a.......a.....a..W",
    "W...n...n...n..n..........................pW",
    "W.O....O....O....O....O....O....O....O.....W",
    "###########.................a..............W",
    "#xxxxxxxxxx...n..................BBBB.BBBB.W",
    "#xxxxxxxxxxx.....n.......M...n.............W",
    "#xxxxxxxxxxxxx...................BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxx.O....O....O....O....O.....W",
    "#xxxxxxxxxxxxxxxx.n.......a................W",
    "#xxxxxxxxxxxxxxxxx...............BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxxxxx..n.......n.............W",
    "#xxxxxxxxxxxxxxxxxxx.............BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxxxxxxx.O....O....O....O.....W",
    "#xxxxxxxxxxxxxxxxxxxxxn....................W",
    "#xxxxxxxxxxxxxxxxxxxxx......n..n..n.....a.pW",
    "#xxxxxxxxxxxxxxxxxxxxxx.............P......W",
    "#xxxxxxxxxxxxxxxxxxxxxxx...................W",
    "#xxxxxxxxxxxxxxxxxxxxxxx...O....O....#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxx............#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxx....n....n..#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxxx...........#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxxx...........#######",
    "###########################O....O....#######",
    "###########################..n....n.......##",
    "###########################............n..##",
    "###########################....##.........##",
    "###########################....##..GGGGGGGG#",
    "###########################........T#T#T#T##",
    "############################WWWWWWW#########",
]
LEVEL_6F = [
    "###########WWWWWWWWWWWWWWW##################",
    "#..#######..d.d.d.d.d.d.d.#T#T#T#T#T#T#T#T##",
    "#T.#######................GGGGGGGGGGGGGGGGG#",
    "##.#######..n..n..n..n..n.........BBB.BBBB.#",
    "#..#######..................n..n..BBB......#",
    "#T.#######........................BBB.BBBB.#",
    "##.#######..O....O....###########....O.....#",
    "#..#####..............###########..........#",
    "##.#####..BB.BBBB.BBB...#########.BBB.BBBB.#",
    "#..#####..BB.BBBB.BBB...#########.BBB.BBBB.#",
    "##.#####..BB.BBBB.BBB...#########.BBB.BBBB.#",
    "W......O....O....O....###UD######....O.....#",
    "W..........................................W",
    "W................................BBBB.BBBB.W",
    "Wp...............................BBBB.BBBB.W",
    "W................................BBBB.BBBB.W",
    "W.O....O....O....O....O....O....O....O.....W",
    "###########................................W",
    "#xxxxxxxxxx...n.............BBBB.BBBB.BBBB.W",
    "#xxxxxxxxxxx.....n.......M..BBBB.BBBB.BBBB.W",
    "#xxxxxxxxxxxxx..............BBBB.BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxx.O....O....O....O....O.....W",
    "#xxxxxxxxxxxxxxxx.n.......a................W",
    "#xxxxxxxxxxxxxxxxx..........BBBB.BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxxxxx..n......BBBB.BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxxxxxx........BBBB.BBBB.BBBB.W",
    "#xxxxxxxxxxxxxxxxxxxx.O....O....O....O.....W",
    "#xxxxxxxxxxxxxxxxxxxxxn....................W",
    "#xxxxxxxxxxxxxxxxxxxxx......n..n..n.....a.pW",
    "#xxxxxxxxxxxxxxxxxxxxxx.............P......W",
    "#xxxxxxxxxxxxxxxxxxxxxxx...................W",
    "#xxxxxxxxxxxxxxxxxxxxxxx...O....O....#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxx............#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxx....n....n..#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxxx...........#######",
    "#xxxxxxxxxxxxxxxxxxxxxxxxx...........#######",
    "###########################O....O....#######",
    "###########################..n....n.......##",
    "###########################............n..##",
    "###########################....##.........##",
    "###########################....##..GGGGGGGG#",
    "###########################........T#T#T#T##",
    "############################WWWWWWW#########",
]
BLOCKED = set("#WBKTCSOGDUkNEYLHQqVvZXxthmdcuejnrapJwgl")

# B1 地下書庫：兩區可移動的密集書架。轉書架尾端的手輪，你站的那一道走道就會打開。
LEVEL_B1 = [
    "#U########################",
    "#P.......................#",
    "#..T4..O.......O.....T...#",
    "#........................#",
    "#........................#",
    "#..kkkkkkkk...kkkkkkkk...#",
    "#..kkkkkkkk...kkkkkkkk...#",
    "#..kkkkkkkk...kkkkkkkk...#",
    "#..kkkkkkkk...kkkkkkkk...#",
    "#..kkkkkkkk...kkkkkkkk...#",
    "#..kkkkkkkk...kkkkkkkk...#",
    "#........................#",
    "#.BBBBBB..BBBBBB..BBBBB..#",
    "#...........M............#",
    "##########################",
]
BANKS_B1 = [
    dict(name="A", col=3, row=5, length=6, aisle=0,
         labels=["000–099", "100–199", "200–299", "300–399", "400–449", "450–499", "500–509"]),
    dict(name="B", col=14, row=5, length=6, aisle=7,
         labels=["510–519", "520–529", "530–539", "540–549", "550–559", "560–569", "570–579"]),
]
EXAM_BOOK = ("B", 1)   # 考古題之書：B 區「520–529」那一櫃的右手邊

# 書架端板上的分類號（中國圖書分類法）
CALL_NUMBERS = ["000 總類", "100 哲學", "200 宗教", "300 自然科學", "400 應用科學",
                "500 社會科學", "600 中國史地", "700 世界史地", "800 語言文學",
                "900 藝術", "529 考試用書", "R 參考書"]

# 4F 清華故事牆
STORY_WALL = [("1925", "國學研究院：四大導師"), ("1931", "梅貽琦：大學者，有大師之謂也"),
              ("1956", "梅貽琦校長在新竹復校"), ("1962", "梅校長長眠於梅園"),
              ("2026", "這張合照最後一排，有人偷偷在讀微積分")]
HISTORY = [("1911", "清華學堂在北京成立"), ("1928", "改名國立清華大學"), ("1956", "在新竹建校"),
           ("1971", "成立大學部"), ("2013", "旺宏館（學習資源中心）啟用")]

def pane_arc(x0, x1, gap0, gap1, depth=3.0, top=0.5, n=24):
    """自助取書區的玻璃房：從北牆鼓出來的弧形玻璃（中間比較平），gap0–gap1 留一個入口。回傳入口左右兩段。"""
    def y(x):
        return top + depth * math.sin(math.pi * (x - x0) / (x1 - x0)) ** 0.4
    xs = [x0 + (x1 - x0) * i / n for i in range(n + 1)]
    left = [(x, y(x)) for x in xs if x < gap0] + [(gap0, y(gap0))]
    right = [(gap1, y(gap1))] + [(x, y(x)) for x in xs if x > gap1]
    left[0] = (x0, top)
    right[-1] = (x1, top)
    return left, right


def ellipse_pts(center, a, b, rot, a0, a1, n=14):
    """橢圓上從角度 a0 到 a1 的一段弧（格子座標，y 朝下）；rot 是長軸轉的角度。"""
    cx, cy = center
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        x, y = a * math.cos(t), b * math.sin(t)
        pts.append((round(cx + x * cr - y * sr, 2), round(cy + x * sr + y * cr, 2)))
    return pts


# 4F–6F 的地毯（6F 影片 IMG_5323）：走道是淺灰毛圈地毯，每排書架底下鋪一條深灰（書架前後各多出半公尺）
CARPET_UPPER = dict(tones=["f6_light", "f6_dark"], zones=[("shelves", 1, 0.5, 0.25)])

FLOORS = {
    "1F": dict(level=LEVEL_1F, floor="tile", banks=[], safe=set(),
               hanging={(3, 6): ("聯合櫃臺", "Service Counter"), (13, 4): ("自助取書區", "Smart Bookshelves · Self Pick-up"),
                        (11, 4): ("資訊島", "Information Retrieval"), (7, 3): ("新知 · 閱報", "New Arrivals · Newspapers"),
                        (15, 10): ("知識集 · 主題展", "The Circle · Exhibition"), (22, 10): ("輕學區", "Light Up Zone"),
                        (18, 17): ("清沙龍", "Idea Hub"), (12, 17): ("逗留點", "Meeting Point"),
                        (8, 14): ("入館服務", "Reception"), (8, 3): ("樓梯間 · 電梯", "Stairs · Elevator"), (3, 9): ("自助還書", "Book Drop")},
               posters=[((0, 5), (1, 0), "missing"), ((8, 0), (0, 1), "notice"), ((20, 4), (-1, 0), "missing"),
                        ((12, 23), (0, -1), "notice")],
               # 照 1F 實景照片：深灰地磚、白牆、白色平頂天花板配嵌燈、整面落地窗、淡紫色指示牌
               wall_tex="wallw", ceiling_tex="plaster", white=True, full_windows=True,
               sign_colors=((236, 236, 246), (72, 58, 128)),
               plank_ceiling=(0, 1, 4.6, 9.5),     # 聯合櫃臺上方的木條天花板
               grid_ceilings=[(20.5, 6, 25, 20.5), (14.5, 17.5, 20.5, 20.5)],   # 輕學區、清沙龍上方的深色格柵
               soffit=dict(center=(18, 22.5), radii=(3.2, 4.0, 4.8), a0=200, a1=340),   # 清沙龍一層層的弧形燈槽
               ropes=[[(7.2, 18.2), (7.9, 19.0), (8.6, 19.8)], [(9.8, 17.0), (10.6, 17.6)]],   # 入館閘門旁的紅色伸縮圍欄
               tvs=[((10, 16), (-1, 0))],          # 柱子上的公告螢幕
               stands=[(9, 17)],                   # 閘門旁的海報架（照入館閘門實拍）
               lift_doors=[(6, 0), (7, 0)],        # 樓梯間左邊兩部電梯（館員專用，按了不會動）
               # 照 1F 影片：新書展示桌、深藍桌巾小圓桌、自助取書區門口的「教師指定參考書」立牌、牆上的「恕」字、地上的葉子貼紙
               draped=[((8, 9), "books"), ((5, 12), "navy"), ((12, 20), "navy")],
               banners=[(11.9, 4.4, 10), (14.1, 4.4, -10)],
               frames=[((10, 0), (0, 1), "恕")],
               decals=[(9.5, 7.6, 20, 1.0), (19.5, 14.5, -35, 0.8)],
               # 1 秒一張的影片畫面：知識集東邊「我的人社超能力」白色展箱、旁邊的吉祥物立牌、地上的彩虹緞帶、圈裡的白色展示台
               # 0.5 秒一張再看：展箱其實在知識集「西邊」、背後是木條天花板和櫃臺，緞帶從黑地毯流到展箱腳下
               # 使用者在平面圖上圈的位置：知識集的西南邊緣（K 逗留點北邊）
               hss=dict(box=(12.0, 14.7, -138), mascots=[(11.2, 14.2, -150), (12.9, 15.4, -120), (11.5, 15.4, -140)],
                        ribbon=[(13.2, 13.7), (12.7, 14.1), (12.3, 14.4)]),
               # 使用者：出入口要像一點。照平面圖：斜面落地窗上兩扇門（出口在北、入口在南），
               # 往裡一點是一整排順著斜窗排的感應閘門
               gate_bank=dict(center=(6.31, 15.32), dir=(0.559, 0.829), n=5, step=0.6),   # 使用者：只有 4 道，出口 2、入口 2
               facade_doors=[((4.29, 14.83), "出口", "Exit"), ((6.04, 17.43), "入口", "Entrance")],
               plinths=[(16.6, 9.0), (12.6, 9.4)],
               pickup_gates=[(12.3, 13.7)],        # 自助取書區入口的紅白防盜門（接在玻璃房的開口兩邊）
               # 知識集：黑色地毯圓區、天花板上發光的白色環、從地上彎上去的白色弧形骨架、木色展示板
               circle=dict(center=(14.73, 11.6), radius=3.9, carpet=(38, 42, 64), halo=(0.95, 1.05, 1.35),
                           boards=[(11.7, 11.4, 90), (12.2, 13.3, 60), (13.5, 14.6, 25), (17.9, 14.0, -40)]),
               # 平面圖上的斜線和弧線（格子座標，可以有小數）：斜面落地窗、自助取書區的玻璃房、白色弧形矮櫃
               curves=[{'kind': 'glass', 'pts': [(1.58, 10.81), (9.4, 22.4)]},
                       {'kind': 'pane', 'pts': pane_arc(9.6, 19.4, 12.3, 13.7)[0]},
                       {'kind': 'pane', 'pts': pane_arc(9.6, 19.4, 12.3, 13.7)[1]},
                       {'kind': 'low', 'h': 0.55, 'pts': [(7.7, 7.56), (9.66, 6.91), (12.26, 5.73), (14.86, 5.21), (17.21, 5.34), (18.51, 5.99)]},
                       {'kind': 'exhibit', 'h': 2.3, 'pts': [(15.78, 9.79), (16.28, 10.2), (16.63, 10.74), (16.8, 11.36), (16.78, 12.01), (16.55, 12.61), (16.15, 13.12), (15.61, 13.48), (14.99, 13.66), (14.35, 13.64), (13.74, 13.42), (13.22, 13.03), (12.86, 12.5), (12.67, 11.88), (12.68, 11.23)]},
                       {'kind': 'low', 'h': 1.0, 'pts': [(8.22, 17.48), (7.95, 17.22), (7.84, 16.86), (7.9, 16.48), (8.13, 16.19), (8.48, 16.03), (8.86, 16.06), (9.18, 16.26), (9.37, 16.59), (9.38, 16.96), (9.21, 17.3)]}]),
    "2F": dict(big_history=True, glass_view="atrium",  # 使用者：玻璃外面是旺宏館內部（圖書館在旺宏館裡）
               level=LEVEL_2F, pillar_benches={(23, 26), (18, 16), (28, 21), (33, 16), (28, 16)}, island=((17.1, 15.75), 2.5, 1.6, -29), stools=8, carts=3, banks=[], safe=set(), lift_doors=[(19, 11), (20, 11)],
               wall_tex="wallw", ceiling_tex="plaster", white=True, band_windows=True,
               sign_colors=((236, 236, 246), (72, 58, 128)),
               shelf_labels=["學位論文 Theses"],
               # 照 2F 影片：論文書架側面的大紅牌、白黃兩色的多角形扶手椅、校史區的藍色校園模型和紫色水墨展板
               # 0.5 秒逐格（2:48–3:23）：現期期刊區（第 17、19、24 列）是腰高的白色矮書架，紅牌 2001…；論文區 R001–R011 排得很密
               low_rows={17, 19, 24}, lake_mural=(15, 17, 11),   # 影片 0:10–0:13：電梯旁一整面成功湖照片牆，前面木頭拱橋欄杆
               end_style="board", facet_chairs=True, white_shelves=True, shelf_fill="light", campus_model=(9.6, 17.4),
               ink_panels=[(16.4, 24.4, -42, "精神")],     # 影片 clip8 0–2s 的「精神」；原本長櫃前那塊「校史」影片裡沒有，會擋住櫃子上的字
               hanging={(21, 13): ("樓梯間 · 電梯", "Stairs · Elevator"), (9, 3): ("電腦教室", "Computer Lab II"),
                        (8, 8): ("電腦共學區", "Computer Lab I"), (15, 12): ("討論室", "Discussion Rooms"),
                        (16, 15): ("資訊島", "Information Retrieval"), (30, 13): ("熱門書刊區", "Popular Books and Periodicals"),
                        (30, 20): ("現期期刊", "Current Periodicals"), (25, 28): ("本校學位論文", "NTHU Theses"),
                        (11, 18): ("校史展示區", "University History")},
               posters=[((3, 10), (1, 0), "missing"), ((20, 31), (0, -1), "notice"), ((13, 15), (1, 0), "missing")],
               # 照 2F 實景照片：灰色條紋地毯、校史展示區的木條天花板、電腦教室的方格天花板、窗邊的格柵天花板
               slat_band=1.3,    # 影片 clip7 10–16s：深咖啡木條天花板只在「校史展示區」長櫃上方那一帶，其他地方是白色天花板
               ceiling_regions=[("ceiling", 5.5, 0.5, 12.5, 5.5)],
               grid_ceilings=[(34.5, 11.5, 39, 30.5), (25, 27, 33, 31), (28.5, 16.6, 34.5, 19.6), (19, 16.6, 23.5, 19.6)],   # 論文區、矮書架上方黑色格柵（影片 clip6、clip9）
               # 地毯（影片 clip4–9）：一片片條紋長條磚。走道米灰；每組沙發、矮書架、論文區、沿著玻璃的校史區底下是深炭灰；
               # 電腦區和東邊窗前閱覽桌那一帶中灰；期刊牆前的走道嵌一條深色長條
               carpet=dict(tones=["f2_light", "f2_dark", "f2_mid"], zones=[
                   ("rect", 2, 3.5, 0.5, 13.5, 16.5), ("rect", 2, 35.6, 11.5, 39.5, 31.5), ("cells", 1, "x", (0, 0)),
                   ("band", 1, [(5.5, 16.6), (13.0, 16.6), (13.24, 16.19), (17.22, 19.26), (18.87, 20.85), (21.47, 23.9), (22.79, 25.78), (25.46, 30.79), (25.6, 30.6)]),
                   ("rect", 1, 24.5, 26.5, 32.5, 30.5), ("shelves", 1, 0.5, 0.25), ("cells", 1, "c", (0.9, 0.75)),
                   ("rect", 1, 23.5, 13.25, 29.5, 13.5)]),
               tri_lights=[(6, 8), (10, 8), (6, 12), (10, 12), (8, 14)],
               label_counter=dict(a=(7.6, 18.0), b=(11.6, 19.6), lines=("校史展示區", "University History")),
               # 影片 0:20–0:34 電腦共學區：一排排白色電腦長桌、鋪綠格子桌巾的圓桌、海報板、左手邊一道霧面玻璃牆
               check_tables=[(6.0, 11.0), (10.5, 11.0)], poster_boards=[(12.4, 7.6, 225), (4.6, 15.2, 45)],
               frost_wall=((4.45, 7.4), (4.45, 15.2)),     # 走進來左手邊（西牆）那道霧面玻璃
               # 影片 0:37–2:03 校史展示區（沿著弧形玻璃）：校園模型旁的白色圓展示櫃、梅貽琦校長與梅園玻璃展示牆、玻璃展示桌
               round_cases=[(7.4, 17.0), (12.6, 17.6)], mei_wall=((12.6, 20.0), (14.2, 21.6)),
               glass_tables=[(16.6, 19.6, -40), (20.8, 24.6, -45)],
               pillar_light=True, fire_signs=True,
               mural=dict(row=16, door=7, c0=8, c1=13),     # 影片 clip4 0s：藍色圓台後面那面北牆
               curves=[{'kind': 'glass', 'pts': [[5.41, 17.71], [6.39, 18.11], [7.34, 18.55], [8.28, 19.03], [9.2, 19.54], [10.1, 20.08], [10.98, 20.66], [11.84, 21.27], [12.68, 21.92], [13.48, 22.59], [14.27, 23.29], [15.02, 24.03], [15.75, 24.79], [16.45, 25.58], [17.12, 26.39], [17.75, 27.23], [18.36, 28.09], [18.93, 28.97], [19.47, 29.88], [19.97, 30.8], [20.44, 31.75]]},
                       {'kind': 'histwall', 'h': 2.4, 'pts': [[13.24, 16.19], [13.93, 16.66], [14.62, 17.14], [15.29, 17.65], [15.94, 18.17], [16.59, 18.7], [17.22, 19.26]]},
                       {'kind': 'histwall', 'h': 2.4, 'pts': [[18.87, 20.85], [19.42, 21.44], [19.95, 22.03], [20.48, 22.64], [20.98, 23.27], [21.47, 23.9]]},
                       {'kind': 'histwall', 'h': 2.4, 'pts': [[22.79, 25.78], [23.29, 26.58], [23.78, 27.4], [24.23, 28.23], [24.67, 29.07], [25.07, 29.92], [25.46, 30.79]]},
                       {'kind': 'glow', 'h': 2.6, 'pts': ellipse_pts((18.0, 26.0), 1.9, 1.9, 0, 225, 385)},    # 校史展示區發光的弧牆
                       {'kind': 'low', 'h': 1.0, 'pts': ellipse_pts((17.1, 15.75), 2.5, 1.6, -29, 35, 145)},   # 資訊島的橢圓矮櫃
                       {'kind': 'low', 'h': 1.0, 'pts': ellipse_pts((17.1, 15.75), 2.5, 1.6, -29, 215, 325)}]),
    "3F": dict(av_line=dict(center=(-1.35, 44.0), R=31.0, mid=-43.0, modules=5),   # 雙人聆賞席：沿著落地窗排一直線（R 30.2→31 讓後面柱子旁留得出走道）
               # 排法（使用者說的）：沙發 玻璃 沙發 電視電視 沙發 玻璃 沙發 …
               level=LEVEL_3F, island=((21.08, 15.79), 2.3, 1.4, 25), stools=8, carts=3, banks=[], safe=set(), lift_doors=[(23, 10), (24, 10)],
               wall_tex="wallw", ceiling_tex="plaster", white=True, band_windows=True, white_shelves=True,
               sign_colors=((236, 236, 246), (72, 58, 128)), blind_col=(58, 58, 64, 240),
               shelf_labels=["DVD 影片", "CD 音樂"], shelf_fill="dvd", label_colors=((232, 104, 30), (255, 255, 255)),
               end_style="blue", end_color=(236, 150, 30),     # 第二批影片：側板霧面玻璃配橘黃邊條
               grid_ceilings=[(28.5, 16.5, 39.5, 25.5, "grid_white")],   # 書架區上方白色鋁格柵
               # 0.5 秒逐格（2:44–3:41）：書架是很密的長排，從服務台旁一路排到東邊窗前，端板大大的橘牌 30xx
               bay_prefix="30", bay_start=1,
               # 使用者新影片 IMG_1322：柱子旁一小群亮面波浪搖椅，兩排、都朝同一邊；後排右邊兩張黑色
               wave_chairs=[(33.9, 28.4, 270, "white"), (33.9, 28.77, 270, "black"), (33.9, 29.14, 270, "black"), (33.0, 28.4, 270, "white"), (33.0, 28.77, 270, "white"), (33.0, 29.14, 270, "white")],
               olive_chairs=[(41.6, 20.5), (41.9, 26.8), (41.2, 13.8)],   # 影片 3:03／3:15／3:22：東窗邊的橄欖綠桶椅
               lang_rooms=dict(row=16, c0=1, c1=9),   # 影片 1:06–1:22：語言學習區是一間間霧面玻璃小房間 L301…
               # 照 3F 影片：服務台上方深色木條天花板、旁邊一排黑色 DVD 斜架、北牆一整面木條牆配電視
               ceiling_regions=[("slats", 24, 12, 38, 17)],
               # 新影片 0:00／3:45：從樓梯出來正前方、柱子 (27,16) 旁邊就是一群黑色 DVD 斜架，服務台在左手邊
               racks=[((25, 14), 180), ((26, 15), 180), ((28, 15), 200), ((27, 14), 160)],
               # 新影片 2:27–2:30：波浪躺椅北邊、柱子旁有幾張白色書桌配橘色旋轉椅
               orange_desks=[(28.4, 27.6), (30.9, 27.6)],
               # 使用者截圖指出：木條牆＋電視是南牆（電視區那面）；北牆的「深色玻璃牆」其實是一整排木框玻璃櫃（格子 w）
               wood_wall=(24, 42, 31, (31, 38), "N"),   # 使用者：牆上有兩台螢幕
               hanging={(25, 13): ("樓梯間 · 電梯", "Stairs · Elevator"), (20, 20): ("視聽聆賞席", "Viewing Carrels"),
                        (32, 22): ("媒體區", "Audio-Visual Collection"), (41, 21): ("發呆區", "Relaxing and Inspiration"),
                        (31, 28): ("電視區", "TV Area"), (8, 13): ("多人聆賞席", "Group Carrels"),
                        (4, 15): ("語言學習區", "Language Learning"), (10, 12): ("小舞台", "Practice Room"),
                        (14, 12): ("簡報練習室", "Presentation Rehearsal Studio"), (19, 12): ("怡嚴音樂聆賞室", "Yee-Yen Listening Room"),
                        (16, 6): ("團體室 · 紅氣球", "Group Room"), (28, 13): ("服務台", "Information Desk"),
                        (21, 13): ("資訊島", "Information Retrieval")},
               posters=[((1, 13), (-1, 0), "missing"), ((20, 12), (0, -1), "notice"), ((30, 30), (0, 1), "missing")],
               # 地毯（影片 IMG_5325）：米白、暖灰、炭黑三色條紋長條磚。走道和開放區米白；膠囊區、服務台、書庫炭黑，
               # 書庫東邊每條走道的炭黑往窗邊伸出去、長短不一；聆賞席底下暖灰，前面一條米白再一大條炭黑；電視區波浪椅那塊炭黑，
               # 南邊木條牆前留一條米白走道
               carpet=dict(tones=["f3_light", "f3_dark", "f3_mid"], zones=[
                   ("cells", 1, "x", (0, 0)),
                   ("rect", 1, 0.5, 12.6, 17.5, 16.5), ("rect", 1, 28.6, 12.6, 32.4, 16.6), ("rect", 1, 26.6, 16.6, 39.6, 25.6),
                   *[("rect", 1, 39.6, r + 0.2, 39.6 + n, r + 0.8) for r, n in ((16, 0.75), (17, 1.75), (18, 1.0), (19, 2.25),
                                                                              (21, 1.25), (22, 2.0), (23, 0.75), (24, 1.5))],
                   ("ring", 2, (-1.35, 44.0), 28.0, 32.3, (16.6, 30.6)), ("ring", 1, (-1.35, 44.0), 33.1, 35.6, (16.6, 29.75)),
                   ("rect", 1, 27.4, 26.9, 35.0, 29.75)]),
               # 白色天花板、整面窗配深色捲簾、小舞台是木地板
               floor_regions=[("wood", 8, 7, 12, 11)], practice_room=(8, 7, 11, 10),
               bell_lights=[],     # 吊燈改掛在聆賞席每座電視櫃上方（av_line）
               curves=[{'kind': 'glass', 'pts': [(10.5, 16.5), (10.53, 17.98), (11.82, 18.61), (13.07, 19.3), (14.29, 20.05), (15.47, 20.87), (16.61, 21.74), (17.7, 22.66), (18.75, 23.64), (19.74, 24.67), (20.68, 25.75), (21.57, 26.88), (22.39, 28.05), (23.16, 29.25), (23.87, 30.5)]},
                       {'kind': 'low', 'h': 1.0, 'pts': ellipse_pts((21.08, 15.79), 2.3, 1.4, 25, 35, 145)},    # 資訊島
                       {'kind': 'low', 'h': 1.0, 'pts': ellipse_pts((21.08, 15.79), 2.3, 1.4, 25, 215, 325)}]),
    "4F": dict(level=LEVEL_4F, carpet=CARPET_UPPER, stools=14, carts=4, banks=[], safe=set(), lift_doors=[(23, 11), (24, 11)],
               # 使用者：4F、5F 整層跟 6F 差不多，只差書櫃跟電梯後面的空間 → 外觀照 6F
               shelf_fill="light", end_style="blue", label_colors=((40, 110, 190), (245, 248, 252)), grid_ceilings=[(24.5, 12.6, 34.5, 17.5, "slats"), (16.5, 12.5, 24.5, 18.5, "grid")], bay_prefix="40",
               wall_tex="wallw", ceiling_tex="plaster", white=True, band_windows=True, white_shelves=True,
               sign_colors=((236, 236, 246), (72, 58, 128)),
               shelf_labels=["000 總類", "010 目錄學", "100 哲學類", "200 宗教類", "300 科學類",
                             "310 數學", "400 應用科學類", "410 醫藥", "490 商業"],
               history=STORY_WALL, whiteboard=(3, 2),
               hanging={(25, 13): ("樓梯間 · 電梯", "Stairs · Elevator"), (1, 5): ("討論室", "Discussion Room"),
                        (32, 13): ("清華故事牆", "NTHU Story Wall"), (35, 22): ("中文圖書 000–499", "Oriental Language Books"),
                        (21, 13): ("資訊島", "Information Retrieval"), (6, 14): ("閱覽區", "Reading Area"),
                        (21, 22): ("閱覽區", "Reading Area"), (33, 38): ("清華書房 · 推薦閱讀", "NTHU Mini-Library")},
               posters=[((5, 16), (0, 1), "missing"), ((26, 12), (0, -1), "notice"), ((36, 34), (1, 0), "missing")],
               # 照 4F 實景照片：深色木條天花板、灰褐條紋地毯、白書架黃色側牌、NTHU 字母書牆、雲朵閱覽桌
               wall_texts=[((29, 12), (0, -1), ("清華圖書館 百年物語", "Visit the Library. Read a Story"))],
               nthu_wall=(27, 35, 36),
               halo=dict(center=(21.04, 15.47), radius=2.4), island=((21.04, 15.47), 2.3, 1.6, 25),
               curves=[{'kind': 'glass', 'pts': [(10.5, 17.5), (10.83, 18.04), (12.07, 18.68), (13.28, 19.37), (14.46, 20.12), (15.59, 20.93), (16.69, 21.79), (17.75, 22.71), (18.76, 23.67), (19.72, 24.68), (20.63, 25.74), (21.49, 26.84), (22.3, 27.98), (23.05, 29.15), (23.74, 30.36), (24.38, 31.61), (24.95, 32.88), (25.46, 34.18), (25.91, 35.5)]},
                       {'kind': 'low', 'h': 1.3, 'pts': [(12.53, 16.46), (17.14, 16.46), (19.09, 17.77)]},     # 閱覽區的矮書櫃隔間
                       {'kind': 'low', 'h': 1.3, 'pts': [(20.51, 18.84), (22.11, 20.61), (24.23, 22.91), (25.48, 24.51), (25.65, 27.17)]},
                       {'kind': 'low', 'h': 1.3, 'pts': [(25.65, 29.3), (25.65, 31.07), (26.89, 35.86)]},
                       {'kind': 'low', 'h': 1.0, 'pts': ellipse_pts((21.04, 15.47), 2.3, 1.6, 25, 35, 145)},    # 資訊島
                       {'kind': 'low', 'h': 1.0, 'pts': ellipse_pts((21.04, 15.47), 2.3, 1.6, 25, 215, 325)}]),
    "B1": dict(level=LEVEL_B1, banks=BANKS_B1, floor="stone", safe=set(),
               hanging={(8, 3): ("密集書庫 A 區", "Compact Shelving A"), (17, 3): ("密集書庫 B 區", "Compact Shelving B"),
                        (2, 3): ("B1 地下書庫", "Basement Stacks")},
               posters=[((0, 2), (1, 0), "missing")]),
}


# 5F、6F 的弧形落地窗、閱覽區的矮櫃隔間、資訊島都跟 4F 同一個位置
_UPPER = dict(banks=[], safe=set(), wall_tex="wallw", white=True, band_windows=True, white_shelves=True,
              sign_colors=((236, 236, 246), (72, 58, 128)), halo=dict(center=(21.04, 15.47), radius=2.4),
              island=((21.04, 15.47), 2.3, 1.6, 25),
              curves=FLOORS["4F"]["curves"],
              # 使用者：電梯就在樓梯間左邊（核心南面），兩部銀灰色電梯，左邊黑色亮面牆掛樓層指引
              lift_doors=[(23, 11), (24, 11)],
              spiral=(31.5, 39.5))    # 南邊研究小間旁的螺旋梯
FLOORS["5F"] = dict(_UPPER, level=LEVEL_5F, carpet=CARPET_UPPER, stools=14, carts=4, ceiling_tex="plaster",
                    shelf_fill="light", end_style="blue", label_colors=((40, 110, 190), (245, 248, 252)), grid_ceilings=[(24.5, 12.6, 34.5, 17.5, "slats"), (16.5, 12.5, 24.5, 18.5, "grid")], bay_prefix="50",
                    shelf_labels=["500 社會科學類", "510 統計", "520 教育", "550 經濟", "570 政治", "580 法律",
                                  "600 中國史地類", "700 世界史地類", "800 語言文學類", "850 中國文學", "900 藝術類"],
                    hanging={(25, 13): ("樓梯間 · 電梯", "Stairs · Elevator"), (1, 1): ("討論室", "Discussion Rooms"),
                             (1, 9): ("影印室", "Photocopy Room"),
                             (21, 13): ("資訊島", "Information Retrieval"), (6, 14): ("閱覽區", "Reading Area"),
                             (18, 5): ("閱覽區", "Reading Area"), (37, 7): ("中文圖書 500–999", "Oriental Language Books"),
                             (35, 22): ("中文圖書 500–999", "Oriental Language Books"), (34, 3): ("研究小間", "Individual Study Rooms"),
                             (36, 38): ("研究小間", "Individual Study Rooms"), (15, 7): ("中文圖書", "Oriental Language Books")},
                    posters=[((5, 17), (0, -1), "missing"), ((26, 11), (0, 1), "notice"), ((36, 34), (1, 0), "missing")],
                    art=dict(cells=[28, 29, 31, 32], row=11, title=(30, ("藝想空間 I", "Art Wall I"))))
FLOORS["6F"] = dict(_UPPER, level=LEVEL_6F, carpet=CARPET_UPPER, dark_stacks=True, ceiling_tex="plaster", shelf_fill="light", end_style="blue",
                    stools=14, carts=4,
                    # 照 6F 實拍影片：灰色條紋地毯、白色書架配藍色分類牌、酒紅色單人沙發
                    label_colors=((40, 110, 190), (245, 248, 252)), bay_prefix="60",
                    # 1 秒一張的影片：電梯廳出來的休息區有一張酒紅色的弧形長椅；研究小間走廊牆邊一台黑色飲水機
                    # 新影片 0:00–0:06：樓梯口出來往東南，照片牆前面的走道是空的；
                    # 休息區有紅色單人椅、白色小圓几、紅底白靠背的圓形沙發；書架平行照片牆，一排排往南
                    # 照片牆對面那幾排的西端：影片裡從牆邊往南是 6039、6037…6029
                    bay_codes={(33, 13): "6039", (33, 15): "6037", (28, 18): "6035", (28, 20): "6033", (28, 23): "6031", (28, 25): "6029"},
                    lounge6=dict(bench=(28.5, 14.6), sofa=(28.5, 14.6, 1.55, 55, 125), tables=[(26.9, 14.0), (30.2, 16.4)],
                                 chairs=[(26.3, 13.5, 120), (27.4, 13.3, 210), (26.6, 14.8, 40), (30.9, 16.3, 250)]),
                    # 0.5 秒一張：樓梯口出來的休息區上面是深色木條天花板，資訊島上方是黑色格柵
                    grid_ceilings=[(24.5, 12.6, 34.5, 17.5, "slats"), (16.5, 12.5, 24.5, 18.5, "grid")], water=[],
                    # 使用者：0:17 的防火門在照片牆右邊、門裡是 D；2:14 那扇在平面圖最右下那個 B 上方的牆上（平面圖畫了門的符號），旁邊是黑色飲水機
                    fire_walls=[dict(row=11, x0=32.5, x1=34.6, door=33.55, swing="S"),
                                dict(row=31, x0=31.6, x1=36.5, door=35.8, swing="S", water="W", water_face="N")],
                    # 使用者說：樓梯間右轉再右轉，電梯廳北邊那面牆是一整排藍白色置物櫃，旁邊兩台灰色書車
                    blue_lockers=[((21, 6), (-1, 0)), ((21, 7), (-1, 0))], extra_carts=[(20.6, 5.2, 90), (20.6, 4.6, 90)],
                    shelf_labels=["A General", "B Philosophy", "D History", "H Social", "P Literature",
                                  "Q Science", "QA Math", "T Technology"],
                    west_labels=(22, ["期刊 中文合訂本"]),
                    hanging={(25, 13): ("樓梯間 · 電梯", "Stairs · Elevator"), (1, 1): ("討論室", "Discussion Rooms"),
                             (1, 9): ("影印室", "Photocopy Room"),
                             (21, 13): ("資訊島", "Information Retrieval"), (6, 14): ("安靜閱覽區", "Quiet Reading Area"),
                             (18, 5): ("閱覽區", "Reading Area"), (37, 7): ("西文圖書", "Western Language Books"),
                             (35, 22): ("西文圖書", "Western Language Books"), (34, 3): ("研究小間", "Individual Study Rooms"),
                             (36, 38): ("研究小間", "Individual Study Rooms"), (15, 7): ("中文期刊合訂本", "Oriental Bound Periodicals")},
                    posters=[((5, 17), (0, -1), "notice"), ((24, 11), (0, 1), "missing"), ((36, 34), (1, 0), "notice")],
                    # 藝想空間 II = 平面圖上 I 那面牆（核心南面，樓梯右邊）。照新影片：
                    # 靠休息區那端是黑色波浪形的展覽標題板，往東五張自然攝影，每張右下一塊黑色說明牌
                    gallery=dict(start=(27.4, 11), face="S", step=0.92),
                    # 使用者：問題四的閱覽室 = 電梯出去右轉（往西）＝平面圖 A 安靜閱覽區。
                    # 影片 5:04：一排排長木桌，桌子中間一道白色隔板，兩邊木椅，走道一路通到西邊窗簾
                    quiet_tables=[(c, 12.8, 15.2) for c in (4, 6, 9, 11, 14, 16)])

def cell_pos(c, r):
    return Vec3(c * CELL, 0, -r * CELL)


def facing_y(d):
    """quad 的正面是 -z。回傳讓正面朝向世界方向 d 的 rotation_y。"""
    return {(0, -1): 0, (0, 1): 180, (1, 0): -90, (-1, 0): 90}[(round(d.x), round(d.z))]


BUMP = 1.2      # 電梯／樓梯間凹進牆裡的深度（公尺）

class FloorBuilder:
    """把一層樓分很多幀蓋完。run(毫秒) 蓋到時間用完就停，蓋完回傳 True。
    停著的時候別人（選角大廳）也會往場景放東西，所以每次停下來都記住「到目前為止是我蓋的」。"""

    def __init__(self, font_path, floor):
        self.world = World(font_path, floor, lazy=True)
        self.own = []
        self.done = False

    def run(self, ms=None):
        if self.done:
            return True
        w = self.world
        mine = set(map(id, self.own))
        w._before = {id(e) for e in scene.entities if id(e) not in mine}
        end = None if ms is None else _time.perf_counter() + ms / 1000
        for _ in w.steps:
            if end is not None and _time.perf_counter() >= end:
                self.own = w._mine()
                return False
        self.done, self.own = True, []
        return True

    def cancel(self):
        """不蓋了：已經放上去的拆掉。"""
        if self.done:
            self.world.unload()
        else:
            fastops.bulk_destroy(self.own)
        self.own = []


class World:
    _textures = None   # 材質只產生一次，換樓層時沿用

    def __init__(self, font_path, floor="1F", lazy=False):
        """lazy=True：只準備好，不馬上蓋；由 FloorBuilder 一小塊一小塊蓋（選角時在背景先蓋）。"""
        self._before = set(map(id, scene.entities))
        self.font_path = font_path
        self.floor = floor
        self.spec = FLOORS[floor]
        self.level = self.spec["level"]
        self.rows, self.cols = len(self.level), len(self.level[0])
        for r, row in enumerate(self.level):
            assert len(row) == self.cols, f"{floor} 第 {r} 行長度 {len(row)}，應該是 {self.cols}"
        self.rng = random.Random(42)
        self.door = None
        self.whiteboard = None
        self.banks = []
        self.stairs = {}        # "up"/"down" → 玩家要站的位置
        self.interactables = [] # 可以按 E 的東西：dict(kind, pos, data)
        self.lockers = 0
        self.history_i = 0
        self.racks = 0
        self.solids = []        # 擋視線的東西（牆、書架）
        self.lights = []        # [panel, pool, 狀態]
        self.notes = {}
        self.clues = {}         # 線索名稱 → 玩家要站在附近的位置
        self.shelf_runs = {}    # 第幾排書架 → 格子
        self.walkable = set()
        self.hides = []         # 可以躲進去的桌子底下（位置）
        self.seats = []         # 真的椅子：(位置, 坐的人面向的角度)，路人和室友坐下就坐在這裡
        self.groups = {}        # 不會動的裝飾依材質分組，最後每組合併成一個 mesh，顯示卡才跑得動
        self.steps = self._steps()
        if not lazy:
            for _ in self.steps:
                pass

    def _mine(self):
        """場景清單裡這層樓蓋出來的東西（開始蓋之前就在的、中途別人放的都不算）。"""
        return [e for e in scene.entities if id(e) not in self._before]

    def _steps(self):
        """蓋一層樓的全部步驟；每個 yield 都是可以先停下來、下一幀再繼續的地方。順序和以前一次蓋完一模一樣。"""
        floor = self.floor
        self.load_textures()
        yield
        yield from self.build()
        yield from self.wall_details()
        yield
        yield from self.ceiling_details()
        yield
        yield from self.stack_ceiling()
        yield
        self.table_clutter(self._mine())
        yield
        self.contact_shadows(self._mine())
        yield
        tile = float(os.environ.get("TJ_TILE", "16"))
        for tex, g in self.groups.values():
            if tile > 0:
                g.texture = tex
                yield from fastops.combine_tiled_steps(g, tile)      # 切塊合併：鏡頭看不到的塊自動不畫
            else:
                fastops.combine(g)
            g.texture = tex
            g.color = color.rgb(SHADE, SHADE, SHADE)
            yield
        if os.environ.get("TJ_LOOSE", "1") != "0":
            yield from fastops.merge_loose_steps(self._mine(), Entity.default_shader,
                                                 self._referenced(), tile if tile > 0 else 1e9)
        if floor == "4F":
            self.place_clues()
        self.build_banks()
        yield
        self.owned = self._mine()   # 換樓層時要拆掉的東西
        # NPC 導航：把擋路的碰撞箱畫到 0.5 公尺小格子上（使用者：NPC 可以穿過任何東西）
        self.nav = nav.Nav([e for e in self.owned if getattr(e, "collider", None) is not None],
                           self.walkable, CELL, self.rows, self.cols, self.owned)
        yield
        nav.register(self.walkable, self.nav)
        nav.register(self.reach(), self.nav)
        yield
        self.nav.mask(self.reach())     # 先算好，不要第一次有人找路時才算（會頓一下）
        yield
        self.nav.mask(self.walkable)

    @staticmethod
    def _h(*k):
        """固定的雜湊：同一格每次蓋出來都一樣（不要每次進遊戲細節亂跳）。"""
        h = 2166136261
        for v in k:
            h = ((h ^ (int(v) & 0xffffffff)) * 16777619) & 0xffffffff
        return h

    def wall_details(self):
        """牆的細節（使用者 12/9：整面白牆什麼都沒有）：踢腳板、插座、消防警報、公告欄。
        只放在朝向走道的牆面；凹進去的電梯／樓梯牆不放。"""
        base = color.rgb32(70, 70, 74)
        recess = self.recess_cells()
        alarm_left = 0
        gap = 1
        for r, row in enumerate(self.level):
            yield
            for c, ch in enumerate(row):
                if ch != "#" or (c, r) in recess:
                    continue
                p = cell_pos(c, r)
                for side in self.open_sides(c, r):
                    nc, nr = c + int(side.x), r - int(side.z)
                    if self.char(nc, nr) in "UD" or (nc, nr) in recess:
                        continue
                    rot = (0, facing_y(side), 0)
                    face = p + side * (CELL / 2)
                    along = Vec3(-side.z, 0, side.x)
                    self.box(face + side * 0.008 + Vec3(0, 0.05, 0),
                             (CELL if side.z else 0.016, 0.1, 0.016 if side.z else CELL), col=base)   # 踢腳板
                    if self.char(nc, nr) != "." or (c, r) in self.mural_cells():
                        continue        # 前面有家具擋著（或整面有展示）不放插座和警報
                    h = self._h(c, r, side.x, side.z)
                    gap -= 1
                    if gap <= 0 and h % 3 != 0:     # 每隔 2～3 格牆放一樣比較大的東西
                        gap = 2 + h % 2
                        kind = ("poster", "poster", "hose", "board", "door", "posters2", "clock")[(h >> 5) % 7]
                        if self.big_wall_item(kind, face, side, h):
                            continue
                    if h % 4 == 0:      # 插座：白色面板＋兩個孔
                        q = face + side * 0.006 + along * ((h >> 4) % 3 - 1) * 0.5 + Vec3(0, 0.32, 0)
                        self.box(q, (0.085 if side.z else 0.012, 0.12, 0.012 if side.z else 0.085),
                                 col=color.rgb32(236, 236, 230))
                        for dy in (0.025, -0.025):
                            self.quad(q + side * 0.007 + Vec3(0, dy, 0), (0.035, 0.012), col=color.rgb32(60, 60, 60), rot=rot)
                    elif h % 9 == 1 and alarm_left <= 0:   # 消防警報（紅色發信機＋警鈴），隔一段才一個
                        alarm_left = 6
                        q = face + side * 0.03 + Vec3(0, 1.45, 0)
                        self.box(q, (0.26 if side.z else 0.06, 0.34, 0.06 if side.z else 0.26), col=color.rgb32(196, 32, 30))
                        self.quad(q + side * 0.031 + Vec3(0, 0.05, 0), (0.1, 0.1), col=color.rgb32(240, 235, 225), rot=rot)
                        self.quad(q + side * 0.032 + Vec3(0, 0.05, 0), (0.05, 0.05), col=color.rgb32(210, 50, 40), rot=rot)
                        Entity(parent=self.group(None), model=fastops.cylinder(resolution=16, radius=0.09, height=0.05),
                               position=q + Vec3(0, 0.3, 0) + side * 0.0, rotation=(90, facing_y(side), 0),
                               color=color.rgb32(200, 36, 32))
                    elif h % 13 == 2:      # 公告欄：木框軟木板，釘幾張紙
                        self.bulletin(face, side, h)
                    alarm_left -= 1

    def mural_cells(self):
        if not hasattr(self, "_mural"):
            m = self.spec.get("mural")
            self._mural = {(c, m["row"]) for c in range(m["door"], m["c1"] + 1)} if m else set()
        return self._mural

    def mural_wall(self, row, door, c0, c1):
        """2F 校史區北牆（影片 clip4 0s）：西邊一扇灰色員工門，接著整面白牆——牆下半部一整排紫色調的樹叢印刷、
        一條白色長層板、上面幾張小燈箱照片，左上角黑色毛筆大字配紫色花枝，右邊幾個紅色印章。"""
        side = Vec3(0, 0, -1)
        zf = -(row + 0.5) * CELL
        self.big_wall_item("door", Vec3(door * CELL, 0, zf), side, 0)
        x0, x1 = (c0 - 0.5) * CELL, (c1 + 0.5) * CELL
        w = x1 - x0
        if "mural" not in self.t:
            band = tx.purple_band(int(w * 128), 210, 21)
            bg = Image.new("RGB", band.size, (246, 246, 248))
            bg.paste(band, (0, 0), band)
            self.t["mural"] = Texture(bg, filtering="mipmap")
            self.t["mural_calli"] = Texture(tx.calligraphy_vertical(self.font_path, "清華"), filtering="mipmap")
            self.t["lightbox"] = [Texture(tx._old_photo(random.Random(40 + k), 192, 128, "landscape", "color"), filtering="mipmap")
                                  for k in range(3)]
        z = zf - 0.012
        self.quad(Vec3((x0 + x1) / 2, 0.82, z), (w, 1.64), self.t["mural"])
        self.quad(Vec3(x0 + 0.75, 2.05, z), (0.72, 1.58), self.t["mural_calli"])
        for k in range(5):                               # 毛筆字旁邊紫色的花
            self.box(Vec3(x0 + 0.35 + k * 0.17, 2.72 + (k % 2) * 0.08, z - 0.01), (0.08, 0.08, 0.01),
                     col=color.rgb32(*((150, 96, 196), (186, 150, 220))[k % 2]))
        self.box(Vec3(x0 + w * 0.62, 1.04, zf - 0.1), (w * 0.62, 0.04, 0.2), col=color.rgb32(248, 248, 248))     # 白色長層板
        for k in range(3):                               # 層板上方的小燈箱照片
            q = Vec3(x0 + w * (0.42 + k * 0.17), 1.62, z - 0.03)
            self.box(q, (0.66, 0.46, 0.05), col=color.rgb32(248, 248, 248))
            self.quad(q + Vec3(0, 0, -0.03), (0.58, 0.38), self.t["lightbox"][k], col=color.rgb(1.15, 1.15, 1.15))
        for k in range(2):                               # 紅色的圓印章
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=16, radius=0.13, height=0.01, direction=(0, 0, -1)),
                   position=Vec3(x1 - 1.2 + k * 0.4, 1.66, z - 0.005), color=color.rgb32(206, 60, 70))

    def big_wall_item(self, kind, face, side, h):
        """牆上比較大的東西。回傳 True 代表放了（這面牆就不再放插座、警報）。"""
        rot = (0, facing_y(side), 0)
        along = Vec3(-side.z, 0, side.x)
        thin = lambda w, hh, d: (w if side.z else d, hh, d if side.z else w)
        if kind in ("poster", "posters2"):      # 有框的海報（一張或兩張並排）
            n = 1 if kind == "poster" else 2
            for k in range(n):
                q = face + side * 0.015 + along * ((k - (n - 1) / 2) * 0.78) + Vec3(0, 1.6, 0)
                self.box(q, thin(0.66, 0.9, 0.02), col=color.rgb32(40, 40, 44))
                self.quad(q + side * 0.011, (0.6, 0.84), self.t["posters"][(h >> (8 + k * 3)) % len(self.t["posters"])],
                          rot=rot)
            return True
        if kind == "hose":                    # 消防栓箱：紅色鐵箱、上半玻璃、白字
            q = face + side * 0.09 + Vec3(0, 1.05, 0)
            self.box(q, thin(0.78, 1.2, 0.18), col=color.rgb32(186, 30, 28))
            self.quad(q + side * 0.091 + Vec3(0, 0.2, 0), (0.62, 0.5), col=color.rgba32(200, 225, 235, 200), rot=rot)
            self.quad(q + side * 0.092 + Vec3(0, 0.2, 0), (0.3, 0.3), col=color.rgb32(150, 40, 36), rot=rot)
            self.quad(q + side * 0.091 + Vec3(0, -0.3, 0), (0.42, 0.13), self.t["hose"], rot=rot)
            self.box(q + side * 0.1 + along * 0.32 + Vec3(0, -0.05, 0), thin(0.03, 0.14, 0.03), col=color.rgb32(220, 220, 220))
            self.collider(q, thin(0.78, 1.2, 0.18), occludes=False)
            return True
        if kind == "board":
            self.bulletin(face, side, h)
            return True
        if kind == "door":                    # 員工門：門框、門把、非請勿入
            q = face + side * 0.02 + Vec3(0, 1.06, 0)
            self.box(q, thin(1.08, 2.16, 0.04), col=color.rgb32(120, 122, 126))
            self.box(q + side * 0.015, thin(0.96, 2.08, 0.04), col=color.rgb32(186, 176, 160))
            self.box(q + side * 0.05 + along * 0.38 + Vec3(0, -0.05, 0), thin(0.14, 0.03, 0.03), col=color.rgb32(200, 200, 205))
            self.quad(q + side * 0.037 + Vec3(0, 0.55, 0), (0.42, 0.16), self.t["staff"], rot=rot)
            return True
        if kind == "clock":                   # 掛鐘：黑框白面，兩根指針
            q = face + side * 0.02 + Vec3(0, 2.4, 0)
            Entity(parent=self.group(None), model="circle", position=q, scale=0.42, rotation=rot,
                   color=color.rgb32(30, 30, 32))
            Entity(parent=self.group(None), model="circle", position=q + side * 0.004, scale=0.37, rotation=rot,
                   color=color.rgb32(246, 246, 242))
            for a, ln in ((-60, 0.1), (40, 0.15)):
                hand = Entity(parent=self.group(None), model="quad", position=q + side * 0.008, rotation=rot,
                              color=color.rgb32(20, 20, 22))
                pivot = Entity(parent=hand, model="quad", origin=(0, -0.5), scale=(0.014, ln), rotation_z=a,
                               color=color.rgb32(20, 20, 22))
                hand.model = None
            return False          # 掛鐘很高，下面還可以放插座
        return False

    def bulletin(self, face, side, h):
        rot = (0, facing_y(side), 0)
        along = Vec3(-side.z, 0, side.x)
        q = face + side * 0.02 + Vec3(0, 1.5, 0)
        self.box(q, (1.3 if side.z else 0.04, 0.9, 0.04 if side.z else 1.3), col=color.rgb32(120, 84, 52))
        self.quad(q + side * 0.021, (1.22, 0.82), col=color.rgb32(186, 146, 100), rot=rot)
        rng = random.Random(h)
        papers = [(250, 250, 245), (255, 240, 150), (190, 225, 250), (255, 205, 205), (215, 245, 205)]
        for k in range(rng.randint(3, 6)):
            w, hh = rng.uniform(0.2, 0.34), rng.uniform(0.22, 0.36)
            x, y = rng.uniform(-0.6 + w / 2, 0.6 - w / 2), rng.uniform(-0.4 + hh / 2, 0.4 - hh / 2)
            pos = q + side * (0.023 + k * 0.001) + along * x + Vec3(0, y, 0)
            self.quad(pos, (w, hh), col=color.rgb32(*rng.choice(papers)), rot=(0, rot[1], rng.uniform(-6, 6)))
            for line in range(rng.randint(2, 5)):     # 字（灰色細條）
                self.quad(pos + side * 0.0005 + Vec3(0, hh / 2 - 0.05 - line * 0.04, 0),
                          (w * rng.uniform(0.5, 0.8), 0.012), col=color.rgb32(120, 120, 125), rot=rot)
            self.quad(pos + side * 0.001 + Vec3(0, hh / 2 - 0.02, 0), (0.025, 0.025),
                      col=color.rgb32(*rng.choice([(220, 40, 40), (40, 90, 220), (40, 160, 60)])), rot=rot)

    def ceiling_details(self):
        """天花板的細節：灑水頭、偵煙器、空調出風口（真的圖書館天花板上一定有）。"""
        y = WALL_H - 0.005
        white = color.rgb32(240, 240, 238)
        for c, r in self.walkable:
            yield
            if self.char(c, r) != ".":
                continue
            p = cell_pos(c, r)
            h = self._h(c, r, 7)
            if c % 5 == 2 and r % 4 == 1:            # 空調出風口：方形外框＋一條條百葉
                q = p + Vec3(0, y - 0.01, 0)
                self.box(q, (0.62, 0.02, 0.62), col=color.rgb32(222, 222, 220))
                for k in range(-3, 4):
                    self.box(q + Vec3(k * 0.07, -0.012, 0), (0.025, 0.012, 0.5), col=color.rgb32(150, 150, 152))
            elif h % 3 == 0:                       # 灑水頭：小白座＋銅色頭
                q = p + Vec3(((h >> 3) % 5 - 2) * 0.25, y, ((h >> 6) % 5 - 2) * 0.25)
                Entity(parent=self.group(None), model=fastops.cylinder(resolution=6, radius=0.05, height=0.015),
                       position=q - Vec3(0, 0.015, 0), color=white)
                Entity(parent=self.group(None), model=fastops.cylinder(resolution=5, radius=0.018, height=0.05),
                       position=q - Vec3(0, 0.065, 0), color=color.rgb32(196, 150, 70))
            elif h % 11 == 1:                      # 偵煙器：白色圓盤＋紅燈
                q = p + Vec3(0, y, 0)
                Entity(parent=self.group(None), model=fastops.cylinder(resolution=10, radius=0.08, height=0.04),
                       position=q - Vec3(0, 0.04, 0), color=white)
                self.box(q - Vec3(0, 0.042, -0.04), (0.012, 0.004, 0.012), col=color.rgb32(230, 40, 30))

    def table_clutter(self, ents):
        """桌上的東西（使用者 12/9：桌上空的像樣品屋）：書、一疊書、筆電、水壺、杯子、筆袋、手機、紙。
        用桌子的碰撞箱找桌面；擺法用固定雜湊，雙人兩台蓋出來一模一樣。"""
        books = [(170, 50, 45), (50, 90, 160), (230, 190, 70), (70, 130, 80), (120, 70, 140), (236, 236, 232), (40, 40, 46)]
        done = set()
        for e in ents:
            if not e or getattr(e, "collider", None) is None or e.model is None:
                continue
            ws, wp = e.world_scale, e.world_position
            top = wp.y + ws.y / 2
            if not (0.68 <= top <= 0.82) or min(ws.x, ws.z) < 0.45 or max(ws.x, ws.z) > 5 or wp.y - ws.y / 2 > 0.1:
                continue
            ch = self.char(round(wp.x / CELL), round(-wp.z / CELL))
            if ch in "YarceulhjZVvbl" or (ch == "." and max(ws.x, ws.z) < 1.2):
                continue            # 沙發、椅子、長凳的碰撞箱也差不多高，不要把東西擺在座位上
            key = (round(wp.x, 1), round(wp.z, 1))
            if key in done:
                continue
            done.add(key)
            h = self._h(wp.x * 10, wp.z * 10, 3)
            if h % 10 < 3:
                continue            # 有些桌子就是空的
            yaw = e.world_rotation_y
            ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
            n = 1 + (h >> 4) % 3 + (1 if max(ws.x, ws.z) > 1.8 else 0)
            rng = random.Random(h)
            for k in range(n):
                lx, lz = rng.uniform(-0.38, 0.38) * ws.x, rng.uniform(-0.32, 0.32) * ws.z
                pos = Vec3(wp.x + lx * ca + lz * sa, top + 0.002, wp.z - lx * sa + lz * ca)
                self.desk_item(rng.choice("bbslwcpfn"), pos, yaw + rng.uniform(-35, 35), rng, books)

    def desk_item(self, kind, pos, yaw, rng, books):
        g = self.group(None)
        rot = (0, yaw, 0)
        if kind == "b":       # 一本書（攤開或闔上）
            Entity(parent=g, model="cube", position=pos + Vec3(0, 0.015, 0), scale=(0.17, 0.03, 0.24), rotation=rot,
                   color=color.rgb32(*rng.choice(books)))
            Entity(parent=g, model="cube", position=pos + Vec3(0, 0.0155, 0), scale=(0.16, 0.028, 0.235), rotation=rot,
                   color=color.rgb32(242, 238, 226))
        elif kind == "s":     # 一疊書
            for k in range(rng.randint(2, 4)):
                Entity(parent=g, model="cube", position=pos + Vec3(0, 0.018 + k * 0.034, 0),
                       scale=(rng.uniform(0.15, 0.2), 0.032, rng.uniform(0.21, 0.27)),
                       rotation=(0, yaw + rng.uniform(-12, 12), 0), color=color.rgb32(*rng.choice(books)))
        elif kind == "l":     # 筆電：底座＋打開的螢幕
            col = color.rgb32(*rng.choice([(190, 192, 196), (60, 62, 68), (215, 200, 185)]))
            base = Entity(parent=g, position=pos, rotation=rot)
            Entity(parent=base, model="cube", position=(0, 0.008, 0), scale=(0.32, 0.016, 0.22), color=col)
            Entity(parent=base, model="cube", position=(0, 0.017, 0.01), scale=(0.27, 0.002, 0.1), color=color.rgb32(40, 40, 44))
            lid = Entity(parent=base, position=(0, 0.016, 0.11), rotation_x=-105)
            Entity(parent=lid, model="cube", position=(0, 0, 0.11), scale=(0.32, 0.01, 0.22), color=col)
            Entity(parent=lid, model="cube", position=(0, -0.006, 0.11), scale=(0.29, 0.002, 0.19),
                   color=color.rgb32(*rng.choice([(70, 110, 160), (235, 235, 240), (40, 50, 60)])))
        elif kind == "w":     # 水壺
            c = color.rgb32(*rng.choice([(60, 140, 200), (230, 90, 80), (90, 170, 110), (200, 200, 205), (40, 40, 44)]))
            Entity(parent=g, model=fastops.cylinder(resolution=8, radius=0.035, height=0.2), position=pos, color=c)
            Entity(parent=g, model=fastops.cylinder(resolution=8, radius=0.03, height=0.04), position=pos + Vec3(0, 0.2, 0),
                   color=color.rgb32(40, 40, 44))
        elif kind == "c":     # 紙杯咖啡
            Entity(parent=g, model=fastops.cylinder(resolution=8, radius=0.04, height=0.12), position=pos,
                   color=color.rgb32(245, 242, 235))
            Entity(parent=g, model=fastops.cylinder(resolution=8, radius=0.043, height=0.04), position=pos + Vec3(0, 0.05, 0),
                   color=color.rgb32(150, 100, 60))
            Entity(parent=g, model=fastops.cylinder(resolution=8, radius=0.042, height=0.012), position=pos + Vec3(0, 0.12, 0),
                   color=color.rgb32(240, 240, 240))
        elif kind == "p":     # 筆袋
            Entity(parent=g, model=fastops.cylinder(resolution=8, radius=0.035, height=0.2), position=pos + Vec3(-0.1, 0.035, 0),
                   rotation=(0, yaw, -90), color=color.rgb32(*rng.choice([(40, 60, 110), (200, 60, 90), (80, 80, 84)])))
        elif kind == "f":     # 手機
            Entity(parent=g, model="cube", position=pos + Vec3(0, 0.005, 0), scale=(0.075, 0.009, 0.15), rotation=rot,
                   color=color.rgb32(28, 28, 30))
        else:                 # 幾張紙／講義
            for k in range(rng.randint(1, 3)):
                Entity(parent=g, model="cube", position=pos + Vec3(rng.uniform(-0.04, 0.04), 0.002 + k * 0.002, rng.uniform(-0.04, 0.04)),
                       scale=(0.21, 0.002, 0.297), rotation=(0, yaw + rng.uniform(-20, 20), 0), color=color.rgb32(250, 250, 246))

    def contact_shadows(self, ents):
        """接觸陰影（使用者 12/9：細節再做好一點）：每個放在地上的東西底下一圈柔和的暗影，牆腳一條暗帶。
        沒有陰影的話家具像浮在地上。全部做成一個 mesh：每個碰撞箱一個內框（暗）＋外框（透明），中間漸層。"""
        verts, cols, tris = [], [], []

        def add(cx, cz, hx, hz, yaw, pad, alpha):
            ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
            base = len(verts)
            for (ex, ez), a in (((hx, hz), alpha), ((hx + pad, hz + pad), 0.0)):
                for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    x, z = sx * ex, sz * ez
                    # Ursina 的 rotation_y 是順時針（從上往下看）
                    verts.append(Vec3(cx + x * ca + z * sa, 0.012, cz - x * sa + z * ca))
                    cols.append(color.rgba(0, 0, 0, a))
            i, o = base, base + 4
            tris.extend([i, i + 2, i + 1, i, i + 3, i + 2])
            for k in range(4):
                k2 = (k + 1) % 4
                tris.extend([i + k, o + k2, o + k, i + k, i + k2, o + k2])

        for e in ents:
            if not e or getattr(e, "collider", None) is None or e.model is None:
                continue
            ws, wp = e.world_scale, e.world_position
            if ws.y < 0.2 or wp.y - ws.y / 2 > 0.4 or max(ws.x, ws.z) > CELL * 6:
                continue        # 地板、懸空的東西、超大的碰撞箱（整片區域）不要
            tall = ws.y >= WALL_H - 0.3
            # 12/18 視覺升級：暗一點、外圈大一點（AO：家具和地板的接觸感更明顯）
            add(wp.x, wp.z, ws.x / 2, ws.z / 2, e.world_rotation_y,
                0.8 if tall else 0.45, 0.5 if tall else min(0.7, 0.38 + ws.y * 0.22))
        for pos, _ in self.seats:
            add(pos.x, pos.z, 0.22, 0.22, 0, 0.28, 0.5)
        if not verts:
            return
        sh = Entity(model=Mesh(vertices=verts, triangles=tris, colors=cols, static=True), color=color.white,
                    double_sided=True)
        sh.setTransparency(True)
        sh.setDepthWrite(False)
        self.shadow = sh

    def unload(self):
        nav.unregister(self.nav)
        fastops.bulk_destroy(self.owned)

    def reach(self):
        """從樓梯口和起點走得到的走道格子。有些走道格子被玻璃或牆整個圍住（例如 2F 的玻璃小間），
        走不進去：卡住時拉回、放路人、放道具都只能用這些格子（使用者：被傳進沒有出入口的小空間）。"""
        if getattr(self, "_reach", None) is None:
            walk = self.walkable
            seeds = []
            for p in [s["pos"] for s in self.stairs.values()] + [self.start]:
                if walk:
                    seeds.append(min(walk, key=lambda c: (cell_pos(*c) - p).length()))
            reach, todo = set(seeds), list(seeds)
            while todo:
                c, r = todo.pop()
                for nxt in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
                    if nxt in walk and nxt not in reach:
                        reach.add(nxt)
                        todo.append(nxt)
            self._reach = reach or set(walk)
        return self._reach

    def hide(self):
        """換到別層時整層藏起來（stash：不畫、不參與碰撞），不拆掉，回來時 show() 就好。
        只動最上層的物件；記下藏之前開著的那些，回來時只打開它們（遊戲中被關掉的東西維持關著）。"""
        ids = set(map(id, self.owned))
        self._hidden = [e for e in self.owned if e and e.enabled and id(getattr(e, "_parent", None)) not in ids]
        for e in self._hidden:
            e.enabled = False

    def show(self):
        for e in getattr(self, "_hidden", []):
            e.enabled = True
        self._hidden = []

    # ---------- 小工具 ----------
    def load_textures(self):
        if World._textures:
            self.t, self.book_tex = World._textures
            return

        def t(img, filtering="mipmap"):     # 開平滑，不然近看一格一格像 Minecraft
            return Texture(img, filtering=filtering)
        self.t = {
            "carpet": t(tx.carpet()), "stone": t(tx.stone()), "ceiling": t(tx.ceiling()),
            "wall": t(tx.wall()), "wood": t(tx.wood()), "metal": t(tx.metal()),
            "window": t(tx.window()), "windows": [t(im) for im in tx.window_panorama()], "panel": t(tx.light_panel()), "glow": t(tx.glow(), "bilinear"),
            "note": t(tx.note_paper()), "screen": t(tx.screen()),
            "tile": t(tx.tile_hd()), "wallw": t(tx.white_wall()), "plaster": t(tx.plaster()), "planks": t(tx.planks()),
            "cubbies": t(tx.cubbies(0)), "grid": t(tx.grid()), "grid_white": t(tx.grid((178, 178, 182), (236, 236, 234))),
            "stripes": t(tx.stripes()), "blind": t(tx.blind()),
            "stripes3": t(tx.bands()), "woodslats": t(tx.wood_slats()),
            "stripes4": t(tx.stripes((128, 120, 112), (66, 56, 52), 19)), "slats": t(tx.slats()),
            "nthu": t(tx.nthu_letters(self.font_path), "bilinear"),
            "missing": t(tx.poster_missing(self.font_path), "bilinear"),
            "notice": t(tx.poster_notice(self.font_path), "bilinear"),
        }
        self.book_tex = [t(tx.books_hd(i, light=False, rows=5)) for i in range(6)]
        self.t["covers"] = [t(tx.covers(i)) for i in range(4)]
        self.t["dvds"] = [t(tx.dvds(i)) for i in range(4)]
        self.t["timeline"] = [t(tx.timeline(i, self.font_path)) for i in range(6)]
        self.t["light_books"] = [t(tx.books_hd(i, rows=6)) for i in range(4)]
        self.t["light_books5"] = [t(tx.books_hd(i + 4, rows=5)) for i in range(3)]   # 3F：跟 DVD 架一樣五層
        self.t["theses"] = [t(tx.books_hd(i + 30, rows=6, palette=tx.THESIS)) for i in range(2)]   # 2F 學位論文
        self.t["stripes6"] = t(tx.stripes((160, 158, 152), (72, 70, 70), 23))
        self.t["leaf"] = t(tx.leaf())
        self.t["mags"] = [t(tx.magazines(i)) for i in range(4)]
        self.t["covers"] = [t(tx.mag_covers(i)) for i in range(6)]
        self.t["stacks"] = [t(tx.mag_stacks(i)) for i in range(4)]
        self.t["screens"] = [t(tx.screen_hd(self.font_path, i)) for i in range(4)]
        self.t["keyboard"] = t(tx.keyboard())
        self.t["posters"] = [t(tx.library_poster(self.font_path, i)) for i in range(len(tx.LIB_POSTERS))]
        self.t["hose"] = t(tx.hose_label(self.font_path), "bilinear")
        self.t["staff"] = self.text_tex(["非請勿入", "STAFF ONLY"], w=256, h=96, bg=(235, 235, 230), fg=(60, 60, 64))
        World._textures = (self.t, self.book_tex)

    def char(self, c, r):
        if 0 <= r < self.rows and 0 <= c < self.cols:
            return self.level[r][c]
        return "#"

    def _referenced(self):
        """程式之後還會用到的物件（互動點、書架、牆…）：合併時不能動它們。燈之後不會再開關，可以合。"""
        ids, stack = set(), [v for k, v in self.__dict__.items() if k not in ("lights", "groups", "t", "_before", "steps")]
        while stack:
            v = stack.pop()
            if isinstance(v, Entity):
                ids.add(id(v))
            elif isinstance(v, dict):
                stack.extend(v.values())
            elif isinstance(v, (list, tuple, set)):
                stack.extend(v)
        return ids

    def group(self, tex):
        key = id(tex)
        if key not in self.groups:
            self.groups[key] = (tex, Entity())
        return self.groups[key][1]

    def box(self, pos, scale, tex=None, col=color.white, tscale=(1, 1), parent=None):
        return Entity(parent=parent or self.group(tex), model="cube", position=pos, scale=scale,
                      texture=tex, color=col, texture_scale=tscale)

    def quad(self, pos, scale, tex=None, col=color.white, rot=(0, 0, 0), parent=None, double=False):
        return Entity(parent=parent or self.group(tex), model="quad", position=pos, scale=scale,
                      texture=tex, color=col, rotation=rot, double_sided=double)

    def collider(self, pos, scale, occludes=True):
        e = Entity(model="cube", position=pos, scale=scale, collider="box", visible=False)
        if occludes:
            self.solids.append(e)
        return e

    def text_tex(self, lines, **kw):
        return Texture(tx.sign(lines, self.font_path, **kw), filtering="bilinear")

    # ---------- 建造 ----------
    def build(self):
        w, d = self.cols * CELL, self.rows * CELL
        center = Vec3((self.cols - 1) * CELL / 2, 0, -(self.rows - 1) * CELL / 2)
        if "carpet" not in self.spec:     # 地毯樓層等書架擺好再鋪（書架底下的顏色不一樣），見 carpet_floor
            Entity(model="quad", position=center, scale=(w, d), rotation_x=90, texture=self.t[self.spec["floor"]],
                   texture_scale=(self.cols * self.spec.get("floor_rep", 1), self.rows * self.spec.get("floor_rep", 1)),
                   color=color.rgb(*[SHADE * self.spec.get("floor_shade", 1.0)] * 3))
        ceiling = self.spec.get("ceiling_tex", "ceiling")
        k = 1 if ceiling in ("plaster", "slats") else 3    # 嵌燈兩公尺一盞；礦纖板 60 公分一塊
        Entity(model="quad", position=center + Vec3(0, WALL_H, 0), scale=(w, d), rotation_x=-90,
               texture=self.t[ceiling], texture_scale=(self.cols * k, self.rows * k),
               color=color.rgb(0.95, 0.95, 0.95) if ceiling in ("plaster", "slats") else color.rgb(0.85, 0.85, 0.85))
        Entity(model="plane", scale=(w, 1, d), position=center, collider="box", visible=False)

        shelf_run = 0
        for r, row in enumerate(self.level):
            for c, ch in enumerate(row):
                yield
                p = cell_pos(c, r)
                if ch not in BLOCKED:
                    self.walkable.add((c, r))
                if ch == "#":
                    self.wall(c, r, p)
                elif ch == "W":
                    self.window(c, r, p)
                elif ch == "B":
                    if self.char(c - 1, r) != "B":
                        shelf_run += 1
                    self.shelf(c, r, p, shelf_run)
                elif ch == "K":
                    self.compact(c, r, p)
                elif ch == "T":
                    self.table(p)
                elif ch == "t":
                    self.round_table(c, r, p)
                elif ch == "h":
                    self.chair_rows(p)
                elif ch == "C":
                    self.carrel(p)
                elif ch == "S":
                    self.counter(c, r, p)
                elif ch == "O":
                    self.pillar(p)
                elif ch == "G":
                    self.glass(c, r, p)
                elif ch == "R":
                    self.gate(p)
                elif ch == ",":
                    self.quad(p + Vec3(0, 0.005, 0), (CELL, CELL), self.t["stone"], rot=(90, 0, 0))
                elif ch == "P":
                    self.start = p
                elif ch == "M":
                    self.monster_start = p
                elif ch in "123456":
                    self.note(ch, p)
                elif ch == "D":
                    self.stair(c, r, p, "down")
                elif ch == "U":
                    self.stair(c, r, p, "up")
                elif ch == "N":
                    self.rack(c, r, p)
                elif ch == "E":
                    self.exhibit(p)
                elif ch == "Y":
                    self.sofa(p, back=-1 if self.char(c, r - 2) == "Y" else 1)   # 兩張一組就面對面坐
                elif ch == "L":
                    self.locker(c, r, p)
                elif ch == "H":
                    self.history(p)
                elif ch in "Qq":
                    self.computer(p, live=ch == "q")
                elif ch in "Vv":
                    self.booth(p, live=ch == "v")
                elif ch == "Z":
                    self.stage(c, r, p)
                elif ch == "X":
                    self.case(p)
                elif ch == "k":
                    self.pc_desk(p)
                elif ch == "m":
                    self.magazine_wall(c, r, p)
                elif ch == "d":
                    self.window_desk(c, r, p)
                elif ch == "c":
                    self.tub_chairs(p)
                elif ch == "u":
                    self.group_booth(p)
                elif ch == "e":
                    self.egg_chair(p)
                elif ch == "j":
                    self.tv_booth(p)
                elif ch == "n":
                    self.cloud_desk(p)
                elif ch == "r":
                    self.round_sofa(p)
                elif ch == "a":
                    self.armchairs(p)
                elif ch == "p":
                    self.plant(p)
                elif ch == "J":
                    self.copier(p)
                elif ch == "w":
                    self.wood_cabinet(c, r, p)
                elif ch == "g":
                    self.signage(c, r, p)
                elif ch == "l":
                    self.wall_bench(c, r, p)
                elif ch == "x":
                    self.collider(p + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H, CELL), occludes=False)
        yield
        yield from self.curves()
        yield
        if "island" in self.spec:
            self.island_terminals(*self.spec["island"])
        yield
        if "circle" in self.spec:
            self.circle(self.spec["circle"])
        yield
        if "carpet" in self.spec:
            yield from self.carpet_floor(self.spec["carpet"])
        yield
        for name, *rect in self.spec.get("floor_regions", []):
            self.floor_region(name, *rect)
        yield
        if "practice_room" in self.spec:
            self.practice_room(*self.spec["practice_room"])
        yield
        for cell in self.spec.get("bell_lights", []):
            self.bell_light(cell_pos(*cell))
        yield
        for (c, r), d, lines in self.spec.get("wall_texts", []):
            self.wall_text(cell_pos(c, r), Vec3(d[0], 0, -d[1]), lines)
        yield
        if "nthu_wall" in self.spec:
            self.nthu_wall(*self.spec["nthu_wall"])
        yield
        if "halo" in self.spec:
            self.halo(**self.spec["halo"])
        yield
        if "elevator" in self.spec:
            self.elevator_lobby(**self.spec["elevator"])
        yield
        if "art" in self.spec:
            self.art_wall(**self.spec["art"])
        yield
        if "gallery" in self.spec:
            self.gallery_wall(**self.spec["gallery"])
        yield
        if "spiral" in self.spec:
            self.spiral_stair(*self.spec["spiral"])
        yield
        for cell in self.spec.get("slat_cells", []):
            self.slat_ceiling(*cell)
        yield
        if "slat_band" in self.spec and "label_counter" in self.spec:    # 2F：只有長櫃上方那一帶是深色木條
            a, b = self.spec["label_counter"]["a"], self.spec["label_counter"]["b"]
            cm = self.spec.get("campus_model", (-9, -9))
            for r in range(self.rows):
                for c in range(self.cols):
                    if self.char(c, r) not in "#x" and self.seg_dist((c, r), a, b) <= self.spec["slat_band"] \
                            and math.hypot(c - cm[0], r - cm[1]) > 1.6:
                        self.slat_ceiling(c, r, dark=True)
        yield
        for name, *rect in self.spec.get("ceiling_regions", []):
            self.ceiling_region(name, *rect)
        yield
        for cell in self.spec.get("tri_lights", []):
            self.tri_light(cell_pos(*cell))
        yield
        if "label_counter" in self.spec:
            self.label_counter(**self.spec["label_counter"])
        yield
        self.exhibit_2f()
        yield
        if "plank_ceiling" in self.spec:
            self.plank_ceiling(*self.spec["plank_ceiling"])
        yield
        for rect in self.spec.get("grid_ceilings", []):
            self.grid_ceiling(*rect)
        yield
        if "soffit" in self.spec:
            self.soffit(**self.spec["soffit"])
        yield
        for g0, g1 in self.spec.get("pickup_gates", []):
            arc = pane_arc(9.6, 19.4, g0, g1)
            self.pickup_gate(*arc[0][-1])
            self.pickup_gate(*arc[1][0])
        yield
        for pts in self.spec.get("ropes", []):
            self.rope(pts)
        yield
        for c, r in self.spec.get("stands", []):
            self.stand(cell_pos(c, r))
            self.walkable.discard((c, r))
        yield
        if self.spec.get("lift_doors"):
            self.lifts(self.spec["lift_doors"])
        yield
        if self.spec.get("stools"):     # 書架走道上的白色圓形踏凳（踢凳）
            aisles = sorted(cell for cell in self.walkable
                            if self.char(cell[0], cell[1] - 1) == "B" or self.char(cell[0], cell[1] + 1) == "B")
            picks = self.rng.sample(aisles, min(len(aisles), self.spec["stools"] + self.spec.get("carts", 0)))
            for k, (c, r) in enumerate(picks):
                q = cell_pos(c, r) + Vec3(self.rng.uniform(-0.5, 0.5), 0, self.rng.uniform(-0.3, 0.3))
                if k < self.spec["stools"]:
                    self.kick_stool(q)
                else:
                    self.book_cart(cell_pos(c, r) + Vec3(self.rng.uniform(-0.3, 0.3), 0, 0), self.rng.choice((0, 180)))
        yield
        if "campus_model" in self.spec:
            c, r = self.spec["campus_model"]
            self.campus_model(Vec3(c * CELL, 0, -r * CELL))
        yield
        for c, r, rot, word in self.spec.get("ink_panels", []):
            self.ink_panel(Vec3(c * CELL, 0, -r * CELL), rot, word)
        yield
        for c, r, *rot in self.spec.get("wave_chairs", []):
            self.wave_chair(cell_pos(c, r), *rot)
            self.walkable.discard((round(c), round(r)))
        yield
        if "lake_mural" in self.spec:
            self.lake_mural(*self.spec["lake_mural"])
        yield
        if "mural" in self.spec:
            self.mural_wall(**self.spec["mural"])
        yield
        if "olive_chairs" in self.spec:
            self.olive_chairs(self.spec["olive_chairs"])
        yield
        if "lang_rooms" in self.spec:
            self.lang_rooms(**self.spec["lang_rooms"])
            self.walkable.discard((c, r))
        yield
        for (c, r), kind in self.spec.get("draped", []):
            self.draped_table(cell_pos(c, r), kind)
            self.walkable.discard((c, r))
        yield
        for c, r, rot in self.spec.get("banners", []):
            self.rollup_banner(Vec3(c * CELL, 0, -r * CELL), rot, ["WELCOME", "教師指定參考書", "Course Reserved Books"])
        yield
        if "av_line" in self.spec:
            s = self.spec["av_line"]
            items = []                        # (沿線距離 m, 種類)
            for m in range(s["modules"]):
                base = m * 4.5
                items += [(base, "sofa+"), (base + 0.75, "speaker"), (base + 1.5, "tv"),
                          (base + 2.25, "speaker"), (base + 3.0, "sofa-")]
                if m < s["modules"] - 1:
                    items.append((base + 3.75, "glass"))
            total = items[-1][0]
            Rm = s["R"] * CELL
            fc, fr = s["center"]
            for i, (d, kind) in enumerate(items):
                a = math.radians(s["mid"]) + (d - total / 2) / Rm
                c, r = fc + s["R"] * math.cos(a), fr + s["R"] * math.sin(a)
                p = Vec3(c * CELL, 0, -r * CELL)
                dc, dr = -(r - fr), (c - fc)                       # 切線（往東北）
                rot = math.degrees(math.atan2(dc, -dr))
                e = Entity(parent=self.group(None), position=p, rotation_y=rot)
                if kind == "speaker":      # 沙發和電視中間正上方的白色喇叭罩（使用者：那不是燈，是喇叭）
                    self.bell_light(p)
                    continue
                if kind == "tv":
                    self.av_tv_pair(e, live=d == 1.5 + 4.5 * (s["modules"] // 2))
                    if d == 1.5 + 4.5 * (s["modules"] // 2):
                        radial = Vec3(c - fc, 0, -(r - fr)).normalized()
                        self.interactables.append(dict(kind="tape", pos=p + radial * 1.6))
                elif kind == "glass":
                    self.av_glass(e)
                else:
                    self.av_sofa(e, 1 if kind == "sofa+" else -1)
                size = {"tv": (1.8, 1.2, 0.8), "glass": (1.6, 1.4, 0.5), "sofa+": (1.7, 0.9, 0.85), "sofa-": (1.7, 0.9, 0.85)}[kind]
                Entity(model="cube", position=p + Vec3(0, size[1] / 2, 0), rotation_y=rot, scale=size, collider="box", visible=False)
                self.walkable.discard((round(c), round(r)))
        yield
        if "gate_bank" in self.spec:
            self.gate_bank(**self.spec["gate_bank"])
        yield
        for (c, r), zh, en in self.spec.get("facade_doors", []):
            self.facade_door(Vec3(c * CELL, 0, -r * CELL), zh, en)
        yield
        if "lounge6" in self.spec:
            self.lounge6(**self.spec["lounge6"])
        yield
        for c, r, R, a0, a1 in self.spec.get("red_benches", []):
            self.red_bench(Vec3(c * CELL, 0, -r * CELL), R, a0, a1)
            self.walkable.discard((round(c), round(r)))
        yield
        for (c, r), d in self.spec.get("blue_lockers", []):
            self.blue_lockers(cell_pos(c, r), Vec3(d[0], 0, -d[1]))
            self.walkable.discard((c, r))
        yield
        for c, r, rot in self.spec.get("extra_carts", []):
            self.book_cart(Vec3(c * CELL, 0, -r * CELL), rot)
        yield
        if "fire_walls" in self.spec:
            self.fire_walls(self.spec["fire_walls"])
        yield
        for (c, r), d in self.spec.get("water", []):
            self.water_dispenser(cell_pos(c, r), Vec3(d[0], 0, -d[1]))
            self.walkable.discard((c, r))
        yield
        if "hss" in self.spec:
            self.hss_exhibit(self.spec["hss"])
        yield
        for c, r in self.spec.get("plinths", []):
            self.plinth(Vec3(c * CELL, 0, -r * CELL))
            self.walkable.discard((round(c), round(r)))
        yield
        for c, r, rot, sx in self.spec.get("decals", []):
            Entity(model="quad", position=Vec3(c * CELL, 0.012, -r * CELL), rotation=(90, rot, 0), scale=(3.2 * sx, 1.6 * sx),
                   texture=self.t["leaf"])
        yield
        for (c, r), d, ch in self.spec.get("frames", []):
            self.calligraphy(cell_pos(c, r), Vec3(d[0], 0, -d[1]), ch)
        yield
        if "quiet_tables" in self.spec:
            self.quiet_tables(self.spec["quiet_tables"])
        yield
        if "orange_desks" in self.spec:
            self.orange_desks(self.spec["orange_desks"])
        yield
        for (c, r), rot in self.spec.get("racks", []):
            self.dvd_rack(cell_pos(c, r), rot)
            self.walkable.discard((c, r))
        yield
        if "wood_wall" in self.spec:
            self.wood_wall(*self.spec["wood_wall"])
        yield
        for (c, r), d in self.spec.get("tvs", []):
            self.tv(cell_pos(c, r), Vec3(d[0], 0, -d[1]))
        yield
        for (c, r), lines in self.spec["hanging"].items():
            self.hanging_sign(cell_pos(c, r), lines)
        yield
        for (c, r), (dc, dr), kind in self.spec["posters"]:
            dvec = Vec3(dc, 0, -dr)
            back = 0.0
            # 海報貼的那格牆：可能是自己這格，也可能是 dvec 指過去的那格（4F 寫法）
            wc, out = ((c, r), dvec) if self.char(c, r) not in ".," and (c, r) not in self.walkable else ((c + dc, r + dr), -dvec)
            if wc in self.recess_cells() and out.z < 0:   # 凹進去的電梯／樓梯牆：貼回真正的牆面，不要浮在空中
                if self.char(*wc) not in "UD":
                    continue                                    # 電梯門上不貼海報
                back = BUMP - 0.11                         # 貼在樓梯門外面一點（門板前面 3 公分；原本剛好跟門面重疊會閃）
            self.quad(cell_pos(c, r) + dvec * (CELL / 2 + 0.025) - out * back + Vec3(self.rng.uniform(-0.4, 0.4), 1.55, 0),
                      (0.6, 0.85), self.t[kind], rot=(0, facing_y(out), self.rng.uniform(-4, 4)))
        yield
        self.ceiling_lights()

    def curves(self):
        """平面圖上的斜線和弧線，用很多段細長方塊接起來：玻璃是整面落地窗，low 是展示架、長椅這類矮牆。
        矮牆經過的格子從 walkable 拿掉，館員和室友才不會穿過去。"""
        white = self.spec.get("white")
        for spec in self.spec.get("curves", []):
            glass = spec["kind"] == "glass"
            pane = spec["kind"] == "pane"
            h = WALL_H if glass or pane else spec.get("h", 1.0)
            pts = [Vec3(c * CELL, 0, -r * CELL) for c, r in spec["pts"]]
            if spec["kind"] == "histwall":     # 整道牆一張長貼圖，一段一段接著貼
                total = sum((q - p).length() for p, q in zip(pts, pts[1:]))
                hk = getattr(self, "hist_k", 0); self.hist_k = hk + 1
                strip = tx.history_wall(hk, self.font_path, w=int(total * 256)).resize((int(total * 160), 384), Image.LANCZOS)
                wall_tex, run_s = Texture(strip, filtering="mipmap"), 0.0
            yield
            for a, b in zip(pts, pts[1:]):
                yield
                d = b - a
                rot = math.degrees(math.atan2(d.x, d.z))
                mid = (a + b) / 2
                if spec["kind"] == "histwall":   # 2F 校史區的白色展牆（影片 clip4 10–14s）：面向玻璃那面貼老照片、說明、牆腳紫色印刷，
                    L = d.length()                # 上面一排凸出來的玻璃展示盒；另一面是白牆
                    Entity(model="cube", position=mid + Vec3(0, h / 2, 0), rotation_y=rot, scale=(0.24, h, L + 0.04),
                           collider="box", color=color.rgb32(244, 244, 244))
                    face = Entity(parent=self.group(wall_tex), position=mid, rotation_y=rot)
                    q = Entity(parent=face, model="quad", position=(0.125, h / 2, 0), rotation_y=-90, scale=(L + 0.04, h),
                               texture=wall_tex)
                    q.texture_scale, q.texture_offset = (L / total, 1), (run_s / total, 0)
                    run_s += L
                    box = Entity(parent=self.group(None), position=mid, rotation_y=rot)
                    self.box((0.27, 1.95, 0), (0.3, 0.03, L - 0.06), col=color.rgb32(248, 248, 248), parent=box)
                    self.box((0.27, 2.13, 0), (0.29, 0.34, L - 0.08), col=color.rgba32(214, 234, 240, 46), parent=box)
                    self.box((0.27, 2.31, 0), (0.31, 0.03, L - 0.04), col=color.rgb32(240, 240, 240), parent=box)
                    self.box((0.27, 2.13, -L / 2), (0.022, 0.36, 0.022), col=color.rgb32(236, 236, 236), parent=box)   # 玻璃盒的分隔框
                    for k in range(int(L / 0.45)):    # 盒子裡的展品：小獎盃、立著的書、白色模型
                        z = -L / 2 + 0.25 + k * 0.45 + self._h(hk, k) % 12 / 100
                        kind = self._h(hk, k, 1) % 3
                        dims = ((0.06, 0.14, 0.06), (0.03, 0.17, 0.12), (0.1, 0.08, 0.1))[kind]
                        self.box((0.27, 1.965 + dims[1] / 2, z), dims, parent=box,
                                 col=color.rgb32(*((206, 170, 70), (130, 52, 48), (240, 240, 240))[kind]))
                    continue
                if pane:   # 室內的玻璃隔間：透明玻璃，上面一圈白色的弧形框，下面一條白色底座
                    Entity(model="cube", position=mid + Vec3(0, h / 2, 0), rotation_y=rot, scale=(0.05, h, d.length() + 0.02),
                           collider="box", color=color.rgba32(170, 200, 210, 40))
                    Entity(model="cube", position=mid + Vec3(0, h - 0.35, 0), rotation_y=rot, scale=(0.35, 0.7, d.length() + 0.1),
                           color=color.rgb32(245, 245, 245))
                    Entity(model="cube", position=mid + Vec3(0, 0.06, 0), rotation_y=rot, scale=(0.2, 0.12, d.length() + 0.1),
                           color=color.rgb32(235, 235, 235))
                    continue
                if spec["kind"] == "exhibit":   # 1F 知識集：一人多高的米白弧形展牆，兩面都印著年表
                    ek = getattr(self, "ex_k", 0); self.ex_k = ek + 1
                    seg = Entity(position=mid, rotation_y=rot)
                    Entity(parent=seg, model="cube", position=(0, h / 2, 0), scale=(0.1, h, d.length() + 0.04),
                           color=color.rgb32(246, 243, 232))
                    Entity(parent=seg, model="quad", position=(0.055, h / 2 + 0.05, 0), rotation_y=-90,
                           scale=(d.length() + 0.04, h * 0.85),
                           texture=self.t["timeline"][ek % 6], color=color.rgb(1.05, 1.05, 1.05))
                    Entity(parent=seg, model="quad", position=(-0.055, h / 2 + 0.05, 0), rotation_y=90,
                           scale=(d.length() + 0.04, h * 0.85),
                           texture=self.t["timeline"][(ek + 3) % 6], color=color.rgb(1.05, 1.05, 1.05))
                    self.collider(mid + Vec3(0, h / 2, 0), (0.12, h, d.length()), occludes=False).rotation_y = rot
                    continue
                if spec["kind"] == "darkglass":   # 3F 媒體區東側：整面深色玻璃牆，映出對面的書架
                    Entity(model="cube", position=mid + Vec3(0, WALL_H / 2, 0), rotation_y=rot,
                           scale=(0.06, WALL_H, d.length() + 0.02), collider="box", color=color.rgba32(28, 30, 34, 225))
                    Entity(model="cube", position=mid + Vec3(0, 0.05, 0), rotation_y=rot,
                           scale=(0.12, 0.1, d.length() + 0.02), color=color.rgb32(20, 20, 22))
                    Entity(model="cube", position=mid + Vec3(0, WALL_H - 0.08, 0), rotation_y=rot,
                           scale=(0.14, 0.16, d.length() + 0.02), color=color.rgb32(36, 30, 26))
                    continue
                if spec["kind"] == "glow":   # 2F 校史展示區：會發光的白色大理石紋弧牆（影片 7_003～7_008），上面一圈白色天花收邊
                    if "marble" not in self.t:
                        self.t["marble"] = Texture(tx.marble(), filtering="mipmap")
                    k = getattr(self, "glow_k", 0); self.glow_k = k + 1
                    seg = Entity(model="cube", position=mid + Vec3(0, h / 2, 0), rotation_y=rot, scale=(0.25, h, d.length() + 0.08),
                                 collider="box", texture=self.t["marble"], color=color.rgb(1.08, 1.08, 1.08))
                    seg.texture_scale = (d.length() / 4, h / 4)
                    seg.texture_offset = (k * d.length() / 4, 0)
                    Entity(model="cube", position=mid + Vec3(0, WALL_H - 0.25, 0), rotation_y=rot, scale=(0.6, 0.5, d.length() + 0.1),
                           color=color.rgb32(244, 244, 242))
                    continue
                seg = Entity(model="cube", position=mid + Vec3(0, h / 2, 0), rotation_y=rot,
                             scale=(0.2 if glass else 0.3, h, d.length() + 0.08), collider="box",
                             texture=self.curve_views()[self.next_glass()] if glass
                             else (None if white else self.t["wood"]),
                             texture_scale=(d.length() / CELL, 1) if glass else (1, 1),
                             color=color.rgb(SHADE, SHADE, SHADE) if glass else
                             (color.rgb32(238, 238, 236) if white else color.rgb32(200, 190, 170)))
                if glass:
                    self.solids.append(seg)
                    fk = getattr(self, "fire_k", 0); self.fire_k = fk + 1
                    if self.spec.get("fire_signs") and fk % 5 == 2:    # 影片 clip4 6s、clip8 6–10s：窗邊柱子上直式的「防火捲門」白牌
                        if "firesign" not in self.t:
                            self.t["firesign"] = self.text_tex(["防", "火", "捲", "門"], w=64, h=224, bg=(250, 250, 250), fg=(28, 28, 30),
                                                               sizes=[38, 38, 38, 38])
                        inward = Vec3(-math.cos(math.radians(rot)), 0, math.sin(math.radians(rot)))
                        self.quad(mid + inward * 0.115 + Vec3(0, 1.78, 0), (0.13, 0.46), self.t["firesign"], rot=(0, rot + 90, 0))
                        self.quad(mid + inward * 0.116 + Vec3(0, 1.52, 0), (0.13, 0.05), col=color.rgb32(200, 40, 40), rot=(0, rot + 90, 0))
                elif white:   # 白色矮櫃上面一層淺灰檯面
                    Entity(model="cube", position=mid + Vec3(0, h + 0.02, 0), rotation_y=rot,
                           scale=(0.38, 0.04, d.length() + 0.1), color=color.rgb32(205, 208, 212))
                    if h >= 1.2 and d.length() > 0.5:   # 閱覽區的矮書櫃：兩面都擺書
                        seg_root = Entity(position=mid, rotation_y=rot)
                        L = d.length() - 0.1
                        books = self.t["light_books"]
                        for side in (1, -1):
                            Entity(parent=seg_root, model="quad", position=(side * 0.155, h * 0.48, 0), rotation_y=-90 * side,
                                   scale=(L, h * 0.82), texture=books[(len(self.solids) + side) % len(books)],
                                   texture_scale=(max(1, round(L / CELL * 2)) / 2, 0.5))
            if not glass:
                for cell in list(self.walkable):
                    if any(self.seg_dist(cell, p, q) < (0.4 if pane else 0.6) for p, q in zip(spec["pts"], spec["pts"][1:])):
                        self.walkable.discard(cell)

    @staticmethod
    def seg_dist(cell, p, q):
        """格子中心到線段 pq 的距離（格子座標）。"""
        (x, y), (x1, y1), (x2, y2) = cell, p, q
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
        return math.hypot(x - x1 - t * dx, y - y1 - t * dy)

    def open_sides(self, c, r):
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if self.char(c + dc, r + dr) not in "#W":
                yield Vec3(dc, 0, -dr)

    def recess_cells(self):
        """電梯＋樓梯門那幾格牆：使用者說是往牆裡凹進去的（南面退 BUMP 公尺）。"""
        if not hasattr(self, "_recess"):
            cells = list(self.spec.get("lift_doors", []))
            if cells:
                c, r = cells[-1]
                while self.char(c + 1, r) in "UD":
                    c += 1
                    cells.append((c, r))
            self._recess = set(cells)
        return self._recess

    def wall(self, c, r, p):
        if not any(True for _ in self.open_sides(c, r)):
            return   # 被牆包住的格子看不到，不用蓋
        if (c, r) in self.recess_cells():      # 南面凹進去
            q = p + Vec3(0, WALL_H / 2, BUMP / 2)
            self.box(q, (CELL, WALL_H, CELL - BUMP), self.t[self.spec.get("wall_tex", "wall")])
            self.collider(q, (CELL, WALL_H, CELL - BUMP))
            return
        self.box(p + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H, CELL), self.t[self.spec.get("wall_tex", "wall")])
        self.collider(p + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H, CELL))

    def window(self, c, r, p):
        if self.spec.get("band_windows"):
            self.band_window(c, r, p)
            return
        if self.spec.get("full_windows"):
            self.full_window(c, r, p)
            return
        self.box(p + Vec3(0, 0.45, 0), (CELL, 0.9, CELL), self.t["wall"], tscale=(1, 0.3))
        self.box(p + Vec3(0, WALL_H - 0.15, 0), (CELL, 0.3, CELL), self.t["wall"], tscale=(1, 0.1))
        self.box(p + Vec3(0, 1.85, 0), (CELL, 1.9, CELL * 0.6), self.view(c, r))
        for side in self.open_sides(c, r):
            self.box(p + side * (CELL / 2) + Vec3(0, 0.92, 0), (CELL if side.z else 0.3, 0.05, 0.3 if side.z else CELL),
                     col=color.rgb32(170, 165, 150))
            pool = self.quad(p + side * (CELL * 0.9) + Vec3(0, 0.015, 0), (CELL * 1.4, CELL * 1.1),
                             self.t["glow"], col=color.rgba32(255, 240, 200, 90), rot=(90, 0, 0))   # 窗邊的陽光
        self.collider(p + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H, CELL))

    def next_glass(self):
        """弧形落地窗一段接一段，用全景圖的下一片。"""
        self.glass_k = getattr(self, "glass_k", -1) + 1
        return self.glass_k % len(self.curve_views())

    def curve_views(self):
        """弧形玻璃看出去的全景。2F 那面玻璃外面是旺宏館的室內中庭（使用者說的），其他樓層是戶外。"""
        if self.spec.get("glass_view") != "atrium":
            return self.t["windows"]
        if "atrium" not in self.t:
            self.t["atrium"] = [Texture(im, filtering="mipmap") for im in tx.atrium_panorama()]
        return self.t["atrium"]

    def view(self, c, r):
        """這格窗戶看出去的那一片風景：沿著窗戶那一排接著同一張全景圖，十幾格才會重複。"""
        across_x = any(side.x for side in self.open_sides(c, r))     # 窗戶朝東西：沿著 z 排
        views = self.t["windows"]
        return views[(r if across_x else c) % len(views)]

    def full_window(self, c, r, p):
        """1F 輕學區那種從地板到天花板的整面落地窗：黑色窗框，中間一條橫框。"""
        frame = color.rgb32(50, 52, 56)
        sides = list(self.open_sides(c, r))
        across_x = any(side.x for side in sides)     # 窗戶朝東西：玻璃沿著 z 方向排
        self.box(p + Vec3(0, WALL_H / 2, 0), (0.3, WALL_H, CELL) if across_x else (CELL, WALL_H, 0.3), self.view(c, r))
        for side in sides:
            face = p + side * (CELL * 0.16)
            along = Vec3(side.z, 0, side.x)
            for k in (-0.5, 0, 0.5):
                self.box(face + along * (k * CELL) + Vec3(0, WALL_H / 2, 0),
                         (0.07 if side.z else 0.05, WALL_H, 0.05 if side.z else 0.07), col=frame)
            for y in (0.04, 2.25, WALL_H - 0.05):
                self.box(face + Vec3(0, y, 0), (CELL if side.z else 0.06, 0.07, 0.06 if side.z else CELL), col=frame)
            self.quad(p + side * (CELL * 0.9) + Vec3(0, 0.015, 0), (CELL * 1.4, CELL * 1.3),
                      self.t["glow"], col=color.rgba32(255, 245, 220, 80), rot=(90, 0, 0))   # 窗邊的陽光
        self.collider(p + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H, CELL))

    def band_window(self, c, r, p):
        """2F 窗邊：白色窗台，上面一整排玻璃，上半截拉下米白色的捲簾。"""
        sides = list(self.open_sides(c, r))
        across_x = any(side.x for side in sides)
        thin = (lambda t, h, y: self.box(p + Vec3(0, y, 0), (t, h, CELL) if across_x else (CELL, h, t)))
        self.box(p + Vec3(0, 0.4, 0), (0.5, 0.8, CELL) if across_x else (CELL, 0.8, 0.5), self.t["wallw"], tscale=(1, 0.3))
        self.box(p + Vec3(0, WALL_H - 0.2, 0), (0.5, 0.4, CELL) if across_x else (CELL, 0.4, 0.5), col=color.rgb32(240, 240, 240))
        self.box(p + Vec3(0, 1.85, 0), (0.1, 2.1, CELL) if across_x else (CELL, 2.1, 0.1), self.view(c, r))
        for side in sides:
            face = p + side * 0.12
            along = Vec3(side.z, 0, side.x)
            self.box(face + Vec3(0, 0.81, 0), (0.3, 0.03, CELL) if across_x else (CELL, 0.03, 0.3), col=color.rgb32(225, 225, 225))
            drop = 0.5 + 0.5 * ((c * 3 + r * 5) % 3) / 2     # 每一片捲簾拉下來的長度不太一樣
            self.box(face + Vec3(0, WALL_H - 0.4 - drop / 2, 0), (0.02, drop, CELL * 0.98) if across_x else (CELL * 0.98, drop, 0.02),
                     self.t["blind"], col=color.rgba32(*self.spec.get("blind_col", (255, 255, 255, 230))))
            for k in (-0.5, 0.5):
                self.box(face + along * (k * CELL) + Vec3(0, 1.85, 0), (0.06, 2.1, 0.06), col=color.rgb32(70, 72, 76))
            self.quad(p + side * (CELL * 0.9) + Vec3(0, 0.015, 0), (CELL * 1.4, CELL * 1.1),
                      self.t["glow"], col=color.rgba32(255, 245, 220, 70), rot=(90, 0, 0))   # 窗邊的陽光
        self.collider(p + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H, CELL))

    def pc_desk(self, p):
        """電腦共學區：白色 A 字腳長桌，中間一片霧面隔板，兩邊各一台懸臂螢幕和白色旋轉椅。"""
        white, steel = color.rgb32(242, 242, 240), color.rgb32(190, 192, 196)
        top = p + Vec3(0, 0.75, 0)
        self.box(top - Vec3(0, 0.02, 0), (CELL * 1.01, 0.05, 1.5), col=white)
        for x in (-0.85, 0.85):     # A 字腳
            for lean in (-1, 1):
                leg = self.box(p + Vec3(x, 0.37, lean * 0.3), (0.05, 0.8, 0.05), col=white)
                leg.rotation_x = lean * 22
        self.box(top + Vec3(0, 0.3, 0), (CELL * 0.98, 0.6, 0.03), col=color.rgba32(225, 230, 232, 200))
        for side in (1, -1):        # 螢幕朝外、椅子朝桌子
            self.monitor(top + Vec3(0, 0, side * 0.3), 180 if side > 0 else 0)
            if self.rng.random() < 0.85:
                self.swivel_chair(p + Vec3(self.rng.uniform(-0.3, 0.3), 0, side * 1.05),
                                  (180 if side > 0 else 0) + self.rng.uniform(-25, 25))
        self.clutter(top, 0.6)
        self.collider(p + Vec3(0, 0.5, 0), (CELL, 1.0, 1.5), occludes=False)

    def magazine_wall(self, c, r, p):
        """期刊區靠牆的長木櫃（影片 5_012～5_027）：淺木色直立隔板、淺灰白背板，最上層斜板立著一本本雜誌封面，
        下面四層平放一疊疊過期期刊。"""
        face = next((s for s in self.open_sides(c, r) if self.char(c + int(s.x), r - int(s.z)) not in BLOCKED), Vec3(0, 0, -1))
        along = Vec3(face.z, 0, face.x)
        fy = facing_y(face)
        D, H = 0.48, 2.3
        back = p - face * (CELL / 2 - 0.04)
        mid = back + face * (D / 2)
        wood, white = color.rgb32(226, 204, 164), color.rgb32(236, 238, 238)
        sz = lambda a, y, f: (a, y, f) if face.z else (f, y, a)
        self.box(back + face * 0.02 + Vec3(0, H / 2, 0), sz(CELL, H, 0.04), col=white)                    # 背板
        for k in (-0.5, 0, 0.5):                                                                         # 直立木隔板
            if k == -0.5 and self.char(c - int(along.x), r + int(along.z)) == "m":
                continue
            self.box(mid + along * (k * CELL) + Vec3(0, H / 2, 0), sz(0.04, H, D), col=wood)
        self.box(mid + Vec3(0, H + 0.02, 0), sz(CELL, 0.04, D + 0.02), col=wood)                        # 頂板
        self.box(mid + Vec3(0, 0.05, 0), sz(CELL, 0.1, D), col=wood)                                     # 踢腳
        for k, y in enumerate((0.1, 0.48, 0.86, 1.24)):                                                  # 下面四層：平放的期刊
            self.box(mid + Vec3(0, y, 0), sz(CELL, 0.025, D), col=wood if k == 0 else white)
            self.quad(mid + face * (D / 2 - 0.06) + Vec3(0, y + 0.13, 0), (CELL * 0.96, 0.24),
                      self.t["stacks"][(c * 3 + r + k) % 4], rot=(0, fy, 0))
        self.box(mid + Vec3(0, 1.62, 0), sz(CELL, 0.03, D), col=wood)                                    # 斜板下面那層
        for half in (-0.25, 0.25):                                                                       # 最上層：斜斜的雜誌封面
            q = self.quad(mid + along * (half * CELL) + face * 0.05 + Vec3(0, 1.92, 0), (CELL * 0.47, 0.5),
                          self.t["covers"][(c * 5 + r * 3 + int(half * 4)) % 6], rot=(0, fy, 0))
            q.look_at(q.world_position - face * 1.0 - Vec3(0, 0.27, 0))     # quad 正面是 -z：朝外、微微朝上
        self.box(mid + face * (D / 2 - 0.02) + Vec3(0, 1.68, 0), sz(CELL, 0.05, 0.03), col=wood)          # 擋雜誌的木條
        self.collider(mid + Vec3(0, H / 2, 0), sz(CELL, H, D))

    def window_desk(self, c, r, p):
        """窗邊閱覽桌：面窗的長桌，前面一道白色隔板，兩邊側板，桌上一條燈；椅子在背窗那一邊，坐的人面向窗戶。"""
        f = Vec3(1, 0, 0)        # 朝窗戶的方向：看旁邊哪一格是窗
        for d in (Vec3(0, 0, 1), Vec3(1, 0, 0), Vec3(0, 0, -1), Vec3(-1, 0, 0)):
            if self.char(c + int(d.x), r - int(d.z)) == "W":
                f = d
                break
        s = Vec3(f.z, 0, -f.x)    # 桌子長的那一邊

        def sz(along_f, y, along_s):
            return (along_f, y, along_s) if f.x else (along_s, y, along_f)

        top = p + Vec3(0, 0.75, 0)
        self.box(top - Vec3(0, 0.02, 0), sz(0.9, 0.05, CELL * 0.98), col=color.rgb32(222, 196, 156))
        self.box(p + f * 0.4 + Vec3(0, 0.37, 0), sz(0.05, 0.74, CELL * 0.9), col=color.rgb32(235, 235, 235))
        for k in (-0.98, 0.98):
            self.box(top + s * k + Vec3(0, 0.25, 0), sz(0.9, 0.5, 0.03), col=color.rgb32(238, 238, 236))
        self.box(top + f * 0.38 + Vec3(0, 0.45, 0), sz(0.06, 0.04, CELL * 0.9), col=color.rgb(1.3, 1.3, 1.25))
        self.clutter(top, 0.2)
        if self.rng.random() < 0.85:
            rot = math.degrees(math.atan2(f.x, f.z))     # 旋轉椅坐的人面向 +z，轉到面向窗戶
            self.swivel_chair(p - f * 0.75 + s * self.rng.uniform(-0.3, 0.3), rot + self.rng.uniform(-20, 20))
        self.hides.append(p)
        self.collider(p + Vec3(0, 0.45, 0), sz(0.9, 0.9, CELL * 0.98), occludes=False)

    def exhibit_2f(self):
        """2F 依影片補上的東西：電腦共學區的格子桌巾圓桌、海報板、霧面玻璃牆；校史展示區的圓展示櫃、梅園展示牆、玻璃展示桌。"""
        sp = self.spec

        def at(c, r):
            return Vec3(c * CELL, 0, -r * CELL)

        def block(c, r):
            self.walkable.discard((round(c), round(r)))
        if sp.get("check_tables"):
            cloth = Texture(tx.check_cloth(), filtering="mipmap")
            for c, r in sp["check_tables"]:
                p = at(c, r)
                Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.6, height=0.03),
                       position=p + Vec3(0, 0.74, 0), color=color.rgb32(70, 130, 80))
                self.quad(p + Vec3(0, 0.775, 0), (1.15, 1.15), cloth, rot=(90, 45, 0))
                for k in range(4):        # 布垂下來的四個角
                    a = math.radians(k * 90)
                    self.box(p + Vec3(math.sin(a) * 0.62, 0.6, math.cos(a) * 0.62), (0.3, 0.3, 0.02), cloth).rotation_y = k * 90
                self.box(p + Vec3(0, 0.37, 0), (0.06, 0.74, 0.06), col=color.rgb32(220, 220, 220))
                for k in range(3):
                    a = k * 120 + self.rng.uniform(-15, 15)
                    q = p + Vec3(math.sin(math.radians(a)) * 0.95, 0, math.cos(math.radians(a)) * 0.95)
                    self.swivel_chair(q, a + 180 + self.rng.uniform(-15, 15))
                self.collider(p + Vec3(0, 0.4, 0), (1.3, 0.8, 1.3), occludes=False)
                block(c, r)
        if sp.get("poster_boards"):
            for i, (c, r, rot) in enumerate(sp["poster_boards"]):
                p = at(c, r)
                b = Entity(parent=self.group(None), position=p, rotation_y=rot)
                for x in (-0.55, 0.55):
                    self.box((x, 0.9, 0), (0.04, 1.8, 0.04), col=color.rgb32(70, 70, 74), parent=b)
                self.box((0, 1.2, 0), (1.1, 1.3, 0.03), col=color.rgb32(246, 246, 246), parent=b)
                tex = self.t["missing" if i % 2 else "notice"]
                hold = Entity(parent=self.group(tex), position=p, rotation_y=rot)
                for z, ry in ((-0.02, 0), (0.02, 180)):
                    Entity(parent=hold, model="quad", position=(0, 1.22, z), rotation_y=ry, scale=(0.95, 1.15), texture=tex)
                self.collider(p + Vec3(0, 0.9, 0), (0.6, 1.8, 0.6), occludes=False)
        if sp.get("frost_wall"):
            a, b = at(*sp["frost_wall"][0]), at(*sp["frost_wall"][1])
            d = b - a
            rot = math.degrees(math.atan2(d.x, d.z))
            mid = (a + b) / 2
            Entity(parent=self.group(None), model="cube", position=mid + Vec3(0, 1.3, 0), rotation_y=rot,
                   scale=(0.04, 2.6, d.length()), color=color.rgba32(226, 236, 238, 175))
            for t in (0, 0.25, 0.5, 0.75, 1):      # 鋁框
                self.box(a + d * t + Vec3(0, 1.3, 0), (0.05, 2.6, 0.05), col=color.rgb32(200, 202, 206))
            Entity(model="cube", position=mid + Vec3(0, 1.3, 0), rotation_y=rot, scale=(0.1, 2.6, d.length()),
                   collider="box", visible=False)
        for i, (c, r) in enumerate(sp.get("round_cases", [])):     # 白色圓柱展示台，上面一個玻璃圓罩
            p = at(c, r)
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.42, height=0.95),
                   position=p, color=color.rgb(1.15, 1.15, 1.13))
            if i % 2 == 0:      # 影片 clip4 0s：玻璃罩裡平放一張彩色世界地圖
                if "atlas" not in self.t:
                    self.t["atlas"] = Texture(tx.world_map(512, 256, atlas=True), filtering="mipmap")
                q = self.quad(p + Vec3(0, 0.957, 0), (0.6, 0.6), self.t["atlas"], rot=(90, 0, 0))
                q.texture_scale, q.texture_offset = (0.5, 1), (0.45, 0)      # 歐亞非＋台灣那半邊
            else:               # 另一個罩子裡是老物件
                for k in range(3):
                    self.box(p + Vec3(-0.18 + k * 0.18, 1.0, 0), (0.12, 0.08, 0.16),
                             col=color.rgb32(*self.rng.choice([(196, 160, 90), (150, 110, 70), (226, 208, 168)])))
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.4, height=0.5),
                   position=p + Vec3(0, 0.96, 0), color=color.rgba32(210, 232, 238, 50))
            self.collider(p + Vec3(0, 0.7, 0), (0.9, 1.4, 0.9), occludes=False)
            block(c, r)
        if sp.get("mei_wall"):        # 梅貽琦校長與梅園：一道玻璃展示牆，後面白板上有標題、照片和梅花
            a, b = at(*sp["mei_wall"][0]), at(*sp["mei_wall"][1])
            d = b - a
            rot = math.degrees(math.atan2(d.x, d.z)) + 90
            mid = (a + b) / 2
            L = d.length()
            Entity(model="cube", position=mid + Vec3(0, 1.2, 0), rotation_y=rot, scale=(L, 2.4, 0.16),
                   collider="box", color=color.rgb32(246, 246, 246))
            tex = Texture(tx.mei_board(self.font_path), filtering="mipmap")
            hold = Entity(parent=self.group(tex), position=mid, rotation_y=rot)
            for z, ry in ((-0.085, 0), (0.085, 180)):
                Entity(parent=hold, model="quad", position=(0, 1.25, z), rotation_y=ry, scale=(L - 0.15, 2.0), texture=tex)
            glass = Entity(parent=self.group(None), position=mid, rotation_y=rot)
            for z in (-0.3, 0.3):
                self.box((0, 1.2, z), (L, 2.3, 0.02), col=color.rgba32(214, 234, 240, 45), parent=glass)
                self.box((0, 0.04, z), (L, 0.08, 0.05), col=color.rgb32(196, 198, 202), parent=glass)
            for t in range(6):
                self.walkable.discard((round((a.x + d.x * t / 5) / CELL), round(-(a.z + d.z * t / 5) / CELL)))
        for c, r, rot in sp.get("glass_tables", []):     # 白色長台，上面一整片玻璃罩，裡面平放老照片和文件
            p = at(c, r)
            g = Entity(parent=self.group(None), position=p, rotation_y=rot)
            self.box((0, 0.52, 0), (1.8, 0.64, 0.8), col=color.rgb(1.15, 1.15, 1.13), parent=g)
            self.box((0, 0.1, 0), (1.72, 0.2, 0.72), col=color.rgb32(206, 190, 230), parent=g)      # 影片 clip7 4–10s：下面一圈淡紫色
            self.box((0, 1.0, 0), (1.76, 0.3, 0.76), col=color.rgba32(210, 230, 236, 45), parent=g)
            for x in (-0.88, 0.88):                       # 玻璃罩的白色細框
                for z in (-0.38, 0.38):
                    self.box((x, 1.0, z), (0.02, 0.3, 0.02), col=color.rgb32(240, 240, 240), parent=g)
            self.box((0, 1.15, 0), (1.78, 0.015, 0.78), col=color.rgba32(230, 240, 244, 70), parent=g)
            for k in range(4):
                self.box((-0.62 + k * 0.42, 0.85, self.rng.uniform(-0.1, 0.1)), (0.3, 0.01, 0.36),
                         col=color.rgb32(*self.rng.choice([(226, 208, 168), (214, 194, 150), (80, 78, 74), (236, 226, 200)])), parent=g)
            self.collider(p + Vec3(0, 0.6, 0), (1.6, 1.2, 1.6), occludes=False)
            block(c, r)

    _lounge_cache = {}

    @classmethod
    def lounge_mesh(cls, kind, col):
        """2F 期刊區的單人椅（影片 5_001、5_019）。kind="facet"：有稜有角的扶手翼背椅；"tub"：圓圓的桶椅。
        兩種都坐在一支鍍鉻旋轉柱、四爪腳上。椅背在 +z，坐的人面向 -z。"""
        key = (kind, col)
        if key not in cls._lounge_cache:
            sh = body.Shape()
            dark = tuple(int(v * 0.82) for v in col)
            chrome = (196, 200, 206)
            if kind == "facet":     # 影片 5_001：像一顆切面的寶石，八角形斷面，扶手從後往前斜斜往下
                def cut(x, y, z):
                    if z < 0.05 and y > 0.3:
                        y = 0.3 + (y - 0.3) * (1 - 0.55 * min(1.0, (0.05 - z) / 0.4))
                    return x, y, z
                sh.loft([(0.2, 0.0, 0.0), (0.21, 0.3, 0.28), (0.38, 0.4, 0.36), (0.6, 0.42, 0.37), (0.92, 0.41, 0.35),
                         (0.95, 0.35, 0.29), (0.9, 0.31, 0.25), (0.55, 0.3, 0.24)], col, seg=8, deform=cut)
                sh.loft([(0.4, 0.0, 0.0), (0.4, 0.29, 0.25), (0.5, 0.29, 0.25), (0.5, 0.0, 0.0)], col, seg=8, at=(0, 0, -0.03))  # 坐墊
            else:
                def cut(x, y, z):     # 前面低、後面高：桶椅前面那一圈往下削
                    if z < 0 and y > 0.32:
                        y = 0.32 + (y - 0.32) * (1 - 0.62 * min(1.0, -z / 0.34))
                    return x, y, z
                sh.loft([(0.26, 0.0, 0.0), (0.27, 0.3, 0.28), (0.4, 0.36, 0.34), (0.62, 0.38, 0.36), (0.8, 0.37, 0.35),
                         (0.83, 0.33, 0.31), (0.8, 0.3, 0.28), (0.6, 0.29, 0.27)], col, seg=20, deform=cut)
                sh.ellipsoid((0, 0.46, -0.02), (0.29, 0.07, 0.27), tuple(min(255, int(v * 1.05)) for v in col), seg=16, rings=6)
            sh.box((0, 0.16, 0), (0.06, 0.22, 0.06), chrome)                                       # 旋轉柱
            for k in range(4):                                                                      # 四爪腳
                a = math.radians(45 + 90 * k)
                sh.box((math.sin(a) * 0.17, 0.035, math.cos(a) * 0.17), (0.05, 0.03, 0.36), chrome, rot=(0, 45 + 90 * k, 0))
            cls._lounge_cache[key] = sh
        return cls._lounge_cache[key].mesh()

    def tub_chairs(self, p):
        """期刊區的單人椅兩張對坐，中間一張白色小圓桌。2F 照影片：黃色／白色的多角形扶手椅，幾組萊姆綠桶椅。"""
        kind, cols = "tub", [(242, 242, 242)]
        if self.spec.get("facet_chairs"):
            if self.rng.random() < 0.35:
                cols = [(170, 204, 110)]                     # 影片 5_019：萊姆綠的桶椅
            else:
                kind, cols = "facet", [(240, 206, 40), (240, 206, 40), (244, 244, 242)]
        for side in (1, -1):
            col = self.rng.choice(cols)
            e = self.soft_entity(self.lounge_mesh(kind, col), p + Vec3(side * 0.62, 0, 0), 90 * side + self.rng.uniform(-20, 20))
            if kind == "facet":
                e.shader = lit_shader      # 平面法線：看得出一面一面的切面
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.3, height=0.03), position=p + Vec3(0, 0.55, 0),
               color=color.rgb32(246, 246, 246))
        self.box(p + Vec3(0, 0.27, 0), (0.05, 0.55, 0.05), col=color.rgb32(246, 246, 246))
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.2, height=0.02), position=p,
               color=color.rgb32(236, 236, 236))
        self.collider(p + Vec3(0, 0.4, 0), (CELL * 0.9, 0.8, 1.0), occludes=False)

    def slat_ceiling(self, c, r, dark=False):
        """校史展示區上面的木條天花板。dark：2F 影片裡那種深咖啡色木條，縫裡黑黑的，中間一條條細長燈。"""
        if not dark:
            self.quad(cell_pos(c, r) + Vec3(0, WALL_H - 0.03, 0), (CELL, CELL), self.t["planks"], rot=(-90, 0, 0))
            return
        q = self.quad(cell_pos(c, r) + Vec3(0, WALL_H - 0.03, 0), (CELL, CELL), self.t["slats"], rot=(-90, 0, 0))
        q.texture_scale = (2, 2)
        for z in (-0.5, 0.5):
            self.box(cell_pos(c, r) + Vec3(0, WALL_H - 0.06, z), (CELL * 0.9, 0.02, 0.05), col=color.rgb(1.6, 1.56, 1.42))

    def ceiling_region(self, name, c0, r0, c1, r1):
        """某一區換一種天花板，例如電腦教室的礦纖板。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 - 0.5) * CELL
        z0, z1 = -(r0 - 0.5) * CELL, -(r1 - 0.5) * CELL
        w, d = abs(x1 - x0), abs(z1 - z0)
        Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H - 0.02, (z0 + z1) / 2), scale=(w, d), rotation_x=-90,
               texture=self.t[name], texture_scale=(w / CELL * 3, d / CELL * 3), color=color.rgb(0.9, 0.9, 0.9))

    def tri_light(self, p):
        """電腦共學區的三叉吊燈：一根吊桿，三支白色燈管往外伸。"""
        hub = p + Vec3(0, WALL_H - 0.7, 0)
        self.box(hub + Vec3(0, 0.35, 0), (0.02, 0.7, 0.02), col=color.rgb32(60, 60, 60))
        for k in range(3):
            arm = Entity(parent=self.group(None), position=hub, rotation_y=k * 120 + 15)
            self.box((0, 0, 0.55), (0.08, 0.06, 1.1), col=color.rgb32(245, 245, 245), parent=arm)
            self.box((0, -0.035, 0.55), (0.05, 0.01, 1.0), col=color.rgb(1.5, 1.5, 1.45), parent=arm)

    def label_counter(self, a, b, lines):
        """校史展示區的白色發光長櫃（影片 clip7 10–18s）：上面一整條斜面玻璃展示櫃，裡面躺著咖啡色框的老文件；
        靠走道那面一端寫著黑色毛筆字「校史展示區」，下面一行 University History。"""
        pa, pb = Vec3(a[0] * CELL, 0, -a[1] * CELL), Vec3(b[0] * CELL, 0, -b[1] * CELL)
        d = pb - pa
        L = d.length()
        rot = math.degrees(math.atan2(d.x, d.z))
        mid = (pa + pb) / 2
        Entity(model="cube", position=mid + Vec3(0, 0.5, 0), rotation_y=rot, scale=(0.6, 1.0, L),
               collider="box", color=color.rgb(1.25, 1.25, 1.22))
        g = Entity(parent=self.group(None), position=mid, rotation_y=rot)
        self.box((0, 0.05, 0), (0.5, 0.1, L - 0.04), col=color.rgb(1.4, 1.4, 1.36), parent=g)    # 底下一圈間接照明
        case = Entity(parent=g, position=(0, 1.0, 0), rotation_z=-12)     # 斜面玻璃櫃：靠走道那邊低、後面高
        self.box((0, 0.01, 0), (0.56, 0.02, L - 0.08), col=color.rgb32(236, 232, 222), parent=case)
        self.box((0, 0.14, 0), (0.56, 0.26, L - 0.1), col=color.rgba32(210, 230, 236, 40), parent=case)
        self.box((0, 0.27, 0), (0.58, 0.015, L - 0.06), col=color.rgb32(246, 246, 246), parent=case)
        n = max(2, int(L / 0.55))
        for i in range(n):
            z = -L / 2 + (i + 0.5) * L / n
            self.box((0, 0.025, z), (0.4, 0.012, 0.42), col=color.rgb32(118, 78, 52), parent=case)     # 咖啡色框
            self.box((0, 0.033, z), (0.32, 0.01, 0.34),
                     col=color.rgb32(*((226, 208, 168), (214, 194, 150), (236, 226, 200))[self._h(i, 7) % 3]), parent=case)
        normal = Vec3(-d.z, 0, d.x).normalized()      # 朝東北，面向走道
        key = ("calli", lines)
        if key not in self.t:
            self.t[key] = Texture(tx.calligraphy_sign(self.font_path, *lines), filtering="mipmap")
        self.quad(mid - d * 0.12 + normal * 0.305 + Vec3(0, 0.55, 0), (2.2, 0.44), self.t[key],
                  rot=(0, math.degrees(math.atan2(-normal.x, -normal.z)), 0), col=color.rgb(1.25, 1.25, 1.22))
        for cell in list(self.walkable):
            if self.seg_dist(cell, a, b) < 0.6:
                self.walkable.discard(cell)

    def shelf(self, c, r, p, run):
        self.shelf_runs.setdefault(run, []).append((c, r))
        tex = self.book_tex[(c * 7 + r * 3) % len(self.book_tex)]
        if self.spec.get("shelf_fill") == "dvd":      # 3F：影片裡大多是米白色的書，每三格夾一格 DVD
            k = c * 7 + r * 3
            tex = self.t["dvds"][k % 4] if k % 3 == 0 else self.t["light_books5"][k % 3]
        elif self.spec.get("shelf_fill") == "light":  # 6F 西文書，書背顏色淺
            tex = self.t["light_books"][(c * 7 + r * 3) % 4]
        if self.spec.get("end_style") == "board" and r >= 26:   # 2F 學位論文區：影片裡整排都是米黃色的論文
            tex = self.t["theses"][(c + r) % 2]
        blue_end = self.spec.get("end_style") == "blue"
        edge = color.rgb32(*self.spec.get("end_color", (40, 110, 190)))
        white = self.spec.get("white_shelves")    # 3F／4F 是白色的書架，側面一塊黃色的分類牌
        frame_col = color.rgb32(238, 238, 236) if white else color.white
        low = r in self.spec.get("low_rows", ())   # 2F 現期期刊：影片裡是一人腰高的白色矮書架
        H = 1.35 if low else 2.2
        mags = low and self.spec.get("end_style") == "board"    # 2F 現期期刊矮書架（影片 clip9 18–24s）：每層一塊斜板放雜誌
        self.box(p + Vec3(0, H / 2, 0), (CELL, H, 0.3 if mags else 0.5), None if white else self.t["metal"], col=frame_col)
        light = white or self.spec.get("shelf_fill") in ("dvd", "light")
        board = color.rgb32(246, 246, 244) if light else color.rgb32(150, 154, 158)
        rows = 3 if low else 6 if self.spec.get("shelf_fill") == "light" else 5
        for side in (1, -1):
            if mags:
                for k in range(rows):
                    hk = self._h(c, r, side, k)
                    if hk % 6 == 0:      # 有幾層是空的
                        continue
                    covers = self.t["covers"][hk % len(self.t["covers"])]
                    hold = Entity(parent=self.group(covers), position=p + Vec3(0, 0.12 + (k + 0.5) * (H - 0.17) / rows, side * 0.215),
                                  rotation_y=0 if side < 0 else 180)
                    q = Entity(parent=hold, model="quad", rotation_x=16, scale=(CELL * 0.94, (H - 0.17) / rows * 0.86), texture=covers)
                    q.texture_scale = (2, 1)
            else:
                # 書往裡面縮一點，前面露出層板的邊，看起來才有深度
                self.quad(p + Vec3(0, H / 2 - 0.02, side * 0.255), (CELL * 0.98, H - 0.1), tex,
                          rot=(0, 0 if side < 0 else 180, 0))
            for k in range(rows):
                y = (H - 0.07) - (H - 0.1) * ((k + 1) / rows - 1.5 / 128)
                self.box(p + Vec3(0, y - 0.01, side * 0.285), (CELL * 0.98, 0.028, 0.065), col=board)
            self.box(p + Vec3(0, 0.06, side * 0.285), (CELL, 0.12, 0.07), col=color.rgb32(60, 62, 66) if not light else board)
            for x in (0, CELL / 2):   # 每格中間、格跟格之間的直立柱
                if x and self.char(c + 1, r) != "B":
                    continue
                self.box(p + Vec3(x, H / 2, side * 0.285), (0.045, H, 0.07), col=board)
        self.box(p + Vec3(0, H + 0.025, 0), (CELL, 0.05, 0.66), col=board)   # 頂蓋
        for dc in (-1, 1):
            if self.char(c + dc, r) != "B":
                end = Vec3(dc, 0, 0)
                self.box(p + end * (CELL / 2) + Vec3(0, H / 2, 0), (0.06, H + 0.04, 0.66),
                         col=color.rgb32(240, 240, 238) if white else color.rgb32(90, 96, 100))
                if self.spec.get("end_style") == "board":   # 2F 學位論文：側面一大塊紅色牌子，白字印區號
                    face = p + end * (CELL / 2 + 0.035)
                    self.box(face + Vec3(0, 0.07, 0), (0.02, 0.1, 0.64), col=color.rgb32(196, 36, 40))     # 底下一條紅色踢腳（影片 6_008）
                    self.box(face + Vec3(0, H - (0.55 if not low else 0.45), 0), (0.02, 1.1 if not low else 0.86, 0.62), col=color.rgb32(196, 36, 40))
                    code = f"{'TR'[run % 2]}{(run * 37 + c) % 400 + 1:03d}"
                    if r < 26:     # 北邊現期期刊區的架子：紅牌印 2001、2002…（影片裡的樣子）
                        code = f"20{(run * 5 + c) % 12 + 1:02d}"
                    self.quad(face + end * 0.015 + Vec3(0, H - (0.24 if not low else 0.21), 0), (0.56, 0.3) if not low else (0.5, 0.27),
                              self.text_tex([code], w=160, h=86, bg=(196, 36, 40), fg=(255, 255, 255), sizes=[58]),
                              rot=(0, facing_y(end), 0))
                    # 影片 clip6 20s、clip9 20s：紅色壓克力上用四顆螺絲夾著兩張白色公告紙
                    title = "期刊陳列" if r < 26 else "學位論文"
                    if ("notice", title) not in self.t:
                        self.t[("notice", title)] = Texture(tx.notice_sheet(self.font_path, title), filtering="mipmap")
                    ny, nh = H - (0.72 if not low else 0.62), 0.34 if not low else 0.26
                    self.quad(face + end * 0.015 + Vec3(0, ny, 0), (0.5, nh), self.t[("notice", title)], rot=(0, facing_y(end), 0))
                    side_v = Vec3(end.z, 0, end.x)
                    for sx in (-0.21, 0.21):
                        for sy in (-nh / 2 + 0.03, nh / 2 - 0.03):
                            self.box(face + end * 0.025 + side_v * sx + Vec3(0, ny + sy, 0), (0.025, 0.025, 0.025),
                                     col=color.rgb32(200, 202, 206))
                    if r >= 26:     # 論文架頂上一塊小白牌
                        self.box(face - end * 0.12 + Vec3(0, H + 0.14, 0), (0.02, 0.22, 0.34), col=color.rgb32(246, 246, 246))
                        self.box(face - end * 0.12 + Vec3(0, H + 0.04, 0), (0.03, 0.04, 0.04), col=color.rgb32(180, 182, 186))
                    continue
                if blue_end:   # 6F：側板是霧面玻璃，兩邊鑲藍色邊條，上面一塊藍框的索書號牌
                    face = p + end * (CELL / 2 + 0.032)
                    self.box(face + Vec3(0, 0.85, 0), (0.01, 1.5, 0.58), col=color.rgb32(222, 230, 236))
                    for z in (-0.31, 0.31):
                        self.box(face + Vec3(0, 1.1, z), (0.02, 2.24, 0.05), col=edge)
                    self.box(face + Vec3(0, 2.0, 0), (0.02, 0.36, 0.66), col=edge)
                labels = self.spec.get("shelf_labels", CALL_NUMBERS)
                if "west_labels" in self.spec and c < self.spec["west_labels"][0]:
                    labels = self.spec["west_labels"][1]    # 6F 西北角是中文期刊合訂本
                label = labels[(run - 1) % len(labels)]
                code, name = label.split(" ")
                if "bay_prefix" in self.spec:   # 6F：藍牌上方印大大的架號 60xx，下面才是索書號（影片裡的 6039、6051…）
                    n = self.spec["bay_start"] + run - 1 if "bay_start" in self.spec else 39 + (run * 2) % 24
                    code, name = f"{self.spec['bay_prefix']}{n:02d}", f"{code} {name}"
                    code = self.spec.get("bay_codes", {}).get((c, r), code)   # 影片看得到的架號直接指定
                if blue_end:   # 影片：藍框裡上面白字架號，下面夾兩張白色紙卡
                    key = ("endcard", code, name)
                    if key not in self.t:
                        self.t[key] = Texture(tx.end_card(code, name.split(" ")[0], self.font_path, tuple(self.spec.get("end_color", (40, 110, 190)))),
                                              filtering="mipmap")
                    self.quad(p + end * (CELL / 2 + 0.045) + Vec3(0, 2.0, 0), (0.62, 0.39), self.t[key], rot=(0, facing_y(end), 0))
                    continue
                bg, fg = self.spec.get("label_colors", ((245, 200, 40), (40, 36, 30)) if white else ((30, 34, 40), (235, 235, 225)))
                self.quad(p + end * (CELL / 2 + 0.045) + Vec3(0, 2.0 if blue_end else 1.75, 0), (0.6 if blue_end else 0.5, 0.28 if blue_end else 0.26),
                          self.text_tex([code, name], w=160, h=80, bg=bg, fg=fg, sizes=[44 if "bay_prefix" in self.spec else 30, 16 if "bay_prefix" in self.spec else 20]),
                          rot=(0, facing_y(end), 0))
        self.collider(p + Vec3(0, H / 2, 0), (CELL, H, 0.62))

    def compact(self, c, r, p):
        self.box(p + Vec3(0, 1.3, 0), (CELL * 0.9, 2.6, CELL * 0.98), self.t["metal"], col=color.rgb32(150, 160, 150))
        for side in (1, -1):
            self.quad(p + Vec3(side * (CELL * 0.45 + 0.005), 1.25, 0), (CELL * 0.95, 2.4),
                      self.book_tex[(r + side) % 6], rot=(0, -90 * side, 0))
        if self.char(c, r + 1) not in "K":   # 走道那一端有手搖輪
            front = p + Vec3(0, 0, -CELL / 2 - 0.02)
            self.quad(front + Vec3(0, 1.3, 0), (CELL * 0.9, 2.6), col=color.rgb32(120, 130, 120), rot=(0, 180, 0))
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=10, radius=0.22, height=0.05, direction=(0, 0, -1)),
                   position=front + Vec3(0, 1.1, -0.02), color=color.rgb32(60, 60, 62))
            self.quad(front + Vec3(0, 2.2, -0.01), (0.5, 0.2),
                      self.text_tex([f"K-{c:02d}"], w=128, h=48, bg=(240, 240, 230), fg=(30, 30, 30), sizes=[30]),
                      rot=(0, 180, 0))
        self.collider(p + Vec3(0, 1.3, 0), (CELL * 0.9, 2.6, CELL * 0.98))

    _chair_cache = {}

    @classmethod
    def chair_mesh(cls, kind, col):
        """圓角的椅子（使用者 12/9：椅子是兩片板）。kind="pad"：軟墊木椅，椅背在 -z；"shell"：一體成型殼椅，椅背在 +z。"""
        key = (kind, col)
        if key not in cls._chair_cache:
            sh = body.Shape()
            if kind == "pad":
                dark = (45, 45, 50)
                sh.sweep([(-0.21, 0.465), (0.2, 0.465)], 0.44, 0.07, col, r=0.03, seg=1)                      # 坐墊
                sh.sweep([(-0.2, 0.6), (-0.22, 0.8), (-0.235, 0.96)], 0.42, 0.055, col, r=0.025, seg=1)       # 靠背墊（微微後仰）
                for x in (-0.2, 0.2):
                    sh.box((x, 0.22, 0.19), (0.03, 0.44, 0.03), dark)
                    sh.sweep([(-0.205, 0.0), (-0.215, 0.44), (-0.245, 0.98)], 0.03, 0.03, dark, at=(x, 0, 0), r=0.012, seg=1)
                    sh.sweep([(-0.19, 0.13), (0.18, 0.13)], 0.02, 0.02, dark, at=(x, 0, 0), r=0.008, seg=1)
            else:
                leg = (180, 182, 186)
                sh.sweep([(-0.23, 0.42), (-0.19, 0.46), (0.1, 0.46), (0.2, 0.5), (0.24, 0.62), (0.27, 0.82), (0.28, 0.96)],
                         0.44, 0.03, col, r=0.012, seg=1)                                                        # 一體成型的殼
                for x in (-0.18, 0.18):
                    for z in (-0.17, 0.17):
                        sh.box((x, 0.22, z), (0.022, 0.44, 0.022), leg)
            cls._chair_cache[key] = sh
        return cls._chair_cache[key].mesh()

    def chair(self, pos, rot):
        self.seats.append((Vec3(pos), rot))
        # 椅背在 -z 那一邊，坐的人面向 +z（跟旋轉椅一樣）
        Entity(parent=self.group(None), model=self.chair_mesh("pad", (70, 80, 110)), position=pos, rotation_y=rot)

    def shell_chair(self, pos, rot, col):
        """1F 那種一體成型的塑膠殼椅：彎彎的椅背，四支細鐵腳。"""
        self.seats.append((Vec3(pos), rot + 180))      # 殼椅的椅背在 +z，坐的人面向 -z
        c = (round(col[0] * 255), round(col[1] * 255), round(col[2] * 255))
        Entity(parent=self.group(None), model=self.chair_mesh("shell", c), position=pos, rotation_y=rot)

    def floor_lamp(self, pos):
        """輕學區窗邊的黑色落地燈。"""
        black = color.rgb32(35, 35, 38)
        self.box(pos + Vec3(0, 0.02, 0), (0.35, 0.04, 0.35), col=black)
        self.box(pos + Vec3(0, 0.95, 0), (0.035, 1.9, 0.035), col=black)
        Entity(parent=self.group(None), model=Cone(resolution=10, radius=0.22, height=0.28, add_bottom=False),
               position=pos + Vec3(0, 1.98, 0), color=black, rotation_x=180, double_sided=True)

    def round_table(self, c, r, p):
        """輕學區：白色圓桌（一支中柱、十字腳），旁邊擺黑白兩色的殼椅。"""
        self.hides.append(p)
        top = p + Vec3(0, 0.74, 0)
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=16, radius=0.55, height=0.04),
               position=top - Vec3(0, 0.04, 0), color=color.rgb32(222, 200, 165))
        self.box(p + Vec3(0, 0.36, 0), (0.07, 0.72, 0.07), col=color.rgb32(190, 192, 196))
        for rot in (45, 135):
            self.box(p + Vec3(0, 0.03, 0), (0.9, 0.04, 0.06), col=color.rgb32(190, 192, 196)).rotation_y = rot
        for k in range(4):
            if self.rng.random() < 0.8:
                ang = math.radians(k * 90 + self.rng.uniform(-20, 20))
                col = color.rgb32(*self.rng.choice([(245, 245, 245), (40, 42, 46), (225, 120, 40), (60, 110, 170), (200, 60, 50)]))
                self.shell_chair(p + Vec3(math.sin(ang), 0, math.cos(ang)) * 0.85, math.degrees(ang) + self.rng.uniform(-15, 15), col)
        if self.char(c + 2, r) == "W" or self.char(c + 1, r) == "W":
            self.floor_lamp(p + Vec3(CELL * 0.55, 0, 0.5))
        self.clutter(top + Vec3(0, 0.0, 0), 0.25)
        self.collider(p + Vec3(0, 0.4, 0), (1.1, 0.8, 1.1), occludes=False)

    def chair_rows(self, p):
        """清沙龍：一排排紅、白、橘、藍的殼椅，面向北邊的白板。"""
        cols = [color.rgb32(185, 40, 35), color.rgb32(240, 240, 240), color.rgb32(215, 105, 45), color.rgb32(30, 95, 140),
                color.rgb32(35, 36, 40)]
        for i, x in enumerate((-0.6, 0, 0.6)):
            for j, z in enumerate((0.45, -0.45)):
                if self.rng.random() < 0.92:
                    self.shell_chair(p + Vec3(x, 0, z), 180 + self.rng.uniform(-6, 6),
                                     cols[(i + int(p.x)) % 4] if self.rng.random() < 0.6 else self.rng.choice(cols))
        self.collider(p + Vec3(0, 0.5, 0), (CELL * 0.9, 1.0, CELL * 0.9), occludes=False)

    def circle(self, spec):
        """知識集：黑色地毯圓區，天花板一圈發光的白色環，三條白色弧形骨架從地上彎上去接到環上，木色展示板。"""
        cx, cy = spec["center"]
        R = spec["radius"] * CELL
        center = Vec3(cx * CELL, 0, -cy * CELL)
        Entity(model=fastops.cylinder(resolution=48, radius=R, height=0.02), position=center + Vec3(0, 0.005, 0),
               color=color.rgb32(*spec.get("carpet", (30, 31, 34))))
        Entity(model=fastops.cylinder(resolution=48, radius=R + 0.08, height=0.012), position=center,
               color=color.rgb32(170, 172, 176))   # 不鏽鋼收邊
        halo_r, n = R * 0.9, 40
        for i in range(n):   # 天花板的白色光環
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p0 = center + Vec3(math.cos(a0), 0, math.sin(a0)) * halo_r
            p1 = center + Vec3(math.cos(a1), 0, math.sin(a1)) * halo_r
            seg = Entity(model="cube", position=(p0 + p1) / 2 + Vec3(0, WALL_H - 0.3, 0), scale=(1.1, 0.45, (p1 - p0).length() + 0.05),
                         color=color.rgb(*spec.get("halo", (1.25, 1.25, 1.3))))
            seg.look_at(p1 + Vec3(0, WALL_H - 0.3, 0))
            seg.rotation_x = 0
        for start in (200, 320, 80):   # 白色弧形骨架：從地毯邊緣斜斜地彎上去
            prev = None
            for k in range(9):
                t = k / 8
                a = math.radians(start + 50 * t)
                rad = R * (1.0 - 0.1 * t)
                pt = center + Vec3(math.cos(a) * rad, (WALL_H - 0.5) * math.sin(t * math.pi / 2), math.sin(a) * rad)
                if prev is not None:
                    seg = Entity(model="cube", position=(prev + pt) / 2, scale=(0.35, 0.06, (pt - prev).length() + 0.08),
                                 color=color.rgb32(245, 245, 245))
                    seg.look_at(pt)
                prev = pt
        for k, (c, r, rot) in enumerate(spec["boards"]):
            self.cover_board(Vec3(c * CELL, 0, -r * CELL), rot, k)

    def cover_board(self, p, rot, k):
        """木色展示板：兩面都貼著書的封面，底下一個木頭底座。"""
        b = Entity(position=p, rotation_y=rot)
        Entity(parent=b, model="cube", position=(0, 1.15, 0), scale=(0.9, 1.9, 0.12), color=color.rgb32(242, 240, 234))
        for side in (1, -1):
            Entity(parent=b, model="quad", position=(0, 1.15, side * 0.065), scale=(0.88, 1.85),
                   texture=self.t["covers"][(k + (side > 0)) % 4], rotation_y=0 if side < 0 else 180)
        Entity(parent=b, model="cube", position=(0, 0.1, 0), scale=(0.75, 0.2, 0.35), color=color.rgb32(200, 175, 135))
        Entity(parent=b, model="cube", position=(0, 0.6, 0), scale=(0.95, 0.03, 0.25), color=color.rgb32(185, 160, 125), collider="box")
        self.collider(p + Vec3(0, 1.0, 0), (0.95, 2.0, 0.95), occludes=False).rotation_y = rot

    def info_desk(self, p, live=False):
        """1F 資訊島：一長條淺木色桌面、不鏽鋼桌腳、懸臂螢幕，配白色旋轉椅。"""
        top = p + Vec3(0, 0.78, 0)
        self.box(top - Vec3(0, 0.02, 0), (CELL * 1.01, 0.05, 0.85), col=color.rgb32(225, 200, 160))
        self.box(p + Vec3(0, 0.38, 0), (0.08, 0.76, 0.08), col=color.rgb32(185, 188, 192))
        self.monitor(top + Vec3(0, 0, 0.18), 0, live=live)
        self.swivel_chair(p + Vec3(self.rng.uniform(-0.3, 0.3), 0, -0.75), self.rng.uniform(-25, 25))
        self.collider(p + Vec3(0, 0.4, 0), (CELL, 0.8, 0.85), occludes=False)

    def monitor(self, base, rot, live=False, w=0.56):
        """一台液晶螢幕：細邊框、背後的外殼、支架和底座，前面放鍵盤和滑鼠。
        base 是桌面上螢幕底座的位置；rot 跟 quad 一樣，0 是螢幕朝 -z（坐的人在 -z 那邊）。"""
        a = math.radians(rot)

        def at(x, y, z):    # 本地座標換成世界座標（跟 Ursina 的 rotation_y 同一個方向）
            return base + Vec3(x * math.cos(a) + z * math.sin(a), y, -x * math.sin(a) + z * math.cos(a))
        h = w * 0.6
        cy = 0.13 + h / 2
        dark, grey = color.rgb32(28, 28, 32), color.rgb32(58, 58, 64)
        parts = [((0, cy, 0), (w + 0.02, h + 0.02, 0.022), dark),          # 邊框
                 ((0, cy, 0.026), (w * 0.62, h * 0.6, 0.035), grey),      # 背後鼓起來的外殼
                 ((0, 0.085, 0.05), (0.045, 0.17, 0.025), grey),           # 支架
                 ((0, 0.008, 0.035), (0.24, 0.016, 0.17), grey),           # 底座
                 ((0.27, 0.012, -0.3), (0.06, 0.022, 0.1), color.rgb32(40, 40, 44)),   # 滑鼠
                 ((0, 0.008, -0.3), (0.44, 0.016, 0.15), color.rgb32(46, 46, 50))]     # 鍵盤底
        for pos, sc, col in parts:
            self.box(at(*pos), sc, col=col).rotation_y = rot
        # 有貼圖的東西不放進 group(None)，不然貼圖會不見
        Entity(model="quad", position=at(0, 0.0175, -0.3), scale=(0.42, 0.13), rotation=(90, rot, 0),
               texture=self.t["keyboard"])
        k = self.rng.randrange(len(self.t["screens"]))
        Entity(model="quad", position=at(0, cy, -0.0125), scale=(w - 0.012, h - 0.012), rotation_y=rot,
               texture=self.t["screens"][k], color=color.rgb(1.35, 1.35, 1.35) if live else color.rgb(1.08, 1.08, 1.08))

    def swivel_chair(self, pos, rot):
        """白色辦公旋轉椅：殼椅加上五爪腳和輪子。"""
        self.seats.append((Vec3(pos), rot))
        ch = Entity(parent=self.group(None), position=pos, rotation_y=rot)
        white, steel = color.rgb32(240, 240, 240), color.rgb32(185, 188, 192)
        self.box((0, 0.5, 0), (0.46, 0.05, 0.44), col=white, parent=ch)
        self.box((0, 0.78, -0.2), (0.44, 0.5, 0.04), col=white, parent=ch)
        self.box((0, 0.27, 0), (0.05, 0.45, 0.05), col=steel, parent=ch)
        self.box((0, 0.46, 0), (0.12, 0.05, 0.12), col=color.rgb32(60, 60, 64), parent=ch)   # 氣壓棒底座
        for x in (-0.25, 0.25):     # 扶手
            self.box((x, 0.62, 0.02), (0.035, 0.22, 0.035), col=steel, parent=ch)
            self.box((x, 0.735, 0.0), (0.06, 0.03, 0.3), col=color.rgb32(70, 70, 74), parent=ch)
        for k in range(5):
            a = math.radians(k * 72)
            leg = self.box((math.sin(a) * 0.15, 0.06, math.cos(a) * 0.15), (0.04, 0.03, 0.3), col=steel, parent=ch)
            leg.rotation_y = k * 72
            self.box((math.sin(a) * 0.29, 0.025, math.cos(a) * 0.29), (0.05, 0.05, 0.05), col=color.rgb32(40, 40, 44), parent=ch)

    def stack_ceiling(self):
        """6F 書庫上面（影片 2744…_015～_023）：天花板是深灰色、看得到管線的開放天花，
        每條走道上方一條細長的白色燈管，沿著走道方向。"""
        if not self.spec.get("dark_stacks"):
            return
        dark, pipe, lamp = color.rgb32(70, 72, 76), color.rgb32(96, 98, 102), color.rgb(1.5, 1.5, 1.45)
        g = self.group(None)
        shelves = {(c, r) for r, row in enumerate(self.level) for c, ch in enumerate(row) if ch == "B"}
        cells = set(shelves)
        for (c, r) in shelves:      # 書架那一區外面再多一圈，深色天花板才不會剛好切在書架邊上
            for dc, dr in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                if (c + dc, r + dr) in self.walkable:
                    cells.add((c + dc, r + dr))
        for (c, r) in cells:
            yield
            p = cell_pos(c, r)
            Entity(parent=g, model="quad", position=p + Vec3(0, WALL_H - 0.05, 0), scale=(CELL + 0.02, CELL + 0.02),
                   rotation_x=-90, color=dark)
            if self._h(c, r) % 3 == 0:
                self.box(p + Vec3(0, WALL_H - 0.22, 0.5), (CELL + 0.01, 0.14, 0.14), col=pipe)          # 風管／管線
        for (c, r) in shelves:      # 書架和書架中間的走道（格子跟格子的交界）上方一條燈管，沿著走道
            for dr in (-1, 1):
                if (c, r + dr) in shelves and dr == -1:
                    continue        # 兩排書架之間的燈只放一次
                if (c, r + dr) in shelves or (c, r + dr) in self.walkable:
                    q = cell_pos(c, r) + Vec3(0, WALL_H - 0.4, dr * -CELL / 2)
                    self.box(q, (CELL + 0.01, 0.04, 0.1), col=lamp)
                    self.box(q + Vec3(0, 0.18, 0), (0.02, 0.36, 0.02), col=dark)

    def grid_ceiling(self, c0, r0, c1, r1, tex="grid"):
        """深色的鋁格柵天花板。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 - 0.5) * CELL
        z0, z1 = -(r0 - 0.5) * CELL, -(r1 - 0.5) * CELL
        w, d = abs(x1 - x0), abs(z1 - z0)
        Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H - 0.03, (z0 + z1) / 2), scale=(w, d), rotation_x=-90,
               texture=self.t[tex], texture_scale=(w / 2, d / 2))

    def soffit(self, center, radii, a0, a1):
        """清沙龍上方一圈一圈往下降的白色弧形天花板，每層邊緣一條燈。"""
        cx, cy = center
        c = Vec3(cx * CELL, 0, -cy * CELL)
        for i, rad in enumerate(sorted(radii, reverse=True)):
            y = WALL_H - 0.15 - i * 0.12
            rad *= CELL
            n = 18
            for k in range(n):
                t0 = math.radians(a0 + (a1 - a0) * k / n)
                t1 = math.radians(a0 + (a1 - a0) * (k + 1) / n)
                p0 = c + Vec3(math.cos(t0) * rad, y, -math.sin(t0) * rad)
                p1 = c + Vec3(math.cos(t1) * rad, y, -math.sin(t1) * rad)
                seg = Entity(model="cube", position=(p0 + p1) / 2, scale=(0.9, 0.12 + i * 0.12, (p1 - p0).length() + 0.05),
                             color=color.rgb32(244, 244, 244))
                seg.look_at(p1)
                lit = Entity(model="cube", position=(p0 + p1) / 2 - Vec3(0, 0.07 + i * 0.06, 0),
                             scale=(0.08, 0.02, (p1 - p0).length() + 0.05), color=color.rgb(1.4, 1.4, 1.3))
                lit.look_at(p1 - Vec3(0, 0.07 + i * 0.06, 0))
                off = (seg.right * 0.42)
                lit.position += off

    def rope(self, pts):
        """不鏽鋼立柱拉紅色伸縮帶（只是裝飾，人可以從旁邊繞過去）。"""
        steel = color.rgb32(190, 192, 196)
        ps = [Vec3(c * CELL, 0, -r * CELL) for c, r in pts]
        for p in ps:
            self.box(p + Vec3(0, 0.02, 0), (0.3, 0.04, 0.3), col=steel)
            self.box(p + Vec3(0, 0.48, 0), (0.06, 0.95, 0.06), col=steel)
        for a, b in zip(ps, ps[1:]):
            band = Entity(model="cube", position=(a + b) / 2 + Vec3(0, 0.88, 0), scale=(0.01, 0.06, (b - a).length()),
                          color=color.rgb32(200, 30, 35))
            band.look_at(b + Vec3(0, 0.88, 0))

    def tv(self, p, d):
        """柱子上一上一下兩台公告螢幕。"""
        face = p + d * 0.53
        for y, lines, bg in ((2.05, ["圖書館內請保持安靜", "Please keep quiet"], (240, 200, 40)),
                             (1.35, ["期中考週", "館藏區 22:00 閉館"], (245, 245, 240))):
            self.box(face + Vec3(0, y, 0), (0.06 if d.x else 0.95, 0.58, 0.95 if d.x else 0.06), col=color.rgb32(20, 20, 22))
            Entity(model="quad", position=face + d * 0.035 + Vec3(0, y, 0), scale=(0.85, 0.5),
                   rotation=(0, facing_y(d), 0), color=color.rgb(1.1, 1.1, 1.1),
                   texture=self.text_tex(lines, w=200, h=118, bg=bg, fg=(40, 30, 30), sizes=[24, 18]))

    def pickup_gate(self, x, y):
        """自助取書區門口那種紅邊白板的防盜門。"""
        p = Vec3(x * CELL, 0, -y * CELL)
        self.box(p + Vec3(0, 0.85, 0), (0.08, 1.7, 0.5), col=color.rgb32(245, 245, 245))
        for z in (-0.25, 0.25):
            self.box(p + Vec3(0, 0.85, z), (0.1, 1.72, 0.04), col=color.rgb32(170, 30, 35))
        self.box(p + Vec3(0, 1.72, 0), (0.1, 0.03, 0.5), col=color.rgb(0.6, 0.7, 1.4))

    def plank_ceiling(self, c0, r0, c1, r1):
        """聯合櫃臺上面那片木條天花板，邊緣一圈白色的弧形燈槽。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 - 0.5) * CELL
        z0, z1 = -(r0 - 0.5) * CELL, -(r1 - 0.5) * CELL
        center = Vec3((x0 + x1) / 2, WALL_H - 0.02, (z0 + z1) / 2)
        w, d = abs(x1 - x0), abs(z1 - z0)
        Entity(model="quad", position=center, scale=(w, d), rotation_x=-90, texture=self.t["planks"],
               texture_scale=(w / 2, d / 2))
        Entity(model="cube", position=Vec3(x1, WALL_H - 0.3, center.z), scale=(0.3, 0.6, d), color=color.rgb32(240, 240, 240))
        Entity(model="cube", position=Vec3(x1 + 0.16, WALL_H - 0.6, center.z), scale=(0.04, 0.03, d), color=color.rgb(1.4, 1.4, 1.35))

    def clutter(self, top, spread):
        """桌上的書、講義、喝一半的飲料。"""
        for _ in range(self.rng.randint(1, 3)):
            off = Vec3(self.rng.uniform(-spread, spread), 0, self.rng.uniform(-0.25, 0.25))
            h = self.rng.uniform(0.03, 0.12)
            book = self.box(top + off + Vec3(0, h / 2, 0), (0.22, h, 0.3), col=color.rgb32(*self.rng.choice(tx.BOOK_COLORS)))
            book.rotation_y = self.rng.uniform(-25, 25)
            pages = self.box(top + off + Vec3(0.015, h / 2, 0), (0.2, h * 0.8, 0.31), col=color.rgb32(238, 232, 214))
            pages.rotation_y = book.rotation_y       # 書頁那一邊是白的
        if self.rng.random() < 0.5:
            self.box(top + Vec3(self.rng.uniform(-spread, spread), 0.08, 0.1), (0.07, 0.16, 0.07),
                     col=color.rgb32(200, 190, 160))

    def lamp(self, top):
        self.box(top + Vec3(0, 0.2, 0), (0.03, 0.4, 0.03), col=color.rgb32(40, 40, 40))
        self.box(top + Vec3(0, 0.42, 0.06), (0.18, 0.06, 0.12), col=color.rgb32(230, 220, 170))

    def table(self, p):
        self.hides.append(p)
        top = p + Vec3(0, 0.76, 0)
        self.box(top - Vec3(0, 0.02, 0), (1.7, 0.05, 1.0), self.t["wood"])
        edge = color.rgb32(70, 52, 36)
        for z in (-0.5, 0.5):        # 桌緣封邊
            self.box(top + Vec3(0, -0.02, z), (1.72, 0.055, 0.02), col=edge)
        for x in (-0.85, 0.85):
            self.box(top + Vec3(x, -0.02, 0), (0.02, 0.055, 1.02), col=edge)
        steel = color.rgb32(50, 50, 54)
        for z in (-0.4, 0.4):
            self.box(top + Vec3(0, -0.1, z), (1.5, 0.1, 0.03), col=steel)          # 桌下橫樑
        for x in (-0.75, 0.75):
            for z in (-0.4, 0.4):
                self.box(p + Vec3(x, 0.37, z), (0.05, 0.74, 0.05), col=steel)
                self.box(p + Vec3(x, 0.01, z), (0.08, 0.02, 0.08), col=color.rgb32(30, 30, 32))   # 腳墊
        self.box(top + Vec3(0, 0.005, 0), (0.24, 0.012, 0.08), col=color.rgb32(40, 40, 44))      # 桌面中間的插座盒
        for x in (-0.06, 0.06):
            self.box(top + Vec3(x, 0.012, 0), (0.05, 0.004, 0.03), col=color.rgb32(220, 220, 215))
        for x in (-0.45, 0.45):
            for z, rot in ((-0.75, 0), (0.75, 180)):
                if self.rng.random() < 0.85:
                    jitter = self.rng.uniform(-15, 15)
                    self.chair(p + Vec3(x + self.rng.uniform(-0.1, 0.1), 0, z), rot + jitter)
        if self.rng.random() < 0.5:
            self.lamp(top + Vec3(0, 0, 0))
        self.clutter(top, 0.6)
        self.collider(p + Vec3(0, 0.4, 0), (1.7, 0.8, 1.0), occludes=False)

    def carrel(self, p):
        self.hides.append(p)
        top = p + Vec3(0, 0.76, 0)
        if self.spec.get("white"):   # 白色桌面、霧面玻璃隔板、白色旋轉椅
            self.box(top - Vec3(0, 0.02, 0), (1.2, 0.05, 0.7), col=color.rgb32(240, 240, 238))
            for x in (-0.6, 0.6):
                self.box(p + Vec3(x, 0.65, 0), (0.04, 1.3, 0.75), col=color.rgba32(222, 230, 232, 190))
            self.box(p + Vec3(0, 1.0, -0.36), (1.2, 0.5, 0.04), col=color.rgba32(222, 230, 232, 190))
            self.monitor(top + Vec3(0, 0, -0.18), 180, w=0.5)     # 螢幕朝 +z，對著坐的人
            self.swivel_chair(p + Vec3(0, 0, 0.6), 180 + self.rng.uniform(-20, 20))
        else:
            self.box(top - Vec3(0, 0.02, 0), (1.2, 0.05, 0.7), self.t["wood"])
            for x in (-0.6, 0.6):
                self.box(p + Vec3(x, 0.65, 0), (0.04, 1.3, 0.75), col=color.rgb32(120, 110, 95))
            self.box(p + Vec3(0, 1.0, -0.36), (1.2, 0.5, 0.04), col=color.rgb32(120, 110, 95))
            self.chair(p + Vec3(0, 0, 0.6), 180 + self.rng.uniform(-20, 20))
        self.lamp(top + Vec3(0.35, 0, -0.2))
        self.clutter(top, 0.3)
        self.collider(p + Vec3(0, 0.65, 0), (1.25, 1.3, 0.75), occludes=False)

    def counter(self, c, r, p):
        if self.floor == "1F" and not any(i["kind"] == "counter_pc" for i in self.interactables):
            self.interactables.append(dict(kind="counter_pc", pos=p + Vec3(CELL * 0.6, 0, 0)))
        if self.spec.get("white"):
            self.white_counter(c, r, p)
            return
        self.box(p + Vec3(0, 0.55, 0), (1.0, 1.1, CELL), self.t["wood"], tscale=(1, 2))
        self.box(p + Vec3(0, 1.12, 0), (1.15, 0.05, CELL * 1.02), col=color.rgb32(210, 205, 195))
        self.box(p + Vec3(0.1, 1.35, 0.3), (0.05, 0.38, 0.55), col=color.rgb32(30, 30, 32))
        self.quad(p + Vec3(0.13, 1.35, 0.3), (0.5, 0.32), self.t["screen"], rot=(0, -90, 0))
        self.collider(p + Vec3(0, 0.55, 0), (1.0, 1.1, CELL), occludes=False)

    def white_counter(self, c, r, p):
        """1F 聯合櫃臺：白色人造石的弧形服務台，一格一個窗口：螢幕、號碼牌、外側一張白色高腳椅。"""
        n = sum(1 for rr in range(r) if self.char(c, rr) == "S") + 1
        white = color.rgb32(242, 242, 240)
        self.box(p + Vec3(0, 0.5, 0), (1.0, 1.0, CELL * 1.01), col=white)
        self.box(p + Vec3(0.05, 1.02, 0), (1.15, 0.05, CELL * 1.02), col=color.rgb32(250, 250, 250))
        self.box(p + Vec3(0.45, 0.06, 0), (0.12, 0.08, CELL), col=color.rgb(1.3, 1.3, 1.25))   # 底下的間接照明
        self.box(p + Vec3(-0.1, 1.33, 0.2), (0.04, 0.38, 0.55), col=color.rgb32(25, 25, 28))
        self.quad(p + Vec3(-0.075, 1.33, 0.2), (0.5, 0.32), self.t["screen"], rot=(0, -90, 0))
        self.box(p + Vec3(0.3, 1.2, -0.45), (0.04, 0.3, 0.35), col=white)
        self.quad(p + Vec3(0.33, 1.2, -0.45), (0.3, 0.26),
                  self.text_tex([str(n)], w=64, h=56, bg=(250, 250, 250), fg=(60, 40, 110), sizes=[40]), rot=(0, -90, 0))
        self.shell_chair(p + Vec3(0.95, 0, -0.45), 90 + self.rng.uniform(-20, 20), color.rgb32(240, 240, 240))
        self.collider(p + Vec3(0, 0.55, 0), (1.0, 1.1, CELL), occludes=False)

    def pillar(self, p):
        if self.spec.get("white"):   # 1F 是光滑的白色圓柱
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=28, radius=0.5, height=WALL_H),
                   position=p, color=color.rgb32(238, 238, 236))
            if self.spec.get("pillar_light"):     # 2F 影片 clip6 18–22s：柱子上方一小條藍色的燈
                for dz in (-1, 1):
                    self.box(p + Vec3(0, 2.62, dz * 0.495), (0.26, 0.05, 0.02), col=color.rgb(0.55, 0.95, 2.2))
        else:
            Entity(parent=self.group(self.t["wall"]), model=fastops.cylinder(resolution=28, radius=0.5, height=WALL_H),
                   position=p, texture=self.t["wall"], texture_scale=(3, 1))
        self.collider(p + Vec3(0, WALL_H / 2, 0), (0.9, WALL_H, 0.9))
        self.pillars = getattr(self, "pillars", 0) + 1
        if self.pillars % 3 == 1:      # 影片裡很多柱子腳邊都有一支紅色滅火器
            d = Vec3(*self.rng.choice(((0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0))))
            q = p + d * 0.62
            Entity(model=fastops.cylinder(resolution=10, radius=0.085, height=0.5), position=q, color=color.rgb32(200, 30, 30))
            self.box(q + Vec3(0, 0.55, 0), (0.07, 0.1, 0.07), col=color.rgb32(30, 30, 32))
            self.box(q + Vec3(0.06, 0.58, 0), (0.12, 0.02, 0.03), col=color.rgb32(30, 30, 32))
            self.quad(q + d * 0.087 + Vec3(0, 0.28, 0), (0.1, 0.14), col=color.rgb32(245, 235, 200), rot=(0, facing_y(d), 0))
        if (round(p.x / CELL), round(-p.z / CELL)) in self.spec.get("pillar_benches", ()):
            self.pillar_bench(p)

    _wave_bench = None

    def pillar_bench(self, p):
        """2F 柱子旁的橘色波浪長椅（影片 clip6 6–10s）：一條厚厚的橘色軟墊帶子，靠柱子那端拱起一個浪，
        底下細細的鍍鉻腳。擺在柱子北邊，長邊東西向。"""
        if World._wave_bench is None:
            pts = [(-0.85, 0.42), (-0.5, 0.42), (-0.2, 0.44), (0.05, 0.56), (0.28, 0.68), (0.5, 0.62), (0.7, 0.46), (0.88, 0.42)]
            path = []      # Catmull-Rom 細分，弧線才圓順
            for k in range(len(pts) - 1):
                p0, p1, p2, p3 = pts[max(k - 1, 0)], pts[k], pts[k + 1], pts[min(k + 2, len(pts) - 1)]
                for t in (0, 0.25, 0.5, 0.75):
                    t2, t3 = t * t, t * t * t
                    path.append(tuple(0.5 * (2 * p1[a] + (-p0[a] + p2[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t2
                                             + (-p0[a] + 3 * p1[a] - 3 * p2[a] + p3[a]) * t3) for a in (0, 1)))
            path.append(pts[-1])
            sh = body.Shape()
            sh.sweep(path, 0.5, 0.15, (236, 146, 28), r=0.05, seg=3)
            chrome = (196, 198, 204)
            for z in (-0.7, -0.1, 0.72):
                for x in (-0.19, 0.19):
                    sh.box((x, 0.18, z), (0.025, 0.36, 0.025), chrome)
                sh.box((0, 0.02, z), (0.42, 0.02, 0.03), chrome)
            World._wave_bench = sh
        self.soft_entity(World._wave_bench.mesh(), p + Vec3(0, 0, 0.86), 90)
        self.collider(p + Vec3(0, 0.3, 0.86), (1.85, 0.6, 0.55), occludes=False)     # 比桌面矮，桌上小物才不會擺到椅子上

    def gate_bank(self, center, dir, n, step):
        """1F 入館：順著斜面落地窗排成一列的不鏽鋼感應閘門，機箱之間是一條條通道，中間灰色擋板。"""
        dc, dr = dir
        along = Vec3(dc, 0, -dr).normalized()           # 世界座標裡沿著窗的方向
        normal = Vec3(-along.z, 0, along.x)             # 走進館內的方向（機箱長邊朝這個方向）
        rot = math.degrees(math.atan2(normal.x, normal.z))
        c0 = Vec3(center[0] * CELL, 0, -center[1] * CELL)
        steel, dark = color.rgb32(176, 178, 182), color.rgb32(70, 72, 78)
        for i in range(n):
            q = c0 + along * ((i - (n - 1) / 2) * step * CELL)
            e = Entity(parent=self.group(None), position=q, rotation_y=rot)
            self.box((0, 0.5, 0), (0.3, 1.0, 1.25), col=steel, parent=e)
            self.box((0, 1.01, 0), (0.32, 0.03, 1.27), col=dark, parent=e)
            self.box((0, 0.72, 0.64), (0.22, 0.05, 0.02), col=color.rgb(0.5, 1.6, 0.7), parent=e)    # 綠燈
            self.box((0, 1.1, -0.35), (0.24, 0.16, 0.2), col=color.rgb32(200, 200, 204), parent=e)   # 刷卡機
            if i < n - 1:   # 擋板：從機箱伸到通道中間
                self.box((0.3, 0.62, 0), (0.3, 0.55, 0.02), col=color.rgba32(120, 124, 130, 170), parent=e)
            Entity(model="cube", position=q + Vec3(0, 0.5, 0), rotation_y=rot, scale=(0.3, 1.0, 1.25),
                   collider="box", visible=False)
        # 每兩道通道上面一塊小牌子：靠出口門那兩道是出口、靠入口門那兩道是入口
        if n == 5:
            for k, (zh, en, bg) in ((-1, ("出口", "Exit", (180, 50, 50))), (1, ("入口", "Entrance", (40, 130, 80)))):
                q = c0 + along * (k * step * CELL)
                tex = self.text_tex([zh, en], w=128, h=64, bg=bg, fg=(255, 255, 255), sizes=[30, 14])
                e = Entity(parent=self.group(tex), position=q + Vec3(0, 1.45, 0), rotation_y=rot)
                self.quad((0, 0, -0.01), (0.9, 0.45), tex, rot=(0, 0, 0), parent=e)
                self.quad((0, 0, 0.01), (0.9, 0.45), tex, rot=(0, 180, 0), parent=e)
                for x in (-0.3, 0.3):
                    self.box(q + along * x + Vec3(0, 1.22, 0), (0.025, 0.42, 0.025), col=steel)
        # 兩端用灰色矮欄杆接到窗邊，人一定要從閘門過
        for s in (-1, 1):
            q = c0 + along * (s * ((n - 1) / 2 * step * CELL + 0.6))
            e = Entity(parent=self.group(None), position=q, rotation_y=rot)
            self.box((0, 0.5, -0.4), (0.06, 1.0, 1.6), col=color.rgba32(200, 210, 214, 150), parent=e)
            self.box((0, 1.0, -0.4), (0.08, 0.04, 1.62), col=steel, parent=e)

    def facade_door(self, p, zh, en):
        """斜面落地窗上的玻璃門：深色門框、兩片玻璃門、上面一塊出口／入口牌，門內一塊深色地墊。"""
        a, b = self.spec["curves"][0]["pts"]
        d = Vec3((b[0] - a[0]) * CELL, 0, -(b[1] - a[1]) * CELL).normalized()
        rot = math.degrees(math.atan2(d.x, d.z)) + 90       # 門面平行窗
        inside = Vec3(-d.z, 0, d.x)        # 往館內（東邊）
        frame = color.rgb32(52, 54, 58)
        p = p + inside * 0.3          # 稍微往館內，才不會被落地窗的外景貼圖蓋住
        e = Entity(parent=self.group(None), position=p, rotation_y=rot)
        for x in (-0.95, 0.95):
            self.box((x, 1.3, 0), (0.1, 2.6, 0.14), col=frame, parent=e)
        self.box((0, 2.65, 0), (2.0, 0.14, 0.16), col=frame, parent=e)
        self.box((0, 0.03, 0), (1.9, 0.04, 0.16), col=color.rgb32(150, 152, 156), parent=e)
        for x in (-0.46, 0.46):
            self.box((x, 1.28, 0), (0.86, 2.5, 0.03), col=color.rgba32(190, 215, 225, 70), parent=e)
            self.box((x + (0.38 if x < 0 else -0.38), 1.1, 0.05), (0.03, 0.5, 0.04), col=color.rgb32(190, 192, 196), parent=e)
        sign = self.text_tex([zh, en], w=200, h=72, bg=(72, 58, 128), fg=(250, 250, 250), sizes=[30, 16])
        self.quad(p + inside * 0.12 + Vec3(0, 2.95, 0), (0.9, 0.32), sign, rot=(0, math.degrees(math.atan2(-inside.x, -inside.z)), 0))
        self.quad(p + inside * 1.2 + Vec3(0, 0.012, 0), (1.8, 1.6), col=color.rgb32(46, 46, 50),
                  rot=(90, math.degrees(math.atan2(d.x, d.z)), 0))

    def orange_desks(self, spots):
        """3F 搖搖椅旁（IMG_1322）：淺木色圓弧桌、中間一片霧面隔板，兩邊是橘／駝色天鵝椅（十字星腳）。"""
        import body
        from shading import lit_shader, person_shader
        sh = body.Shape()
        wood, wood2, chrome = (226, 196, 150), (200, 166, 118), (190, 192, 198)
        tones = [(226, 108, 36), (204, 148, 88)]
        for c, r in spots:
            x, z = c * CELL, -r * CELL
            sh.ellipsoid((x, 0.725, z), (0.86, 0.03, 0.46), wood, seg=32, rings=6)
            sh.tube(0.06, 0.7, 0.3, 0.3, wood2, seg=24, at=(x, 0, z), sx=2.0)
            for dx in (-0.55, 0.55):                       # 金屬腳
                sh.box((x + dx, 0.03, z), (0.08, 0.04, 0.7), chrome)
            for dx in (-0.4, 0.4):
                for side in (1, -1):
                    cx, cz = x + dx + self.rng.uniform(-0.05, 0.05), z + side * 0.78
                    yaw = (0 if side > 0 else 180) + self.rng.uniform(-25, 25)
                    col = self.rng.choice(tones)
                    R = body._rot(0, yaw, 0)
                    sh.ellipsoid((cx, 0.5, cz), (0.27, 0.08, 0.26), col, rot=(0, yaw, 0))
                    for lobe in (-1, 1):                   # 天鵝椅：上緣分成兩瓣的高椅背
                        q = R((lobe * 0.07, 0, 0.17))
                        sh.ellipsoid((cx + q[0], 0.78, cz + q[2]), (0.19, 0.28, 0.08), col, rot=(-14, yaw + lobe * 8, lobe * -6))
                    sh.tube(0.06, 0.44, 0.03, 0.025, chrome, at=(cx, 0, cz))
                    for k in range(5):
                        sh.tube(0.0, 0.28, 0.015, 0.012, chrome, at=(cx, 0.05, cz), rot=(90, yaw + k * 72, 0))
            self.box((0, 0, 0), (1.5, 0.5, 0.03), col=color.rgba32(225, 235, 238, 150),
                     parent=Entity(position=(x, 1.0, z)))   # 霧面隔板
            self.collider(Vec3(x, 0.4, z), (1.8, 0.8, 1.0), occludes=False)
            self.hides.append(Vec3(x, 0, z))
            self.walkable.discard((round(c), round(r)))
        e = Entity(model=sh.mesh(), double_sided=True)
        e.shader = person_shader

    def quiet_tables(self, runs):
        """6F 安靜閱覽區：南北向的長木桌，桌子中線一道白色隔板，兩邊各一排木椅面對隔板。"""
        steel, white = color.rgb32(60, 60, 64), color.rgb32(242, 242, 238)
        for c, r0, r1 in runs:
            x = c * CELL
            z0, z1 = -r0 * CELL, -r1 * CELL
            L, zc = abs(z1 - z0), (z0 + z1) / 2
            self.box(Vec3(x, 0.74, zc), (1.3, 0.05, L), self.t["wood"], tscale=(1, L / 2))
            self.box(Vec3(x, 1.0, zc), (0.04, 0.5, L - 0.1), col=white)                  # 白色隔板
            for k in range(int(L // 2) + 1):
                zz = z0 - min(k * 2.0, L - 0.1) + (0.05 if k == 0 else 0)
                self.box(Vec3(x, 0.36, zz), (1.1, 0.72, 0.05), col=steel)               # 桌腳板
            n = int(L / 0.95)
            for i in range(n):
                zz = z0 - (i + 0.5) * L / n
                self.hides.append(Vec3(x, 0, zz))
                for side, rot in ((-1, 90), (1, 270)):
                    if self.rng.random() < 0.85:
                        self.chair(Vec3(x + side * 0.85, 0, zz + self.rng.uniform(-0.08, 0.08)), rot + self.rng.uniform(-12, 12))
                if self.rng.random() < 0.35:
                    self.clutter(Vec3(x + self.rng.choice((-0.35, 0.35)), 0.76, zz), 0.25)
            self.collider(Vec3(x, 0.45, zc), (1.3, 0.9, L), occludes=False)
            for r in range(math.ceil(r0), math.floor(r1) + 1):
                self.walkable.discard((round(c), r))

    def lake_mural(self, c0, c1, row):
        """2F 電梯旁的拍照牆：一整面成功湖水墨照片，前面一段木地板和木頭拱橋欄杆（影片 0:10–0:13）。"""
        import body
        from shading import lit_shader, person_shader
        x0, x1 = (c0 - 0.5) * CELL, (c1 + 0.5) * CELL
        zf = -row * CELL - CELL / 2 - 0.03          # 牆的南面
        tex = Texture(Image.open(PHOTOS / "lake_mural.png"), filtering="bilinear")
        self.quad(Vec3((x0 + x1) / 2, 1.45, zf), (x1 - x0, 2.6), tex, rot=(0, 0, 0))
        sh = body.Shape()
        wood, wood2 = (214, 160, 96), (190, 132, 74)
        L = x1 - x0 - 0.6
        sh.box(((x0 + x1) / 2, 0.06, zf - 0.8), (L, 0.12, 1.5), wood2)          # 木地板平台
        for k in range(7):                                                      # 拱橋欄杆：立柱＋上面一條弧形扶手
            t = k / 6
            x = x0 + 0.3 + L * t
            hgt = 0.9 + 0.18 * math.sin(math.pi * t)
            sh.box((x, 0.12 + hgt / 2, zf - 1.45), (0.08, hgt, 0.08), wood)
        for k in range(24):
            t0, t1 = k / 24, (k + 1) / 24
            xa, xb = x0 + 0.3 + L * t0, x0 + 0.3 + L * t1
            ya, yb = 0.12 + 0.9 + 0.18 * math.sin(math.pi * t0), 0.12 + 0.9 + 0.18 * math.sin(math.pi * t1)
            ang = -math.degrees(math.atan2(yb - ya, xb - xa))
            sh.box(((xa + xb) / 2, (ya + yb) / 2, zf - 1.45), (xb - xa + 0.02, 0.07, 0.1), wood, rot=(0, 0, ang))
            sh.box(((xa + xb) / 2, (ya + yb) / 2 - 0.45, zf - 1.45), (xb - xa + 0.02, 0.05, 0.06), wood, rot=(0, 0, ang))
        e = Entity(model=sh.mesh(), double_sided=True)
        e.shader = person_shader
        self.collider(Vec3((x0 + x1) / 2, 0.5, zf - 1.45), (L, 1.0, 0.15), occludes=False)

    def olive_chairs(self, spots):
        """3F 東窗邊：橄欖綠的圓桶單人沙發（影片 3:03、3:22）。"""
        import body
        from shading import lit_shader, person_shader
        sh = body.Shape()
        olive, olive2 = (150, 160, 70), (170, 178, 88)
        for c, r in spots:
            x, z = c * CELL, -r * CELL
            sh.loft([(0.02, 0.40, 0.40), (0.10, 0.44, 0.44), (0.62, 0.46, 0.46), (0.70, 0.42, 0.42),
                     (0.71, 0.34, 0.34), (0.40, 0.33, 0.33)], olive, seg=20, at=(x, 0, z))
            sh.ellipsoid((x, 0.42, z), (0.34, 0.07, 0.34), olive2)
            self.collider(Vec3(x, 0.35, z), (0.9, 0.7, 0.9), occludes=False)
            self.walkable.discard((round(c), round(r)))
        e = Entity(model=sh.mesh(), double_sided=True)
        e.shader = person_shader

    def lang_rooms(self, row, c0, c1):
        """3F 語言學習區：沿南牆一間間小房間，前面一整片霧面玻璃（中間一道透明帶），每間有門和房號 L301…"""
        frost, clear = color.rgba32(226, 236, 238, 170), color.rgba32(210, 230, 236, 70)
        zf = -row * CELL + CELL / 2          # 房間北邊（走道那側）
        zb = -row * CELL - CELL / 2          # 房間南邊的牆
        for i, c in enumerate(range(c0, c1 + 1)):
            x = c * CELL
            door = x + CELL / 2 - 0.5        # 每間右手邊留 0.9 m 的門（開著）
            wx0, wx1 = x - CELL / 2, door - 0.45
            w = wx1 - wx0
            self.box(Vec3((wx0 + wx1) / 2, 0.6, zf), (w, 1.2, 0.03), col=frost)
            self.box(Vec3((wx0 + wx1) / 2, 1.5, zf), (w, 0.6, 0.03), col=clear)
            self.box(Vec3((wx0 + wx1) / 2, 2.35, zf), (w, 1.1, 0.03), col=frost)
            self.box(Vec3(door, 2.6, zf), (0.9, 0.6, 0.03), col=frost)          # 門楣
            self.collider(Vec3((wx0 + wx1) / 2, 1.4, zf), (w, 2.8, 0.1), occludes=False)
            leaf = Entity(parent=self.group(None), position=Vec3(door + 0.45, 0, zf), rotation_y=-70)   # 推開的玻璃門
            Entity(parent=leaf, model="cube", position=(-0.45, 1.05, 0), scale=(0.88, 2.1, 0.03), color=frost)
            Entity(parent=leaf, model="cube", position=(-0.8, 1.05, 0.04), scale=(0.025, 0.35, 0.025), color=color.rgb32(200, 202, 206))
            if c < c1:                       # 房間之間的隔間（霧面玻璃）
                self.box(Vec3(x + CELL / 2, 1.4, (zf + zb) / 2), (0.03, 2.8, CELL), col=frost)
                self.collider(Vec3(x + CELL / 2, 1.4, (zf + zb) / 2), (0.1, 2.8, CELL), occludes=False)
            self.quad(Vec3(x - 0.55, 2.55, zf + 0.02), (0.36, 0.2),
                      self.text_tex([f"L3{i + 1:02d}"], w=96, h=48, bg=(236, 240, 242), fg=(90, 96, 104), sizes=[30]), rot=(0, 180, 0))
        self.box(Vec3((c0 - 0.5) * CELL, 1.4, (zf + zb) / 2), (0.03, 2.8, CELL), col=frost)
        self.box(Vec3((c1 + 0.5) * CELL, 1.4, (zf + zb) / 2), (0.03, 2.8, CELL), col=frost)

    def lounge6(self, bench, tables, chairs, sofa=None):
        """6F 樓梯口的休息區：圓滑的酒紅色單人椅（十字星腳）、白色小圓几、紅底白靠背圓沙發。"""
        import body
        from shading import lit_shader, person_shader
        sh = body.Shape()
        red, red2 = (122, 28, 36), (140, 36, 44)
        chrome = (196, 198, 204)
        white = (240, 240, 238)
        for c, r, yaw in chairs:
            at = (c * CELL, 0, -r * CELL)
            rot = (0, yaw, 0)
            sh.ellipsoid((at[0], 0.42, at[2]), (0.38, 0.09, 0.36), red2, rot=rot)                     # 坐墊
            R = body._rot(*rot)
            def put(x, y, z):
                q = R((x, y, z))
                return (q[0] + at[0], q[1] + y * 0 + 0, q[2] + at[2])
            for (x, y, z), radii, tilt in [((0, 0.62, 0.28), (0.46, 0.22, 0.08), (-18, 0, 0)),            # 椅背（往外翹的翼形）
                                          ((0.36, 0.52, 0.04), (0.08, 0.07, 0.3), (0, 0, -25)),            # 扶手：低、往外斜
                                          ((-0.36, 0.52, 0.04), (0.08, 0.07, 0.3), (0, 0, 25))]:
                q = put(x, 0, z)
                sh.ellipsoid((q[0], y, q[2]), radii, red, rot=(tilt[0], yaw, tilt[2]))
            sh.tube(0.05, 0.36, 0.035, 0.03, chrome, at=at)                                                 # 中柱
            for k in range(4):                                                                                # 十字星腳
                sh.tube(0.0, 0.34, 0.018, 0.014, chrome, at=(at[0], 0.04, at[2]), rot=(90, yaw + 45 + k * 90, 0))
            self.collider(Vec3(at[0], 0.45, at[2]), (0.9, 0.9, 0.9), occludes=False)
            self.walkable.discard((round(c), round(r)))
        for c, r in tables:
            at = (c * CELL, 0, -r * CELL)
            sh.loft([(0.52, 0, 0), (0.52, 0.3, 0.3), (0.55, 0.3, 0.3), (0.556, 0.2, 0.2), (0.558, 0, 0)], white, seg=20, at=at)
            sh.tube(0.02, 0.52, 0.018, 0.018, chrome, at=at)
            sh.loft([(0.0, 0, 0), (0.0, 0.24, 0.24), (0.025, 0.24, 0.24), (0.03, 0.16, 0.16), (0.032, 0, 0)], chrome, seg=20, at=at)
            self.collider(Vec3(at[0], 0.3, at[2]), (0.6, 0.6, 0.6), occludes=False)
        c, r = bench
        at = (c * CELL, 0, -r * CELL)
        sh.loft([(0.0, 0, 0), (0.0, 0.98, 0.98), (0.36, 0.98, 0.98), (0.4, 0.95, 0.95), (0.4, 0, 0)], (190, 50, 44), seg=32, at=at)
        sh.loft([(0.4, 0.95, 0.95), (0.44, 0.93, 0.93), (0.47, 0.8, 0.8), (0.48, 0.5, 0.5), (0.485, 0, 0)], (206, 64, 56), seg=32, at=at)   # 坐墊
        sh.loft([(0.44, 0.5, 0.5), (0.9, 0.5, 0.5), (0.98, 0.44, 0.44), (1.0, 0.3, 0.3), (1.01, 0, 0)], white, seg=24, at=at)  # 白色圓靠背
        self.collider(Vec3(at[0], 0.5, at[2]), (2.0, 1.0, 2.0), occludes=False)
        self.walkable.discard((round(c), round(r)))
        if sofa:      # 圓沙發後面那張米白色半弧形沙發，靠背在外側
            c, r, R, a0, a1 = sofa
            ctr = (c * CELL, 0, -r * CELL)
            col = sh._col((232, 222, 200))
            # 截面（d = 離圓心半徑的偏移、y），坐墊在內側、靠背在外側，圓角
            prof = [(-0.42, 0.02), (-0.46, 0.2), (-0.44, 0.38), (-0.36, 0.44), (0.0, 0.45), (0.14, 0.47),
                    (0.2, 0.62), (0.22, 0.8), (0.28, 0.88), (0.38, 0.88), (0.44, 0.8), (0.45, 0.02)]
            m = len(prof)
            norms = []
            for i in range(m):          # 截面每一點往外的法線（2D）
                pd, py = prof[i - 1]
                nd, ny = prof[(i + 1) % m]
                td, ty = nd - pd, ny - py
                norms.append((ty, -td))
            n = 18
            base = len(sh.v)
            for k in range(n + 1):
                a = math.radians(a0 + (a1 - a0) * k / n)
                sx, sz = math.sin(a), math.cos(a)
                for (d, y), (nd, ny) in zip(prof, norms):
                    sh.v.append((ctr[0] + sx * (R + d), y, ctr[2] + sz * (R + d)))
                    L = math.hypot(nd, ny) or 1
                    sh.n.append((sx * nd / L, ny / L, sz * nd / L))
                    sh.c.append(col)
            for k in range(n):
                for i in range(m):
                    p0, p1 = base + k * m + i, base + k * m + (i + 1) % m
                    q0, q1 = p0 + m, p1 + m
                    sh.t += [(p0, p1, q1), (p0, q1, q0)]
            for k in (0, n):            # 兩端封口
                a = math.radians(a0 + (a1 - a0) * k / n)
                sx, sz = math.sin(a), math.cos(a)
                tang = (sz, 0, -sx) if k == 0 else (-sz, 0, sx)
                cb = len(sh.v)
                for d, y in prof:
                    sh.v.append((ctr[0] + sx * (R + d), y, ctr[2] + sz * (R + d)))
                    sh.n.append(tang)
                    sh.c.append(col)
                for i in range(1, m - 1):
                    sh.t.append((cb, cb + i, cb + i + 1))
            for k in range(3):
                a = math.radians(a0 + (a1 - a0) * (k + 0.5) / 3)
                self.collider(Vec3(ctr[0] + math.sin(a) * (R + 0.15), 0.4, ctr[2] + math.cos(a) * (R + 0.15)), (1.0, 0.8, 1.0), occludes=False)
        e = Entity(model=sh.mesh(), double_sided=True)
        e.shader = person_shader

    def red_bench(self, p, R, a0, a1):
        """6F 休息區：酒紅色的弧形長椅，上面一層淺色坐墊。"""
        n = 10
        for k in range(n):
            a = math.radians(a0 + (a1 - a0) * (k + 0.5) / n)
            q = p + Vec3(math.sin(a), 0, math.cos(a)) * R
            w = 2 * math.pi * R * abs(a1 - a0) / 360 / n + 0.03
            seg = self.box(q + Vec3(0, 0.2, 0), (w, 0.4, 0.5), col=color.rgb32(128, 34, 42))
            seg.rotation_y = math.degrees(a)
            top = self.box(q + Vec3(0, 0.43, 0), (w, 0.06, 0.48), col=color.rgb32(196, 92, 92))
            top.rotation_y = math.degrees(a)
        self.collider(p + Vec3(0, 0.25, 0), (R * 2 + 0.5, 0.5, R * 2 + 0.5), occludes=False)

    def blue_lockers(self, p, d):
        """6F 電梯廳旁靠牆的一整排置物櫃：白色外框，一格格藍色小門，每格一個鎖孔。"""
        q = p - d * 0.7
        side = Vec3(d.z, 0, -d.x)          # 沿著牆的方向
        wide = (0.5, 1.95, CELL) if d.x else (CELL, 1.95, 0.5)
        self.box(q + Vec3(0, 0.98, 0), wide, col=color.rgb32(240, 242, 244))
        front = q + d * 0.255
        rot = (0, facing_y(d), 0)
        for i in range(5):                 # 一格寬 0.38、五欄
            for j in range(5):             # 五層
                pos = front + side * (-0.78 + i * 0.39) + Vec3(0, 0.22 + j * 0.37, 0)
                self.quad(pos, (0.35, 0.33), col=color.rgb32(70, 140, 214), rot=rot)
                self.quad(pos + d * 0.005 + side * 0.12 + Vec3(0, 0.08, 0), (0.03, 0.05), col=color.rgb32(220, 224, 230), rot=rot)
        self.collider(q + Vec3(0, 0.98, 0), wide, occludes=False)

    def fire_walls(self, walls):
        """6F 防火門：白色隔牆中間一扇開著的灰色鐵門，門板上一條紫色標示（影片 0:17、2:14）。
        每道牆沿著某一列 (row) 的中線，從 x0 到 x1（以格為單位），門在 door；water='W'/'E' 在門的那一側擺飲水機。"""
        white, steel, frame = color.rgb32(240, 240, 238), color.rgb32(120, 124, 130), color.rgb32(70, 72, 78)
        dw, dh = 1.1, 2.15
        for w in walls:
            z = -w["row"] * CELL
            x0, x1, xd = w["x0"] * CELL, w["x1"] * CELL, w["door"] * CELL
            for a, b in ((x0, xd - dw / 2), (xd + dw / 2, x1)):
                if b - a > 0.02:
                    self.box(Vec3((a + b) / 2, WALL_H / 2, z), (b - a, WALL_H, 0.24), col=white)
                    self.collider(Vec3((a + b) / 2, WALL_H / 2, z), (b - a, WALL_H, 0.24))
            self.box(Vec3(xd, (dh + WALL_H) / 2, z), (dw, WALL_H - dh, 0.24), col=white)      # 門楣
            for sx in (-1, 1):                                                                  # 深灰門框
                self.box(Vec3(xd + sx * (dw / 2 + 0.03), dh / 2, z), (0.06, dh, 0.3), col=frame)
            self.box(Vec3(xd, dh + 0.03, z), (dw + 0.12, 0.06, 0.3), col=frame)
            sz = -1 if w.get("swing", "N") == "S" else 1                                        # 門板往哪一邊開
            hinge = Vec3(xd - dw / 2, 0, z)
            self.box(hinge + Vec3(0.04, dh / 2, sz * (dw / 2 + 0.12)), (0.06, dh - 0.04, dw - 0.04), col=steel)
            self.box(hinge + Vec3(0.08, 1.05, sz * (dw / 2 + 0.12)), (0.02, 0.06, 0.5), col=color.rgb32(200, 202, 206))   # 推桿
            self.box(hinge + Vec3(0.08, 1.35, sz * (dw / 2 + 0.12)), (0.02, 0.12, 0.62), col=color.rgb32(96, 58, 150))    # 紫色標示
            self.box(hinge + Vec3(0.0, 1.35, sz * (dw / 2 + 0.12)), (0.02, 0.12, 0.62), col=color.rgb32(96, 58, 150))
            for c in range(int(math.floor(w["x0"] + 0.5)), int(math.ceil(w["x1"] - 0.5)) + 1):
                if abs(c - w["door"]) > 0.6:
                    self.walkable.discard((c, w["row"]))
            if w.get("water"):
                side = -1 if w["water"] == "W" else 1
                face = Vec3(0, 0, 1 if w.get("water_face", "N") == "N" else -1)
                self.water_dispenser(Vec3(xd + side * (dw / 2 + 0.45), 0, z) + face * 1.05, face)

    def water_dispenser(self, p, d):
        """黑色的飲水機，靠牆放。"""
        q = p - d * 0.7
        self.box(q + Vec3(0, 0.65, 0), (0.42, 1.3, 0.42), col=color.rgb32(28, 28, 30))
        self.box(q + d * 0.2 + Vec3(0, 0.95, 0), (0.3, 0.3, 0.04), col=color.rgb32(60, 62, 66))
        self.box(q + d * 0.2 + Vec3(0, 1.2, 0), (0.12, 0.05, 0.03), col=color.rgb(0.3, 1.3, 1.6))
        self.box(q + d * 0.2 + Vec3(0, 0.78, 0), (0.24, 0.02, 0.1), col=color.rgb32(150, 152, 156))
        self.collider(q + Vec3(0, 0.65, 0), (0.45, 1.3, 0.45), occludes=False)

    def glass(self, c, r, p):
        along_x = self.char(c - 1, r) == "G" or self.char(c + 1, r) == "G"
        size = (CELL, WALL_H - 0.1, 0.06) if along_x else (0.06, WALL_H - 0.1, CELL)
        frame = color.rgb32(70, 74, 78)
        self.box(p + Vec3(0, WALL_H / 2, 0), size, col=color.rgba32(150, 190, 200, 45))
        self.box(p + Vec3(0, 0.05, 0), (size[0] + 0.02, 0.1, size[2] + 0.04), col=frame)
        self.box(p + Vec3(0, WALL_H - 0.05, 0), (size[0] + 0.02, 0.1, size[2] + 0.04), col=frame)
        self.collider(p + Vec3(0, WALL_H / 2, 0), size, occludes=False)

    def gate(self, p):
        if self.spec.get("white"):   # 1F 入館（照實拍）：兩座不鏽鋼閘門機箱，中間兩片灰色擋板，機箱上有刷卡螢幕和綠燈
            steel, dark = color.rgb32(176, 178, 182), color.rgb32(70, 72, 78)
            for x in (-0.82, 0.82):
                self.box(p + Vec3(x, 0.5, 0), (0.4, 1.0, 1.25), col=steel)
                self.box(p + Vec3(x, 1.01, 0), (0.42, 0.03, 1.27), col=dark)
                self.box(p + Vec3(x, 0.72, 0.64), (0.3, 0.05, 0.02), col=color.rgb(0.5, 1.6, 0.7))     # 綠燈
                self.box(p + Vec3(x, 1.12, 0.35), (0.3, 0.2, 0.22), col=color.rgb32(200, 200, 204))    # 刷卡機
                self.quad(p + Vec3(x, 1.2, 0.462), (0.24, 0.12), self.t["screen"], rot=(0, 180, 0))
                self.box(p + Vec3(x * 0.55, 0.62, 0), (0.42, 0.6, 0.02), col=color.rgba32(120, 124, 130, 170))   # 擋板
                self.collider(p + Vec3(x, 0.5, 0), (0.4, 1.0, 1.25), occludes=False)
            return
        for x in (-0.9, 0.9):
            self.box(p + Vec3(x, 0.5, 0), (0.18, 1.0, 0.7), col=color.rgb32(170, 172, 175))
            self.box(p + Vec3(x, 1.0, 0), (0.2, 0.03, 0.72), col=color.rgb32(40, 160, 90))
            self.collider(p + Vec3(x, 0.5, 0), (0.18, 1.0, 0.7), occludes=False)

    def stand(self, p):
        """入館閘門旁的黑框海報架：「氣質閱讀 優質學習」和入館須知。"""
        tex = self.text_tex(["氣質閱讀", "優質學習", "刷卡入館 · 請勿飲食", "請勿佔位 · 輕聲細語"],
                            w=160, h=240, bg=(70, 74, 92), fg=(240, 236, 220), sizes=[24, 24, 14, 14])
        for rot in (0, 180):
            self.quad(p + Vec3(0, 1.35, 0.02 if rot else -0.02), (0.7, 1.05), tex, rot=(0, rot, 0))
        self.box(p + Vec3(0, 1.35, 0), (0.76, 1.12, 0.03), col=color.rgb32(25, 25, 28))
        self.box(p + Vec3(0, 0.4, 0), (0.04, 0.8, 0.04), col=color.rgb32(25, 25, 28))
        self.box(p + Vec3(0, 0.03, 0), (0.6, 0.04, 0.5), col=color.rgb32(25, 25, 28))
        self.collider(p + Vec3(0, 0.9, 0), (0.8, 1.8, 0.3), occludes=False)

    def note(self, key, p):
        self.box(p + Vec3(0, 0.45, 0), (0.8, 0.05, 0.5), self.t["metal"])
        self.box(p + Vec3(0, 0.85, 0), (0.8, 0.05, 0.5), self.t["metal"])
        for x in (-0.38, 0.38):
            self.box(p + Vec3(x, 0.45, 0), (0.04, 0.9, 0.5), col=color.rgb32(110, 112, 115))
        for i in range(5):
            self.box(p + Vec3(-0.3 + i * 0.13, 0.6, 0), (0.08, 0.26, 0.3), col=color.rgb32(*tx.BOOK_COLORS[i * 2]))
        self.notes[key] = Entity(model="quad", position=p + Vec3(0, 0.885, 0), scale=(0.3, 0.38),
                                 rotation=(90, 20, 0), texture=self.t["note"], double_sided=True)

    # ---------- 解謎線索 ----------
    def place_clues(self):
        """三個線索各自藏在總圖的設施裡，筆記只告訴你去哪找。"""
        # 1. 「300 科學類」那排書架上，一本凸出來的書
        labels = self.spec.get("shelf_labels", CALL_NUMBERS)
        run = next(i for i in sorted(self.shelf_runs) if labels[(i - 1) % len(labels)].startswith("300"))
        cells = self.shelf_runs[run]
        c, r = cells[len(cells) // 2]
        p = cell_pos(c, r)
        Entity(model="cube", position=p + Vec3(0.3, 1.32, -0.36), scale=(0.07, 0.3, 0.22),
               color=color.rgb32(150, 40, 35))
        Entity(model="quad", position=p + Vec3(0.3, 1.52, -0.36), scale=(0.05, 0.06), rotation=(0, 0, 0),
               color=color.rgb32(240, 235, 210))   # 書頁間露出的紙條
        self.clues["book"] = cell_pos(c, r + 1)
        # 2. 討論室的白板（數字每局不同，開局時才畫上去）
        wall = self.spec["whiteboard"]
        p = cell_pos(*wall) + Vec3(-CELL / 2 - 0.02, 1.5, 0)
        self.whiteboard = Entity(model="quad", position=p, scale=(1.5, 0.95), rotation=(0, 90, 0))
        self.clues["whiteboard"] = cell_pos(wall[0] - 1, wall[1])

    def set_code(self, code):
        if self.whiteboard:
            self.whiteboard.texture = Texture(tx.whiteboard(code[2], self.font_path), filtering="bilinear")

    # ---------- 1F／2F 的設施 ----------
    def stair(self, c, r, p, direction):
        side = next(Vec3(dc, 0, -dr) for dc, dr in ((0, 1), (0, -1), (1, 0), (-1, 0))
                    if self.char(c + dc, r + dr) not in BLOCKED)   # 朝向可以走的那一格
        self.wall(c, r, p)
        if (c, r) in self.recess_cells() and side.z < 0:
            p = p - side * BUMP          # 樓梯門跟電梯一起凹進牆裡
        door = Entity(model="cube", position=p + side * (CELL / 2 + 0.03) + Vec3(0, 1.1, 0),
                      scale=(1.2 if side.z else 0.06, 2.2, 0.06 if side.z else 1.2), color=color.rgb32(48, 70, 60))
        i = ORDER.index(self.floor) + (1 if direction == "up" else -1)
        target = ORDER[i] if 0 <= i < len(ORDER) else None
        label = f"{'↑' if direction == 'up' else '↓'} {target or '—'}"
        sub = "B1 密集書庫：館員專用" if target == "B1" else "樓梯間 Stairs"
        self.quad(p + side * (CELL / 2 + 0.07) + Vec3(0, 2.55, 0), (1.1, 0.34),
                  self.text_tex([label, sub], w=256, h=80, bg=(20, 110, 60)), rot=(0, facing_y(side), 0))
        self.stairs[direction] = dict(pos=p + side * CELL, door=door, target=target)

    def rack(self, c, r, p):
        """報紙／期刊架：斜的架子上插著一份份報紙。"""
        white = self.spec.get("white")
        self.box(p + Vec3(0, 0.6, 0), (CELL * 0.9, 1.2, 0.5), None if white else self.t["wood"],
                 col=color.rgb32(240, 240, 238) if white else color.white)
        mags = self.floor != "1F"      # 2F 以上是期刊架：兩面斜板上立著一本本雜誌（影片裡是白色的架子）
        for side in (1, -1):
            if mags:
                self.quad(p + Vec3(0, 0.92, side * 0.255), (CELL * 0.86, 0.46), self.t["covers"][(c * 3 + r + side) % 6],
                          rot=(0, 0 if side < 0 else 180, 0))
                for y in (0.2, 0.5):      # 下面兩層平放的期刊
                    self.quad(p + Vec3(0, y, side * 0.255), (CELL * 0.86, 0.22), self.t["stacks"][(c + r * 3 + side + int(y * 10)) % 4],
                              rot=(0, 0 if side < 0 else 180, 0))
                    self.box(p + Vec3(0, y - 0.12, side * 0.27), (CELL * 0.88, 0.02, 0.04), col=color.rgb32(246, 246, 244))
                continue
            for i in range(4):
                self.box(p + Vec3(-0.65 + i * 0.43, 1.0, side * 0.27), (0.36, 0.45, 0.02), col=color.rgb32(215, 210, 195))
                self.box(p + Vec3(-0.65 + i * 0.43, 1.1, side * 0.285), (0.3, 0.04, 0.005), col=color.rgb32(40, 40, 40))
        self.collider(p + Vec3(0, 0.6, 0), (CELL * 0.9, 1.2, 0.5), occludes=False)
        self.racks += 1
        if self.racks == 1:   # 第一份報紙：日期是明天
            self.interactables.append(dict(kind="read", pos=p + Vec3(0, 0, -CELL * 0.6), data="newspaper"))

    def exhibit(self, p):
        if self.spec.get("white"):
            self.cover_board(p, 0, 3)
            self.interactables.append(dict(kind="read", pos=p, data="exhibit"))
            return
        tex = self.text_tex(["知識集 · 主題展", "總圖的夜"], w=200, h=260, bg=(40, 40, 60), sizes=[26, 34])
        for rot in (0, 180):
            self.quad(p + Vec3(0, 1.3, 0.03 if rot else -0.03), (0.9, 1.2), tex, rot=(0, rot, 0))
        self.box(p + Vec3(0, 0.35, 0), (0.06, 0.7, 0.06), col=color.rgb32(60, 60, 60))
        self.collider(p + Vec3(0, 1.0, 0), (1.0, 2.0, 0.2), occludes=False)
        self.interactables.append(dict(kind="read", pos=p, data="exhibit"))

    _sofa_cache = {}

    @classmethod
    def sofa_mesh(cls, col, n=2, leg=(70, 52, 40)):
        """圓角的布沙發（使用者 12/9：沙發是方塊）：底座、n 個坐墊、靠背墊、圓扶手、四支木腳。椅背在 +z。"""
        key = (col, n, leg)
        if key not in cls._sofa_cache:
            sh = body.Shape()
            dark = tuple(int(c * 0.86) for c in col)
            w = 0.72 * n + 0.36
            sh.sweep([(-0.4, 0.24), (0.4, 0.24)], w, 0.2, dark, r=0.06, seg=3)                     # 底座
            for k in range(n):
                x = (k - (n - 1) / 2) * 0.72
                sh.sweep([(-0.38, 0.41), (0.26, 0.41)], 0.7, 0.15, col, at=(x, 0, 0), r=0.065, seg=3)   # 坐墊
                sh.sweep([(0.28, 0.4), (0.33, 0.62), (0.36, 0.86)], 0.7, 0.2, col, at=(x, 0, 0), r=0.08, seg=3)   # 靠背墊
            sh.sweep([(0.4, 0.3), (0.42, 0.88)], w, 0.12, dark, r=0.05, seg=3)                     # 後面的背板
            for sx in (-1, 1):
                sh.sweep([(-0.4, 0.4), (0.4, 0.4)], 0.17, 0.44, dark, at=(sx * (w / 2 - 0.085), 0, 0), r=0.07, seg=3)   # 圓扶手
                for z in (-0.33, 0.33):
                    sh.tube(0.0, 0.14, 0.025, 0.02, leg, seg=8, at=(sx * (w / 2 - 0.1), 0, z))
            cls._sofa_cache[key] = sh
        return cls._sofa_cache[key].mesh()      # 每個 Entity 要自己的一份 mesh（同一份會被搬走）

    def soft_entity(self, mesh, pos, rot_y):
        e = Entity(model=mesh, position=pos, rotation_y=rot_y, double_sided=True)
        e.shader = person_shader
        return e

    def sofa(self, p, back=1):
        """沙發：椅背在 back 那一邊（1 = 北），坐的人面向另一邊。"""
        self.soft_entity(self.sofa_mesh((150, 74, 60)), p, 0 if back == 1 else 180)
        self.collider(p + Vec3(0, 0.4, 0), (1.8, 0.8, 0.8), occludes=False)

    def kick_stool(self, q):
        """走道上的白色圓形踏凳：上窄下寬，底下一圈深色橡膠，側面有兩個握把孔。"""
        g, white = self.group(None), color.rgb32(242, 242, 240)
        Entity(parent=g, model=Cone(resolution=20, radius=0.23, height=0.4, add_bottom=False), position=q,
               color=white, double_sided=True)
        Entity(parent=g, model=fastops.cylinder(resolution=20, radius=0.16, height=0.03), position=q + Vec3(0, 0.38, 0),
               color=color.rgb32(232, 232, 230))
        Entity(parent=g, model=fastops.cylinder(resolution=20, radius=0.235, height=0.035), position=q,
               color=color.rgb32(70, 72, 76))
        for a in (0, 180):
            d = Vec3(math.sin(math.radians(a)), 0, math.cos(math.radians(a)))
            self.box(q + d * 0.19 + Vec3(0, 0.22, 0), (0.1, 0.05, 0.02), col=color.rgb32(150, 150, 152)).rotation_y = a

    def book_cart(self, p, rot):
        """還書車：灰色鐵架，兩層斜斜的書槽，四個輪子，上面堆著待上架的書。"""
        cart = Entity(parent=self.group(None), position=p, rotation_y=rot)
        steel, dark = color.rgb32(176, 180, 186), color.rgb32(150, 154, 160)     # 影片裡的書車是灰色鐵架
        if self.spec.get("end_style") == "board":     # 2F 影片裡的還書車是白色的
            steel, dark = color.rgb32(242, 242, 240), color.rgb32(236, 236, 234)
        for x in (-0.42, 0.42):
            self.box((x, 0.5, 0), (0.03, 0.9, 0.45), col=dark, parent=cart)          # 側板（深咖啡）
            for z in (-0.18, 0.18):
                self.box((x, 0.04, z), (0.06, 0.08, 0.06), col=color.rgb32(30, 30, 32), parent=cart)
        for y in (0.3, 0.72):
            b = self.box((0, y, 0), (0.84, 0.025, 0.42), col=steel, parent=cart)
            b.rotation_x = 12
            x = -0.38
            while x < 0.36:          # 一排書
                w = self.rng.uniform(0.03, 0.06)
                h = self.rng.uniform(0.16, 0.26)
                bk = self.box((x + w / 2, y + h / 2 + 0.02, 0), (w, h, 0.2),
                              col=color.rgb32(*self.rng.choice(tx.BOOK_COLORS)), parent=cart)
                bk.rotation_z = self.rng.uniform(-6, 6)
                x += w + 0.004
        self.box((0, 0.95, 0.2), (0.86, 0.03, 0.03), col=steel, parent=cart)       # 推把
        if self.spec.get("end_style") == "board":   # 2F 的還書車上面插一塊紅牌（影片裡的 2003）
            for x in (-0.2, 0.2):
                self.box((x, 1.02, 0), (0.02, 0.16, 0.02), col=steel, parent=cart)
            self.box((0, 1.27, 0), (0.56, 0.36, 0.03), col=color.rgb32(196, 36, 40), parent=cart)
            code = self.text_tex([f"20{self.rng.randint(1, 12):02d}"], w=120, h=70, bg=(196, 36, 40), fg=(255, 255, 255), sizes=[44])
            ec = Entity(parent=self.group(code), position=p, rotation_y=rot)
            for side in (1, -1):
                self.quad((0, 1.3, side * 0.017), (0.44, 0.24), code, rot=(0, 0 if side < 0 else 180, 0), parent=ec)
        self.collider(p + Vec3(0, 0.5, 0), (0.9, 1.0, 0.5), occludes=False)

    def locker(self, c, r, p):
        """自助取書櫃：一格一格小門，每格有編號。"""
        self.lockers += 1
        n = self.lockers
        side = next(Vec3(dc, 0, -dr) for dc, dr in ((0, 1), (0, -1), (1, 0), (-1, 0))
                    if self.char(c + dc, r + dr) not in BLOCKED)   # 櫃門朝向走道，不是朝向隔壁的櫃子
        body = color.rgb32(200, 200, 205)
        self.box(p + Vec3(0, 1.1, 0), (CELL * 0.9, 2.2, CELL * 0.9), col=color.rgb32(240, 240, 240) if self.spec.get("white") else body)
        if self.spec.get("white"):   # 實景是白色的開放格子櫃，看得到裡面的書
            self.quad(p + side * (CELL * 0.45 + 0.015) + Vec3(0, 1.1, 0), (CELL * 0.88, 2.15), self.t["cubbies"],
                      rot=(0, facing_y(side), 0))
        for row in range(4 if not self.spec.get("white") else 0):
            for k in (-1, 1):
                off = Vec3(side.z, 0, -side.x) * (k * 0.42) + Vec3(0, 0.4 + row * 0.5, 0)
                self.box(p + side * (CELL * 0.45 + 0.01) + off, (0.02 if side.x else 0.78, 0.44, 0.78 if side.x else 0.02),
                         col=color.rgb32(170, 175, 182))
        self.quad(p + side * (CELL * 0.45 + 0.03) + Vec3(0, 2.05, 0), (0.6, 0.2),
                  self.text_tex([f"A{n:02d}"], w=128, h=48, bg=(30, 30, 30), sizes=[30]), rot=(0, facing_y(side), 0))
        self.collider(p + Vec3(0, 1.1, 0), (CELL * 0.9, 2.2, CELL * 0.9))
        self.interactables.append(dict(kind="locker", pos=p + side * CELL, look=p + side * (CELL * 0.45) + Vec3(0, 1.2, 0), data=n))

    def history(self, p):
        panels = self.spec.get("history", HISTORY)
        year, text = panels[self.history_i % len(panels)]
        self.history_i += 1
        if self.spec.get("white"):   # 白色的展示板，黑字
            tex = self.text_tex([year, text], w=220, h=280, bg=(246, 246, 244), fg=(40, 40, 44), sizes=[64, 20])
        else:
            tex = self.text_tex([year, text], w=220, h=280, bg=(70, 50, 30), sizes=[64, 20])
        if self.spec.get("big_history"):   # 2F 校史展區：一人多高的白色大展板，上面老照片、下面淡墨山水，斜斜地錯開排
            e = Entity(parent=self.group(None), position=p, rotation_y=(-25, 20, -15, 30)[self.history_i % 4])
            self.box((0, 1.15, 0), (2.1, 2.3, 0.12), col=color.rgb32(246, 246, 246), parent=e)
            # 影片 clip8 12–24s：上面藍綠色小標題＋老照片＋說明，下半部淡淡的水墨湖景
            art = Texture(tx.history_board(self.history_i, self.font_path), filtering="mipmap")
            ea = Entity(parent=self.group(art), position=p, rotation_y=e.rotation_y)
            for side in (1, -1):
                self.quad((0, 1.15, side * 0.065), (2.04, 2.22), art, rot=(0, 0 if side < 0 else 180, 0), parent=ea)
            self.box((0, 0.03, 0), (2.1, 0.06, 0.16), col=color.rgb32(210, 210, 212), parent=e)
            self.collider(p + Vec3(0, 1.0, 0), (1.5, 2.0, 0.7), occludes=False)
            self.interactables.append(dict(kind="read", pos=p, data=f"history:{year} {text}"))
            return
        c, r = round(p.x / CELL), round(-p.z / CELL)
        if self.char(c, r - 1) == "#":   # 4F 故事牆：用細線吊在白牆上的照片展板，上面一排軌道燈
            wall = p + Vec3(0, 0, CELL / 2)
            self.quad(wall + Vec3(0, 1.55, -0.04), (0.95, 1.2), tex)
            for x in (-0.4, 0.4):
                self.box(wall + Vec3(x, 2.5, -0.03), (0.01, 0.7, 0.01), col=color.rgb32(120, 120, 120))
            self.box(wall + Vec3(0, WALL_H - 0.25, -0.5), (CELL, 0.04, 0.04), col=color.rgb32(30, 30, 30))
            self.box(wall + Vec3(0, WALL_H - 0.4, -0.5), (0.12, 0.2, 0.12), col=color.rgb(1.4, 1.4, 1.35))
            self.collider(p + Vec3(0, 1.0, CELL / 2 - 0.1), (1.0, 2.0, 0.2), occludes=False)
        else:
            for rot in (0, 180):
                self.quad(p + Vec3(0, 1.35, 0.03 if rot else -0.03), (0.95, 1.2), tex, rot=(0, rot, 0))
            self.box(p + Vec3(0, 0.35, 0), (0.08, 0.7, 0.08), col=color.rgb32(60, 50, 40))
            self.collider(p + Vec3(0, 1.0, 0), (1.0, 2.0, 0.2), occludes=False)
        self.interactables.append(dict(kind="read", pos=p, data=f"history:{year} {text}"))

    def computer(self, p, live=False):
        if self.spec.get("white"):
            self.info_desk(p, live)
            if live:   # 這台還亮著
                self.interactables.append(dict(kind="lab_pc", pos=p + Vec3(0, 0, -CELL * 0.5)))
            return
        top = p + Vec3(0, 0.76, 0)
        self.box(top - Vec3(0, 0.02, 0), (1.4, 0.05, 0.8), self.t["wood"])
        self.box(p + Vec3(0, 0.37, 0.3), (1.4, 0.74, 0.05), col=color.rgb32(50, 50, 54))
        self.monitor(top + Vec3(0, 0, 0.2), 0, live=live)
        if live:
            self.interactables.append(dict(kind="lab_pc", pos=p + Vec3(0, 0, -CELL * 0.5)))
        self.chair(p + Vec3(0, 0, -0.6), self.rng.uniform(-20, 20))
        self.collider(p + Vec3(0, 0.4, 0), (1.4, 0.8, 0.8), occludes=False)

    # ---------- 3F／4F 的設施 ----------
    def booth(self, p, live=False):
        """視聽座位：小螢幕加耳機。還在播的那台螢幕是亮的。"""
        if self.spec.get("white"):
            self.white_booth(p, live)
            return
        top = p + Vec3(0, 0.76, 0)
        self.box(top - Vec3(0, 0.02, 0), (1.4, 0.05, 0.8), self.t["wood"])
        for x in (-0.7, 0.7):
            self.box(p + Vec3(x, 0.7, 0), (0.04, 1.4, 0.8), col=color.rgb32(70, 60, 80))
        self.box(top + Vec3(0, 0.28, 0.25), (0.75, 0.45, 0.04), col=color.rgb32(20, 20, 24))
        for x in (-0.12, 0.12):   # 耳機
            self.box(top + Vec3(0.4 + x * 0.4, 0.06, -0.1), (0.07, 0.12, 0.1), col=color.rgb32(30, 30, 30))
        self.box(top + Vec3(0.4, 0.13, -0.1), (0.14, 0.02, 0.03), col=color.rgb32(30, 30, 30))
        if live:
            Entity(model="quad", position=top + Vec3(0, 0.28, 0.225), scale=(0.68, 0.4),
                   texture=self.text_tex(["▶ 錄音帶", "03:00"], w=200, h=120, bg=(20, 40, 90), sizes=[34, 30]),
                   color=color.rgb(1.4, 1.4, 1.4))
            self.interactables.append(dict(kind="tape", pos=p + Vec3(0, 0, -CELL * 0.5)))
        self.chair(p + Vec3(0, 0, -0.6), self.rng.uniform(-20, 20))
        self.collider(p + Vec3(0, 0.7, 0), (1.4, 1.4, 0.8), occludes=False)

    def white_booth(self, p, live):
        """（舊的 V 格子用；3F 現在改用 av_line）"""
        e = Entity(parent=self.group(None), position=p)
        self.av_tv_pair(e, live)

    def _oval_console(self, e):
        """橢圓淺木色矮櫃：上下兩片木板、中間挖空露出深色，兩端實心，底下金屬腳。長軸沿本地 x。"""
        wood, wood_top = color.rgb32(214, 186, 142), color.rgb32(232, 212, 176)
        for y, rad, h, sc, col in ((0.06, 0.5, 0.06, (1.7, 1, 0.66), wood), (0.4, 0.5, 0.06, (1.7, 1, 0.66), wood_top),
                                   (0.12, 0.47, 0.28, (1.6, 1, 0.58), color.rgb32(70, 60, 50))):
            Entity(parent=e, model=fastops.cylinder(resolution=24, radius=rad, height=h), position=(0, y, 0), scale=sc, color=col)
        for x in (-0.74, 0.74):
            self.box((x, 0.26, 0), (0.08, 0.3, 0.3), col=wood, parent=e)
        for x in (-0.45, 0.45):
            self.box((x, 0.03, 0), (0.05, 0.06, 0.4), col=color.rgb32(160, 162, 166), parent=e)

    def av_tv_pair(self, e, live=False):
        """一座橢圓矮櫃上兩台黑色薄電視背對背，各自對著前後一張沙發（沿線 ±z），中間夾一片小的霧面玻璃。"""
        self._oval_console(e)
        self.box((0, 0.84, 0), (1.15, 0.8, 0.02), col=color.rgba32(226, 236, 236, 205), parent=e)
        for x in (-0.585, 0.585):
            self.box((x, 0.84, 0), (0.03, 0.8, 0.04), col=color.rgb32(200, 202, 206), parent=e)
        for side in (1, -1):
            z = side * 0.06
            self.box((0, 0.48, z * 2), (0.3, 0.04, 0.14), col=color.rgb32(28, 28, 30), parent=e)
            self.box((0, 0.58, z * 2), (0.05, 0.18, 0.04), col=color.rgb32(28, 28, 30), parent=e)
            self.box((0, 0.92, z * 2), (0.98, 0.58, 0.04), col=color.rgb32(16, 16, 18), parent=e)
            q = (0, 0.92, z * 2 + side * 0.025)
            ry = 180 if side > 0 else 0          # quad 的正面朝 -z：+z 那台要轉 180 才看得到
            # 使用者：視聽區螢幕沒有亮 → 每台都在播片（亮度 >1 會發光）。
            # 有貼圖的面要放在那張貼圖自己的 group 底下，不然合併模型時貼圖會被丟掉（之前就是因為這樣全黑）
            if live and side < 0:
                tex = self.text_tex(["▶ 錄音帶", "03:00"], w=200, h=120, bg=(20, 40, 90), sizes=[34, 30])
            else:
                if not hasattr(self, "_movies"):
                    self._movies = [Texture(tx.movie_frame(k), filtering="bilinear") for k in range(4)]
                tex = self._movies[self.rng.randrange(4)]
            holder = Entity(parent=self.group(tex), position=e.world_position, rotation_y=e.world_rotation_y)
            Entity(parent=holder, model="quad", position=q, scale=(0.92, 0.52), rotation_y=ry,
                   texture=tex, color=color.rgb(1.35, 1.35, 1.35))

    def av_glass(self, e):
        """背對背兩張沙發中間：橢圓矮櫃上立一片霧面玻璃屏風。"""
        self._oval_console(e)
        self.box((0, 0.86, 0), (1.5, 0.86, 0.03), col=color.rgba32(226, 236, 236, 205), parent=e)
        for x in (-0.76, 0.76):
            self.box((x, 0.86, 0), (0.04, 0.86, 0.05), col=color.rgb32(200, 202, 206), parent=e)

    def av_sofa(self, e, facing):
        """低背方扶手的雙人皮沙發（米白或駝色），鍍鉻斜腳。facing = +1 面向本地 +z，-1 面向 -z。"""
        tone = self.rng.choice([(236, 226, 188), (240, 232, 200), (200, 172, 132), (190, 160, 118)])
        leather, dark = color.rgb32(*tone), color.rgb32(*(int(v * 0.86) for v in tone))
        f = facing
        self.box((0, 0.33, 0), (1.5, 0.16, 0.72), col=leather, parent=e)
        self.box((0, 0.2, 0), (1.62, 0.12, 0.76), col=dark, parent=e)
        self.box((0, 0.55, -0.3 * f), (1.5, 0.42, 0.16), col=leather, parent=e)
        for x in (-0.76, 0.76):
            self.box((x, 0.38, 0), (0.14, 0.34, 0.76), col=leather, parent=e)
            for z in (-0.3, 0.3):
                leg = self.box((x * 0.95, 0.07, z), (0.03, 0.16, 0.03), col=color.rgb32(196, 198, 202), parent=e)
                leg.rotation_z = 12 if x > 0 else -12

    def egg_seat(self, pos, rot, col):
        """蛋殼椅：圓圓的椅身包住你，下面一支鍍鉻腳。"""
        ch = Entity(parent=self.group(None), position=pos, rotation_y=rot)
        steel = color.rgb32(195, 198, 202)
        Entity(parent=ch, model="sphere", position=(0, 0.62, 0), scale=(0.72, 0.5, 0.66), color=col)
        Entity(parent=ch, model="cube", position=(0, 0.95, -0.25), scale=(0.66, 0.65, 0.16), color=col)
        Entity(parent=ch, model="cube", position=(0, 0.3, 0), scale=(0.05, 0.4, 0.05), color=steel)
        for k in range(5):
            Entity(parent=ch, model="cube", position=(0, 0.04, 0), scale=(0.04, 0.03, 0.6), rotation_y=k * 72, color=steel)

    def egg_chair(self, p):
        """3F 發呆區：面向窗戶的灰紫色高背蛋椅，下面一塊鍍鉻圓盤。"""
        rot = -90 + self.rng.uniform(-30, 30)   # 背對大廳、面向東邊的窗
        ch = Entity(parent=self.group(None), position=p, rotation_y=rot)
        col, steel = color.rgb32(62, 64, 118), color.rgb32(200, 202, 206)   # 影片 3:03：藏青偏紫
        Entity(parent=ch, model=fastops.cylinder(resolution=16, radius=0.32, height=0.03), color=steel)
        Entity(parent=ch, model="cube", position=(0, 0.22, 0), scale=(0.06, 0.4, 0.06), color=steel)
        Entity(parent=ch, model="sphere", position=(0, 0.5, 0.02), scale=(0.8, 0.3, 0.75), color=col)
        Entity(parent=ch, model="sphere", position=(0, 1.0, 0.3), scale=(0.85, 1.05, 0.25), color=col)
        for x in (-0.38, 0.38):
            Entity(parent=ch, model="sphere", position=(x, 0.75, 0.05), scale=(0.18, 0.45, 0.55), color=col)
        self.collider(p + Vec3(0, 0.6, 0), (1.0, 1.2, 1.0), occludes=False)

    @staticmethod
    def lathe(sh, profile, a0, a1, steps, col, seam=None, every=6):
        """把側面輪廓 profile=[(r, y), ...] 繞 y 軸轉一段角度（度，0 = 北），做成平滑的曲面，加進 body.Shape。
        seam 給顏色的話，每隔 every 格畫一條細細的接縫。"""
        base = len(sh.v)
        c0, cs = sh._col(col), sh._col(seam or col)
        cols = steps + 1
        for i in range(cols):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            sa, ca = math.sin(a), math.cos(a)
            cc = cs if seam and i % every == 0 else c0
            for k, (r, y) in enumerate(profile):
                r0, y0 = profile[max(k - 1, 0)]
                r1, y1 = profile[min(k + 1, len(profile) - 1)]
                dr, dy = r1 - r0, y1 - y0               # 輪廓切線 → 法線 (dy, -dr)
                ln = math.hypot(dy, dr) or 1
                nr, ny = dy / ln, -dr / ln
                sh.v.append((sa * r, y, ca * r))
                sh.n.append((sa * nr, ny, ca * nr))
                sh.c.append(cc)
        m = len(profile)
        for i in range(steps):
            for k in range(m - 1):
                a, b = base + i * m + k, base + (i + 1) * m + k
                sh.t += [(a, b, b + 1), (a, b + 1, a + 1)]
        return sh

    _pod_cache = {}

    def pod_mesh(self):
        """3F 多人聆賞席（影片 5_004～5_020）：一顆很大、圓鼓鼓、像棉花糖的米白色膠囊，表面一道道直的接縫，
        側面開一個口，裡面沿牆一圈深灰色長椅、米色靠墊，牆上一台螢幕。"""
        if "pod" not in self._pod_cache:
            sh = body.Shape()
            R, H, shell, seam = 1.0, 2.25, (236, 230, 216), (206, 198, 182)
            prof = []
            for k in range(15):            # 圓鼓鼓的側面：上下都收得很圓（超橢圓），底下平平的貼地
                th = -math.pi / 2 + math.pi * k / 14
                y = H / 2 + H / 2 * math.copysign(abs(math.sin(th)) ** 1.0, th)
                r = R * max(0.0, math.cos(th)) ** 0.42
                prof.append((max(r, 0.001) if k < 14 else 0.001, y))
            prof[0] = (R * 0.78, 0.0)
            cut = 9                        # 開口的上緣在第幾個點
            self.lathe(sh, prof[:cut + 1], 225, 495, 54, shell, seam)             # 牆，南邊留一個開口
            self.lathe(sh, prof[cut:], 0, 360, 72, shell, seam, every=8)          # 上面一圈和屋頂
            bench = [(R - 0.62, 0.0), (R - 0.62, 0.4), (R - 0.58, 0.44), (R - 0.12, 0.44), (R - 0.12, 0.0)]
            self.lathe(sh, bench, 240, 480, 30, (96, 94, 92))                     # 深灰色長椅
            backrest = [(R - 0.2, 0.46), (R - 0.16, 0.62), (R - 0.15, 0.86), (R - 0.1, 0.9)]
            self.lathe(sh, backrest, 240, 480, 30, (204, 196, 182))              # 米色靠墊
            sh.v = [(x * 1.35, y, z) for x, y, z in sh.v]                           # 東西向拉長成橢圓
            sh.n = [body._norm((nx / 1.35, ny, nz)) for nx, ny, nz in sh.n]
            self._pod_cache["pod"] = sh
        return self._pod_cache["pod"].mesh()

    def group_booth(self, p):
        """3F 多人聆賞席：米白色的大膠囊包廂，開口朝南（走廊），裡面一圈長椅，牆上一台螢幕。"""
        e = Entity(model=self.pod_mesh(), position=p, double_sided=True)
        e.shader = person_shader
        q = p + Vec3(0, 0, 0.84)                                                    # 開口對面（北）的牆上掛一台螢幕
        self.box(q + Vec3(0, 1.3, 0), (0.86, 0.5, 0.05), col=color.rgb32(24, 24, 28))
        self.box(q + Vec3(0, 1.3, -0.03), (0.8, 0.44, 0.01), col=color.rgb32(40, 52, 70))
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.32, height=0.4), position=p,
               color=color.rgb32(246, 246, 244))     # 中間一張白色小圓桌
        self.collider(p + Vec3(0, 1.0, 0), (2.7, 2.0, CELL * 0.95), occludes=False)

    def draped_table(self, p, kind):
        """1F 桌巾桌：navy 是深藍桌巾的小圓桌；books 是米色桌巾的新書展示長桌，上面擺書和一盆綠色植物。"""
        if kind == "navy":
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=16, radius=0.55, height=0.74), position=p,
                   color=color.rgb32(40, 52, 82))
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=16, radius=0.57, height=0.03), position=p + Vec3(0, 0.74, 0),
                   color=color.rgb32(50, 64, 98))
            self.collider(p + Vec3(0, 0.4, 0), (1.15, 0.8, 1.15), occludes=False)
            return
        self.box(p + Vec3(0, 0.38, 0), (1.9, 0.76, 0.9), col=color.rgb32(222, 210, 186))
        for i in range(5):
            self.box(p + Vec3(-0.75 + i * 0.3, 0.8, self.rng.uniform(-0.2, 0.2)), (0.22, 0.05, 0.3),
                     col=color.rgb32(*tx.BOOK_COLORS[(i * 3) % len(tx.BOOK_COLORS)]))
        self.box(p + Vec3(0.55, 0.86, 0.15), (0.3, 0.2, 0.3), col=color.rgb32(120, 90, 60))
        Entity(parent=self.group(None), model="sphere", position=p + Vec3(0.55, 1.12, 0.15), scale=0.5,
               color=color.rgb32(70, 120, 60))
        self.collider(p + Vec3(0, 0.4, 0), (1.9, 0.8, 0.9), occludes=False)

    def rollup_banner(self, p, rot, lines):
        """捲軸立牌：深藍色漸層，上面印字。"""
        b = Entity(position=p, rotation_y=rot)
        self.box((0, 0.04, 0), (0.85, 0.08, 0.25), col=color.rgb32(190, 192, 196), parent=b)
        tex = self.text_tex(lines, w=160, h=360, bg=(46, 66, 120), fg=(240, 240, 248), sizes=[22, 14])
        Entity(parent=b, model="quad", position=(0, 1.08, 0), scale=(0.8, 1.95), texture=tex, double_sided=True)
        self.collider(p + Vec3(0, 1.0, 0), (0.85, 2.0, 0.3), occludes=False).rotation_y = rot

    def calligraphy(self, p, d, char):
        """掛在白牆上的書法：深色木框、米白紙、一個大字。"""
        face = p + d * (CELL / 2 + 0.03) + Vec3(0, 1.7, 0)
        self.box(face, (0.75 if not d.x else 0.04, 0.95, 0.04 if not d.x else 0.75), col=color.rgb32(70, 46, 30))
        tex = self.text_tex([char], w=96, h=128, bg=(240, 234, 214), fg=(30, 28, 26), sizes=[72])
        self.quad(face + d * 0.025, (0.6, 0.8), tex, rot=(0, facing_y(d), 0))

    def campus_model(self, p):
        """2F 校史展示區的藍色大圓台（影片 clip4 0s、1s）：寶藍色的矮圓台，台面上一顆顆透明水晶方塊
        排成世界地圖，幾塊白色字牌；外圈一段透明壓克力圍邊。"""
        R = 1.35
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=40, radius=R, height=0.6), position=p,
               color=color.rgb32(46, 72, 196))
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=40, radius=R - 0.03, height=0.02), position=p + Vec3(0, 0.6, 0),
               color=color.rgb32(62, 94, 214))
        crystal, white = color.rgba32(196, 222, 250, 120), color.rgb32(246, 246, 246)
        for lat in range(80, -60, -9):                 # 水晶方塊排成的世界地圖（經緯度 → 台面上的位置）
            for lon in range(-170, 180, 9):
                x, z = lon / 180 * R * 0.92, lat / 90 * R * 0.5
                if x * x + z * z > (R - 0.08) ** 2 or not tx.land_mask(lon, lat):
                    continue
                h = 0.03 + (self._h(lat, lon) % 5) / 100
                self.box(p + Vec3(x, 0.62 + h / 2, z), (0.048, h, 0.048), col=crystal)
        for k in range(5):                             # 白色字牌
            a = math.radians(200 + k * 33)
            self.box(p + Vec3(math.cos(a) * 0.95, 0.64, math.sin(a) * 0.95), (0.16, 0.06, 0.08), col=white).rotation_y = -math.degrees(a)
        for k in range(14):                            # 外圈一段透明圍邊
            a0, a1 = math.radians(150 + k * 15), math.radians(165 + k * 15)
            q0 = p + Vec3(math.cos(a0) * R, 0, math.sin(a0) * R)
            q1 = p + Vec3(math.cos(a1) * R, 0, math.sin(a1) * R)
            e = self.box((q0 + q1) / 2 + Vec3(0, 0.72, 0), (0.015, 0.24, (q1 - q0).length() + 0.01), col=color.rgba32(214, 236, 244, 60))
            e.rotation_y = math.degrees(math.atan2((q1 - q0).x, (q1 - q0).z))
        self.collider(p + Vec3(0, 0.3, 0), (2.5, 0.6, 2.5), occludes=False)
        cell = (round(p.x / CELL), round(-p.z / CELL))
        self.walkable.discard(cell)

    def ink_panel(self, p, rot, word):
        """2F 校史展示區的白色展板：紫色水墨書法大字。"""
        b = Entity(position=p, rotation_y=rot)
        Entity(parent=b, model="cube", position=(0, 1.2, 0), scale=(1.6, 2.4, 0.12), color=color.rgb32(246, 246, 248))
        tex = Texture(tx.ink(word, self.font_path), filtering="bilinear")
        for z, ry in ((-0.065, 0), (0.065, 180)):
            Entity(parent=b, model="quad", position=(0, 1.2, z), rotation_y=ry, scale=(1.5, 2.25), texture=tex)
        self.collider(p + Vec3(0, 1.2, 0), (1.6, 2.4, 0.15), occludes=False).rotation_y = rot

    def wave_chair(self, p, rot=180, tone="white"):
        """3F 的白色亮面波浪搖椅（使用者新影片 IMG_1322）：一整片彎成迴圈的板子，
        底下是貼地的弧形搖腳，前緣往上捲成座面，再往後升成高高的椅背；兩側是空的。尾端有兩張黑色的。"""
        import body
        from shading import lit_shader, person_shader

        def build():
            pts = [(-0.30, 0.05), (-0.05, 0.02), (0.22, 0.03), (0.40, 0.10), (0.46, 0.24), (0.40, 0.36),
                   (0.22, 0.38), (0.02, 0.37), (-0.16, 0.46), (-0.28, 0.64), (-0.35, 0.84), (-0.36, 1.0), (-0.32, 1.08)]
            path = []      # Catmull-Rom 細分，讓弧線圓滑
            for k in range(len(pts) - 1):
                p0, p1, p2, p3 = pts[max(k - 1, 0)], pts[k], pts[k + 1], pts[min(k + 2, len(pts) - 1)]
                for t in (0, 0.25, 0.5, 0.75):
                    t2, t3 = t * t, t * t * t
                    path.append(tuple(0.5 * (2 * p1[a] + (-p0[a] + p2[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t2
                                            + (-p0[a] + 3 * p1[a] - 3 * p2[a] + p3[a]) * t3) for a in (0, 1)))
            path.append(pts[-1])
            col = {"white": (246, 246, 244), "orange": (238, 120, 36)}.get(tone, (26, 26, 30))
            return body.Shape().sweep(path, 0.6, 0.07, col, r=0.03)
        e = Entity(model=body.cached(("wave_chair", tone), build), position=p, rotation_y=rot, double_sided=True)
        e.shader = person_shader
        self.collider(p + Vec3(0, 0.5, 0), (0.62, 1.0, 0.8), occludes=False)

    def dvd_rack(self, p, rot):
        """3F 媒體區的黑色斜架：兩面都斜斜地擺著 DVD 封面。"""
        rk = Entity(parent=self.group(None), position=p, rotation_y=rot)
        black = color.rgb32(26, 26, 28)
        for x in (-0.45, 0.45):
            self.box((x, 0.85, 0), (0.04, 1.7, 0.5), col=black, parent=rk)
            for k in range(11):        # 側板像底片一樣打一排小方孔
                for zz in (-0.2, 0.2):
                    self.box((x, 0.12 + k * 0.15, zz), (0.05, 0.06, 0.05), col=color.rgb32(220, 220, 220), parent=rk)
        self.box((0, 0.05, 0), (0.94, 0.1, 0.5), col=black, parent=rk)
        for side in (1, -1):
            for i in range(4):
                y = 0.45 + i * 0.36
                tex = self.t["covers"][(i + side + 4) % 4]
                holder = Entity(parent=self.group(tex), position=p, rotation_y=rot)   # 有貼圖的要放在同材質的 group 裡，不然合併時貼圖會掉
                face = Entity(parent=holder, model="quad", position=(0, y, side * 0.17), scale=(0.86, 0.3),
                              rotation=(-15 * side, 0 if side < 0 else 180, 0),
                              texture=tex, color=color.rgb(0.95, 0.95, 0.95))
                self.box((0, y - 0.16, side * 0.2), (0.86, 0.02, 0.1), col=black, parent=rk)
        self.collider(p + Vec3(0, 0.85, 0), (1.0, 1.7, 1.0), occludes=False)

    def wood_wall(self, c0, c1, row, tv_at=None, face="S"):
        """木條牆：貼在 row 那排牆的南面（face="N" 則是北面，給南牆用），中間掛一台電視。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 + 0.5) * CELL
        w = x1 - x0
        if face == "N":
            z = -row * CELL + CELL / 2 + 0.02
            Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H / 2, z), scale=(w, WALL_H), rotation_y=180,
                   texture=self.t["woodslats"], texture_scale=(w / 1.2, 1), color=color.rgb(0.95, 0.95, 0.95))
            for c in ((tv_at,) if isinstance(tv_at, (int, float)) else tv_at or ()):
                x = c * CELL
                self.box(Vec3(x, 1.7, z + 0.04), (1.5, 0.9, 0.06), col=color.rgb32(18, 18, 20))
                if not hasattr(self, "_movies"):
                    self._movies = [Texture(tx.movie_frame(k), filtering="bilinear") for k in range(4)]
                Entity(model="quad", position=Vec3(x, 1.7, z + 0.075), scale=(1.38, 0.78), rotation_y=180,
                       texture=self._movies[int(c) % 4], color=color.rgb(1.35, 1.35, 1.35))   # 螢幕在播片（會發光）
            return
        z = -row * CELL - CELL / 2 - 0.02
        if self.spec.get("dark_glass_wall") and tv_at is not None:
            # 影片裡電視那一小段還是木條牆，兩邊才是深色玻璃
            a, b = tv_at - 2, tv_at + 2
            for s0, s1 in ((c0, a - 1), (b + 1, c1)):
                if s1 >= s0:
                    self._dark_glass(s0, s1, row)
            c0, c1 = a, b
            x0, x1 = (c0 - 0.5) * CELL, (c1 + 0.5) * CELL
            w = x1 - x0
            Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H / 2, z), scale=(w, WALL_H),
                   texture=self.t["woodslats"], texture_scale=(w / 1.2, 1), color=color.rgb(0.95, 0.95, 0.95))
        elif self.spec.get("dark_glass_wall"):   # 3F：一整片深色玻璃，隔著看得到後面淡淡的書架，一段段黑色直框
            Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H / 2, z - 0.01), scale=(w, WALL_H),
                   texture=self.t["light_books"][0], texture_scale=(w / 2.4, 1.4), color=color.rgb32(70, 74, 82))
            Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H / 2, z - 0.03), scale=(w, WALL_H),
                   color=color.rgba32(16, 18, 22, 200))
            x = x0
            while x <= x1 + 0.01:
                self.box(Vec3(x, WALL_H / 2, z - 0.05), (0.06, WALL_H, 0.05), col=color.rgb32(20, 20, 22))
                x += 2.4
            self.box(Vec3((x0 + x1) / 2, 0.06, z - 0.06), (w, 0.12, 0.06), col=color.rgb32(26, 26, 28))
        else:
            Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H / 2, z), scale=(w, WALL_H),
                   texture=self.t["woodslats"], texture_scale=(w / 1.2, 1), color=color.rgb(0.95, 0.95, 0.95))
        if tv_at is not None:
            x = tv_at * CELL
            self.box(Vec3(x, 1.7, z - 0.04), (1.5, 0.9, 0.06), col=color.rgb32(18, 18, 20))
            if not hasattr(self, "_movies"):
                self._movies = [Texture(tx.movie_frame(k), filtering="bilinear") for k in range(4)]
            Entity(model="quad", position=Vec3(x, 1.7, z - 0.075), scale=(1.38, 0.78),
                   texture=self._movies[int(x) % 4], color=color.rgb(1.35, 1.35, 1.35))

    def _dark_glass(self, c0, c1, row):
        """一段深色玻璃牆：後面淡淡看得到書架，一段段黑色直框，底下一條黑色踢腳。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 + 0.5) * CELL
        z = -row * CELL - CELL / 2 - 0.02
        w = x1 - x0
        Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H / 2, z - 0.01), scale=(w, WALL_H),
               texture=self.t["light_books"][0], texture_scale=(w / 2.4, 1.4), color=color.rgb32(70, 74, 82))
        Entity(model="quad", position=Vec3((x0 + x1) / 2, WALL_H / 2, z - 0.03), scale=(w, WALL_H),
               color=color.rgba32(16, 18, 22, 200))
        x = x0
        while x <= x1 + 0.01:
            self.box(Vec3(x, WALL_H / 2, z - 0.05), (0.06, WALL_H, 0.05), col=color.rgb32(20, 20, 22))
            x += 2.4
        self.box(Vec3((x0 + x1) / 2, 0.06, z - 0.06), (w, 0.12, 0.06), col=color.rgb32(26, 26, 28))

    def tv_booth(self, p):
        """3F 電視區：米白色沙發，前面一張木頭圓桌上放電視，旁邊兩片霧面玻璃。"""
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.75, height=0.55), position=p + Vec3(0, 0, -0.3),
               color=color.rgb32(222, 196, 158))
        self.box(p + Vec3(0, 0.85, -0.3), (0.95, 0.58, 0.05), col=color.rgb32(18, 18, 20))
        self.quad(p + Vec3(0, 0.85, -0.33), (0.88, 0.5), self.t["screen"], rot=(0, 0, 0))
        self.box(p + Vec3(0, 0.6, -0.3), (0.3, 0.05, 0.2), col=color.rgb32(25, 25, 28))
        sofa = color.rgb32(236, 228, 206)
        self.box(p + Vec3(0, 0.22, 0.75), (1.3, 0.44, 0.7), col=sofa)
        self.box(p + Vec3(0, 0.6, 1.05), (1.3, 0.45, 0.18), col=sofa)
        for x in (-0.6, 0.6):
            self.box(p + Vec3(x, 0.35, 0.75), (0.16, 0.5, 0.7), col=sofa)
        for x in (-0.95, 0.95):
            self.box(p + Vec3(x, 0.9, 0.2), (0.04, 1.8, 1.4), col=color.rgba32(220, 230, 232, 170))
        self.collider(p + Vec3(0, 0.6, 0.2), (CELL, 1.2, CELL * 0.9), occludes=False)

    def cloud_desk(self, p):
        """4F 閱覽區的雲朵桌：三片圓弧拼成的淺木色桌面，中間 Y 字形的霧面隔板和檯燈，配白色椅子。"""
        self.hides.append(p)
        top = p + Vec3(0, 0.75, 0)
        wood = color.rgb32(230, 208, 172)
        for k in range(3):
            a = math.radians(k * 120 + 30)
            off = Vec3(math.sin(a), 0, math.cos(a)) * 0.45
            Entity(parent=self.group(None), model=fastops.cylinder(resolution=14, radius=0.55, height=0.04), position=top + off - Vec3(0, 0.04, 0),
                   color=wood)
            self.box(top + off * 0.5 + Vec3(0, -0.38, 0), (0.5, 0.7, 0.04), col=color.rgb32(222, 196, 160)).rotation_y = k * 120 + 30
            arm = self.box(top + off * 0.55 + Vec3(0, 0.25, 0), (0.03, 0.5, 0.8), col=color.rgba32(225, 232, 234, 180))
            arm.rotation_y = k * 120 + 90
            seat = p + Vec3(math.sin(a + math.pi / 3), 0, math.cos(a + math.pi / 3)) * 1.0
            if self.rng.random() < 0.8:
                self.shell_chair(seat, math.degrees(a + math.pi / 3) + self.rng.uniform(-15, 15), color.rgb32(242, 242, 242))
        self.lamp(top + Vec3(0.1, 0, 0.1))
        self.clutter(top, 0.35)
        self.collider(p + Vec3(0, 0.45, 0), (1.6, 0.9, 1.6), occludes=False)

    def round_sofa(self, p):
        """4F 的紅色圓形沙發，中間一個米白色的圓靠背。"""
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=24, radius=1.0, height=0.42), position=p, color=color.rgb32(205, 58, 40))
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=20, radius=0.5, height=0.85), position=p, color=color.rgb32(238, 232, 220))
        self.collider(p + Vec3(0, 0.45, 0), (CELL, 0.9, CELL), occludes=False)

    def copier(self, p):
        """1F 複印機：米白機身、上面深灰的掃描蓋和操作面板，側邊兩層紙匣。"""
        body, dark = color.rgb32(232, 230, 224), color.rgb32(70, 72, 78)
        self.box(p + Vec3(0, 0.45, 0), (0.95, 0.9, 0.7), col=body)
        self.box(p + Vec3(0, 0.93, 0.02), (0.92, 0.06, 0.62), col=dark)                       # 掃描蓋
        self.box(p + Vec3(0.28, 0.95, -0.34), (0.32, 0.08, 0.12), col=color.rgb32(40, 40, 44))  # 操作面板
        self.quad(p + Vec3(0.28, 1.0, -0.34), (0.22, 0.08), col=color.rgb(0.6, 1.2, 1.3), rot=(70, 0, 0))   # 亮著的小螢幕
        for y in (0.22, 0.48):     # 前面的紙匣
            self.box(p + Vec3(0, y, -0.36), (0.8, 0.2, 0.02), col=color.rgb32(214, 212, 206))
            self.box(p + Vec3(0, y + 0.06, -0.38), (0.22, 0.03, 0.03), col=dark)
        self.box(p + Vec3(-0.55, 0.7, 0), (0.18, 0.04, 0.4), col=color.rgb32(214, 212, 206))   # 出紙匣
        self.box(p + Vec3(-0.55, 0.73, 0), (0.15, 0.02, 0.3), col=color.white)                 # 印好的紙
        self.collider(p + Vec3(0, 0.5, 0), (1.1, 1.0, 0.8), occludes=False)

    def facing(self, c, r):
        """這格旁邊哪一邊是可以走的地方（東西要朝那邊放）。"""
        sides = [s for s in self.open_sides(c, r) if self.char(c + int(s.x), r - int(s.z)) not in BLOCKED]
        back_to_wall = [s for s in sides if self.char(c - int(s.x), r + int(s.z)) in "#W"]   # 背靠牆的那一面優先
        return (back_to_wall or sides or [Vec3(0, 0, -1)])[0]

    def wood_cabinet(self, c, r, p):
        """3F 服務台旁：一人多高的深色木框玻璃門櫃，裡面幾層擺著 CD、DVD 盒。"""
        f = self.facing(c, r)
        side = Vec3(f.z, 0, -f.x)
        wood = color.rgb32(70, 48, 34)
        back = p - f * 0.55
        self.box(back + Vec3(0, 1.15, 0), (CELL if f.z else 0.6, 2.3, 0.6 if f.z else CELL), col=wood)
        for k in range(4):     # 一層層的東西：深色玻璃後面一排排盒子
            y = 0.35 + k * 0.5
            self.box(back + f * 0.22 + Vec3(0, y, 0), (1.7 if f.z else 0.2, 0.3, 0.2 if f.z else 1.7),
                     col=color.rgb32(*self.rng.choice(((150, 140, 120), (120, 90, 80), (200, 196, 186)))))
        glass = self.box(back + f * 0.31 + Vec3(0, 1.15, 0), (1.9 if f.z else 0.02, 2.15, 0.02 if f.z else 1.9),
                         col=color.rgba32(60, 60, 64, 110))
        self.box(back + f * 0.32 + Vec3(0, 1.15, 0), (0.05 if f.z else 0.03, 2.2, 0.03 if f.z else 0.05), col=wood)   # 中間門縫
        for s_ in (-1, 1):
            self.box(back + f * 0.33 + side * 0.1 * s_ + Vec3(0, 1.1, 0), (0.02, 0.25, 0.02), col=color.rgb32(190, 190, 190))
        self.collider(back + Vec3(0, 1.15, 0), (CELL if f.z else 0.6, 2.3, 0.6 if f.z else CELL))

    def hss_exhibit(self, spec):
        """1F 知識集東邊：「我的人社超能力」白色展箱、吉祥物立牌、地上一條淡彩色緞帶。"""
        c, r, rot = spec["box"]
        p = Vec3(c * CELL, 0, -r * CELL)
        e = Entity(parent=self.group(None), position=p, rotation_y=rot)
        self.box((0, 1.15, 0), (1.3, 2.3, 0.9), col=color.rgb32(248, 248, 246), parent=e)
        art = Texture(tx.hss_board(self.font_path), filtering="mipmap")
        ea = Entity(parent=self.group(art), position=p, rotation_y=rot)   # 有貼圖的要放在同一張貼圖的群組裡，合併時才不會掉貼圖
        for side in (1, -1):
            self.quad((0, 1.2, side * 0.455), (1.24, 2.1), art, rot=(0, 0 if side < 0 else 180, 0), parent=ea)
        self.collider(p + Vec3(0, 1.0, 0), (1.2, 2.0, 1.2), occludes=False)
        self.walkable.discard((round(c), round(r)))
        for k, (mc, mr, mrot) in enumerate(spec["mascots"]):
            q = Vec3(mc * CELL, 0, -mr * CELL)
            self.box(q + Vec3(0, 0.02, 0), (0.4, 0.04, 0.3), col=color.rgb32(235, 235, 232))
            mt = Texture(tx.mascot(k), filtering="mipmap")
            Entity(parent=self.group(mt), model="quad", position=q + Vec3(0, 0.6, 0), scale=(0.75, 1.12),
                   rotation_y=mrot, texture=mt, double_sided=True)
            self.collider(q + Vec3(0, 0.6, 0), (0.5, 1.2, 0.5), occludes=False)
        tex = Texture(tx.ribbon(), filtering="mipmap")
        pts = spec["ribbon"]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            a, b = Vec3(x0 * CELL, 0, -y0 * CELL), Vec3(x1 * CELL, 0, -y1 * CELL)
            d = b - a
            Entity(parent=self.group(tex), model="quad", position=(a + b) / 2 + Vec3(0, 0.011, 0),
                   rotation=(90, math.degrees(math.atan2(d.x, d.z)) + 90, 0), scale=(d.length() + 0.3, 0.9), texture=tex)

    def plinth(self, p):
        """知識集圈裡的白色展示台，上面一個玻璃罩，裡面放一個小展品。"""
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=16, radius=0.3, height=1.0), position=p,
               color=color.rgb32(248, 248, 246))     # 影片裡是圓柱形的白色展示台
        self.box(p + Vec3(0, 1.08, 0), (0.22, 0.16, 0.16), col=color.rgb32(*self.rng.choice(tx.BOOK_COLORS)))
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=16, radius=0.26, height=0.3), position=p + Vec3(0, 1.0, 0),
               color=color.rgba32(200, 225, 235, 50))
        self.collider(p + Vec3(0, 0.6, 0), (0.55, 1.2, 0.55), occludes=False)

    def wall_bench(self, c, r, p):
        """2F 期刊牆尾端：靠白牆的米色長條軟墊椅（影片 IMG_5326_5），一格一段。"""
        f = self.facing(c, r)
        q = p - f * 0.6
        along = (1.85, 0.5) if f.z else (0.5, 1.85)
        self.box(q + Vec3(0, 0.08, 0), (along[0] - 0.1, 0.16, along[1] - 0.1), col=color.rgb32(70, 64, 58))
        self.box(q + Vec3(0, 0.3, 0), (along[0], 0.28, along[1]), col=color.rgb32(196, 172, 132))
        self.collider(q + Vec3(0, 0.25, 0), (along[0], 0.5, along[1]), occludes=False)

    def signage(self, c, r, p):
        """1F 服務台邊的電子看板：銀色立架上一面直立的螢幕，下面一個放傳單的小架子。"""
        f = self.facing(c, r)
        steel = color.rgb32(190, 192, 196)
        self.box(p + Vec3(0, 0.02, 0), (0.6, 0.04, 0.45), col=steel)
        self.box(p + Vec3(0, 0.55, 0), (0.08, 1.1, 0.08), col=steel)
        self.box(p + Vec3(0, 1.35, 0), (0.62 if f.z else 0.06, 1.05, 0.06 if f.z else 0.62), col=color.rgb32(30, 30, 34))
        k = self.rng.randrange(len(self.t["screens"]))
        self.quad(p + f * 0.035 + Vec3(0, 1.35, 0), (0.56, 0.98), self.t["screens"][k], col=color.rgb(1.3, 1.3, 1.3),
                  rot=(0, facing_y(f), 0))
        self.box(p + f * 0.12 + Vec3(0, 0.65, 0), (0.4 if f.z else 0.2, 0.3, 0.2 if f.z else 0.4), col=steel)
        self.collider(p + Vec3(0, 0.9, 0), (0.6, 1.8, 0.6), occludes=False)

    def island_terminals(self, center, a, b, rot):
        """資訊島：橢圓矮櫃上面一圈查詢用的電腦，螢幕朝外，人站在外面查書。"""
        cx, cy = center
        for ang in (60, 90, 120, 240, 270, 300):
            (x, y) = ellipse_pts(center, a, b, rot, ang, ang, n=1)[0]
            pos = Vec3(x * CELL, 0, -y * CELL)
            out = pos - Vec3(cx * CELL, 0, -cy * CELL)
            out.y = 0
            out = out.normalized()
            r = math.degrees(math.atan2(-out.x, -out.z))
            self.monitor(pos - out * 0.1 + Vec3(0, 1.04, 0), r, w=0.42)

    def plant(self, p):
        """窗邊、角落的大盆栽：白色圓盆，一叢深淺不同的綠葉。"""
        g = self.group(None)
        Entity(parent=g, model=fastops.cylinder(resolution=16, radius=0.32, height=0.55), position=p, color=color.rgb32(240, 240, 238))
        Entity(parent=g, model=fastops.cylinder(resolution=16, radius=0.3, height=0.02), position=p + Vec3(0, 0.55, 0),
               color=color.rgb32(70, 52, 40))
        self.box(p + Vec3(0, 0.85, 0), (0.06, 0.7, 0.06), col=color.rgb32(96, 72, 50))
        greens = [(58, 110, 52), (76, 132, 60), (46, 92, 44), (90, 146, 70)]
        for k in range(14):
            a = self.rng.uniform(0, math.tau)
            rad = self.rng.uniform(0.05, 0.42)
            y = self.rng.uniform(0.9, 1.75)
            Entity(parent=g, model="sphere", position=p + Vec3(math.sin(a) * rad, y, math.cos(a) * rad),
                   scale=(0.42, 0.3, 0.42), color=color.rgb32(*self.rng.choice(greens)))
        self.collider(p + Vec3(0, 0.6, 0), (0.7, 1.2, 0.7), occludes=False)

    def armchairs(self, p):
        """酒紅色單人沙發兩張，中間一張白色小圓几。"""
        for side in (1, -1):        # 圓角的單人沙發（原本是方塊）
            self.soft_entity(self.sofa_mesh((128, 36, 36), n=1, leg=(190, 192, 196)), p + Vec3(side * 0.65, 0, 0),
                             side * 90 + self.rng.uniform(-20, 20))
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=14, radius=0.3, height=0.03), position=p + Vec3(0, 0.55, 0),
               color=color.rgb32(245, 245, 245))
        self.box(p + Vec3(0, 0.27, 0), (0.04, 0.55, 0.04), col=color.rgb32(190, 192, 196))
        self.collider(p + Vec3(0, 0.45, 0), (CELL * 0.95, 0.9, 1.1), occludes=False)

    def floor_region(self, name, c0, r0, c1, r1, rep=2):
        """某一區換一種地板，例如 3F 小舞台的木地板。rep = 每格貼幾次。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 - 0.5) * CELL
        z0, z1 = -(r0 - 0.5) * CELL, -(r1 - 0.5) * CELL
        w, d = abs(x1 - x0), abs(z1 - z0)
        Entity(model="quad", position=Vec3((x0 + x1) / 2, 0.006, (z0 + z1) / 2), scale=(w, d), rotation_x=90,
               texture=self.t[name], texture_scale=(w / CELL * rep, d / CELL * rep), color=color.rgb(SHADE, SHADE, SHADE))

    def carpet_tex(self, name):
        """地毯磚貼圖第一次用到才做（textures.CARPETS），做好留著給之後的樓層。"""
        key = ("carpet", name)
        if key not in self.t:
            self.t[key] = Texture(tx.carpet_tile(name), filtering="mipmap")
        return self.t[key]

    def carpet_floor(self, spec):
        """照影片鋪地毯：整層切成 25 公分一格（地毯磚的寬），先填好每一格是哪一種顏色（走道淺、書架和座位底下深…），
        同色的格子併成長方形，每種顏色一個 mesh。貼圖座標直接用世界座標（一張 4 m），所以磚縫和條紋在色塊之間接得起來，
        整層也看不出每幾公尺重複一次的花紋（原本照片小塊每 2 m 重複，3F 變成黑白斑馬紋、4–6F 一條條淺色線）。
        沿著弧形落地窗的那幾圈（ring、band）不切格子，直接做成平滑的弧形薄片鋪在上面，邊緣才不會變成鋸齒。
        zones 依序蓋上去（格子座標，可以有小數）：
          ("rect", 顏色, c0, r0, c1, r1)            長方形，c0／c1 是左右邊、r0／r1 是上下邊
          ("cells", 顏色, 字元們, (往左右擴, 往上下擴)) 格子圖裡這些字元的格子（例如沙發 c）往外擴幾格
          ("shelves", 顏色, 前後多幾公尺, 兩端多幾公尺)  每排書架底下
          ("ring", 顏色, (圓心 c, r), 半徑0, 半徑1, 第幾列到第幾列)  沿著弧形落地窗的一圈（只留這幾列之間）
          ("band", 顏色, 內緣折線)                    弧形玻璃（curves 的 glass）跟內緣折線之間那一帶"""
        import numpy as np
        k = 8                                    # 一格 2 m 切成 8 × 8 塊 25 公分
        W, H = self.cols * k, self.rows * k
        Z = np.zeros((H, W), np.uint8)
        smooth = {}                              # 顏色 → 一塊塊凸多邊形（格子座標），鋪在格子地毯上面

        def ij(c, r):
            return int(round((c + 0.5) * k)), int(round((r + 0.5) * k))

        def rect(t, c0, r0, c1, r1):
            (i0, j0), (i1, j1) = ij(min(c0, c1), min(r0, r1)), ij(max(c0, c1), max(r0, r1))
            Z[max(0, j0):max(0, j1), max(0, i0):max(0, i1)] = t

        def clip(poly, a, b, d):                 # 只留 a·c + b·r + d ≥ 0 那一邊
            out = []
            for p, q in zip(poly, poly[1:] + poly[:1]):
                fp, fq = a * p[0] + b * p[1] + d, a * q[0] + b * q[1] + d
                if fp >= 0:
                    out.append(p)
                if (fp >= 0) != (fq >= 0):
                    s = fp / (fp - fq)
                    out.append((p[0] + (q[0] - p[0]) * s, p[1] + (q[1] - p[1]) * s))
            return out

        def resample(pts, n):                    # 折線照長度平均取 n 個點
            P = [Vec3(c, 0, r) for c, r in pts]
            seg = [(q - p).length() for p, q in zip(P, P[1:])]
            total, out, i, acc = sum(seg), [], 0, 0.0
            for m in range(n):
                s = total * m / (n - 1)
                while i < len(seg) - 1 and acc + seg[i] < s:
                    acc += seg[i]
                    i += 1
                f = min(1.0, max(0.0, (s - acc) / seg[i])) if seg[i] else 0.0
                out.append(P[i] + (P[i + 1] - P[i]) * f)
            return out

        for op, t, *a in spec["zones"]:
            if op == "rect":
                rect(t, *a)
            elif op == "cells":
                chars, (pc, pr) = a
                for r, row in enumerate(self.level):
                    for c, ch in enumerate(row):
                        if ch in chars:
                            rect(t, c - 0.5 - pc, r - 0.5 - pr, c + 0.5 + pc, r + 0.5 + pr)
            elif op == "shelves":
                mz, mx = a[0] / CELL, a[1] / CELL
                for cells in self.shelf_runs.values():
                    cs = [c for c, _ in cells]
                    r = cells[0][1]
                    rect(t, min(cs) - 0.5 - mx, r - mz, max(cs) + 0.5 + mx, r + mz)
            elif op == "ring":
                (cc, rc), R0, R1, (rmin, rmax) = a
                for deg in range(0, 90):         # 圓心在樓層西南邊外面，這一圈只會經過東北那四分之一
                    q = []
                    for R, d in ((R0, deg), (R1, deg), (R1, deg + 1), (R0, deg + 1)):
                        q.append((cc + R * math.cos(math.radians(d)), rc - R * math.sin(math.radians(d))))
                    q = clip(clip(clip(clip(q, 0, 1, -rmin), 0, -1, rmax), 1, 0, 0.5), -1, 0, self.cols - 0.5)
                    if len(q) >= 3:
                        smooth.setdefault(t, []).append(q)
            elif op == "band":
                outer = next(s["pts"] for s in self.spec["curves"] if s["kind"] == "glass")
                O, I = resample(outer, 48), resample(a[0], 48)
                O = [o + (o - i).normalized() * 0.25 for o, i in zip(O, I)]     # 外緣往玻璃外推一點，塞到玻璃底下
                for m in range(47):
                    smooth.setdefault(t, []).append([(v.x, v.z) for v in (O[m], I[m], I[m + 1], O[m + 1])])

        P = 4.0          # 一張地毯貼圖 = 4 m（textures.carpet_lines 的 period）
        shade = SHADE * self.spec.get("floor_shade", 1.0)
        for t, name in enumerate(spec["tones"]):
            verts, tris, uvs = [], [], []

            def add(pts, y=0.0):                 # 一塊凸多邊形（格子座標）→ 扇形三角形
                n = len(verts)
                for c, r in pts:
                    x, z = c * CELL, -r * CELL
                    verts.append(Vec3(x, y, z))
                    uvs.append((x / P, z / P))
                for m in range(1, len(pts) - 1):
                    tris.extend((n, n + m, n + m + 1))

            yield
            growing = {}         # 同一段 (i0, i1) 一列一列往下長，長不下去就收成一個長方形
            for j in range(H + 1):
                yield
                runs = set()
                if j < H:
                    edge = np.diff(np.concatenate(([0], (Z[j] == t).astype(np.int8), [0])))
                    runs = set(zip(np.flatnonzero(edge == 1).tolist(), np.flatnonzero(edge == -1).tolist()))
                for key in [key for key in growing if key not in runs]:
                    (c0, r0), (c1, r1) = [(i / k - 0.5, jj / k - 0.5) for i, jj in ((key[0], growing.pop(key)), (key[1], j))]
                    add([(c0, r0), (c1, r0), (c1, r1), (c0, r1)])
                for key in runs:
                    growing.setdefault(key, j)
            for q in smooth.get(t, []):
                add(q, 0.004)
            yield
            if verts:
                Entity(model=Mesh(vertices=verts, triangles=tris, uvs=uvs), texture=self.carpet_tex(name),
                       double_sided=True, color=color.rgb(shade, shade, shade))

    def practice_room(self, c0, r0, c1, r1):
        """3F 小舞台：木紋牆板、北牆一面投影布幕，南邊兩排弧形的咖啡色軟墊階梯。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 + 0.5) * CELL
        z0, z1 = -(r0 - 0.5) * CELL, -(r1 + 0.5) * CELL
        w, d = x1 - x0, z0 - z1
        wood = color.rgb32(206, 170, 128)
        self.quad(Vec3(x0 + 0.02, WALL_H / 2, (z0 + z1) / 2), (d, WALL_H), self.t["wood"], col=wood, rot=(0, -90, 0))
        self.quad(Vec3(x1 - 0.02, WALL_H / 2, (z0 + z1) / 2), (d, WALL_H), self.t["wood"], col=wood, rot=(0, 90, 0))
        self.quad(Vec3((x0 + x1) / 2, WALL_H / 2, z0 - 0.02), (w, WALL_H), col=color.rgb32(240, 238, 232), rot=(0, 180, 0))
        self.quad(Vec3((x0 + x1) / 2, 1.6, z0 - 0.04), (w * 0.5, 1.4), col=color.rgb(1.15, 1.15, 1.15), rot=(0, 180, 0))
        self.box(Vec3((x0 + x1) / 2, 2.33, z0 - 0.05), (w * 0.52, 0.06, 0.04), col=color.rgb32(30, 30, 30))
        self.box(Vec3((x0 + x1) / 2, WALL_H - 0.3, (z0 + z1) / 2), (0.5, 0.25, 0.4), col=color.rgb32(245, 245, 245))   # 投影機
        for k, zz in enumerate((z1 + 1.6, z1 + 0.7)):     # 兩排弧形軟墊
            n = 8
            for i in range(n):
                t = (i + 0.5) / n - 0.5
                pos = Vec3((x0 + x1) / 2 + t * (w - 0.6), 0.08 + k * 0.12, zz - 0.8 * (1 - (2 * t) ** 2) * 0.5)
                self.box(pos, ((w - 0.6) / n - 0.04, 0.16 + k * 0.24, 0.55), col=color.rgb32(120, 92, 82)).rotation_y = -t * 40

    def bell_light(self, p):
        """3F 的白色喇叭罩（聆賞席上方，像吊燈一樣垂下來的定向喇叭）。"""
        # 影片裡是細長的喇叭形小吊燈，掛得比人頭高很多
        self.box(p + Vec3(0, WALL_H - 0.35, 0), (0.012, 0.7, 0.012), col=color.rgb32(200, 200, 200))
        Entity(parent=self.group(None), model=Cone(resolution=14, radius=0.22, height=0.42, add_bottom=False),
               position=p + Vec3(0, WALL_H - 1.12, 0), color=color.rgb32(245, 245, 245), double_sided=True)
        self.box(p + Vec3(0, WALL_H - 1.13, 0), (0.12, 0.03, 0.12), col=color.rgb(1.5, 1.5, 1.4))

    def wall_text(self, p, d, lines):
        """直接印在白牆上的大字，例如 4F 故事牆的標題。"""
        tex = self.text_tex(list(lines), w=384, h=96, bg=(244, 244, 242), fg=(70, 70, 72), sizes=[40, 18])
        self.quad(p + d * (CELL / 2 - 0.02) + Vec3(0, 1.9, 0), (2.6, 0.65), tex, rot=(0, facing_y(-d), 0))

    def nthu_wall(self, c0, c1, r):
        """4F 清華書房外面那片玻璃牆：銀色書架拼成 N T H U 四個大字，兩面都看得到。"""
        x0, x1 = (c0 - 0.5) * CELL, (c1 + 0.5) * CELL
        mid = Vec3((x0 + x1) / 2, 1.5, -r * CELL)
        for side in (1, -1):
            self.quad(mid + Vec3(0, 0, side * 0.06), (x1 - x0, 2.6), self.t["nthu"], rot=(0, 0 if side > 0 else 180, 0))

    def halo(self, center, radius):
        """4F 資訊島上面那圈發光的圓形燈槽。"""
        cx, cy = center
        c = Vec3(cx * CELL, WALL_H - 0.35, -cy * CELL)
        R, n = radius * CELL, 32
        for i in range(n):
            a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p0, p1 = c + Vec3(math.cos(a0), 0, math.sin(a0)) * R, c + Vec3(math.cos(a1), 0, math.sin(a1)) * R
            seg = Entity(model="cube", position=(p0 + p1) / 2, scale=(0.9, 0.55, (p1 - p0).length() + 0.05),
                         color=color.rgb(1.3, 1.3, 1.45))
            seg.look_at(p1)
            seg.rotation_x = 0

    def lifts(self, cells):
        """樓梯間左邊的電梯（照 6F 電梯廳的樣子）：白牆上兩部銀灰色電梯、中間叫車按鈕，
        再往左一格是黑色亮面牆，掛樓層指引和公告。cells 是牆格，電梯畫在它的南面。"""
        white, black = color.rgb32(236, 236, 234), color.rgb32(16, 17, 22)
        rot = (0, facing_y(Vec3(0, 0, -1)), 0)
        DEP = BUMP
        def wallface(c, r):
            return cell_pos(c, r) + Vec3(0, 0, -(CELL / 2 + 0.02))
        def face(c, r):
            return wallface(c, r) + Vec3(0, 0, DEP)
        # 使用者：電梯和樓梯間是往牆裡凹進去的（不是凸出來）；凹槽底部的頂上補一條門楣
        (c0, r0), (c1, r1) = cells[0], cells[-1]
        ce = max(c for c, _ in self.recess_cells())
        a, b = wallface(c0, r0) + Vec3(-CELL / 2, 0, 0), wallface(ce, r1) + Vec3(CELL / 2, 0, 0)
        self.box(Vec3((a.x + b.x) / 2, WALL_H - 0.03, a.z + DEP / 2), (b.x - a.x, 0.06, DEP), col=white)
        if ce > c1:     # 電梯和樓梯之間一道淺灰分隔縫
            xg = (wallface(c1, r1).x + wallface(c1 + 1, r1).x) / 2
            self.box(Vec3(xg, WALL_H / 2, a.z + DEP - 0.005), (0.04, WALL_H, 0.012), col=color.rgb32(150, 150, 152))
        for c, r in cells:
            f = face(c, r)
            self.quad(f + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H), col=white, rot=rot)
            self.box(f + Vec3(0, 1.2, -0.01), (1.36, 2.46, 0.03), col=color.rgb32(96, 98, 102))      # 門框
            self.box(f + Vec3(0, 1.18, -0.03), (1.28, 2.36, 0.02), col=color.rgb32(140, 142, 146))   # 不鏽鋼門
            self.box(f + Vec3(0, 1.18, -0.045), (0.02, 2.36, 0.01), col=color.rgb32(70, 72, 76))     # 門縫
            self.box(f + Vec3(0, 2.6, -0.02), (0.36, 0.14, 0.02), col=color.rgb32(20, 20, 24))        # 樓層顯示
            self.box(f + Vec3(0, 2.6, -0.032), (0.12, 0.07, 0.005), col=color.rgb(1.4, 0.55, 0.2))
        mid = (face(c0, r0) + face(c1, r1)) / 2
        self.box(mid + Vec3(0, 1.2, -0.02), (0.16, 0.34, 0.03), col=color.rgb32(150, 150, 154))      # 叫車按鈕
        for y in (1.27, 1.13):
            self.box(mid + Vec3(0, y, -0.04), (0.06, 0.06, 0.01), col=color.rgb(1.3, 1.3, 1.1))
        side = (c0 - 1, r0)
        if self.char(*side) == "#":
            f = wallface(*side)
            self.quad(f + Vec3(0, WALL_H / 2, -0.005), (CELL, WALL_H), col=black, rot=rot)
            self.quad(f + Vec3(-0.6, 1.6, -0.01), (0.12, WALL_H * 0.9), col=color.rgba32(120, 130, 160, 60), rot=rot)
            lines = ["6F 西文圖書", "5F 中文圖書 500–999", "4F 中文圖書 000–499",
                     "3F 視聽 · 語言學習", "2F 期刊 · 學位論文", "1F 借還書 · 清沙龍"]
            tex = self.text_tex(lines, w=160, h=320, bg=(20, 20, 24), fg=(235, 225, 200), sizes=[16] * 6)
            self.quad(f + Vec3(0.45, 1.5, -0.015), (0.6, 1.4), tex, rot=rot)
            self.quad(f + Vec3(-0.45, 1.9, -0.015), (0.7, 0.9), self.t["notice"], col=color.rgb(1.25, 1.25, 1.3), rot=rot)

    def elevator_lobby(self, cells, doors, buttons, directory):
        """5F／6F 電梯廳：牆面貼黑色亮面板，東牆是白牆配兩部銀灰色電梯，北牆掛樓層指引。"""
        c0, r0, c1, r1 = cells
        black, white = color.rgb32(16, 17, 22), color.rgb32(236, 236, 234)
        for c in range(c0, c1 + 1):
            for r in range(r0, r1 + 1):
                p = cell_pos(c, r)
                for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if self.char(c + dc, r + dr) != "#":
                        continue
                    d = Vec3(dc, 0, -dr)
                    face, rot = p + d * (CELL / 2 - 0.02), (0, facing_y(-d), 0)
                    wall = (c + dc, r + dr)
                    if wall in doors:
                        self.quad(face + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H), col=white, rot=rot)
                        self.quad(face - d * 0.01 + Vec3(0, 1.2, 0), (1.3, 2.4), col=color.rgb32(132, 134, 138), rot=rot)
                        self.quad(face - d * 0.02 + Vec3(0, 1.2, 0), (0.02, 2.4), col=color.rgb32(70, 72, 76), rot=rot)
                    elif wall == buttons:
                        self.quad(face + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H), col=white, rot=rot)
                        self.quad(face - d * 0.01 + Vec3(0, 1.2, 0), (0.16, 0.34), col=color.rgb32(150, 150, 154), rot=rot)
                        for y in (1.27, 1.13):
                            self.quad(face - d * 0.02 + Vec3(0, y, 0), (0.06, 0.06), col=color.rgb(1.3, 1.3, 1.1), rot=rot)
                    else:   # 黑色亮面牆，上面一道反光
                        self.quad(face + Vec3(0, WALL_H / 2, 0), (CELL, WALL_H), col=black, rot=rot)
                        self.quad(face - d * 0.01 + Vec3(0.3 * dr, 1.6, 0.3 * dc), (0.12, WALL_H * 0.9),
                                  col=color.rgba32(120, 130, 160, 60), rot=rot)
                    if wall == directory:   # 樓層指引：深色板子上一排白字，旁邊掛一塊亮著的公告板
                        lines = ["6F 西文圖書", "5F 中文圖書 500–999", "4F 中文圖書 000–499",
                                 "3F 視聽 · 語言學習", "2F 期刊 · 學位論文", "1F 借還書 · 清沙龍"]
                        tex = self.text_tex(lines, w=160, h=320, bg=(20, 20, 24), fg=(235, 225, 200), sizes=[16] * 6)
                        self.quad(face - d * 0.02 + Vec3(-0.45 * dr, 1.5, -0.45 * dc), (0.6, 1.4), tex, rot=rot)
                        self.quad(face - d * 0.02 + Vec3(0.45 * dr, 2.0, 0.45 * dc), (0.7, 0.9),
                                  self.t["notice"], col=color.rgb(1.25, 1.25, 1.3), rot=rot)

    def art_wall(self, cells, row, title, style="paint"):
        """藝想空間：核心南面的白牆上一排畫框，中間印著標題。"""
        for i, c in enumerate(cells):
            p = cell_pos(c, row) + Vec3(0, 0, -(CELL / 2 + 0.03))
            self.quad(p + Vec3(0, 1.5, 0), (1.25, 0.95), col=color.rgb32(40, 36, 32))
            art = tx.photo(i + row) if style == "photo" else tx.painting(i + row)
            self.quad(p + Vec3(0, 1.5, -0.01), (1.1, 0.8), Texture(art, filtering=None))
            self.box(p + Vec3(0, 2.9, 0), (0.25, 0.05, 0.25), col=color.rgb32(40, 40, 44))   # 打在畫上的軌道燈
            self.quad(p + Vec3(0, 1.5, -0.015), (1.6, 1.4), self.t["glow"], col=color.rgba32(255, 245, 225, 50))
        c, lines = title
        self.wall_text(cell_pos(c, row + 1), Vec3(0, 0, 1), lines)

    def gallery_wall(self, start, face, step):
        """6F 藝想空間 II：平面圖上 I 那面牆（核心南面）。照片是從實拍影片截下來拉正的。
        start=(c, r) 是標題板所在的格子，face 是牆面朝哪邊；照片沿著牆往東排。"""
        out, along = {"S": (Vec3(0, 0, -1), Vec3(1, 0, 0)), "E": (Vec3(1, 0, 0), Vec3(0, 0, 1))}[face]
        c, r = start
        base = cell_pos(c, r) + out * (CELL / 2 + 0.03)
        rot = (0, facing_y(out), 0)
        def thick(t, h, w):      # 牆的法線方向厚度 t、高 h、沿牆寬 w
            return Vec3(abs(out.x) * t + abs(along.x) * w, h, abs(out.z) * t + abs(along.z) * w)
        title = Texture(Image.open(PHOTOS / "gallery6_title.png"), filtering="bilinear")
        self.quad(base + out * 0.02 + Vec3(0, 1.45, 0), (0.95, 1.42), title, rot=rot)
        frame = color.rgb32(28, 28, 30)
        light = color.rgb32(235, 235, 235)
        for i in range(5):
            p = base + along * ((i + 1) * step * CELL)
            tex = Texture(Image.open(PHOTOS / f"gallery6_{i}.png"), filtering="bilinear")
            self.box(p + out * 0.02 + Vec3(0, 1.6, 0), thick(0.04, 0.78, 1.16), col=frame)    # 無框輸出板的厚度
            self.quad(p + out * 0.045 + Vec3(0, 1.6, 0), (1.14, 0.76), tex, rot=rot)
            self.box(p + out * 0.012 + along * 0.62 + Vec3(0, 1.02, 0), thick(0.02, 0.26, 0.18), col=frame)   # 右下角說明牌
            self.box(p + out * 0.7 - along * 0.2 + Vec3(0, WALL_H - 0.15, 0), thick(0.07, 0.07, 0.16), col=light)  # 軌道燈
            warm = (255, 214, 160, 70) if i % 2 else (225, 238, 255, 60)
            self.quad(p + out * 0.008 + Vec3(0, 1.55, 0), (1.9, 1.8), self.t["glow"], col=color.rgba32(*warm), rot=rot)
        # 天花板上整條白色軌道
        mid = base + along * (3 * step * CELL) + out * 0.7 + Vec3(0, WALL_H - 0.08, 0)
        self.box(mid, thick(0.05, 0.04, 5.6 * step * CELL), col=light)

    def spiral_stair(self, cx, cy):
        """研究小間旁邊那座白色螺旋梯（裝飾，走不上去）。"""
        center = Vec3(cx * CELL, 0, -cy * CELL)
        Entity(parent=self.group(None), model=fastops.cylinder(resolution=12, radius=0.12, height=WALL_H),
               position=center, color=color.rgb32(230, 230, 228))
        for i in range(16):
            a = math.radians(i * 26)
            step = Entity(parent=self.group(None), model="cube", color=color.rgb32(222, 222, 220),
                          position=center + Vec3(math.cos(a) * 0.75, 0.18 + i * 0.19, math.sin(a) * 0.75),
                          scale=(1.4, 0.06, 0.45))
            step.rotation_y = -math.degrees(a)
        self.collider(center + Vec3(0, WALL_H / 2, 0), (CELL * 1.6, WALL_H, CELL * 1.6), occludes=False)

    def stage(self, c, r, p):
        """3F 小舞台：木頭平台，左上角放一台鋼琴和麥克風架。"""
        self.box(p + Vec3(0, 0.2, 0), (CELL, 0.4, CELL), self.t["wood"], tscale=(2, 2))
        if self.char(c - 1, r) != "Z" and self.char(c, r - 1) != "Z":
            self.box(p + Vec3(0.2, 0.95, 0.2), (1.5, 1.1, 0.6), col=color.rgb32(15, 15, 18))
            self.box(p + Vec3(0.2, 0.92, -0.18), (1.4, 0.06, 0.2), col=color.rgb32(235, 235, 230))
        if self.char(c + 1, r) != "Z" and self.char(c, r + 1) != "Z":
            self.box(p + Vec3(0, 1.1, 0), (0.03, 1.4, 0.03), col=color.rgb32(40, 40, 40))
            self.box(p + Vec3(0, 1.82, 0), (0.06, 0.12, 0.06), col=color.rgb32(70, 70, 70))
        self.collider(p + Vec3(0, 0.5, 0), (CELL, 1.0, CELL), occludes=False)

    def case(self, p):
        """清華書房的玻璃展示櫃。第一個上了密碼鎖。"""
        self.box(p + Vec3(0, 0.4, 0), (1.6, 0.8, 0.9), self.t["wood"])
        for i in range(5):
            self.box(p + Vec3(-0.55 + i * 0.27, 0.95, 0), (0.18, 0.28, 0.12), col=color.rgb32(*tx.BOOK_COLORS[i * 2 + 1]))
        self.box(p + Vec3(0, 1.1, 0), (1.6, 0.6, 0.9), col=color.rgba32(150, 190, 200, 40))
        self.collider(p + Vec3(0, 0.7, 0), (1.6, 1.4, 0.9), occludes=False)
        if not any(i["kind"] == "case" for i in self.interactables):
            self.box(p + Vec3(0.4, 0.55, -0.46), (0.2, 0.25, 0.04), col=color.rgb32(40, 40, 44))   # 密碼鎖
            self.interactables.append(dict(kind="case", pos=p + Vec3(0, 0, -CELL * 0.7)))

    def hanging_sign(self, p, lines):
        bg, fg = self.spec.get("sign_colors", ((28, 58, 52), (235, 235, 225)))
        tex = self.text_tex(list(lines), bg=bg, fg=fg)
        for rot in (0, 180):
            self.quad(p + Vec3(0, 2.6, 0.02 if rot else -0.02), (1.3, 0.4), tex, rot=(0, rot, 0))
        for x in (-0.5, 0.5):
            self.box(p + Vec3(x, 2.95, 0), (0.015, 0.3, 0.015), col=color.rgb32(60, 60, 60))

    def ceiling_lights(self):
        strip = self.spec.get("ceiling_tex") in ("plaster", "slats")     # 1F 以上是細長的線型燈
        for (c, r) in sorted(self.walkable | self.bank_cells()):
            if self.level[r][c] == "R":
                continue
            # 線型燈：影片裡是一整條一整條平行的長燈，隔一欄一條、整欄連起來；方形燈板還是棋盤排
            if (c % 2 if strip else (c + r) % 2):
                continue
            p = cell_pos(c, r)
            safe = (c, r) in self.spec["safe"]     # 夜讀區的燈比較暖
            state = "on"                           # 白天：燈全部是好的
            panel = Entity(model="quad", position=p + Vec3(0, WALL_H - 0.01, 0), scale=(0.1, CELL) if strip else (0.6, 1.2),
                           rotation=(-90, 0, 0), texture=None if strip else self.t["panel"])
            pool = None
            if not strip or r % 2 == 0:      # 線型燈每格都有，地上的光暈只留一半
                pool = Entity(model="quad", position=p + Vec3(0, 0.02, 0), scale=4.2 if safe else 3.2,
                              rotation=(90, 0, 0), texture=self.t["glow"],
                              color=color.rgba32(255, 230, 180, 90) if safe else color.rgba32(220, 235, 255, 50))
            light = [panel, pool, state]
            self.set_light(light, state != "dead")
            self.lights.append(light)

    @staticmethod
    def set_light(light, on):
        panel, pool, _ = light
        panel.color = color.rgb(1.4, 1.4, 1.36) if on else color.rgb32(70, 70, 70)   # 比 1 亮 = 自己發光
        if pool:
            pool.enabled = on


    # ---------- 可移動的密集書架 ----------
    def bank_cells(self):
        return {(c, r) for r, row in enumerate(self.level) for c, ch in enumerate(row) if ch == "k"}

    def build_banks(self):
        self.exam_book = None
        for spec in self.spec["banks"]:
            bank = dict(spec, units=[])
            z_mid = -(spec["row"] + (spec["length"] - 1) / 2) * CELL
            for i, label in enumerate(spec["labels"]):
                unit = Entity(position=(self.bank_x(bank, i, spec["aisle"]), 0, z_mid))
                length = spec["length"] * CELL - 0.1
                Entity(parent=unit, model="cube", position=(0, 1.3, 0), scale=(CELL * 0.92, 2.6, length),
                       texture=self.t["metal"], color=color.rgb(0.5, 0.55, 0.5))
                for side in (1, -1):
                    Entity(parent=unit, model="quad", position=(side * CELL * 0.465, 1.25, 0),
                           scale=(length, 2.4), rotation=(0, -90 * side, 0),
                           texture=self.book_tex[(i + side) % 6], texture_scale=(spec["length"], 1),
                           color=color.rgb(SHADE, SHADE, SHADE))
                front = length / 2 + 0.02
                Entity(parent=unit, model="quad", position=(0, 2.2, front), scale=(0.9, 0.3), rotation=(0, 180, 0),
                       texture=self.text_tex([f"{spec['name']}-{i + 1}", label], w=200, h=80,
                                             bg=(240, 240, 230), fg=(30, 30, 30), sizes=[30, 24]))
                Entity(parent=unit, model=fastops.cylinder(resolution=10, radius=0.25, height=0.06, direction=(0, 0, 1)),
                       position=(0, 1.1, front), color=color.rgb32(70, 70, 72))
                Entity(parent=unit, model="cube", position=(0, 1.1, front + 0.07), scale=(0.04, 0.4, 0.04),
                       color=color.rgb32(70, 70, 72))
                hit = Entity(parent=unit, model="cube", position=(0, 1.3, 0), scale=(CELL * 0.92, 2.6, length),
                             collider="box", visible=False)
                self.solids.append(hit)
                if (spec["name"], i) == EXAM_BOOK:
                    self.exam_book = Entity(parent=unit, model="cube", position=(CELL * 0.48, 1.3, -1.2),
                                            scale=(0.1, 0.32, 0.24), color=color.rgb32(200, 160, 60))
                bank["units"].append(unit)
            self.banks.append(bank)
            self.open_aisle(bank, spec["aisle"], animate=False)

    @staticmethod
    def bank_x(bank, i, aisle):
        return (bank["col"] + i + (1 if i >= aisle else 0)) * CELL

    def bank_at(self, pos):
        """玩家站在哪一區書架的正前方，回傳 (區, 走道編號)。"""
        c, r = round(pos.x / CELL), round(-pos.z / CELL)
        for bank in self.banks:
            n = len(bank["units"])
            if r == bank["row"] - 1 and bank["col"] <= c <= bank["col"] + n:
                return bank, c - bank["col"]
        return None, None

    def open_aisle(self, bank, aisle, animate=True):
        bank["aisle"] = aisle
        for i, unit in enumerate(bank["units"]):
            x = self.bank_x(bank, i, aisle)
            if animate:
                unit.animate_x(x, duration=1.2)
            else:
                unit.x = x
        cols = range(bank["col"], bank["col"] + len(bank["units"]) + 1)
        rows = range(bank["row"], bank["row"] + bank["length"])
        for c in cols:
            for r in rows:
                self.walkable.discard((c, r))
        for r in rows:
            self.walkable.add((bank["col"] + aisle, r))
