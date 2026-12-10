#!/bin/bash
# 打包成 Mac 版：在終端機執行  bash tools/build_mac.sh
# 做好之後是 dist/TouJuan.app，雙擊就能玩（Apple 晶片的 Mac）。別人第一次開要按右鍵 →「打開」。
set -e
cd "$(dirname "$0")/.."
python3 -m pip install -r requirements.txt pyinstaller
python3 -m PyInstaller --noconfirm --clean --onedir --windowed --name TouJuan \
  --paths game \
  --collect-all ursina \
  --collect-submodules panda3d --collect-data panda3d --collect-binaries panda3d \
  --exclude-module panda3d.rocket --exclude-module panda3d.awesomium \
  --add-data "game/photos:photos" --add-data "game/music:music" --add-data "game/sounds:sounds" \
  game/main.py
echo
echo "完成！遊戲在 dist/TouJuan.app"
