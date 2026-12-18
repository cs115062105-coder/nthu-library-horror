# 痛扁偷卷室友

清大程設 Final Project（第 17 組）：第一人稱 3D 搞笑潛行遊戲，舞台是清大總圖（旺宏館）1F–6F。
「說好一起擺爛，結果你偷卷？」

![標題畫面](docs/screenshots/title.jpg)

- **單人故事模式**：照室友留下的線索一層層往上找，躲開館員，在 4F 抓到他、痛扁他；之後換你偷偷上 5F、6F 讀書。
- **多人躲貓貓**（2–4 台電腦，Demo 主打）：偷卷室友混在穿得一模一樣的路人裡翻考古題，抓人的（鬼）要從人群裡認出真人。
- 全部用 Python（Ursina／Panda3D）寫成：地圖照官方樓層平面圖、人物和家具都是程式生成，貼圖用實地拍的照片。

## 快速開始

```
pip install -r requirements.txt
python3 game/main.py          # Windows：py game\main.py
```

需要 Python 3.10 以上，Windows、macOS 都可以（會自動找系統的中文字型）。

## Demo 當天（兩台電腦 1v1 躲貓貓）

1. 兩台都先更新、檢查：
   ```
   git pull
   python3 tools/check_demo.py
   ```
   全部 OK 才開遊戲。印出來的「遊戲版本」兩台要一樣。
2. 測兩台連得到（防火牆、同一個網路）：A 台 `python3 tools/check_demo.py --listen`，B 台 `python3 tools/check_demo.py --peer <A 台的 IP>`。
3. 兩台都用 Demo 模式開：
   ```
   python3 game/main.py --demo
   ```
   會跳過標題，直接停在「躲貓貓：開房間或加入」。一台按「開房間」，另一台在右邊的房間列表按加入。
4. 一局結束後，結算畫面 20 秒沒人按會自動「同一邊再來」，回選角大廳，下一組同學直接選角開玩，不用重連。
5. 出狀況時：遊戲出錯不會閃退，錯誤會記在遊戲資料夾的 `crash_log.txt`。卡住超過 6 秒會寫 `freeze_log.txt`。按 ` 鍵看 FPS、網路延遲和版本。

![開房間](docs/screenshots/room.jpg)

## 操作

| 按鍵 | 作用 |
|---|---|
| WASD／滑鼠 | 移動、看 |
| Shift | 跑（躲貓貓裡會有腳步聲，對方聽得到） |
| Ctrl | 躡手躡腳 |
| E | 互動：翻書櫃、坐下／站起、抓人、搭電梯 |
| 1、2 | 用道具 |
| Q | 角色技能 |
| M | 小地圖（小 → 大 → 關） |
| Tab（按住） | 事件紀錄 |
| V | 第三人稱 |
| Esc | 暫停選單 |
| ` 或 F3 | FPS、網路延遲、版本 |

躲貓貓開局時畫面會先跳任務卡，開局 60 秒內畫面下方也會常駐按鍵說明。

## 躲貓貓怎麼玩

![遊戲畫面](docs/screenshots/hud.jpg)

**偷卷室友**：開局坐在 2F–6F 某一層，每層都有幾個同學跟你穿得一模一樣。
找畫面上有「！」的書櫃按 E 翻，答對上面的題目（普物、清大、離散、謎語、微積分、程設）就拿到考古題。
拿齊後從出口（綠色光柱）溜出去就贏；用走的才像路人。

**抓人的（鬼）**：從 1F 進來，前 10 秒閉眼。聽腳步聲、看「有人在 XF 翻到考古題」的通報，
找出動作怪怪的那個人，靠近按 E 抓。抓錯 2 次就輸。抓人由被抓那台用自己真正的位置判定，影分身換位後不會誤判。

**角色**（選角大廳走到角色前按 E 看介紹）：

| 抓人的 | 室友 |
|---|---|
| 學長：探查室友在哪層 | 變裝達人：當場換成附近路人的衣服 |
| 體保生：跑最快、耳朵最靈 | 騙子學弟：被探查時報假樓層 |
| 糾察隊長：封鎖這層的樓梯電梯 | 書呆子：翻書最快、最像路人 |
| 埋伏者：藏感應器 | 社恐：短暫隱身 |
| | 影分身：跟路人換位、放出分身 |
| | 工讀生：運書電梯直接換樓層 |

多人時可以 1 鬼對 2／3 室友或 2 對 2，考古題全隊共用，被抓的人改當觀戰。另有「巡館」模式（抓人的 vs 館員）。
數值（冷卻、人數、時間）都在 `game/vs_common.py` 開頭。

![結算](docs/screenshots/result.jpg)

## 程式結構

| 檔案 | 內容 |
|---|---|
| `game/main.py` | 啟動、`Game` 主體、暫停選單 |
| `game/g_*.py`、`game/game_data.py` | 單人模式：設定、大廳背景、卡關提示、劇情、互動、文字資料 |
| `game/versus.py` | 多人模式主流程（開局、主迴圈、收尾） |
| `game/vs_*.py` | 多人模式各部分：常數、電梯陷阱、考古題、路人、走位、抓人、技能、道具、連線同步、畫面 |
| `game/duo_panel.py`、`game/net.py` | 開房間／加入、區網連線（TCP 50517、找房間 UDP 50518）、延遲量測、版本檢查 |
| `game/pickroom.py` | 3D 選角大廳 |
| `game/world.py`、`game/nav.py` | 格子地圖 → 3D 場景、尋路 |
| `game/body.py`、`game/npc.py`、`game/crowd.py` | 程式生成的人物、館員、路人 |
| `game/menu.py`、`game/hud.py` | 選單和遊戲介面（用 PIL 畫） |
| `game/shading.py`、`game/textures.py` | 光影 shader、材質 |
| `game/sfx.py`、`game/sounds/` | 音效（CC0，來源見 `game/sounds/CREDITS.txt`） |
| `game/crashguard.py` | 出錯不閃退、寫 `crash_log.txt` |

## 測試

```
python3 tools/test_net.py                  # 連線單元測試（延遲、版本不符）
python3 tools/smoke_test.py single         # 單人：開局 → 1F–6F → 破關 → 回主選單
python3 tools/smoke_test.py duo            # 兩個視窗自己連自己：選角 → 技能 → 抓人判定 → 逃出 → Demo 自動再來
python3 tools/smoke_test.py multi          # 四個視窗：1 鬼對 3 室友
```

最後印「全部通過」才算過。Linux 沒螢幕時會自動用 xvfb。

## 打包成一鍵開啟的版本

- Windows：雙擊 `tools\build_windows.bat`，做好是 `dist\TouJuan\TouJuan.exe`（整個資料夾壓成 zip 給別人）。
- Mac：`bash tools/build_mac.sh`，做好是 `dist/TouJuan.app`（別人第一次開要右鍵 →「打開」）。
