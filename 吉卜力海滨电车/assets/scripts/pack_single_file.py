"""
Packs Saltlight Line ("潮光号 · 07") into a TRUE single-file offline index.html:
  - Inlines offline Three.js r170 bundle (three + GLTFLoader + RoomEnvironment + OrbitControls)
  - Inlines src/style.css, src/audio.js, src/world.js, src/game.js
  - Base64-embeds all 7 Blender GLB models into window.__EMBEDDED_GLBS__ (loaded via GLTFLoader.parse)
  - Uses crisp inline SVG icons (zero broken emoji/glyphs on any OS)
  - Verifies combined asset budget < 20 MB (ZERO fetch(), ZERO CORS issues on file://!)
"""

import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # 吉卜力海滨电车/
SRC_DIR = ROOT / "src"
MODEL_DIR = ROOT / "assets" / "models"
OUT_HTML = ROOT / "index.html"
THREE_BUNDLE = Path("/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/040198d7-1d80-4868-af47-f357e460a792/scratch/three-bundle/three-bundle.js")

MODEL_NAMES = ["tram", "station", "lighthouse", "town_houses", "windmill", "sky_whale", "balloon"]


def svg(inner: str, cls: str = "ui-ico") -> str:
    return f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true">{inner}</svg>'


ICONS = {
    "album":   svg('<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="M21 16l-5-5-8 9"/>', "ui-ico sm"),
    "train":   svg('<rect x="5" y="4" width="14" height="13" rx="3"/><path d="M5 11h14M8 20l2-3M16 20l-2-3"/><circle cx="9" cy="14" r="1"/><circle cx="15" cy="14" r="1"/>'),
    "cam":     svg('<rect x="2" y="7" width="14" height="10" rx="2"/><path d="M16 10l6-3v10l-6-3z"/>'),
    "walk":    svg('<circle cx="12" cy="5" r="2"/><path d="M10 21l2-6 3 2 1 4M12 10l-3 5M12 10l3 2 2-1"/>'),
    "bell":    svg('<path d="M18 16v-4a6 6 0 1 0-12 0v4l-2 2h16zM10 21h4"/>'),
    "lantern": svg('<ellipse cx="12" cy="12" rx="5.5" ry="7"/><path d="M9 5h6M9 19h6M12 2v3M12 19v3"/>'),
    "chime":   svg('<path d="M5 6h14M8 6v10M12 6v12M16 6v8"/><circle cx="12" cy="20" r="1.2"/>'),
    "sun":     svg('<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>'),
    "rainbow": svg('<path d="M4 17a8 8 0 0 1 16 0"/><path d="M7.5 17a4.5 4.5 0 0 1 9 0"/><path d="M11 17a1 1 0 0 1 2 0"/>'),
    "photo":   svg('<path d="M4 8h4l2-2h4l2 2h4v10H4z"/><circle cx="12" cy="13" r="3.2"/>'),
    "audio":   svg('<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 6a8.5 8.5 0 0 1 0 12"/>'),
    "zen":     svg('<path d="M5 19c1-7 6-12 14-14-2 8-7 13-14 14z"/><path d="M5 19l8-8"/>'),
    "pause":   svg('<path d="M8 5v14M16 5v14"/>', "ui-ico sm"),
    "shutter": svg('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>', "ui-ico sm"),
}


