"""單人劇情的文字資料、設定檔、字型等小工具（從 main.py 拆出來）。"""
import os
from pathlib import Path
from ursina import Text, application, color

SETTINGS = Path.home() / ".tou_juan_settings.json"


# 畫質：低／中／高（設定裡調，下一局生效）。電腦比較慢就選低：路人少一點、霧拉近，霧後面的東西整個不畫。
# （光影 shader 本身很便宜，關掉畫面會整片發白，所以三種都開）
RENDER_SCALES = (0.5, 0.75, 1.0)    # 渲染解析度（設定裡調）：3D 場景用幾成的解析度畫

QUALITY = [dict(name="低", lit=True, crowd=0.5, fog=(16.0, 55.0)),
           dict(name="中", lit=True, crowd=0.75, fog=(22.0, 80.0)),
           dict(name="高", lit=True, crowd=1.0, fog=(28.0, 110.0))]


def load_setting(key, default):
    try:
        import json
        return json.loads(SETTINGS.read_text()).get(key, default)
    except Exception:
        return default


def save_setting(key, value):
    try:
        import json
        data = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
        data[key] = value
        SETTINGS.write_text(json.dumps(data))
    except Exception:
        pass

FLOOR_LABEL = {"1F": "借還書·知識集", "2F": "期刊·學位論文·校史展示", "3F": "視聽媒體·語言學習",
               "4F": "中文圖書 000–499", "5F": "中文圖書 500–999", "6F": "西文圖書·安靜閱讀區"}
MENU_SPOT = (20, 12)    # 大廳背景：1F 東側窗邊閱覽區（黃昏），館員在鏡頭後面看不到
MENU_LIBRARIAN = (10, 13)
MENU_YAW = 100
SKY = color.rgb32(226, 226, 218)   # 白天的霧：遠處淡淡的米白色

NOTES = {
    "1": "（輕學區，室友常坐的位子）桌上刻著：「擺爛聯盟　永不讀書」。\n旁邊卻壓著一張今天的「預約取書」收據……\n去聯合櫃臺的電腦查查看他預約了什麼。",
    "2": "（2F 桌上的便條，室友的字）「電腦教室最裡面那台，密碼是一天幾小時，再接一小時幾分鐘。一分鐘都不能浪費。」\n下面又補一行：「……我為什麼要寫下來？」",
    "3": "一張計算紙，寫滿了微積分。最下面寫著：「不能讓他知道。」",
    "5": "（語言學習區，耳機還是熱的）隨手寫的紙條：\n「線代錄音 → 視聽區最裡面那台（螢幕亮著）」",
    "6": "（被撕下來的筆記本內頁）「清華書房展示櫃：三碼。\n第一碼＝錄音帶的嗶聲數，第二碼夾在『300 科學類』的書裡，\n第三碼在討論室白板上。裡面放的是……要給他的東西。」",
    "4": "（B1 入口桌上）你到底怎麼進來的？館員看到會哭。",
}
# 樓梯間的門鎖：(樓層, 方向) → (需要的東西, 沒有時的提示)。白天的樓梯大家都能走，只有這兩扇不行
LOCKS = {
    ("1F", "down"): ("b1", "B1 密集書庫：館員專用。（室友不可能在這裡）"),
    ("4F", "up"): ("phase2", "先在 4F 抓到室友再說！"),
    ("6F", "up"): ("7f", "7F 是行政中心，不對外開放。"),
}
READABLE = {
    "newspaper": "《清華新聞》頭條：「期中考週，總圖座位一位難求」\n副標：「有學生自稱『完全沒讀』，卻被拍到在 4F 讀到閉館」",
    "exhibit": "主題展「總圖的一天」\n18:00 晚餐人潮離開，是館內最安靜的四小時。\n館員提醒：館內請勿奔跑。",
}
CLUES = {
    "book": (1, "《物種原始》裡夾著一張便條：\n「第二碼：{d}」\n下面還寫著：「他一定想不到我在這裡。」"),
    "whiteboard": (2, "白板寫滿了微積分算式，角落圈著一個數字：{d}\n旁邊寫著：「讀書會成員：只有我。」"),
}
# 第二階段：5F、6F 的考試用書（書名, 題庫分類）
EXAM_BOOKS = {"calc": ("微積分 精選 500 題", "5F"), "linalg": ("線性代數 一次搞懂", "5F"), "prog": ("程式設計 考前衝刺", "6F")}
# 被繃帶室友抓到的懲罰：原本的書被沒收，要多找一本（依序加進來）。最後一個值是讀的時候考哪一類題目
EXTRA_BOOKS = {"phys": ("普通物理 歷屆考古", "6F", "calc"), "stat": ("機率與統計 重點整理", "5F", "calc"),
               "ds": ("資料結構 一本通", "6F", "prog")}
BOOKS = dict(EXAM_BOOKS, **{k: v[:2] for k, v in EXTRA_BOOKS.items()})
QUIZ_KIND = dict({"calc": "calc", "linalg": "linalg", "prog": "prog"}, **{k: v[2] for k, v in EXTRA_BOOKS.items()})
CAUGHT_LIMIT = 3     # 被繃帶室友抓到幾次就 GAME OVER
TRANSCRIPT = [
    ("旁白", "室友縮在地上求饒，書包裡滑出一張紙。"),
    ("你", "……這是什麼？期中考模擬考成績單？"),
    ("旁白", "微積分 98。線性代數 100。程式設計 A+。"),
    ("你", "（腦袋一片空白）……所以全宿舍只有我一個人在擺爛？"),
    ("室友", "你、你不要跟過來喔！我要上樓繼續讀……啊不是，我要回宿舍！"),
    ("你", "完了完了完了。我也要讀。可是絕對不能讓他知道。"),
    ("旁白", "第二階段：換你偷卷！上 5F、6F 找到 3 本考試用書，坐下來偷偷讀完。\n頭包繃帶的室友會在樓上巡，被他看到你在讀書就前功盡棄。"),
]
FIGHT_LINES = ["我只是剛好路過！", "我真的沒讀啦！", "這本是幫你借的！", "不要打臉！明天要考試！",
               "我錯了我錯了！", "是書自己跳到我手上的！", "你小聲點！館員會來！"]

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msjh.ttc", "C:/Windows/Fonts/msjhbd.ttc", "C:/Windows/Fonts/mingliu.ttc",
    "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]


def wrap(s, width=20):
    """中文沒有空白可以斷行，固定每幾個字換一行（原本的換行保留）。"""
    return "\n".join(line[i:i + width] for line in s.split("\n") for i in range(0, max(len(line), 1), width))


def menu_bubble(text, font_path):
    """大廳背景的對話泡泡：白底圓角＋小尾巴。"""
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(font_path, 56)
    w = int(f.getlength(text)) + 64
    img = Image.new("RGBA", (w, 130), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, w - 4, 100), 30, fill=(255, 255, 255, 245), outline=(40, 40, 40), width=4)
    d.polygon([(w // 2 - 16, 98), (w // 2 + 16, 98), (w // 2, 126)], fill=(255, 255, 255, 245), outline=(40, 40, 40))
    d.rectangle((w // 2 - 14, 94, w // 2 + 14, 99), fill=(255, 255, 255, 245))
    d.text((32, 22), text, font=f, fill=(40, 40, 40))
    return img


def find_font():
    return next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)


def setup_font(path):
    if path:
        # Ursina 只會在字型資料夾裡用檔名找字型，所以把系統字型資料夾設成字型資料夾
        application.fonts_folder = Path(path).parent
        Text.default_font = Path(path).name
