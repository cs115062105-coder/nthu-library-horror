"""單人劇情的文字資料、設定檔、字型等小工具（從 main.py 拆出來）。"""
from lang import EN, L
import os
from pathlib import Path
from ursina import Text, application, color

SETTINGS = Path.home() / ".tou_juan_settings.json"


# 畫質：低／中／高（設定裡調，下一局生效）。電腦比較慢就選低：路人少一點、霧拉近，霧後面的東西整個不畫。
# （光影 shader 本身很便宜，關掉畫面會整片發白，所以三種都開）
RENDER_SCALES = (0.5, 0.75, 1.0)    # 渲染解析度（設定裡調）：3D 場景用幾成的解析度畫

QUALITY = [dict(name=L("低", "Low"), lit=True, crowd=0.5, fog=(16.0, 55.0)),
           dict(name=L("中", "Mid"), lit=True, crowd=0.75, fog=(22.0, 80.0)),
           dict(name=L("高", "High"), lit=True, crowd=1.0, fog=(28.0, 110.0))]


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

FLOOR_LABEL = {"1F": L("借還書·知識集", "Circulation · Knowledge Hub"), "2F": L("期刊·學位論文·校史展示", "Periodicals · Theses · History Exhibit"), "3F": L("視聽媒體·語言學習", "Audiovisual · Language Learning"),
               "4F": L("中文圖書 000–499", "Chinese Books 000–499"), "5F": L("中文圖書 500–999", "Chinese Books 500–999"), "6F": L("西文圖書·安靜閱讀區", "Western Books · Quiet Reading")}
MENU_SPOT = (20, 12)    # 大廳背景：1F 東側窗邊閱覽區（黃昏），館員在鏡頭後面看不到
MENU_LIBRARIAN = (10, 13)
MENU_YAW = 100
SKY = color.rgb32(226, 226, 218)   # 白天的霧：遠處淡淡的米白色

NOTES = {
    "1": L("（輕學區，室友常坐的位子）桌上刻著：「擺爛聯盟　永不讀書」。\n旁邊卻壓著一張今天的「預約取書」收據……\n去聯合櫃臺的電腦查查看他預約了什麼。", "(Light study area, your roommate's usual seat) Carved into the desk: \"Slacker Alliance: never study\".\nBut under it is today's \"book pickup\" receipt...\nCheck the computer at the main counter to see what he reserved."),
    "2": L("（2F 桌上的便條，室友的字）「電腦教室最裡面那台，密碼就用我預約那本書的索書號，他絕對想不到。」\n下面又補一行：「……我為什麼要寫下來？」", "(A note on a 2F desk, in your roommate's handwriting) \"The last computer in the computer room. The password is the call number of the book I reserved. He'll never guess.\"\nAnd below: \"...why am I writing this down?\""),
    "3": L("一張計算紙，寫滿了微積分。最下面寫著：「不能讓他知道。」", "A sheet of scratch paper covered in calculus. At the bottom: \"He must never know.\""),
    "5": L("（語言學習區，耳機還是熱的）隨手寫的紙條：\n「線代錄音 → 視聽區最裡面那台（螢幕亮著）」", "(Language learning area, the headphones are still warm) A scribbled note:\n\"Linear algebra recording → last station in the AV area (screen on)\""),
    "6": L("（被撕下來的筆記本內頁）「清華書房展示櫃：三碼。\n第一碼＝錄音帶的嗶聲數，第二碼夾在『300 科學類』的書裡，\n第三碼在討論室白板上。裡面放的是……要給他的東西。」", "(A page torn from a notebook) \"Tsinghua Study display case: 3 digits.\nDigit 1 = number of beeps on the tape, digit 2 is tucked in a book in '300 Science',\ndigit 3 is on the discussion room whiteboard. Inside is... something for him.\""),
    "4": L("（B1 入口桌上）你到底怎麼進來的？館員看到會哭。", "(Desk at the B1 entrance) How did you even get in here? The librarian would cry."),
}
# 樓梯間的門鎖：(樓層, 方向) → (需要的東西, 沒有時的提示)。白天的樓梯大家都能走，只有這兩扇不行
LOCKS = {
    ("1F", "down"): ("b1", L("B1 密集書庫：館員專用。（室友不可能在這裡）", "B1 compact stacks: staff only. (Your roommate can't be here.)")),
    ("4F", "up"): ("phase2", L("先在 4F 抓到室友再說！", "Catch your roommate on 4F first!")),
    ("6F", "up"): ("7f", L("7F 是行政中心，不對外開放。", "7F is the administration centre, closed to the public.")),
}
READABLE = {
    "newspaper": L("《清華新聞》頭條：「期中考週，總圖座位一位難求」\n副標：「有學生自稱『完全沒讀』，卻被拍到在 4F 讀到閉館」", "Tsinghua News headline: \"Midterm week: library seats impossible to find\"\nSubhead: \"Student claims he 'didn't study at all', photographed studying on 4F until closing\""),
    "exhibit": L("主題展「總圖的一天」\n18:00 晚餐人潮離開，是館內最安靜的四小時。\n館員提醒：館內請勿奔跑。", "Exhibit: \"A Day at the Main Library\"\n18:00 the dinner crowd leaves, the quietest four hours of the day.\nReminder from the librarians: no running in the library."),
}
CLUES = {
    "book": (1, L("《物種原始》裡夾著一張便條：\n「第二碼：{d}」\n下面還寫著：「他一定想不到我在這裡。」", "A note tucked inside On the Origin of Species:\n\"Digit 2: {d}\"\nAnd below: \"He'll never think to look here.\"")),
    "whiteboard": (2, L("白板寫滿了微積分算式，角落圈著一個數字：{d}\n旁邊寫著：「讀書會成員：只有我。」", "The whiteboard is full of calculus, with one number circled in the corner: {d}\nNext to it: \"Study group members: just me.\"")),
}
# 第二階段：5F、6F 的考試用書（書名, 題庫分類）
EXAM_BOOKS = {"calc": (L("微積分 精選 500 題", "Calculus: 500 Best Problems"), "5F"), "linalg": (L("線性代數 一次搞懂", "Linear Algebra Made Easy"), "5F"), "prog": (L("程式設計 考前衝刺", "Programming: Exam Cram"), "6F")}
# 被繃帶室友抓到的懲罰：原本的書被沒收，要多找一本（依序加進來）。最後一個值是讀的時候考哪一類題目
EXTRA_BOOKS = {"phys": (L("普通物理 歷屆考古", "Physics Past Exams"), "6F", "calc"), "stat": (L("機率與統計 重點整理", "Probability & Statistics Notes"), "5F", "calc"),
               "ds": (L("資料結構 一本通", "Data Structures All-in-One"), "6F", "prog")}
