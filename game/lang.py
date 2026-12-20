"""語言（使用者 12/20：做英文版）。

設定裡選「語言：中文／English」，存在 ~/.tou_juan_settings.json 的 lang；重開遊戲後生效
（很多文字在程式一開始就排好了，中途換語言容易漏換，乾脆重開）。
也可以用 `python game/main.py --en` 或環境變數 TJ_LANG=en 直接開英文版。

寫法：L("中文", "English")。英文版回傳第二個，中文版回傳第一個。
場景裡的招牌（樓層標示、書區名、海報）照真實圖書館保留中文，不翻。"""
import json
import os
import sys
from pathlib import Path


def _pick():
    if "--en" in sys.argv:
        return "en"
    if "--zh" in sys.argv:
        return "zh"
    env = os.environ.get("TJ_LANG")
    if env in ("en", "zh"):
        return env
    try:
        return json.loads((Path.home() / ".tou_juan_settings.json").read_text()).get("lang", "zh")
    except Exception:
        return "zh"


LANG = _pick()
EN = LANG == "en"


def L(zh, en):
    return en if EN else zh


_OUTFIT = {"紅色": "red", "藍色": "blue", "綠色": "green", "黃色": "yellow", "白色": "white", "黑色": "black",
           "黑色棒球帽": "black cap", "紅色毛帽": "red beanie", "沒戴帽子": "no hat"}


def outfit_en(name):
    """室友穿著（crowd.JACKETS／HATS／BAGS 的中文 key）翻成英文。"""
    return _OUTFIT.get(name, name)


def tokens(s):
    """換行用的小段：英文單字（連同後面的空白）不拆開，中文一個字一段。"""
    out, i = [], 0
    while i < len(s):
        j = i + 1
        if s[i].isascii() and not s[i].isspace():
            while j < len(s) and s[j].isascii() and not s[j].isspace():
                j += 1
            while j < len(s) and s[j] == " ":
                j += 1
        out.append(s[i:j])
        i = j
    return out


_DIFF = {"簡單": "Easy", "普通": "Normal", "困難": "Hard"}


def diff_name(d):
    """難度的中文 key（存檔、排行榜用）→ 顯示用的名字。"""
    return _DIFF.get(d, d) if EN else d
