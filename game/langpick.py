"""開遊戲先選語言（使用者 12/20：「一進遊戲前問你選中英文」）。

整個遊戲的文字在 import 的時候就照語言排好了（lang.py），所以要在載入遊戲之前就決定。
做法：main.py 一開始用另一個程序開一個小視窗（只用 Panda3D，開得很快），
選好把結果印出來、關掉視窗，main 再照選的語言載入遊戲。
上次選的會先框起來，直接按 Enter 就好；選擇會存在 ~/.tou_juan_settings.json 的 lang。
`python game/main.py --en`／`--zh` 或環境變數 TJ_LANG=en/zh 會跳過這個視窗。"""
import json
import os
import subprocess
import sys
from pathlib import Path

SETTINGS = Path.home() / ".tou_juan_settings.json"
W, H = 760, 430
BG, YEL, WHITE, GRY = (24, 16, 30), (255, 205, 70), (240, 240, 245), (150, 152, 165)


def _saved():
    try:
        return json.loads(SETTINGS.read_text()).get("lang", "zh")
    except Exception:
        return "zh"


def _save(lang):
    try:
        data = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
        data["lang"] = lang
        SETTINGS.write_text(json.dumps(data))
    except Exception:
        pass


def ask():
    """main.py 呼叫：沒指定語言就開選語言視窗，結果放進環境變數 TJ_LANG。關掉視窗 = 不玩了。"""
    if "--en" in sys.argv or "--zh" in sys.argv or os.environ.get("TJ_LANG") in ("en", "zh"):
        return
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), _saved()],
                           stdout=subprocess.PIPE, text=True, timeout=600)
        out = [ln for ln in r.stdout.splitlines() if ln.startswith("LANG=")]
    except Exception as e:          # 小視窗開不起來：不要卡住，照上次的語言開遊戲
        print("選語言視窗開不起來，用上次的語言：", e)
        return
    if not out:
        if r.returncode == 3:       # 使用者關掉視窗／按 Esc
            sys.exit(0)
        return
    lang = out[-1][5:]
    if lang in ("en", "zh"):
        _save(lang)
        os.environ["TJ_LANG"] = lang


def _draw(font_path, sel, hover):
    from PIL import Image, ImageDraw, ImageFont
    k = 2
    img = Image.new("RGBA", (W * k, H * k), BG + (255,))
    d = ImageDraw.Draw(img)

    def f(n):
        try:
            return ImageFont.truetype(font_path, n * k)
        except Exception:
            return ImageFont.load_default()
    d.text((W * k / 2, 70 * k), "選擇語言　Choose Language", font=f(34), fill=WHITE, anchor="mm")
    for i, (big, small) in enumerate((("中文", "Traditional Chinese"), ("English", "英文"))):
        x0 = 70 + i * 320
        on = i == sel
        box = [x0 * k, 130 * k, (x0 + 300) * k, 320 * k]
        d.rounded_rectangle(box, 22 * k, fill=(52, 44, 62) if on or i == hover else (38, 32, 46),
                            outline=YEL if on else (80, 74, 90), width=(5 if on else 2) * k)
        d.text(((x0 + 150) * k, 210 * k), big, font=f(56), fill=YEL if on else WHITE, anchor="mm")
        d.text(((x0 + 150) * k, 272 * k), small, font=f(22), fill=GRY, anchor="mm")
    d.text((W * k / 2, 376 * k), "← →  選擇 Select　　Enter  確定 Confirm", font=f(20), fill=GRY, anchor="mm")
    return img.resize((W, H), Image.LANCZOS).transpose(Image.FLIP_TOP_BOTTOM)


def _run(default):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from panda3d.core import CardMaker, Texture, WindowProperties, loadPrcFileData
    loadPrcFileData("", f"win-size {W} {H}\nwindow-title 痛扁偷卷室友\nsync-video true\naudio-library-name null")
    from direct.showbase.ShowBase import ShowBase
    font_path = None
    try:
        from game_data import FONT_CANDIDATES
        font_path = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
    except Exception:
        pass
    base = ShowBase()
    base.disableMouse()
    base.setBackgroundColor(BG[0] / 255, BG[1] / 255, BG[2] / 255, 1)
    tex = Texture()
    tex.setup2dTexture(W, H, Texture.T_unsigned_byte, Texture.F_rgba)
    cm = CardMaker("pick")
    cm.setFrame(-1, 1, -1, 1)
    base.render2d.attachNewNode(cm.generate()).setTexture(tex)
    st = {"sel": 1 if default == "en" else 0, "hover": -1, "drawn": None}

    def redraw():
        key = (st["sel"], st["hover"])
        if key != st["drawn"]:
            st["drawn"] = key
            tex.setRamImageAs(_draw(font_path, *key).tobytes(), "RGBA")

    def choose(i=None):
        if i is not None:
            st["sel"] = i
        print("LANG=" + ("zh", "en")[st["sel"]], flush=True)
        os._exit(0)

    def card_at():
        if not base.mouseWatcherNode.hasMouse():
            return -1
        m = base.mouseWatcherNode.getMouse()
        x, y = (m.x + 1) / 2 * W, (1 - m.y) / 2 * H
        for i in range(2):
            x0 = 70 + i * 320
            if x0 <= x <= x0 + 300 and 130 <= y <= 320:
                return i
        return -1

    def move(step):
        st["sel"] = (st["sel"] + step) % 2

    def tick(task):
        st["hover"] = card_at()
        if base.win.isClosed():
            os._exit(3)
        redraw()
        return task.cont

    def click():
        i = card_at()
        if i >= 0:
            choose(i)

    for key, fn in (("arrow_left", lambda: move(-1)), ("arrow_right", lambda: move(1)),
                    ("a", lambda: move(-1)), ("d", lambda: move(1)), ("enter", choose), ("space", choose),
                    ("1", lambda: choose(0)), ("2", lambda: choose(1)), ("mouse1", click),
                    ("escape", lambda: os._exit(3))):
        base.accept(key, fn)
    base.accept("window-event", lambda w: os._exit(3) if w.isClosed() else None)
    props = WindowProperties()
    props.setForeground(True)
    base.win.requestProperties(props)
    redraw()
    base.taskMgr.add(tick, "tick")
    base.run()


if __name__ == "__main__":
    _run(sys.argv[1] if len(sys.argv) > 1 else "zh")