BOOKS = dict(EXAM_BOOKS, **{k: v[:2] for k, v in EXTRA_BOOKS.items()})
QUIZ_KIND = dict({"calc": "calc", "linalg": "linalg", "prog": "prog"}, **{k: v[2] for k, v in EXTRA_BOOKS.items()})
CAUGHT_LIMIT = 3     # 被繃帶室友抓到幾次就 GAME OVER
TRANSCRIPT = [
    (L("旁白", "Narrator"), L("室友縮在地上求饒，書包裡滑出一張紙。", "Your roommate curls up on the floor begging for mercy. A sheet of paper slides out of his backpack.")),
    (L("你", "You"), L("……這是什麼？期中考模擬考成績單？", "...What's this? A mock midterm transcript?")),
    (L("旁白", "Narrator"), L("微積分 98。線性代數 100。程式設計 A+。", "Calculus 98. Linear Algebra 100. Programming A+.")),
    (L("你", "You"), L("（腦袋一片空白）……所以全宿舍只有我一個人在擺爛？", "(Mind goes blank) ...So I'm the only one in the whole dorm slacking off?")),
    (L("室友", "Roommate"), L("你、你不要跟過來喔！我要上樓繼續讀……啊不是，我要回宿舍！", "D-don't follow me! I'm going upstairs to keep studying... I mean, I'm going back to the dorm!")),
    (L("你", "You"), L("完了完了完了。我也要讀。可是絕對不能讓他知道。", "I'm doomed. I have to study too. But he must never find out.")),
    (L("旁白", "Narrator"), L("第二階段：換你偷卷！上 5F、6F 找到 3 本考試用書，坐下來偷偷讀完。\n頭包繃帶的室友會在樓上巡，被他看到你在讀書就前功盡棄。", "Phase 2: your turn to cram! Find 3 exam books on 5F and 6F, then sit down and read them in secret.\nYour bandaged roommate patrols upstairs. If he sees you studying, it's all for nothing.")),
]
FIGHT_LINES = [L("我只是剛好路過！", "I was just passing by!"), L("我真的沒讀啦！", "I swear I didn't study!"), L("這本是幫你借的！", "I borrowed this for you!"), L("不要打臉！明天要考試！", "Not the face! I have an exam tomorrow!"),
               L("我錯了我錯了！", "I'm sorry, I'm sorry!"), L("是書自己跳到我手上的！", "The book jumped into my hands!"), L("你小聲點！館員會來！", "Keep it down! The librarian's coming!")]

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msjh.ttc", "C:/Windows/Fonts/msjhbd.ttc", "C:/Windows/Fonts/mingliu.ttc",
    "/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]


def wrap(s, width=20):
    """中文沒有空白可以斷行，固定每幾個字換一行（原本的換行保留）。英文照單字換行。"""
    if EN:
        from hud import wrap as word_wrap
        return word_wrap(s, 3 * width)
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
