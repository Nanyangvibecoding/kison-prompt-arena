/* =====================================================================
   Saltlight Line · 潮光号 — Main Engine, Cozy Gameplay & Photo Mode
   Zero pressure, zero timers, zero failure. Double-click offline HTML.
   ===================================================================== */
(function () {
  'use strict';

  const UP = new THREE.Vector3(0, 1, 0);
  const MODEL_NAMES = ['tram', 'station', 'lighthouse', 'town_houses', 'windmill', 'sky_whale', 'balloon'];
  const CAM_LABELS = ['跟拍观景', '车内靠窗', '司机视角', '无人机航拍', '电影机位'];
  const WEATHER_KEYS = ['clear', 'mist', 'rainbow'];
  const WEATHER_LABELS = { clear: '晴空暖风', mist: '云海薄雾', rainbow: '太阳雨 · 双虹' };
  const TIME_MODES = [{ label: '1×', mult: 1 }, { label: '12×', mult: 12 }, { label: '暂停', mult: 0 }];

  const LIVERIES = [
    { id: 'pine',     name: '松绿 · 潮光', need: 0,  enamel: 0xffffff, terra: 0xffffff, cream: 0xffffff, swatch: '#21523f' },
    { id: 'sunset',   name: '夕霞 · 琥珀', need: 4,  enamel: 0xd98a5f, terra: 0xf4c878, cream: 0xfff0da, swatch: '#c45e38' },
    { id: 'cerulean', name: '云鲸 · 晴蓝', need: 8,  enamel: 0x62a8d4, terra: 0x9de0e8, cream: 0xf0f6ff, swatch: '#2c6894' },
    { id: 'sakura',   name: '花信 · 樱白', need: 12, enamel: 0xe6a8b8, terra: 0xf5d6a6, cream: 0xfff7f4, swatch: '#c97b8e' },
  ];

  const PASSENGER_STORIES = {
    day: [
      { coat: 0xc96c4c, hat: 0xf2e3c2, text: '“第一次坐潮光号去瀑谷岛，妈妈说穿过水雾时能许愿。”' },
      { coat: 0x3b6e87, hat: 0xe8d094, text: '“早安，面包房刚出炉的盐面包还热着呢。”' },
    ],
    dusk: [
      { coat: 0x7a5c8a, hat: 0xdec89c, text: '“黄昏的海面像融化的蜜糖，云鲸最喜欢这时候浮上来。”' },
      { coat: 0x567f68, hat: null,     text: '“老伴以前是灯塔守夜人，我每年这时候都会乘末班车去看它。”' },
    ],
    night: [
      { coat: 0x364f78, hat: 0xe7c688, text: '“萤火虫又跟着车厢飘啦，按 L 放一盏心愿天灯吧。”' },
      { coat: 0x8f4e52, hat: null,     text: '“夜里的灯塔光束扫过云海，像在给我们打招呼。”' },
    ],
  };

  function b64ToBuffer(b64) {
    const bin = atob(b64);
    const len = bin.length;
    const out = new Uint8Array(len);
    for (let i = 0; i < len; i++) out[i] = bin.charCodeAt(i);
    return out.buffer;
  }

  function formatClock(t) {
    const hrs = Math.floor(t * 24) % 24;
    const mins = Math.floor((t * 24 * 60) % 60);
    return `${String(hrs).padStart(2, '0')}:${String(mins).padStart(2, '0')}`;
  }

  // Build crisp Ghibli sky-gradient PMREM environment texture (replaces white-box RoomEnvironment!)
  function makeSkyPMREM(pmrem, topHex, horHex, groundHex) {
    const envScene = new THREE.Scene();
    const skyGeo = new THREE.SphereGeometry(12, 16, 12);
    const skyMat = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      uniforms: {
        uTop: { value: new THREE.Color(topHex) },
        uHor: { value: new THREE.Color(horHex) },
        uGnd: { value: new THREE.Color(groundHex) },
      },
      vertexShader: 'varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: 'uniform vec3 uTop,uHor,uGnd; varying vec3 vD; void main(){ float h=vD.y; vec3 c = h>=0.0 ? mix(uHor,uTop,smoothstep(0.0,0.7,h)) : mix(uHor,uGnd,smoothstep(0.0,-0.5,h)); gl_FragColor=vec4(c,1.0); }'
    });
    envScene.add(new THREE.Mesh(skyGeo, skyMat));
    return pmrem.fromScene(envScene, 0.04).texture;
  }

  function startApp() {
    const canvas = document.getElementById('game-canvas');
    const loadBar = document.getElementById('load-bar-fill');
    const loadStatus = document.getElementById('load-status');
    const loadingScreen = document.getElementById('loading-screen');

    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance', preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.04;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0xcde8f5, 0.0020);

    const camera = new THREE.PerspectiveCamera(44, window.innerWidth / window.innerHeight, 0.12, 1400);
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envDayTex = makeSkyPMREM(pmrem, 0x2478cc, 0xd8eff8, 0x6e604a);
    const envDuskTex = makeSkyPMREM(pmrem, 0x26265c, 0xf09b64, 0x462d26);
    scene.environment = envDayTex;
    scene.environmentIntensity = 0.42;

    const hemi = new THREE.HemisphereLight(0x9ed4f5, 0x7d654a, 0.78);
    const sun = new THREE.DirectionalLight(0xfff3d4, 2.35);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1536, 1536);
    sun.shadow.camera.near = 2; sun.shadow.camera.far = 110;
    sun.shadow.camera.left = -32; sun.shadow.camera.right = 32;
    sun.shadow.camera.top = 26; sun.shadow.camera.bottom = -18;
    sun.shadow.bias = -0.0005;
    sun.shadow.normalBias = 0.035;
    const fill = new THREE.DirectionalLight(0x7bbce8, 0.38);
    fill.position.set(-14, 12, 16);
    scene.add(hemi, sun, sun.target, fill);

    const audio = new window.SaltlightAudio();

    // State
    const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const state = {
      loadedModels: 0,
      u: 0.0,
      speed: 5.4,
      targetSpeed: 5.4,
      autoCruise: true,
      timeOfDay: 0.44,
      timeModeIdx: 0,
      weatherIdx: 0,
      weatherMix: { mist: 0, rain: 0, rainbow: 0 },
      camMode: 0,
      orbitYaw: 0.62,
      orbitPitch: 0.24,
      orbitDist: 16.5,
      interiorYaw: 0.14,
      interiorPitch: -0.04,
      freeCamActive: false,
      photoMode: false,
      photoPaused: false,
      photoFilter: 'natural',
      photoFov: 44,
      photoTilt: 0,
      photoPos: new THREE.Vector3(),
      photoYaw: 0,
      photoPitch: 0,
      onFoot: false,
      walkerPos: new THREE.Vector3(),
      walkerYaw: 0,
      walkerGroundY: 5.55,
      doorOpen: 0,
      stationPause: 0,
      lastIslandId: '',
      lastPeriod: '',
      shardsCollected: 0,
      liveryId: 'pine',
      lanternsLaunched: 0,
      bellsRung: 0,
      catPets: 0,
      chimesPlayed: 0,
      interactionsDone: {},
      photosTaken: 0,
      hudHidden: false,
      isDragging: false,
      lastPtrX: 0,
      lastPtrY: 0,
      keys: {},
      fixedCamSpot: null,
      fixedCamForU: -1,
    };

    const album = [];
    const loaded = {};
    let world = null;
    let tramRoot = null, bodyPivot = null, wheelNodes = [], doorL = null, doorR = null;
    let tramBaseMats = { enamel: [], terra: [], cream: [] };
    let tramEmissiveMats = [];
    let cabinLightF = null, cabinLightM = null, spillL = null, spillR = null, headPoint = null, headBeamMat = null;
    let cabinPassenger = null;
    let cabinPassengerMat = null;
    let walkerMesh = null;
    let lastFrameTime = performance.now();
    let elapsed = 0;
    let rafId = null;
    let avgJsStepMs = 1.0;
    let avgLogicMs = 0.5;
    let loopPaused = false;

    const el = (id) => document.getElementById(id);
    const whisperBox = el('whisper-box');
    const interactPrompt = el('interact-prompt');
    let whisperTimer = 0;

    function showWhisper(text, secs = 5.2) {
      if (!whisperBox) return;
      whisperBox.textContent = text;
      whisperBox.classList.add('show');
      whisperTimer = secs;
    }

    function closeAllPopovers(exceptId = null) {
      ['time-panel', 'chime-panel', 'livery-panel', 'album-panel'].forEach(id => {
        if (id !== exceptId) {
          const n = el(id);
          if (n) n.classList.remove('open');
        }
      });
    }

    function updateHudText() {
      if (!world) return;
      const curIsl = world.ISLANDS.reduce((best, isl) => {
        let d = Math.abs(state.u - isl.u); d = Math.min(d, 1 - d);
        return d < best.d ? { isl, d } : best;
      }, { isl: world.ISLANDS[0], d: 9 }).isl;
      el('place-name').textContent = curIsl.name;
      const modeTag = state.timeModeIdx === 0 ? '' : ` · ${TIME_MODES[state.timeModeIdx].label}`;
      el('place-meta').textContent = `${formatClock(state.timeOfDay)}${modeTag} · ${WEATHER_LABELS[WEATHER_KEYS[state.weatherIdx]]}`;
      el('shard-count').textContent = `${state.shardsCollected}/12`;
      el('btn-cruise').classList.toggle('active', state.autoCruise && !state.onFoot);
      el('cam-label').textContent = state.onFoot ? '漫步岛屿' : CAM_LABELS[state.camMode];
      el('time-mode-lbl').textContent = TIME_MODES[state.timeModeIdx].label;
      el('time-slider').value = String(Math.round(state.timeOfDay * 1000));
      el('btn-weather').classList.toggle('active', state.weatherIdx !== 0);
      el('btn-foot').classList.toggle('active', state.onFoot);
      el('btn-photo').classList.toggle('active', state.photoMode);
      el('album-count').textContent = String(album.length);
      document.body.classList.toggle('driver-view', !state.onFoot && !state.photoMode && state.camMode === 2);
      document.body.classList.toggle('photo-open', state.photoMode);
    }

    function renderLiveryMenu() {
      const box = el('livery-list');
      if (!box) return;
      box.innerHTML = '';
      LIVERIES.forEach(lv => {
        const unlocked = state.shardsCollected >= lv.need;
        const item = document.createElement('button');
        item.className = 'livery-item' + (unlocked ? '' : ' locked') + (state.liveryId === lv.id ? ' selected' : '');
        item.innerHTML = `<span class="swatch" style="background:${lv.swatch}"></span><span>${lv.name}</span><span style="margin-left:auto;font-size:11px;opacity:.75">${unlocked ? (state.liveryId === lv.id ? '使用中' : '切换') : `✦${lv.need}`}</span>`;
        if (unlocked) {
          item.addEventListener('click', () => { setLivery(lv.id); renderLiveryMenu(); });
        }
        box.appendChild(item);
      });
    }

    function setLivery(id) {
      const lv = LIVERIES.find(l => l.id === id) || LIVERIES[0];
      state.liveryId = lv.id;
      tramBaseMats.enamel.forEach(m => m.color.setHex(lv.enamel));
      tramBaseMats.terra.forEach(m => m.color.setHex(lv.terra));
      tramBaseMats.cream.forEach(m => m.color.setHex(lv.cream));
      showWhisper(`已换上涂装「${lv.name}」`, 3.2);
      renderLiveryMenu();
    }

    function updatePassengerForTime() {
      const period = (state.timeOfDay > 0.28 && state.timeOfDay < 0.66) ? 'day'
                   : (state.timeOfDay >= 0.66 && state.timeOfDay <= 0.80) ? 'dusk' : 'night';
      if (period === state.lastPeriod) return;
      state.lastPeriod = period;
      const list = PASSENGER_STORIES[period];
      const pick = list[Math.floor(Math.random() * list.length)];
      if (cabinPassengerMat) cabinPassengerMat.color.setHex(pick.coat);
      if (elapsed > 2.5) showWhisper(pick.text, 6.2);
    }

    function buildTramInstance() {
      tramRoot = loaded.tram;
      wheelNodes = [];
      tramEmissiveMats = [];
      tramRoot.traverse(o => {
        if (o.name.includes('Wheel_L') || o.name.includes('Wheel_R')) {
          if (o.children.length > 0 && !o.name.endsWith('_Rim') && !o.name.endsWith('_Dish')) {
            wheelNodes.push(o);
          }
        }
        if (o.name === 'Door_Left') doorL = o;
        if (o.name === 'Door_Right') doorR = o;
        if (o.name === 'BodyPivot') bodyPivot = o;
        if (o.isMesh) {
          const mat = o.material;
          const isGlass = mat && (mat.name.includes('Glass') && !mat.name.includes('Clerestory'));
          o.castShadow = !isGlass;
          o.receiveShadow = true;
          if (o.geometry.attributes.color && !isGlass && !mat.name.includes('Glow') && !mat.name.includes('Signboard') && !mat.name.includes('Number') && !mat.name.includes('Gauge')) {
            mat.vertexColors = true;
          }
          if (mat) {
            if (isGlass) {
              mat.transparent = true; mat.opacity = 0.22; mat.depthWrite = false;
              mat.roughness = 0.06; mat.metalness = 0.16; mat.envMapIntensity = 1.35;
            }
            if (mat.name.includes('EnamelGreen')) tramBaseMats.enamel.push(mat);
            if (mat.name.includes('RoofTerracotta')) tramBaseMats.terra.push(mat);
            if (mat.name.includes('CreamWood')) tramBaseMats.cream.push(mat);
            if (mat.name.includes('WarmLamp') || mat.name.includes('Headlight') || mat.name.includes('Clerestory') || mat.name.includes('Signboard') || mat.name.includes('TailRed')) {
              tramEmissiveMats.push(mat);
            }
            if (mat.map) mat.map.anisotropy = 4;
            if (mat.normalMap) mat.normalMap.anisotropy = 4;
          }
        }
      });

      const anchor = bodyPivot || tramRoot;
      // Calibrated warm amber cabin lights (decay 2, zero blown-out white glare!)
      cabinLightF = new THREE.PointLight(0xffbe6b, 1.0, 7.5, 2.0); cabinLightF.position.set(0, 2.68, -1.6);
      cabinLightM = new THREE.PointLight(0xffc070, 1.1, 7.5, 2.0); cabinLightM.position.set(0, 2.68, 0.8);
      // Warm amber window spill lights flanking exterior (cast cozy golden pools onto wet stone/decks!)
      spillL = new THREE.PointLight(0xffb858, 0.0, 8.5, 2.0); spillL.position.set(-1.95, 1.85, 0.0);
      spillR = new THREE.PointLight(0xffb858, 0.0, 8.5, 2.0); spillR.position.set(1.95, 1.85, 0.0);
      headPoint = new THREE.PointLight(0xffd98a, 0.0, 15.0, 1.8); headPoint.position.set(0, 1.48, -5.2);

      // Soft Fresnel volumetric headlight beam!
      const beamG = new THREE.ConeGeometry(2.8, 17.5, 20, 1, true);
      beamG.translate(0, -8.75, 0);
      beamG.rotateX(Math.PI / 2);
      headBeamMat = window.SaltlightWorld.makeVolumetricBeamMat(0xffd98a, 0.0, 2.3);
      const beam = new THREE.Mesh(beamG, headBeamMat);
      beam.position.set(0, 1.46, -4.45);

      // Seated charming passenger on left bench (no peg-doll hover/clip!)
      cabinPassenger = window.SaltlightWorld.createPerson(0xc96c4c, 0xf2e3c2, 0.88, true);
      cabinPassenger.position.set(-0.72, 1.00, -0.45);
      cabinPassenger.rotation.y = Math.PI * 0.5;
      cabinPassengerMat = cabinPassenger.userData.coatMat;

      anchor.add(cabinLightF, cabinLightM, spillL, spillR, headPoint, beam, cabinPassenger);
      scene.add(tramRoot);

      // Walking traveler figure (kept hidden in first-person stroll so hat never clips camera!)
      walkerMesh = window.SaltlightWorld.createPerson(0x285c48, 0xf0d694, 0.96, false);
      walkerMesh.visible = false;
      scene.add(walkerMesh);
    }

    function updateTramPose(dt, t) {
      if (!tramRoot || !world) return null;
      const f = world.sampleFrame(state.u);
      tramRoot.position.copy(f.pos);
      const m = new THREE.Matrix4().makeBasis(f.right, f.up, f.tan.clone().negate());
      tramRoot.quaternion.setFromRotationMatrix(m);

      if (bodyPivot && !reducedMotion) {
        const swayAmp = Math.min(1, Math.abs(state.speed) / 6.0);
        bodyPivot.rotation.z = Math.sin(t * 2.2) * 0.011 * swayAmp;
        bodyPivot.rotation.x = Math.cos(t * 1.6) * 0.005 * swayAmp;
        bodyPivot.position.y = Math.sin(t * 3.1) * 0.012 * swayAmp;
      }

      // Spin wheelsets around their TRUE axle origins!
      const dRot = (state.speed * dt) / 0.36;
      wheelNodes.forEach(w => { w.rotation.x -= dRot; });

      // Smooth sliding double doors at stations
      const doorTarget = (state.stationPause > 0 || state.onFoot) ? 1.0 : 0.0;
      state.doorOpen += (doorTarget - state.doorOpen) * Math.min(1, dt * 4.5);
      if (doorL) doorL.position.z = 0.415 + state.doorOpen * 0.58;
      if (doorR) doorR.position.z = -0.415 - state.doorOpen * 0.58;

      // Sync world matrix immediately so interior/driver camera never lags 1 frame behind!
      tramRoot.updateMatrixWorld(true);
      return f;
    }

    // ---------------------------------------------------------------
    // Cozy Gameplay Actions
    // ---------------------------------------------------------------
    function triggerBell() {
      audio.playBrassBell();
      state.bellsRung++;
      if (world && tramRoot) {
        world.triggerBellRipple(tramRoot.position);
        const nearW = world.whales[0];
        if (nearW && nearW.obj.position.distanceTo(tramRoot.position) < 95) {
          setTimeout(() => audio.playWhaleSong(), 350);
          showWhisper('叮——远处的云鲸听见了铜铃，轻轻唱着歌浮近了轨道。', 4.8);
        } else {
          showWhisper('清脆的铜铃声顺着海风飘向云海，站台上的旅人挥了挥手。', 3.6);
        }
      }
    }

    function launchLantern() {
      if (!world || !tramRoot) return;
      audio.playLanternWhoosh();
      const base = state.onFoot ? state.walkerPos : tramRoot.position;
      world.launchSkyLantern(base);
      state.lanternsLaunched++;
      showWhisper('一盏温暖的心愿天灯缓缓升起，飘进了星海与晚霞里。', 3.8);
    }

    function petCabinCat() {
      audio.playPurr();
      state.catPets++;
      showWhisper('车厢窗边的三花猫发出了满足的呼噜声，耳朵轻轻抖了抖。', 3.5);
    }

    function playChime(idx) {
      audio.playChime(idx, 0.25);
      state.chimesPlayed++;
      const btn = document.querySelector(`.chime-key[data-idx="${idx}"]`);
      if (btn) { btn.classList.add('ring'); setTimeout(() => btn.classList.remove('ring'), 220); }
    }

    function findNearestStation() {
      let best = world.stationDoorsInfo[0], bestD = 999;
      world.stationDoorsInfo.forEach(s => {
        let d = Math.abs(state.u - s.u); d = Math.min(d, 1 - d);
        if (d < bestD) { bestD = d; best = s; }
      });
      return best;
    }

    function disembark(forceStationId = null) {
      if (!world || state.photoMode) return;
      closeAllPopovers();
      const st = forceStationId
        ? world.stationDoorsInfo.find(s => s.islandId === forceStationId) || findNearestStation()
        : findNearestStation();
      state.u = st.u;
      state.speed = 0; state.targetSpeed = 0;
      state.onFoot = true;
      const isl = world.ISLANDS.find(i => i.id === st.islandId);
      state.walkerGroundY = isl ? isl.yGround : 5.55;
      state.walkerPos.copy(st.pos).addScaledVector(st.right, 2.2).add(new THREE.Vector3(0, 0.72, 0));
      state.walkerYaw = Math.atan2(st.right.x, st.right.z);
      state.interiorPitch = -0.04;
      if (walkerMesh) { walkerMesh.position.copy(state.walkerPos); walkerMesh.visible = false; }
      showWhisper(`已抵达「${isl ? isl.name : '站台'}」站台 · WASD 漫步 · E 互动 · F 登车`, 5.0);
      updateHudText();
    }

    function boardTram() {
      state.onFoot = false;
      if (walkerMesh) walkerMesh.visible = false;
      state.targetSpeed = state.autoCruise ? 5.4 : 0;
      showWhisper('回到潮光号车厢，准备再次出发。', 3.0);
      updateHudText();
    }

    function getNearestInteractable() {
      if (!world || !state.onFoot) return null;
      let best = null, bestD = 999;
      world.interactables.forEach(it => {
        const d = state.walkerPos.distanceTo(it.pos);
        if (d <= it.radius && d < bestD) { bestD = d; best = it; }
      });
      return best;
    }

    function doInteract() {
      if (!state.onFoot) {
        if (state.camMode === 1) petCabinCat();
        else triggerBell();
        return;
      }
      const it = getNearestInteractable();
      if (!it) { triggerBell(); return; }
      it.doneCount++;
      state.interactionsDone[it.id] = (state.interactionsDone[it.id] || 0) + 1;
      if (it.id === 'cat') {
        audio.playPurr();
        state.catPets++;
        showWhisper('橘猫眯起眼睛蹭了蹭你的手心，发出呼噜呼噜的声音。', 4.0);
      } else if (it.id === 'harborBell') {
        audio.playHarborBell();
        world.triggerBellRipple(it.pos);
        setTimeout(() => audio.playWhaleSong(), 450);
        showWhisper('厚重的铜钟声荡过云海，灯塔下的云鲸轻轻喷出了彩虹水雾。', 4.8);
      } else if (it.id === 'riverLantern') {
        audio.playLanternWhoosh();
        world.releaseRiverLantern();
        showWhisper('一盏莲花河灯顺着碧蓝溪水，慢慢漂向瀑布外的云海。', 4.5);
      } else if (it.id === 'painter') {
        audio.playChime(3, 0.25);
        if (it.onUse) it.onUse();
        showWhisper('“谢谢你的晴海蓝！看，画布上的黄昏海面亮起来了。”', 4.8);
      }
    }

    // ---------------------------------------------------------------
    // Photo Mode (C) — Free framing + 4 Live Filters + DPR Postcard Export
    // ---------------------------------------------------------------
    function applyFilterClass(f) {
      state.photoFilter = f;
      canvas.classList.remove('filter-film', 'filter-watercolor', 'filter-night');
      const fo = el('filter-overlay');
      fo.className = '';
      if (f !== 'natural') {
        canvas.classList.add('filter-' + f);
        fo.classList.add(f);
      }
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.toggle('active', b.dataset.filter === f));
    }

    function enterPhotoMode() {
      if (state.photoMode) return;
      closeAllPopovers();
      state.photoMode = true;
      state.photoPos.copy(camera.position);
      const dir = new THREE.Vector3(); camera.getWorldDirection(dir);
      state.photoYaw = Math.atan2(dir.x, dir.z);
      state.photoPitch = Math.asin(THREE.MathUtils.clamp(dir.y, -0.95, 0.95));
      state.photoFov = camera.fov;
      state.photoTilt = 0;
      el('photo-fov').value = String(Math.round(camera.fov));
      el('photo-tilt').value = '0';
      el('photo-overlay').classList.add('open');
      el('hud-root').classList.add('zen');
      updateHudText();
    }

    function exitPhotoMode() {
      if (!state.photoMode) return;
      state.photoMode = false;
      state.photoPaused = false;
      el('photo-pause').innerHTML = el('photo-pause').innerHTML.replace('继续', '定格');
      applyFilterClass('natural');
      el('photo-overlay').classList.remove('open');
      if (!state.hudHidden) el('hud-root').classList.remove('zen');
      updateHudText();
    }

    function snapPhoto() {
      audio.playShutter();
      const fl = el('shutter-flash');
      fl.classList.add('flash');
      setTimeout(() => fl.classList.remove('flash'), 90);

      renderer.render(scene, camera);
      const out = document.createElement('canvas');
      out.width = canvas.width; out.height = canvas.height;
      const dpr = Math.max(1, out.width / Math.max(1, canvas.clientWidth || out.width));
      const octx = out.getContext('2d');
      octx.filter =
        state.photoFilter === 'film' ? 'sepia(0.24) contrast(1.08) saturate(1.12) brightness(0.98)' :
        state.photoFilter === 'watercolor' ? 'saturate(1.32) contrast(0.94) brightness(1.08)' :
        state.photoFilter === 'night' ? 'contrast(1.12) saturate(1.18) brightness(0.96) hue-rotate(-8deg)' : 'none';
      octx.drawImage(canvas, 0, 0);
      octx.filter = 'none';

      // Bake matching vignette overlay into exported PNG
      if (state.photoFilter !== 'natural') {
        const vg = octx.createRadialGradient(out.width / 2, out.height / 2, out.width * 0.28, out.width / 2, out.height / 2, out.width * 0.65);
        vg.addColorStop(0, 'rgba(0,0,0,0)');
        vg.addColorStop(1, state.photoFilter === 'film' ? 'rgba(36,24,14,0.34)' : state.photoFilter === 'night' ? 'rgba(8,14,34,0.40)' : 'rgba(235,224,200,0.22)');
        octx.fillStyle = vg; octx.fillRect(0, 0, out.width, out.height);
      }

      const curIsl = world ? world.ISLANDS.reduce((b, x) => {
        const d = Math.min(Math.abs(state.u - x.u), 1 - Math.abs(state.u - x.u));
        return d < b.d ? { x, d } : b;
      }, { x: world.ISLANDS[0], d: 9 }).x.name : '潮光号';
      const label = `潮光号 · ${curIsl} · ${formatClock(state.timeOfDay)}`;

      octx.strokeStyle = 'rgba(250,244,232,0.78)'; octx.lineWidth = 10 * dpr;
      octx.strokeRect(5 * dpr, 5 * dpr, out.width - 10 * dpr, out.height - 10 * dpr);
      octx.font = `bold ${Math.round(17 * dpr)}px "Noto Serif CJK SC", "Songti SC", Georgia, serif`;
      const tw = octx.measureText(label).width;
      const boxW = tw + 28 * dpr, boxH = 38 * dpr;
      const bx = 26 * dpr, by = out.height - 62 * dpr;
      octx.fillStyle = 'rgba(24,34,30,0.66)';
      octx.fillRect(bx, by, boxW, boxH);
      octx.fillStyle = '#faf0d8';
      octx.fillText(label, bx + 14 * dpr, by + 24 * dpr);

      const url = out.toDataURL('image/png');
      state.photosTaken++;
      album.unshift({ url, title: `${curIsl} · ${formatClock(state.timeOfDay)}`, filter: state.photoFilter });
      if (album.length > 12) album.pop();
      renderAlbum();
      updateHudText();
      return url;
    }

    function renderAlbum() {
      const box = el('album-list');
      if (!box) return;
      box.innerHTML = '';
      if (album.length === 0) {
        box.innerHTML = '<p style="font-size:12px;color:#5a665f;margin:0">按 C 进入拍照模式，拍下旅途中的光影明信片。</p>';
        return;
      }
      album.forEach((p, idx) => {
        const card = document.createElement('div');
        card.className = 'album-card';
        card.innerHTML = `<img src="${p.url}" alt="${p.title}" /><div class="album-card-meta"><span>${p.title}</span><a href="${p.url}" download="saltlight_${idx + 1}.png">存图 PNG</a></div>`;
        box.appendChild(card);
      });
    }

    // ---------------------------------------------------------------
    // Camera Rig (5 Cinematic Modes + Walker + Photo Free-Fly)
    // ---------------------------------------------------------------
    function updateCamera(dt, tramFrame) {
      if (state.freeCamActive) return;

      if (state.photoMode) {
        const moveSpd = 12 * dt;
        const fwd = new THREE.Vector3(Math.sin(state.photoYaw), 0, Math.cos(state.photoYaw));
        const rgt = new THREE.Vector3().crossVectors(fwd, UP).normalize();
        if (state.keys.KeyW) state.photoPos.addScaledVector(fwd, moveSpd);
        if (state.keys.KeyS) state.photoPos.addScaledVector(fwd, -moveSpd);
        if (state.keys.KeyA) state.photoPos.addScaledVector(rgt, -moveSpd);
        if (state.keys.KeyD) state.photoPos.addScaledVector(rgt, moveSpd);
        if (state.keys.KeyQ) state.photoPos.y -= moveSpd;
        if (state.keys.KeyE) state.photoPos.y += moveSpd;
        camera.position.copy(state.photoPos);
        const look = state.photoPos.clone().add(new THREE.Vector3(
          Math.sin(state.photoYaw) * Math.cos(state.photoPitch),
          Math.sin(state.photoPitch),
          Math.cos(state.photoYaw) * Math.cos(state.photoPitch)
        ));
        camera.fov = state.photoFov;
        camera.lookAt(look);
        camera.rotateZ(THREE.MathUtils.degToRad(state.photoTilt)); // true optical roll axis!
        camera.updateProjectionMatrix();
        return;
      }

      if (state.onFoot) {
        const fwd = new THREE.Vector3(Math.sin(state.walkerYaw), 0, Math.cos(state.walkerYaw));
        const rgt = new THREE.Vector3().crossVectors(fwd, UP).normalize();
        const ws = 6.2 * dt;
        if (state.keys.KeyW || state.keys.ArrowUp) state.walkerPos.addScaledVector(fwd, ws);
        if (state.keys.KeyS || state.keys.ArrowDown) state.walkerPos.addScaledVector(fwd, -ws);
        if (state.keys.KeyA || state.keys.ArrowLeft) state.walkerPos.addScaledVector(rgt, -ws);
        if (state.keys.KeyD || state.keys.ArrowRight) state.walkerPos.addScaledVector(rgt, ws);
        const curIsl = world.ISLANDS.reduce((b, x) => state.walkerPos.distanceTo(x.center) < b.d ? { x, d: state.walkerPos.distanceTo(x.center) } : b, { x: world.ISLANDS[0], d: 999 }).x;
        const off = state.walkerPos.clone().sub(curIsl.center);
        off.y = 0;
        if (off.length() > 30) { off.setLength(30); state.walkerPos.x = curIsl.center.x + off.x; state.walkerPos.z = curIsl.center.z + off.z; }
        state.walkerPos.y = curIsl.yGround + 0.72;
        if (walkerMesh) {
          walkerMesh.position.copy(state.walkerPos);
          walkerMesh.rotation.y = state.walkerYaw;
          walkerMesh.visible = false; // hide own straw hat in first-person eye-level view!
        }
        camera.fov = 56;
        camera.position.set(state.walkerPos.x, state.walkerPos.y + 1.55, state.walkerPos.z);
        const look = camera.position.clone().add(new THREE.Vector3(
          Math.sin(state.walkerYaw) * Math.cos(state.interiorPitch),
          Math.sin(state.interiorPitch),
          Math.cos(state.walkerYaw) * Math.cos(state.interiorPitch)
        ));
        camera.lookAt(look);
        camera.updateProjectionMatrix();
        return;
      }

      if (!tramRoot || !tramFrame) return;

      if (state.camMode === 0) {
        const t = tramFrame.pos.clone().add(new THREE.Vector3(0, 2.25, 0));
        const baseYaw = Math.atan2(-tramFrame.tan.x, -tramFrame.tan.z);
        const yaw = baseYaw + state.orbitYaw;
        camera.fov = 42;
        camera.position.set(
          t.x + Math.sin(yaw) * Math.cos(state.orbitPitch) * state.orbitDist,
          t.y + Math.sin(state.orbitPitch) * state.orbitDist + 1.1,
          t.z + Math.cos(yaw) * Math.cos(state.orbitPitch) * state.orbitDist
        );
        camera.lookAt(t);
      } else if (state.camMode === 1) {
        camera.fov = 58;
        const lp = new THREE.Vector3(-0.14, 2.08, 1.55);
        camera.position.copy(lp).applyMatrix4(tramRoot.matrixWorld);
        const targetLocal = new THREE.Vector3(
          -0.14 + Math.sin(state.interiorYaw) * 5.0,
          1.98 + Math.sin(state.interiorPitch) * 3.0,
          1.55 - Math.cos(state.interiorYaw) * 5.0
        );
        camera.lookAt(targetLocal.applyMatrix4(tramRoot.matrixWorld));
      } else if (state.camMode === 2) {
        camera.fov = 52;
        const dp = new THREE.Vector3(0.0, 2.26, -2.65).applyMatrix4(tramRoot.matrixWorld);
        camera.position.copy(dp);
        const lk = new THREE.Vector3(Math.sin(state.interiorYaw) * 6, 1.92 + Math.sin(state.interiorPitch) * 3, -18).applyMatrix4(tramRoot.matrixWorld);
        camera.lookAt(lk);
      } else if (state.camMode === 3) {
        camera.fov = 46;
        const a = elapsed * 0.14;
        camera.position.copy(tramFrame.pos).addScaledVector(tramFrame.right, Math.sin(a) * 28 + 16).addScaledVector(tramFrame.tan, -16).add(new THREE.Vector3(0, 14.5 + Math.cos(a) * 3, 0));
        camera.lookAt(tramFrame.pos.clone().add(new THREE.Vector3(0, 2.8, 0)));
      } else if (state.camMode === 4) {
        camera.fov = 38;
        let du = state.u - state.fixedCamForU;
        if (du < -0.5) du += 1; if (du > 0.5) du -= 1;
        if (!state.fixedCamSpot || Math.abs(du) > 0.085) {
          state.fixedCamForU = (state.u + 0.042) % 1;
          const af = world.sampleFrame(state.fixedCamForU);
          state.fixedCamSpot = af.pos.clone().addScaledVector(af.right, -11.5).add(new THREE.Vector3(0, 2.6, 0));
        }
        camera.position.copy(state.fixedCamSpot);
        camera.lookAt(tramFrame.pos.clone().add(new THREE.Vector3(0, 2.1, 0)));
      }
      camera.updateProjectionMatrix();
    }

    // ---------------------------------------------------------------
    // Main Simulation Step
    // ---------------------------------------------------------------
    function stepSimulation(rawDt) {
      const t0 = performance.now();
      const dt = Math.min(0.05, Math.max(0.001, rawDt));
      if (!state.photoPaused) elapsed += dt;

      const mult = TIME_MODES[state.timeModeIdx].mult;
      if (!state.photoPaused && mult > 0) {
        state.timeOfDay = (state.timeOfDay + (dt * mult) / 240.0) % 1.0;
      }

      const wKey = WEATHER_KEYS[state.weatherIdx];
      const tgtMist = wKey === 'mist' ? 0.85 : wKey === 'rainbow' ? 0.25 : 0.0;
      const tgtRain = wKey === 'rainbow' ? 0.72 : 0.0;
      const tgtRb   = wKey === 'rainbow' ? 1.0 : 0.0;
      state.weatherMix.mist += (tgtMist - state.weatherMix.mist) * Math.min(1, dt * 1.4);
      state.weatherMix.rain += (tgtRain - state.weatherMix.rain) * Math.min(1, dt * 1.4);
      state.weatherMix.rainbow += (tgtRb - state.weatherMix.rainbow) * Math.min(1, dt * 0.9);

      if (!state.onFoot && !state.photoPaused) {
        if (state.keys.KeyW || state.keys.ArrowUp) {
          state.autoCruise = false;
          state.targetSpeed = Math.min(14.5, state.targetSpeed + dt * 6.5);
        } else if (state.keys.KeyS || state.keys.ArrowDown) {
          state.autoCruise = false;
          state.targetSpeed = Math.max(-5.5, state.targetSpeed - dt * 7.5);
        } else if (state.autoCruise) {
          if (state.stationPause > 0) {
            state.stationPause -= dt;
            state.targetSpeed = 0.0;
          } else {
            state.targetSpeed = 5.4;
          }
        }
        state.speed += (state.targetSpeed - state.speed) * Math.min(1, dt * 3.0);
        if (world) {
          state.u = ((state.u + (state.speed * dt) / world.totalLength) % 1 + 1) % 1;
        }
      }

      const tramFrame = updateTramPose(state.photoPaused ? 0 : dt, elapsed);

      if (world && tramFrame) {
        world.ISLANDS.forEach(isl => {
          let d = Math.abs(state.u - isl.u); d = Math.min(d, 1 - d);
          if (d < 0.012 && state.lastIslandId !== isl.id) {
            state.lastIslandId = isl.id;
            if (!state.onFoot && elapsed > 2.0) showWhisper(`${isl.name} — ${isl.whisper}`, 6.0);
          }
        });

        const colCenter = state.onFoot ? state.walkerPos : tramFrame.pos;
        world.shards.forEach(s => {
          if (!s.collected && s.grp.position.distanceTo(colCenter) < 5.2) {
            s.collected = true; s.grp.visible = false;
            state.shardsCollected++;
            audio.playShardChime();
            const newlyUnlocked = LIVERIES.find(l => l.need === state.shardsCollected);
            showWhisper(newlyUnlocked
              ? `✦ 收集到潮光碎片 (${state.shardsCollected}/12) · 解锁新涂装「${newlyUnlocked.name}」`
              : `✦ 收集到一枚潮光碎片 (${state.shardsCollected}/12)`, 4.5);
            renderLiveryMenu();
          }
        });

        // Update camera first so sky dome / ocean / rain center cleanly on current frame camera!
        updatePassengerForTime();
        updateCamera(dt, tramFrame);

        const env = world.updateWorld(state.photoPaused ? 0 : dt, elapsed, {
          timeOfDay: state.timeOfDay,
          weatherMix: state.weatherMix,
          tramPos: tramFrame.pos,
          tramTan: tramFrame.tan,
          tramRight: tramFrame.right,
          camPos: camera.position,
          reducedMotion,
        });

        // Sync sun & tram-centered directional shadow frustum
        const sPos = tramFrame.pos.clone().addScaledVector(env.sunDir.y > 0.08 ? env.sunDir : env.moonDir, 44);
        sun.position.copy(sPos);
        sun.target.position.copy(tramFrame.pos);
        sun.target.updateMatrixWorld();

        // Crisp day / dramatic golden dusk / serene moonlit night lighting hierarchy
        if (env.nightW > 0.65) {
          sun.color.setHex(0x86a8f0); sun.intensity = 0.52;
          hemi.color.setHex(0x1c2b56); hemi.groundColor.setHex(0x111524); hemi.intensity = 0.24;
          fill.color.setHex(0x223664); fill.intensity = 0.08;
          renderer.toneMappingExposure = 0.98;
          scene.environment = envDayTex;
          scene.environmentIntensity = 0.12;
        } else if (env.duskW > 0.32) {
          sun.color.setHex(0xffa85c); sun.intensity = 2.15;
          hemi.color.setHex(0x9c72a8); hemi.groundColor.setHex(0x4d3028); hemi.intensity = 0.62;
          fill.color.setHex(0x5a4c8a); fill.intensity = 0.24;
          renderer.toneMappingExposure = 1.04;
          scene.environment = envDuskTex;
          scene.environmentIntensity = 0.30;
        } else {
          sun.color.setHex(0xfff3d4); sun.intensity = 2.35;
          hemi.color.setHex(0x9ed4f5); hemi.groundColor.setHex(0x7d654a); hemi.intensity = 0.78;
          fill.color.setHex(0x7bbce8); fill.intensity = 0.38;
          renderer.toneMappingExposure = 1.04;
          scene.environment = envDayTex;
          scene.environmentIntensity = 0.42;
        }
        scene.fog.color.copy(env.fogColor);
        scene.fog.density = 0.0018 + state.weatherMix.mist * 0.0068 + state.weatherMix.rain * 0.0020 + env.nightW * 0.0010;

        // Warm balanced cabin glow (NO blowout!), exterior amber window spill & volumetric headlight beam
        const cabInt = 0.85 + env.duskW * 1.15 + env.nightW * 1.95;
        if (cabinLightF) cabinLightF.intensity = cabInt;
        if (cabinLightM) cabinLightM.intensity = cabInt * 1.08;
        const spillInt = env.duskW * 2.4 + env.nightW * 3.8;
        if (spillL) spillL.intensity = spillInt;
        if (spillR) spillR.intensity = spillInt;
        if (headPoint) headPoint.intensity = env.duskW * 5.0 + env.nightW * 9.5;
        if (headBeamMat) headBeamMat.uniforms.uOpacity.value = Math.min(0.22, env.duskW * 0.13 + env.nightW * 0.20);

        tramEmissiveMats.forEach(m => {
          if (m.name.includes('Clerestory')) m.emissiveIntensity = 0.18 + env.duskW * 0.75 + env.nightW * 1.15;
          else if (m.name.includes('Signboard')) m.emissiveIntensity = 0.12 + env.duskW * 0.36 + env.nightW * 0.65;
          else m.emissiveIntensity = 0.75 + env.duskW * 1.45 + env.nightW * 2.25;
        });

        audio.update(dt, {
          speed: state.speed,
          onFoot: state.onFoot,
          rain: state.weatherMix.rain,
          waterfall: env.inWaterfallMist,
          nearStation: world.ISLANDS.some(i => Math.min(Math.abs(state.u - i.u), 1 - Math.abs(state.u - i.u)) < 0.03),
        });
      }

      const nearInt = getNearestInteractable();
      if (nearInt && !state.photoMode) {
        interactPrompt.innerHTML = `<kbd>E</kbd>${nearInt.label}`;
        interactPrompt.classList.add('show');
      } else {
        interactPrompt.classList.remove('show');
      }

      if (whisperTimer > 0) {
        whisperTimer -= dt;
        if (whisperTimer <= 0) whisperBox.classList.remove('show');
      }

      avgLogicMs = avgLogicMs * 0.9 + (performance.now() - t0) * 0.1;
      renderer.render(scene, camera);
      const jsMs = performance.now() - t0;
      avgJsStepMs = avgJsStepMs * 0.9 + jsMs * 0.1;
    }

    function animate() {
      if (loopPaused) { rafId = null; return; }
      rafId = requestAnimationFrame(animate);
      const now = performance.now();
      const dt = (now - lastFrameTime) / 1000;
      lastFrameTime = now;
      stepSimulation(dt);
      if (Math.floor(now / 250) !== Math.floor((now - dt * 1000) / 250)) updateHudText();
    }

    // ---------------------------------------------------------------
    // Load All 7 Base64-Embedded Blender GLBs (Zero fetch, 100% file://!)
    // ---------------------------------------------------------------
    const loader = new GLTFLoader();
    const ASSETS = window.__EMBEDDED_GLBS__ || {};
    let loadedCount = 0;

    function finishBoot() {
      world = window.SaltlightWorld.createWorld(scene, loaded);
      buildTramInstance();
      renderLiveryMenu();
      renderAlbum();
      updateHudText();
      stepSimulation(0.016);
      loadingScreen.classList.add('hidden');
      setTimeout(() => { loadingScreen.style.display = 'none'; }, 750);
      setTimeout(() => showWhisper('欢迎搭乘潮光号 · 按 E 摇铃 · 按 C 拍照 · 按 F 下车漫步', 6.0), 600);
      window.__ARENA_READY__ = true;
      lastFrameTime = performance.now();
      animate();
    }

    MODEL_NAMES.forEach(name => {
      const b64 = ASSETS[name];
      if (!b64) { console.error('Missing embedded GLB:', name); return; }
      loader.parse(b64ToBuffer(b64), '', (gltf) => {
        gltf.scene.traverse(o => {
          if (!o.isMesh) return;
          const m = o.material;
          const isGlass = m && (m.name.includes('Glass') || m.name.includes('LanternGlass'));
          const isEmissive = m && (m.name.includes('Glow') || m.name.includes('Beacon') || m.name.includes('Burner'));
          if (o.geometry.attributes.color && m && !isEmissive && !isGlass && !m.name.includes('Clock') && !m.name.includes('Sign')) {
            m.vertexColors = true;
          }
          if (isGlass) {
            m.transparent = true; m.opacity = 0.28; m.depthWrite = false;
          }
          if (name !== 'tram') {
            o.castShadow = !isGlass && !isEmissive && name !== 'sky_whale' && name !== 'balloon';
            o.receiveShadow = true;
          }
        });
        loaded[name] = gltf.scene;
        loadedCount++;
        state.loadedModels = loadedCount;
        loadBar.style.width = `${Math.round((loadedCount / MODEL_NAMES.length) * 100)}%`;
        loadStatus.textContent = `已加载 Blender 资产 ${loadedCount} / ${MODEL_NAMES.length}`;
        if (loadedCount === MODEL_NAMES.length) finishBoot();
      }, (err) => {
        console.error('GLB parse failed for', name, err);
        loadStatus.textContent = `模型解析失败：${name}`;
      });
    });

    // ---------------------------------------------------------------
    // Input Bindings
    // ---------------------------------------------------------------
    canvas.addEventListener('pointerdown', (e) => {
      audio.unlock();
      state.isDragging = true;
      state.lastPtrX = e.clientX; state.lastPtrY = e.clientY;
    });
    window.addEventListener('pointerup', () => { state.isDragging = false; });
    window.addEventListener('blur', () => { state.keys = {}; state.isDragging = false; });
    window.addEventListener('pointermove', (e) => {
      if (!state.isDragging) return;
      const dx = e.clientX - state.lastPtrX, dy = e.clientY - state.lastPtrY;
      state.lastPtrX = e.clientX; state.lastPtrY = e.clientY;
      if (state.photoMode) {
        state.photoYaw -= dx * 0.005;
        state.photoPitch = THREE.MathUtils.clamp(state.photoPitch - dy * 0.005, -1.2, 1.2);
      } else if (state.onFoot) {
        state.walkerYaw -= dx * 0.005;
        state.interiorPitch = THREE.MathUtils.clamp(state.interiorPitch - dy * 0.004, -0.7, 0.7);
      } else if (state.camMode === 1 || state.camMode === 2) {
        state.interiorYaw = THREE.MathUtils.clamp(state.interiorYaw + dx * 0.0045, -1.8, 1.8);
        state.interiorPitch = THREE.MathUtils.clamp(state.interiorPitch - dy * 0.004, -0.65, 0.78);
      } else {
        state.orbitYaw -= dx * 0.0055;
        state.orbitPitch = THREE.MathUtils.clamp(state.orbitPitch + dy * 0.0045, 0.04, 1.15);
      }
    });
    canvas.addEventListener('wheel', (e) => {
      if (state.photoMode) {
        state.photoFov = THREE.MathUtils.clamp(state.photoFov + e.deltaY * 0.03, 24, 78);
        el('photo-fov').value = String(Math.round(state.photoFov));
      } else {
        state.orbitDist = THREE.MathUtils.clamp(state.orbitDist + e.deltaY * 0.015, 7.5, 42);
      }
    }, { passive: true });

    window.addEventListener('keydown', (e) => {
      audio.unlock();
      state.keys[e.code] = true;
      if (e.code === 'Space') {
        e.preventDefault();
        if (state.onFoot || state.photoMode) return;
        state.camMode = (state.camMode + 1) % CAM_LABELS.length;
        state.interiorYaw = state.camMode === 2 ? 0.0 : 0.14;
        state.interiorPitch = -0.04;
        updateHudText();
      } else if (e.code === 'KeyE') {
        if (!state.photoMode) doInteract();
      } else if (e.code === 'KeyL') {
        launchLantern();
      } else if (e.code === 'KeyC') {
        if (state.photoMode) exitPhotoMode(); else enterPhotoMode();
      } else if (e.code === 'KeyF') {
        if (state.photoMode) return;
        if (state.onFoot) boardTram(); else disembark();
      } else if (e.code === 'KeyT') {
        state.timeModeIdx = (state.timeModeIdx + 1) % TIME_MODES.length;
        showWhisper(`时间流速：${TIME_MODES[state.timeModeIdx].label}`, 2.4);
        updateHudText();
      } else if (e.code === 'KeyV') {
        state.weatherIdx = (state.weatherIdx + 1) % WEATHER_KEYS.length;
        updateHudText();
      } else if (e.code === 'KeyH') {
        if (state.photoMode) return;
        state.hudHidden = !state.hudHidden;
        if (state.hudHidden) closeAllPopovers();
        document.body.classList.toggle('zen-mode', state.hudHidden);
      } else if (e.code === 'KeyA' && !state.onFoot && !state.photoMode) {
        state.autoCruise = !state.autoCruise;
        state.targetSpeed = state.autoCruise ? 5.4 : 0.0;
        showWhisper(state.autoCruise ? '已开启自动巡航' : '已关闭自动巡航，电车缓缓停靠', 2.4);
        updateHudText();
      } else if (e.code.startsWith('Digit')) {
        const n = parseInt(e.code.slice(5), 10);
        if (n >= 1 && n <= 5) playChime(n - 1);
      } else if (e.code === 'Escape' && state.photoMode) {
        exitPhotoMode();
      }
    });
    window.addEventListener('keyup', (e) => { state.keys[e.code] = false; });

    // Dock button clicks with mode guards & mutually exclusive popovers
    el('btn-cruise').addEventListener('click', () => {
      if (state.onFoot || state.photoMode) return;
      state.autoCruise = !state.autoCruise;
      state.targetSpeed = state.autoCruise ? 5.4 : 0.0;
      updateHudText();
    });
    el('btn-cam').addEventListener('click', () => {
      if (state.photoMode) return;
      if (state.onFoot) boardTram();
      state.camMode = (state.camMode + 1) % CAM_LABELS.length;
      state.interiorYaw = state.camMode === 2 ? 0.0 : 0.14;
      updateHudText();
    });
    el('btn-bell').addEventListener('click', () => { if (!state.photoMode) doInteract(); });
    el('interact-prompt').addEventListener('click', () => doInteract());
    el('btn-foot').addEventListener('click', () => {
      if (state.photoMode) return;
      if (state.onFoot) boardTram(); else disembark();
    });
    el('btn-photo').addEventListener('click', () => { if (state.photoMode) exitPhotoMode(); else enterPhotoMode(); });
    el('btn-lantern').addEventListener('click', () => launchLantern());
    el('btn-weather').addEventListener('click', () => { state.weatherIdx = (state.weatherIdx + 1) % WEATHER_KEYS.length; updateHudText(); });
    el('btn-time').addEventListener('click', () => {
      const open = !el('time-panel').classList.contains('open');
      closeAllPopovers();
      if (open) el('time-panel').classList.add('open');
    });
    el('btn-chime').addEventListener('click', () => {
      const open = !el('chime-panel').classList.contains('open');
      closeAllPopovers();
      if (open) el('chime-panel').classList.add('open');
    });
    el('btn-zen').addEventListener('click', () => { closeAllPopovers(); state.hudHidden = true; document.body.classList.add('zen-mode'); });
    el('zen-hint').addEventListener('click', () => { state.hudHidden = false; document.body.classList.remove('zen-mode'); });
    el('btn-mute').addEventListener('click', () => {
      audio.unlock(); audio.setEnabled(!audio.enabled);
      el('btn-mute').classList.toggle('active', !audio.enabled);
      el('mute-lbl').textContent = audio.enabled ? '音效' : '静音';
    });
    el('btn-shard').addEventListener('click', () => {
      const open = !el('livery-panel').classList.contains('open');
      closeAllPopovers();
      if (open) { el('livery-panel').classList.add('open'); renderLiveryMenu(); }
    });
    el('btn-album').addEventListener('click', () => {
      const open = !el('album-panel').classList.contains('open');
      closeAllPopovers();
      if (open) { el('album-panel').classList.add('open'); renderAlbum(); }
    });

    el('time-slider').addEventListener('input', (e) => { state.timeOfDay = Number(e.target.value) / 1000; state.timeModeIdx = 2; updateHudText(); });
    document.querySelectorAll('.time-preset').forEach(b => b.addEventListener('click', () => {
      state.timeOfDay = b.dataset.t === 'day' ? 0.44 : b.dataset.t === 'dusk' ? 0.74 : 0.04;
      state.timeModeIdx = 2; // pause automatically when jumping to preset mood!
      updateHudText();
    }));
    el('time-mode-btn').addEventListener('click', () => { state.timeModeIdx = (state.timeModeIdx + 1) % TIME_MODES.length; updateHudText(); });

    document.querySelectorAll('.chime-key').forEach(b => b.addEventListener('click', () => playChime(Number(b.dataset.idx))));
    document.querySelectorAll('.filter-btn').forEach(b => {
      if (b.dataset.filter) b.addEventListener('click', () => applyFilterClass(b.dataset.filter));
    });
    el('photo-fov').addEventListener('input', (e) => { state.photoFov = Number(e.target.value); });
    el('photo-tilt').addEventListener('input', (e) => { state.photoTilt = Number(e.target.value); });
    el('photo-pause').addEventListener('click', () => {
      state.photoPaused = !state.photoPaused;
      const span = el('photo-pause').querySelector('span');
      if (span) span.textContent = state.photoPaused ? '继续' : '定格';
    });
    el('photo-shutter').addEventListener('click', () => {
      const url = snapPhoto();
      const a = document.createElement('a'); a.href = url; a.download = `saltlight_${state.photosTaken}.png`; a.click();
    });
    el('photo-exit').addEventListener('click', () => exitPhotoMode());

    window.addEventListener('resize', () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden && rafId) { cancelAnimationFrame(rafId); rafId = null; }
      else if (!document.hidden && !rafId && window.__ARENA_READY__ && !loopPaused) { lastFrameTime = performance.now(); animate(); }
    });

    // ---------------------------------------------------------------
    // Deterministic Read-Only + Verification Hook (with batched setView!)
    // ---------------------------------------------------------------
    function applyTimePreset(p) {
      state.timeOfDay = p === 'day' ? 0.44 : p === 'dusk' ? 0.74 : 0.04;
      state.timeModeIdx = 2;
    }
    function applyWeather(k) {
      const i = WEATHER_KEYS.indexOf(k); if (i >= 0) state.weatherIdx = i;
      state.weatherMix.mist = k === 'mist' ? 0.85 : k === 'rainbow' ? 0.25 : 0.0;
      state.weatherMix.rain = k === 'rainbow' ? 0.72 : 0.0;
      state.weatherMix.rainbow = k === 'rainbow' ? 1.0 : 0.0;
    }

    window.__ARENA__ = {
      // Single-render batched state setter for ultra-fast SwiftShader testing!
      setView: (opts = {}) => {
        if (opts.timePreset) applyTimePreset(opts.timePreset);
        if (opts.time !== undefined) { state.timeOfDay = ((opts.time % 1) + 1) % 1; state.timeModeIdx = 2; }
        if (opts.weather) applyWeather(opts.weather);
        if (opts.u !== undefined) { state.u = ((opts.u % 1) + 1) % 1; state.fixedCamSpot = null; }
        if (opts.speed !== undefined) { state.speed = opts.speed; state.targetSpeed = opts.speed; state.autoCruise = false; }
        if (opts.camMode !== undefined) {
          state.freeCamActive = false; state.onFoot = false;
          if (walkerMesh) walkerMesh.visible = false;
          state.camMode = opts.camMode % CAM_LABELS.length;
          state.interiorYaw = opts.camMode === 2 ? 0.0 : 0.14;
          state.interiorPitch = -0.04;
        }
        if (opts.orbit) {
          state.freeCamActive = false;
          [state.orbitYaw, state.orbitPitch, state.orbitDist] = opts.orbit;
        }
        if (opts.photoMode === true) {
          enterPhotoMode();
          if (opts.filter) applyFilterClass(opts.filter);
        } else if (opts.photoMode === false) {
          exitPhotoMode();
        }
        if (opts.hideWhisper) whisperBox.classList.remove('show');
        if (opts.freeCam) {
          state.freeCamActive = true;
          camera.fov = opts.freeCam.fov || 42;
          camera.position.set(...opts.freeCam.pos);
          camera.lookAt(...opts.freeCam.lookAt);
          camera.updateProjectionMatrix();
        }
        updateHudText();
        stepSimulation(0.016);
      },
      setTime: (t) => { state.timeOfDay = ((t % 1) + 1) % 1; state.timeModeIdx = 2; updateHudText(); stepSimulation(0.016); },
      setTimePreset: (p) => { applyTimePreset(p); updateHudText(); stepSimulation(0.016); },
      setTimeMode: (idx) => { state.timeModeIdx = idx % TIME_MODES.length; updateHudText(); },
      setWeather: (k) => { applyWeather(k); updateHudText(); stepSimulation(0.016); },
      setTrackU: (u) => { state.u = ((u % 1) + 1) % 1; state.fixedCamSpot = null; updateHudText(); stepSimulation(0.016); },
      setSpeed: (s) => { state.speed = s; state.targetSpeed = s; state.autoCruise = false; },
      setAutoCruise: (v) => { state.autoCruise = !!v; state.targetSpeed = state.autoCruise ? 5.4 : 0; updateHudText(); },
      setCameraMode: (m) => { state.freeCamActive = false; state.onFoot = false; if (walkerMesh) walkerMesh.visible = false; state.camMode = m % CAM_LABELS.length; state.interiorYaw = state.camMode === 2 ? 0.0 : 0.14; state.interiorPitch = -0.04; updateHudText(); stepSimulation(0.016); },
      setCameraOrbit: (yaw, pitch, dist) => { state.freeCamActive = false; state.orbitYaw = yaw; state.orbitPitch = pitch; state.orbitDist = dist; stepSimulation(0.016); },
      setFreeCamera: (pos, lookAt, fov = 42) => {
        state.freeCamActive = true;
        camera.fov = fov; camera.position.set(pos[0], pos[1], pos[2]);
        camera.lookAt(lookAt[0], lookAt[1], lookAt[2]); camera.updateProjectionMatrix();
        renderer.render(scene, camera);
      },
      clearFreeCamera: () => { state.freeCamActive = false; stepSimulation(0.016); },
      enterPhotoMode: (filter = 'film') => { enterPhotoMode(); applyFilterClass(filter); renderer.render(scene, camera); },
      exitPhotoMode: () => exitPhotoMode(),
      snapPhoto: () => snapPhoto(),
      disembark: (id) => { disembark(id); stepSimulation(0.016); },
      boardTram: () => { boardTram(); stepSimulation(0.016); },
      teleportWalker: (pos, yaw = 0) => { state.walkerPos.set(pos[0], pos[1], pos[2]); state.walkerYaw = yaw; stepSimulation(0.016); },
      interact: () => { doInteract(); stepSimulation(0.016); },
      launchLantern: () => { launchLantern(); stepSimulation(0.016); },
      petCabinCat: () => { petCabinCat(); },
      playChime: (i) => { playChime(i); },
      setLivery: (id) => { setLivery(id); renderer.render(scene, camera); },
      collectShard: (i) => {
        if (world && world.shards[i] && !world.shards[i].collected) {
          world.shards[i].collected = true; world.shards[i].grp.visible = false; state.shardsCollected++;
          renderLiveryMenu(); updateHudText();
        }
      },
      setHudHidden: (v) => { state.hudHidden = !!v; if (v) closeAllPopovers(); document.body.classList.toggle('zen-mode', state.hudHidden); },
      pauseLoop: () => { loopPaused = true; if (rafId) { cancelAnimationFrame(rafId); rafId = null; } },
      resumeLoop: () => { if (loopPaused) { loopPaused = false; lastFrameTime = performance.now(); animate(); } },
      step: (dt = 0.016, frames = 1) => { for (let i = 0; i < frames; i++) stepSimulation(dt); },
      getStats: () => ({
        loadedModels: state.loadedModels,
        u: +state.u.toFixed(4),
        speed: +state.speed.toFixed(2),
        targetSpeed: +state.targetSpeed.toFixed(2),
        autoCruise: state.autoCruise,
        timeOfDay: +state.timeOfDay.toFixed(3),
        timeMode: TIME_MODES[state.timeModeIdx].label,
        weather: WEATHER_KEYS[state.weatherIdx],
        camMode: state.camMode,
        onFoot: state.onFoot,
        photoMode: state.photoMode,
        photoFilter: state.photoFilter,
        photosTaken: album.length,
        lanternsLaunched: state.lanternsLaunched,
        bellsRung: state.bellsRung,
        catPets: state.catPets,
        chimesPlayed: state.chimesPlayed,
        shardsCollected: state.shardsCollected,
        liveryId: state.liveryId,
        interactionsDone: { ...state.interactionsDone },
        parapetRoughness: world ? +world.mats.parapetWet.roughness.toFixed(3) : -1,
        drawCalls: renderer.info.render.calls,
        triangles: renderer.info.render.triangles,
        jsStepMs: +avgJsStepMs.toFixed(2),
        jsLogicMs: +avgLogicMs.toFixed(2),
        tramPos: tramRoot ? tramRoot.position.toArray().map(n => +n.toFixed(2)) : null,
        whalePos: world && world.whales[0] ? world.whales[0].obj.position.toArray().map(n => +n.toFixed(2)) : null,
      }),
    };
  }

  window.addEventListener('DOMContentLoaded', startApp);
})();