def main():
    assert THREE_BUNDLE.exists(), f"Missing Three.js bundle: {THREE_BUNDLE}"
    three_js = THREE_BUNDLE.read_text(encoding="utf-8")
    css = (SRC_DIR / "style.css").read_text(encoding="utf-8")
    audio_js = (SRC_DIR / "audio.js").read_text(encoding="utf-8")
    world_js = (SRC_DIR / "world.js").read_text(encoding="utf-8")
    game_js = (SRC_DIR / "game.js").read_text(encoding="utf-8")

    embedded = {}
    raw_total = 0
    b64_total = 0
    print("=== Packing Blender GLB Assets ===")
    for name in MODEL_NAMES:
        p = MODEL_DIR / f"{name}.glb"
        raw = p.read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        embedded[name] = b64
        raw_total += len(raw)
        b64_total += len(b64)
        print(f"  {name:14s}: raw {len(raw)/1024:7.1f} KB  |  b64 {len(b64)/1024:7.1f} KB")

    glb_json = json.dumps(embedded, separators=(",", ":"))
    assert raw_total < 20 * 1024 * 1024, f"Raw GLBs exceed 20 MB! ({raw_total/1024/1024:.2f} MB)"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <meta name="description" content="潮光号 · Saltlight Line — 纯休闲吉卜力云海电车观景体验。离线单文件双击即开，Blender PBR 建模 + WebGL 光影 + 拍照模式 + 岛屿漫步。" />
  <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='8' fill='%231e5340'/><rect x='6' y='9' width='20' height='14' rx='3' fill='%23faf4e8'/><rect x='9' y='12' width='14' height='6' rx='1' fill='%231e5340'/><circle cx='11' cy='21' r='2' fill='%23d59e3c'/><circle cx='21' cy='21' r='2' fill='%23d59e3c'/></svg>" />
  <title>潮光号 · Saltlight Line — 云海电车观景漫游</title>
  <style>{css}</style>
</head>
<body>
  <div id="game-wrap">
    <canvas id="game-canvas" role="img" aria-label="潮光号吉卜力云海电车 3D 观景世界"></canvas>
    <div id="filter-overlay"></div>
  </div>

  <div id="loading-screen">
    <h1>潮 光 号 · 07</h1>
    <p id="loading-sub">Saltlight Line — 云海之上的慢旅</p>
    <div class="load-bar"><div id="load-bar-fill"></div></div>
    <p id="load-status" style="font-size:12px;opacity:.75;">正在准备 Blender 云海世界…</p>
  </div>

  <div id="hud-root">
    <div class="hud-top">
      <div class="hud-top-left">
        <div class="glass-pill place-badge">
          <span class="place-name" id="place-name">潮光镇</span>
          <span class="place-meta" id="place-meta">10:05 · 晴空暖风</span>
        </div>
        <button class="chip-btn" id="btn-shard" title="潮光碎片 · 解锁电车涂装">
          <span>✦</span><span id="shard-count">0/12</span>
        </button>
      </div>
      <div class="hud-top-right">
        <button class="chip-btn" id="btn-album" title="旅途相册">
          {ICONS["album"]}<span>相册 <strong id="album-count">0</strong></span>
        </button>
      </div>
    </div>

    <div id="whisper-box"></div>
    <div id="interact-prompt"></div>

    <!-- Time Control Popover -->
    <div id="time-panel" class="glass-pill">
      <button class="mini-btn time-preset" data-t="day">晨光</button>
      <button class="mini-btn time-preset" data-t="dusk">黄昏</button>
      <button class="mini-btn time-preset" data-t="night">夜晚</button>
      <input type="range" id="time-slider" min="0" max="1000" value="420" aria-label="昼夜时间" />
      <button class="mini-btn" id="time-mode-btn">流速 <span id="time-mode-lbl">1×</span></button>
    </div>

    <!-- Pentatonic Wind Chime Bar (simplified 宫商角徵羽) -->
    <div id="chime-panel" class="glass-pill">
      <button class="chime-key" data-idx="0"><span>1</span><span>宫</span></button>
      <button class="chime-key" data-idx="1"><span>2</span><span>商</span></button>
      <button class="chime-key" data-idx="2"><span>3</span><span>角</span></button>
      <button class="chime-key" data-idx="3"><span>4</span><span>徵</span></button>
      <button class="chime-key" data-idx="4"><span>5</span><span>羽</span></button>
    </div>

    <!-- Unlockable Tram Liveries Drawer -->
    <div id="livery-panel">
      <h3>电车涂装 · 潮光碎片</h3>
      <p>沿途可随缘收集 12 枚碎片，不影响任何游玩。</p>
      <div id="livery-list"></div>
    </div>

    <!-- Bottom Minimal Tactile Dock (unified inline SVG icons) -->
    <div class="hud-bottom glass-pill">
      <button class="dock-btn active" id="btn-cruise" title="自动巡航 (A) · W/S 调速"><span class="ico">{ICONS["train"]}</span><span>巡航</span></button>
      <button class="dock-btn" id="btn-cam" title="切换视角 (Space)"><span class="ico">{ICONS["cam"]}</span><span id="cam-label">跟拍观景</span></button>
      <button class="dock-btn" id="btn-foot" title="下车漫步 / 登车 (F)"><span class="ico">{ICONS["walk"]}</span><span>漫步</span></button>
      <span class="dock-sep"></span>
      <button class="dock-btn" id="btn-bell" title="摇铃 / 互动 (E)"><span class="ico">{ICONS["bell"]}</span><span>摇铃</span></button>
      <button class="dock-btn" id="btn-lantern" title="放飞心愿天灯 (L)"><span class="ico">{ICONS["lantern"]}</span><span>天灯</span></button>
      <button class="dock-btn" id="btn-chime" title="演奏五声风铃 (1-5)"><span class="ico">{ICONS["chime"]}</span><span>风铃</span></button>
      <span class="dock-sep"></span>
      <button class="dock-btn" id="btn-time" title="昼夜时间控制 (T)"><span class="ico">{ICONS["sun"]}</span><span>昼夜</span></button>
      <button class="dock-btn" id="btn-weather" title="切换天气与双彩虹 (V)"><span class="ico">{ICONS["rainbow"]}</span><span>天气</span></button>
      <button class="dock-btn" id="btn-photo" title="拍照模式 (C)"><span class="ico">{ICONS["photo"]}</span><span>拍照</span></button>
      <span class="dock-sep"></span>
      <button class="dock-btn" id="btn-mute" title="开关环境音"><span class="ico">{ICONS["audio"]}</span><span id="mute-lbl">音效</span></button>
      <button class="dock-btn" id="btn-zen" title="隐藏界面纯享风景 (H)"><span class="ico">{ICONS["zen"]}</span><span>沉浸</span></button>
    </div>

    <div id="album-panel">
      <h3><span>旅途明信片相册</span><button class="mini-btn" onclick="document.getElementById('album-panel').classList.remove('open')">收起</button></h3>
      <div id="album-list"></div>
    </div>
  </div>

  <!-- Photo Mode Overlay (C) -->
  <div id="photo-overlay">
    <div class="photo-grid">
      <div class="corner tl"></div><div class="corner tr"></div>
      <div class="corner bl"></div><div class="corner br"></div>
    </div>
    <div class="photo-top-label">取景模式 · WASD 自由移动 · 滚轮变焦 · ESC 退出</div>
    <div class="photo-bar">
      <button class="filter-btn active" data-filter="natural">原片</button>
      <button class="filter-btn" data-filter="film">复古胶片</button>
      <button class="filter-btn" data-filter="watercolor">吉卜力水彩</button>
      <button class="filter-btn" data-filter="night">静谧夜景</button>
      <label>焦距 <input type="range" id="photo-fov" min="24" max="78" value="44" /></label>
      <label>倾斜 <input type="range" id="photo-tilt" min="-15" max="15" value="0" /></label>
      <button class="filter-btn" id="photo-pause">{ICONS["pause"]}<span>定格</span></button>
      <button class="shutter-btn" id="photo-shutter">{ICONS["shutter"]}<span>存图 PNG</span></button>
      <button class="filter-btn" id="photo-exit">退出</button>
    </div>
  </div>

  <div id="shutter-flash"></div>
  <button id="zen-hint">按 H 显示界面</button>

  <script>{three_js}</script>
  <script>window.__EMBEDDED_GLBS__ = {glb_json};</script>
  <script>{audio_js}</script>
  <script>{world_js}</script>
  <script>{game_js}</script>
</body>
</html>
"""
    OUT_HTML.write_text(html, encoding="utf-8")
    total_mb = OUT_HTML.stat().st_size / (1024 * 1024)
    print(f"Raw GLBs total : {raw_total/1024/1024:.2f} MB")
    print(f"Base64 GLBs    : {b64_total/1024/1024:.2f} MB")
    print(f"Single HTML out: {OUT_HTML} ({total_mb:.2f} MB)")
    assert total_mb < 20.0, f"Single HTML exceeds 20 MB budget: {total_mb:.2f} MB"
    print("OK — TRUE SINGLE-FILE OFFLINE HTML PACKED WELL UNDER 20 MB!")


if __name__ == "__main__":
    main()
