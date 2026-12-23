/* =====================================================================
   Saltlight Line · 潮光号 — Scenic Cloud-Sea World Builder & Animator
   4 themed floating islands, undulating stone-arch viaduct, Blender GLB
   landmarks, seamless 512px procedural PBR maps, custom GLSL shaders:
     1) Soft-edged Cascade Meadow waterfall mist & wet stone reflections
     2) Sky-Whales swimming safely alongside the open viaduct + bell spout
     3) Crisp Ghibli day azure, Journey Fresnel god-rays, molten-gold dusk sea
     4) Soft Gaussian firefly light-ribbons trailing beside & behind tram
   ===================================================================== */
(function () {
  'use strict';

  const UP = new THREE.Vector3(0, 1, 0);

  // Deterministic PRNG
  function rng(seed) {
    let s = seed % 2147483647;
    if (s <= 0) s += 2147483646;
    return () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; };
  }

  // Periodic seamless procedural Canvas PBR texture + matched height-canvas normal generator
  function makeCanvasTexPair(w, h, drawFn, repeatX = 1, repeatY = 1, normalStrength = 2.4) {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const hc = document.createElement('canvas'); hc.width = w; hc.height = h;
    const cn = document.createElement('canvas'); cn.width = w; cn.height = h;
    const ctx = c.getContext('2d');
    const hctx = hc.getContext('2d');
    const nctx = cn.getContext('2d');
    hctx.fillStyle = '#808080';
    hctx.fillRect(0, 0, w, h);

    // Helper to stamp a callback across periodic boundaries
    const wrapDraw = (x, y, fn) => {
      for (const ox of [-w, 0, w]) {
        for (const oy of [-h, 0, h]) {
          fn(x + ox, y + oy);
        }
      }
    };
    drawFn(ctx, hctx, w, h, wrapDraw);

    const hData = hctx.getImageData(0, 0, w, h).data;
    const height = new Float32Array(w * h);
    for (let i = 0; i < w * h; i++) height[i] = hData[i * 4] / 255;

    const img = nctx.createImageData(w, h);
    for (let y = 0; y < h; y++) {
      const ym = (y - 1 + h) % h, yp = (y + 1) % h;
      for (let x = 0; x < w; x++) {
        const xm = (x - 1 + w) % w, xp = (x + 1) % w;
        const dx = (height[y * w + xp] - height[y * w + xm]) * normalStrength;
        const dy = (height[yp * w + x] - height[ym * w + x]) * normalStrength;
        const len = Math.hypot(dx, dy, 1);
        const i = (y * w + x) * 4;
        img.data[i] = Math.floor(((-dx / len) * 0.5 + 0.5) * 255);
        img.data[i + 1] = Math.floor(((dy / len) * 0.5 + 0.5) * 255);
        img.data[i + 2] = Math.floor(((1 / len) * 0.5 + 0.5) * 255);
        img.data[i + 3] = 255;
      }
    }
    nctx.putImageData(img, 0, 0);

    const map = new THREE.CanvasTexture(c);
    map.wrapS = map.wrapT = THREE.RepeatWrapping;
    map.repeat.set(repeatX, repeatY);
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 4;

    const normalMap = new THREE.CanvasTexture(cn);
    normalMap.wrapS = normalMap.wrapT = THREE.RepeatWrapping;
    normalMap.repeat.set(repeatX, repeatY);
    normalMap.anisotropy = 4;
    return { map, normalMap };
  }

  function makeGlowSpriteTex(inner, mid, outer) {
    const c = document.createElement('canvas'); c.width = 128; c.height = 128;
    const ctx = c.getContext('2d');
    const g = ctx.createRadialGradient(64, 64, 2, 64, 64, 64);
    g.addColorStop(0, inner); g.addColorStop(0.36, mid); g.addColorStop(1, outer);
    ctx.fillStyle = g; ctx.fillRect(0, 0, 128, 128);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }

  // Custom soft-edge volumetric beam material (Fresnel + longitudinal + near-camera fade)
  function makeVolumetricBeamMat(colorHex, opacity = 0.10, power = 2.2) {
    return new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.FrontSide,
      uniforms: {
        uColor: { value: new THREE.Color(colorHex) },
        uOpacity: { value: opacity },
        uPower: { value: power },
      },
      vertexShader: `
        varying vec3 vNormalView;
        varying vec3 vPosView;
        varying vec2 vUv;
        void main() {
          vUv = uv;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          vPosView = mv.xyz;
          vNormalView = normalize(normalMatrix * normal);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform vec3 uColor;
        uniform float uOpacity, uPower;
        varying vec3 vNormalView;
        varying vec3 vPosView;
        varying vec2 vUv;
        void main() {
          float fres = pow(abs(dot(normalize(vNormalView), normalize(-vPosView))), uPower);
          float ends = smoothstep(0.0, 0.24, vUv.y) * smoothstep(1.0, 0.10, vUv.y);
          float nearFade = smoothstep(3.5, 16.0, length(vPosView));
          float a = uOpacity * fres * ends * nearFade;
          if (a < 0.002) discard;
          gl_FragColor = vec4(uColor, a);
        }`,
    });
  }

  // Custom soft-edged flowing waterfall shader (feathered sides + dual-speed foam streaks)
  function makeWaterfallMat(waterTex) {
    return new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      uniforms: {
        uTex: { value: waterTex },
        uTime: { value: 0 },
        uTint: { value: new THREE.Color(0xcff6fb) },
        uDeep: { value: new THREE.Color(0x4ca9c2) },
      },
      vertexShader: `
        varying vec2 vUv;
        void main() {
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }`,
      fragmentShader: `
        uniform sampler2D uTex;
        uniform float uTime;
        uniform vec3 uTint, uDeep;
        varying vec2 vUv;
        void main() {
          float edgeX = smoothstep(0.0, 0.18, vUv.x) * smoothstep(1.0, 0.82, vUv.x);
          float edgeY = smoothstep(0.0, 0.10, vUv.y) * smoothstep(1.0, 0.90, vUv.y);
          vec2 uv1 = vec2(vUv.x * 1.4, vUv.y * 2.2 + uTime * 0.72);
          vec2 uv2 = vec2(vUv.x * 2.3 + 0.37, vUv.y * 3.4 + uTime * 1.15);
          float s1 = texture2D(uTex, uv1).r;
          float s2 = texture2D(uTex, uv2).r;
          float foam = clamp(s1 * 0.65 + s2 * 0.55, 0.0, 1.0);
          float crest = smoothstep(0.75, 1.0, vUv.y) * 0.45 + smoothstep(0.18, 0.0, vUv.y) * 0.55;
          vec3 col = mix(uDeep, uTint, clamp(foam * 0.72 + crest, 0.0, 1.0));
          float alpha = edgeX * edgeY * (0.42 + foam * 0.44 + crest * 0.25);
          gl_FragColor = vec4(col, clamp(alpha, 0.0, 0.92));
        }`,
    });
  }

  // Merge non-indexed/indexed BufferGeometries sharing position, normal, color
  function mergeColoredGeoms(geoms) {
    let total = 0;
    const expanded = geoms.map(g => (g.index ? g.toNonIndexed() : g));
    for (const g of expanded) total += g.attributes.position.count;
    const pos = new Float32Array(total * 3);
    const nrm = new Float32Array(total * 3);
    const col = new Float32Array(total * 3);
    let off = 0;
    for (const g of expanded) {
      const n = g.attributes.position.count;
      pos.set(g.attributes.position.array, off * 3);
      nrm.set(g.attributes.normal.array, off * 3);
      col.set(g.attributes.color.array, off * 3);
      off += n;
    }
    const out = new THREE.BufferGeometry();
    out.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    out.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));
    out.setAttribute('color', new THREE.BufferAttribute(col, 3));
    return out;
  }

  // Fluffy multi-puff painterly cloud geometry with vertical shading baked in vertex colors
  function createFluffyCloudGeo() {
    const puffs = [
      { x: 0.0,   y: 0.22, z: 0.0,  sx: 0.72, sy: 0.55, sz: 0.62 },
      { x: -0.58, y: 0.04, z: 0.14, sx: 0.54, sy: 0.40, sz: 0.48 },
      { x: 0.56,  y: 0.02, z: -0.10,sx: 0.56, sy: 0.42, sz: 0.50 },
      { x: -0.26, y: 0.34, z: -0.22,sx: 0.46, sy: 0.40, sz: 0.44 },
      { x: 0.28,  y: 0.28, z: 0.22, sx: 0.44, sy: 0.38, sz: 0.42 },
      { x: 0.0,   y: -0.10,z: 0.0,  sx: 0.88, sy: 0.24, sz: 0.64 },
    ];
    const parts = puffs.map(p => {
      const g = new THREE.SphereGeometry(1, 10, 7);
      const pos = g.attributes.position;
      const cols = new Float32Array(pos.count * 3);
      for (let i = 0; i < pos.count; i++) {
        let vx = pos.getX(i) * p.sx + p.x;
        let vy = pos.getY(i) * p.sy + p.y;
        let vz = pos.getZ(i) * p.sz + p.z;
        if (vy < -0.14) vy = -0.14 + (vy + 0.14) * 0.25; // softly flattened cloud base
        pos.setXYZ(i, vx, vy, vz);
        const shade = THREE.MathUtils.clamp((vy + 0.25) / 0.95, 0, 1);
        // Sunlit warm top -> cool lavender-blue shadow belly
        cols[i * 3] = 0.64 + shade * 0.36;
        cols[i * 3 + 1] = 0.70 + shade * 0.29;
        cols[i * 3 + 2] = 0.82 + shade * 0.16;
      }
      g.setAttribute('color', new THREE.BufferAttribute(cols, 3));
      g.computeVertexNormals();
      return g;
    });
    return mergeColoredGeoms(parts);
  }

  function makeProceduralWorldMats() {
    // 512px seamless lush Ghibli coastal meadow grass with blades, clover & sunlit dry flecks
    const grassPair = makeCanvasTexPair(512, 512, (ctx, hctx, w, h, wrapDraw) => {
      const r = rng(101);
      ctx.fillStyle = '#4f7f42'; ctx.fillRect(0, 0, w, h);
      hctx.fillStyle = '#707070'; hctx.fillRect(0, 0, w, h);
      // Soft macro meadow patches
      for (let i = 0; i < 420; i++) {
        const x = r() * w, y = r() * h, rad = 16 + r() * 44;
        const pick = r();
        ctx.fillStyle = pick > 0.60 ? 'rgba(116,162,76,0.16)' : pick > 0.24 ? 'rgba(56,96,46,0.18)' : 'rgba(154,148,84,0.10)';
        hctx.fillStyle = pick > 0.5 ? 'rgba(165,165,165,0.12)' : 'rgba(92,92,92,0.12)';
        wrapDraw(x, y, (dx, dy) => {
          ctx.beginPath(); ctx.arc(dx, dy, rad, 0, Math.PI * 2); ctx.fill();
          hctx.beginPath(); hctx.arc(dx, dy, rad, 0, Math.PI * 2); hctx.fill();
        });
      }
      // Fine overlapping painted grass blades
      for (let i = 0; i < 7500; i++) {
        const x = r() * w, y = r() * h, len = 4 + r() * 9, ang = (r() - 0.5) * 0.9 - Math.PI / 2;
        const pick = r();
        ctx.strokeStyle = pick > 0.66 ? 'rgba(138,184,92,0.42)' : pick > 0.30 ? 'rgba(66,112,50,0.44)' : 'rgba(182,172,102,0.28)';
        ctx.lineWidth = 1.0 + r() * 1.2;
        hctx.strokeStyle = pick > 0.5 ? 'rgba(210,210,210,0.35)' : 'rgba(108,108,108,0.3)';
        hctx.lineWidth = 1.2;
        const ex = Math.cos(ang) * len, ey = Math.sin(ang) * len;
        wrapDraw(x, y, (dx, dy) => {
          ctx.beginPath(); ctx.moveTo(dx, dy); ctx.lineTo(dx + ex, dy + ey); ctx.stroke();
          hctx.beginPath(); hctx.moveTo(dx, dy); hctx.lineTo(dx + ex, dy + ey); hctx.stroke();
        });
      }
    }, 6, 6, 1.9);

    // 512px weathered coastal ashlar stone masonry with recessed mortar, moss & rain streaks
    const stonePair = makeCanvasTexPair(512, 512, (ctx, hctx, w, h, wrapDraw) => {
      const r = rng(202);
      ctx.fillStyle = '#5a554e'; ctx.fillRect(0, 0, w, h);
      hctx.fillStyle = '#282828'; hctx.fillRect(0, 0, w, h);
      const rows = 8, cols = 4, bh = h / rows, bw = w / cols;
      for (let row = 0; row < rows; row++) {
        const off = (row % 2) * (bw * 0.5);
        for (let col = -1; col <= cols; col++) {
          const x = col * bw + off, y = row * bh;
          const v = 158 + Math.floor((r() - 0.5) * 34);
          const warm = Math.floor((r() - 0.5) * 14);
          const moss = r() > 0.72;
          const cStr = moss ? `rgb(${v - 28},${v - 10},${v - 34})` : `rgb(${v + warm + 8},${v + warm * 0.5},${v - 8})`;
          const hv = 160 + Math.floor((r() - 0.5) * 44);
          ctx.fillStyle = cStr;
          ctx.fillRect(x + 3, y + 3, bw - 6, bh - 6);
          hctx.fillStyle = `rgb(${hv},${hv},${hv})`;
          hctx.fillRect(x + 4, y + 4, bw - 8, bh - 8);
          // Bevel highlight on stone top edge + darker lower contact shadow
          ctx.fillStyle = 'rgba(255,248,232,0.12)'; ctx.fillRect(x + 3, y + 3, bw - 6, 4);
          ctx.fillStyle = 'rgba(26,22,18,0.18)'; ctx.fillRect(x + 3, y + bh - 8, bw - 6, 5);
        }
      }
      // Subtle surface pitting & vertical weathering streaks
      for (let i = 0; i < 1800; i++) {
        const x = r() * w, y = r() * h, rad = 1.5 + r() * 5.0;
        const dark = r() > 0.45;
        ctx.fillStyle = dark ? 'rgba(42,38,32,0.12)' : 'rgba(235,228,210,0.08)';
        hctx.fillStyle = dark ? 'rgba(65,65,65,0.16)' : 'rgba(210,210,210,0.12)';
        wrapDraw(x, y, (dx, dy) => {
          ctx.beginPath(); ctx.arc(dx, dy, rad, 0, Math.PI * 2); ctx.fill();
          hctx.beginPath(); hctx.arc(dx, dy, rad, 0, Math.PI * 2); hctx.fill();
        });
      }
      for (let i = 0; i < 36; i++) {
        const x = r() * w, sw = 3 + r() * 14, sh = 45 + r() * 180, y = r() * h;
        ctx.fillStyle = r() > 0.65 ? 'rgba(62,88,52,0.12)' : 'rgba(44,40,36,0.12)';
        wrapDraw(x, y, (dx, dy) => { ctx.fillRect(dx, dy, sw, sh); });
      }
    }, 1, 1, 2.8);

    // 512px stratified coastal limestone cliff with sharp cracks & moss veins
    const cliffPair = makeCanvasTexPair(512, 512, (ctx, hctx, w, h, wrapDraw) => {
      const r = rng(303);
      ctx.fillStyle = '#6c635b'; ctx.fillRect(0, 0, w, h);
      hctx.fillStyle = '#808080'; hctx.fillRect(0, 0, w, h);
      // Periodic layered geological bands
      for (let y = 0; y < h; y++) {
        const a = (y / h) * Math.PI * 2;
        const st = Math.sin(a * 6) * 14 + Math.cos(a * 14) * 9 + Math.sin(a * 3 + 1.2) * 10;
        const cr = Math.max(40, Math.min(220, Math.round(114 + st)));
        const cg = Math.max(38, Math.min(210, Math.round(104 + st * 0.92)));
        const cb = Math.max(36, Math.min(200, Math.round(96 + st * 0.85)));
        ctx.fillStyle = `rgb(${cr},${cg},${cb})`; ctx.fillRect(0, y, w, 1);
        const hv = Math.max(40, Math.min(220, Math.round(128 + st * 1.9)));
        hctx.fillStyle = `rgb(${hv},${hv},${hv})`; hctx.fillRect(0, y, w, 1);
      }
      // Chiseled angled rock facets & crevices
      for (let i = 0; i < 620; i++) {
        const x = r() * w, y = r() * h, rw = 14 + r() * 48, rh = 6 + r() * 24;
        const moss = r() > 0.78;
        const lit = r() > 0.55;
        ctx.fillStyle = moss ? 'rgba(72,108,58,0.28)' : lit ? 'rgba(182,170,152,0.16)' : 'rgba(42,36,34,0.24)';
        hctx.fillStyle = lit ? 'rgba(205,205,205,0.22)' : 'rgba(42,42,42,0.25)';
        wrapDraw(x, y, (dx, dy) => {
          ctx.beginPath(); ctx.moveTo(dx, dy); ctx.lineTo(dx + rw, dy + rh * 0.25);
          ctx.lineTo(dx + rw * 0.82, dy + rh); ctx.lineTo(dx - rw * 0.12, dy + rh * 0.8);
          ctx.closePath(); ctx.fill();
          hctx.beginPath(); hctx.moveTo(dx, dy); hctx.lineTo(dx + rw, dy + rh * 0.25);
          hctx.lineTo(dx + rw * 0.82, dy + rh); hctx.lineTo(dx - rw * 0.12, dy + rh * 0.8);
          hctx.closePath(); hctx.fill();
        });
      }
      // Crisp vertical rock fractures
      for (let i = 0; i < 140; i++) {
        let x = r() * w, y = r() * h;
        const len = 3 + Math.floor(r() * 5);
        ctx.strokeStyle = 'rgba(30,26,24,0.42)'; ctx.lineWidth = 1.2 + r() * 1.4;
        hctx.strokeStyle = 'rgba(18,18,18,0.65)'; hctx.lineWidth = 2.0;
        const pts = [[0, 0]];
        for (let k = 1; k <= len; k++) pts.push([(r() - 0.5) * 16, k * 14]);
        wrapDraw(x, y, (dx, dy) => {
          ctx.beginPath(); hctx.beginPath();
          ctx.moveTo(dx, dy); hctx.moveTo(dx, dy);
          for (const [px, py] of pts) { ctx.lineTo(dx + px, dy + py); hctx.lineTo(dx + px, dy + py); }
          ctx.stroke(); hctx.stroke();
        });
      }
    }, 2, 2, 3.2);

    // 256px weathered oak sleeper wood with fibers, knots & grease scuffs
    const woodPair = makeCanvasTexPair(256, 256, (ctx, hctx, w, h, wrapDraw) => {
      const r = rng(404);
      ctx.fillStyle = '#624029'; ctx.fillRect(0, 0, w, h);
      hctx.fillStyle = '#808080'; hctx.fillRect(0, 0, w, h);
      for (let y = 0; y < h; y++) {
        const a = (y / h) * Math.PI * 2;
        const d = Math.sin(a * 12) * 11 + Math.sin(a * 28 + 0.5) * 6;
        ctx.fillStyle = `rgb(${Math.round(98 + d)},${Math.round(64 + d * 0.65)},${Math.round(41 + d * 0.42)})`;
        ctx.fillRect(0, y, w, 1);
        const hv = Math.round(128 + d * 2.5);
        hctx.fillStyle = `rgb(${hv},${hv},${hv})`; hctx.fillRect(0, y, w, 1);
      }
      // Subtle wood knots & check splits
      for (let i = 0; i < 6; i++) {
        const x = r() * w, y = r() * h, rx = 10 + r() * 14, ry = 5 + r() * 7;
        ctx.fillStyle = 'rgba(42,24,14,0.45)';
        hctx.fillStyle = 'rgba(48,48,48,0.5)';
        wrapDraw(x, y, (dx, dy) => {
          ctx.beginPath(); ctx.ellipse(dx, dy, rx, ry, 0, 0, Math.PI * 2); ctx.fill();
          hctx.beginPath(); hctx.ellipse(dx, dy, rx, ry, 0, 0, Math.PI * 2); hctx.fill();
        });
      }
      for (let i = 0; i < 80; i++) {
        const x = r() * w, y = r() * h, lw = 28 + r() * 80;
        ctx.fillStyle = r() > 0.5 ? 'rgba(34,20,12,0.22)' : 'rgba(136,96,62,0.14)';
        wrapDraw(x, y, (dx, dy) => { ctx.fillRect(dx, dy, lw, 1.5); });
      }
    }, 1, 1, 2.2);

    // 256px mottled granite track ballast gravel bed
    const ballastPair = makeCanvasTexPair(256, 256, (ctx, hctx, w, h, wrapDraw) => {
      const r = rng(454);
      ctx.fillStyle = '#5a5650'; ctx.fillRect(0, 0, w, h);
      hctx.fillStyle = '#505050'; hctx.fillRect(0, 0, w, h);
      for (let i = 0; i < 2400; i++) {
        const x = r() * w, y = r() * h, rad = 2.0 + r() * 4.5;
        const v = 78 + Math.floor(r() * 74);
        ctx.fillStyle = `rgb(${v + 4},${v},${v - 5})`;
        const hv = 80 + Math.floor(r() * 145);
        hctx.fillStyle = `rgb(${hv},${hv},${hv})`;
        wrapDraw(x, y, (dx, dy) => {
          ctx.beginPath(); ctx.arc(dx, dy, rad, 0, Math.PI * 2); ctx.fill();
          hctx.beginPath(); hctx.arc(dx, dy, rad, 0, Math.PI * 2); hctx.fill();
        });
      }
    }, 1, 1, 3.0);

    const waterFlowTex = (() => {
      const c = document.createElement('canvas'); c.width = 128; c.height = 256;
      const ctx = c.getContext('2d'); const r = rng(505);
      ctx.fillStyle = '#383838'; ctx.fillRect(0, 0, 128, 256);
      for (let i = 0; i < 520; i++) {
        const x = r() * 128, y = r() * 256, len = 24 + r() * 68, bw = 1.5 + r() * 5.0;
        const v = r() > 0.38 ? 190 + Math.floor(r() * 65) : 95 + Math.floor(r() * 75);
        ctx.fillStyle = `rgba(${v},${v},${v},0.46)`;
        for (const oy of [-256, 0, 256]) ctx.fillRect(x, y + oy, bw, len);
      }
      const t = new THREE.CanvasTexture(c);
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      return t;
    })();

    // Dedicated cloned textures for pier stonework (metric world brick size!)
    const pierMap = stonePair.map.clone(); pierMap.needsUpdate = true; pierMap.repeat.set(1.6, 8.5);
    const pierNrm = stonePair.normalMap.clone(); pierNrm.needsUpdate = true; pierNrm.repeat.set(1.6, 8.5);

    const stoneDeckMap = stonePair.map.clone(); stoneDeckMap.needsUpdate = true; stoneDeckMap.repeat.set(1, 1);
    const stoneDeckNrm = stonePair.normalMap.clone(); stoneDeckNrm.needsUpdate = true; stoneDeckNrm.repeat.set(1, 1);

    const waterFallMat = makeWaterfallMat(waterFlowTex);

    return {
      grass: new THREE.MeshStandardMaterial({ ...grassPair, normalScale: new THREE.Vector2(0.85, 0.85), roughness: 0.90, metalness: 0.0 }),
      grassLush: new THREE.MeshStandardMaterial({ ...grassPair, color: 0xbae09e, normalScale: new THREE.Vector2(0.75, 0.75), roughness: 0.88 }),
      earthRim: new THREE.MeshStandardMaterial({ ...cliffPair, color: 0x8f745c, normalScale: new THREE.Vector2(0.95, 0.95), roughness: 0.96 }),
      stone: new THREE.MeshStandardMaterial({ map: stoneDeckMap, normalMap: stoneDeckNrm, normalScale: new THREE.Vector2(0.9, 0.9), roughness: 0.86, metalness: 0.04 }),
      viaductStone: new THREE.MeshStandardMaterial({ map: stoneDeckMap, normalMap: stoneDeckNrm, color: 0xdfd5c4, normalScale: new THREE.Vector2(0.95, 0.95), roughness: 0.84, metalness: 0.05 }),
      pierStone: new THREE.MeshStandardMaterial({ map: pierMap, normalMap: pierNrm, color: 0xd8cebc, normalScale: new THREE.Vector2(1.0, 1.0), roughness: 0.88, metalness: 0.04 }),
      parapetWet: new THREE.MeshStandardMaterial({ map: stoneDeckMap, normalMap: stoneDeckNrm, color: 0xdcd2c2, normalScale: new THREE.Vector2(1.0, 1.0), roughness: 0.84, metalness: 0.06 }),
      ballast: new THREE.MeshStandardMaterial({ ...ballastPair, normalScale: new THREE.Vector2(1.1, 1.1), roughness: 0.96, metalness: 0.02 }),
      cliff: new THREE.MeshStandardMaterial({ ...cliffPair, normalScale: new THREE.Vector2(1.15, 1.15), roughness: 0.94, metalness: 0.02 }),
      wood: new THREE.MeshStandardMaterial({ ...woodPair, normalScale: new THREE.Vector2(0.9, 0.9), roughness: 0.84, metalness: 0.02 }),
      railSteel: new THREE.MeshStandardMaterial({ color: 0x76828c, roughness: 0.30, metalness: 0.86 }),
      waterFall: waterFallMat,
      waterFallTex: waterFlowTex,
      lagoon: new THREE.MeshStandardMaterial({
        color: 0x2ca2ba, roughness: 0.08, metalness: 0.28, transparent: true, opacity: 0.88
      }),
      foliagePine: new THREE.MeshStandardMaterial({ color: 0x2b623c, roughness: 0.88 }),
      foliageLight: new THREE.MeshStandardMaterial({ color: 0x4b8948, roughness: 0.85 }),
      foliageSakura: new THREE.MeshStandardMaterial({ color: 0xf0b2bd, roughness: 0.74 }),
      cloud: new THREE.MeshStandardMaterial({
        color: 0xfffaf2, vertexColors: true, roughness: 0.96,
        emissive: 0x2a3548, emissiveIntensity: 0.05,
      }),
      warmHaloTex: makeGlowSpriteTex('rgba(255,222,146,0.92)', 'rgba(255,172,78,0.34)', 'rgba(255,142,48,0)'),
      mistTex: makeGlowSpriteTex('rgba(244,250,255,0.68)', 'rgba(220,240,248,0.28)', 'rgba(206,232,244,0)'),
      starTex: makeGlowSpriteTex('rgba(255,252,235,1.0)', 'rgba(212,226,255,0.45)', 'rgba(180,200,255,0)'),
    };
  }

  // Stylized warm townsfolk figure with hair cap, cream collar/scarf & optional seated pose!
  function createPerson(colorHex, hatColorHex = null, scale = 1.0, seated = false) {
    const g = new THREE.Group();
    const coat = new THREE.MeshStandardMaterial({ color: colorHex, roughness: 0.88 });
    const skin = new THREE.MeshStandardMaterial({ color: 0xf2ccb0, roughness: 0.80 });
    const hair = new THREE.MeshStandardMaterial({ color: 0x3b2c24, roughness: 0.90 });
    const scarf = new THREE.MeshStandardMaterial({ color: 0xf5ecd9, roughness: 0.88 });
    const shoe = new THREE.MeshStandardMaterial({ color: 0x3b332f, roughness: 0.92 });

    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.23, seated ? 0.62 : 0.86, 12), coat);
    body.position.y = seated ? 0.50 : 0.64; body.castShadow = true;
    const collar = new THREE.Mesh(new THREE.TorusGeometry(0.145, 0.045, 7, 12), scarf);
    collar.rotation.x = Math.PI / 2; collar.position.y = seated ? 0.80 : 1.05;
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.165, 12, 10), skin);
    head.position.y = seated ? 0.99 : 1.24; head.castShadow = true;
    const hairCap = new THREE.Mesh(new THREE.SphereGeometry(0.172, 12, 8, 0, Math.PI * 2, 0, Math.PI * 0.58), hair);
    hairCap.position.y = head.position.y + 0.02; hairCap.rotation.x = -0.25;

    const lLeg = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.052, 0.36, 7), shoe);
    const rLeg = lLeg.clone();
    if (seated) {
      // Bent thighs resting horizontally on bench + lower calves drooping down
      lLeg.rotation.x = Math.PI / 2; lLeg.position.set(-0.08, 0.24, 0.16);
      rLeg.rotation.x = Math.PI / 2; rLeg.position.set(0.08, 0.24, 0.16);
      const lCalf = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.046, 0.34, 7), shoe);
      const rCalf = lCalf.clone();
      lCalf.position.set(-0.08, 0.07, 0.32); rCalf.position.set(0.08, 0.07, 0.32);
      g.add(lCalf, rCalf);
    } else {
      lLeg.position.set(-0.08, 0.18, 0); rLeg.position.set(0.08, 0.18, 0);
    }
    const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.044, 0.44, 7), coat);
    arm.position.set(0.22, seated ? 0.62 : 0.86, seated ? 0.06 : 0);
    arm.rotation.z = -0.28; if (seated) arm.rotation.x = -0.45;
    const armL = arm.clone(); armL.position.x = -0.22; armL.rotation.z = 0.28;
    g.add(body, collar, head, hairCap, lLeg, rLeg, arm, armL);
    if (hatColorHex !== null) {
      const hm = new THREE.MeshStandardMaterial({ color: hatColorHex, roughness: 0.88 });
      const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.27, 0.29, 0.035, 14), hm);
      brim.position.y = head.position.y + 0.12;
      const top = new THREE.Mesh(new THREE.CylinderGeometry(0.145, 0.17, 0.12, 12), hm);
      top.position.y = head.position.y + 0.19;
      g.add(brim, top);
    }
    g.scale.setScalar(scale);
    g.userData = { arm, armL, lLeg, rLeg, coatMat: coat, baseY: 0 };
    return g;
  }

  // Rich coastal pine, broad-leaf, or sakura tree builder (scaled taller & multi-clustered!)
  function createTree(mats, type = 'pine', scale = 1.0, seed = 1) {
    const r = rng(seed);
    const s = scale * 1.35;
    const g = new THREE.Group();
    const trunk = new THREE.Mesh(
      new THREE.CylinderGeometry(0.16 * s, 0.28 * s, 2.7 * s, 7),
      mats.wood
    );
    trunk.position.y = 1.35 * s; trunk.castShadow = true; trunk.receiveShadow = true;
    g.add(trunk);
    if (type === 'sakura') {
      for (let i = 0; i < 6; i++) {
        const puff = new THREE.Mesh(new THREE.DodecahedronGeometry((0.95 + r() * 0.55) * s, 1), mats.foliageSakura);
        puff.position.set((r() - 0.5) * 1.9 * s, (2.8 + r() * 1.1) * s, (r() - 0.5) * 1.9 * s);
        puff.scale.y = 0.72; puff.castShadow = true; puff.receiveShadow = true;
        g.add(puff);
      }
    } else if (type === 'pine') {
      for (let i = 0; i < 4; i++) {
        const c = new THREE.Mesh(
          new THREE.ConeGeometry((1.85 - i * 0.34) * s, (2.1 - i * 0.18) * s, 10),
          i >= 2 ? mats.foliageLight : mats.foliagePine
        );
        c.position.y = (2.1 + i * 1.12) * s; c.rotation.y = i * 0.5;
        c.castShadow = true; c.receiveShadow = true;
        g.add(c);
      }
    } else {
      for (let i = 0; i < 5; i++) {
        const puff = new THREE.Mesh(new THREE.DodecahedronGeometry((1.05 + r() * 0.48) * s, 1), i < 2 ? mats.foliagePine : mats.foliageLight);
        puff.position.set((r() - 0.5) * 1.6 * s, (2.7 + r() * 1.15) * s, (r() - 0.5) * 1.6 * s);
        puff.scale.y = 0.78; puff.castShadow = true; puff.receiveShadow = true;
        g.add(puff);
      }
    }
    return g;
  }

  function cloneHouse(townRoot, name) {
    if (!townRoot) return null;
    const found = townRoot.getObjectByName(name);
    if (!found) return null;
    const c = found.clone(true);
    c.position.set(0, 0, 0);
    return c;
  }

  // Organic tapered floating island rock mass + sloped mossy turf collar (no flat hockey puck!)
  function createFloatingIsland(mats, rx, rz, depth, yTop, seed = 1) {
    const r = rng(seed);
    const g = new THREE.Group();
    const wobble = (ang) => 1.0 + 0.08 * Math.sin(ang * 3 + seed) + 0.05 * Math.cos(ang * 5 - seed * 0.7);

    // Sunlit grass cap (gentle thickness with slight overhang)
    const topGeo = new THREE.CylinderGeometry(1.0, 0.94, 0.85, 32, 1);
    const tp = topGeo.attributes.position;
    for (let i = 0; i < tp.count; i++) {
      const vx = tp.getX(i), vz = tp.getZ(i);
      const ang = Math.atan2(vz, vx);
      const wob = wobble(ang);
      tp.setX(i, vx * rx * wob);
      tp.setZ(i, vz * rz * wob);
    }
    topGeo.computeVertexNormals();
    const top = new THREE.Mesh(topGeo, mats.grass);
    top.position.y = yTop - 0.425; top.receiveShadow = true; top.castShadow = false;
    g.add(top);

    // Warm earthen/limestone collar transition below turf (no flat green cut edge!)
    const rimGeo = new THREE.CylinderGeometry(0.95, 0.86, 2.2, 32, 2);
    const rmp = rimGeo.attributes.position;
    for (let i = 0; i < rmp.count; i++) {
      const vx = rmp.getX(i), vz = rmp.getZ(i);
      const ang = Math.atan2(vz, vx);
      const wob = wobble(ang) * (0.97 + 0.04 * Math.sin(ang * 9 + seed));
      rmp.setX(i, vx * rx * wob);
      rmp.setZ(i, vz * rz * wob);
    }
    rimGeo.computeVertexNormals();
    const rim = new THREE.Mesh(rimGeo, mats.earthRim);
    rim.position.y = yTop - 1.9; rim.receiveShadow = true;
    g.add(rim);

    // Sculpted layered mossy limestone underside crag plunging into the cloud sea
    const rockGeo = new THREE.ConeGeometry(0.92, depth, 24, 5);
    rockGeo.rotateX(Math.PI);
    const rp = rockGeo.attributes.position;
    for (let i = 0; i < rp.count; i++) {
      const vx = rp.getX(i), vy = rp.getY(i), vz = rp.getZ(i);
      const ang = Math.atan2(vz, vx);
      const t = (vy + depth * 0.5) / depth;
      const step = 0.90 + 0.14 * Math.sin(ang * 4 + vy * 0.14 + seed) + 0.09 * Math.cos(ang * 7 - seed);
      const pinch = Math.pow(t, 0.72) / Math.max(t, 0.15);
      const fac = Math.min(1.12, Math.max(0.85, pinch * 0.85 + 0.15));
      rp.setX(i, vx * rx * step * fac);
      rp.setZ(i, vz * rz * step * fac);
      if (t < 0.14) rp.setY(i, vy + (r() - 0.5) * 1.4);
    }
    rockGeo.computeVertexNormals();
    const rock = new THREE.Mesh(rockGeo, mats.cliff);
    rock.position.y = yTop - 2.2 - depth * 0.5;
    rock.receiveShadow = true;
    g.add(rock);

    // Tightly embedded secondary rock buttresses (kept strictly BELOW grass lawn!)
    for (let k = 0; k < 5; k++) {
      const a = k * 1.25 + seed;
      const mini = new THREE.Mesh(new THREE.DodecahedronGeometry(3.0 + r() * 2.2, 1), mats.cliff);
      mini.position.set(Math.cos(a) * rx * 0.60, yTop - 10.5 - r() * 4.5, Math.sin(a) * rz * 0.60);
      mini.scale.set(1.15, 0.95, 1.05);
      mini.receiveShadow = true;
      g.add(mini);
    }
    return g;
  }

  // Helper to append a correctly-wound quad with explicit metric UVs
  function pushQuad(posArr, uvArr, idxArr, p0, p1, p2, p3, u0, v0, u1, v1) {
    const base = posArr.length / 3;
    posArr.push(p0.x, p0.y, p0.z, p1.x, p1.y, p1.z, p2.x, p2.y, p2.z, p3.x, p3.y, p3.z);
    uvArr.push(u0, v0, u1, v0, u0, v1, u1, v1);
    idxArr.push(base, base + 1, base + 2, base + 1, base + 3, base + 2);
  }

  // -------------------------------------------------------------------
  // Main World Constructor
  // -------------------------------------------------------------------
  function createWorld(scene, models) {
    const mats = makeProceduralWorldMats();
    const root = new THREE.Group();
    scene.add(root);

    // ---------------------------------------------------------------
    // 1. Grand Undulating 4-Island Scenic Track Spline (~795m Loop)
    // ---------------------------------------------------------------
    const ctrlPts = [
      new THREE.Vector3(0,    6.0,  122), // u=0.00 Saltlight Town
      new THREE.Vector3(46,   6.2,  116),
      new THREE.Vector3(96,   7.8,   88), // Open cloud-sea viaduct + hero whale
      new THREE.Vector3(124,  9.5,   32),
      new THREE.Vector3(124,  9.5,  -22), // u=0.255 Windmill & Lighthouse Cape
      new THREE.Vector3(98,  11.0,  -84),
      new THREE.Vector3(44,  12.0, -118),
      new THREE.Vector3(0,   12.0, -122), // u=0.50 Cascade Meadow & Waterfall Mist!
      new THREE.Vector3(-48, 11.4, -114),
      new THREE.Vector3(-98,  9.4,  -82), // Sunset horizon viaduct
      new THREE.Vector3(-124, 7.6,  -26),
      new THREE.Vector3(-124, 7.6,   28), // u=0.755 Sunset Atelier Isle
      new THREE.Vector3(-96,  6.8,   86),
      new THREE.Vector3(-46,  6.1,  118),
    ];
    const curve = new THREE.CatmullRomCurve3(ctrlPts, true, 'catmullrom', 0.45);
    const totalLength = curve.getLength();

    const sampleFrame = (u) => {
      const uu = ((u % 1) + 1) % 1;
      const pos = curve.getPointAt(uu);
      const tan = curve.getTangentAt(uu).normalize();
      const right = new THREE.Vector3().crossVectors(tan, UP).normalize(); // +X = right boarding side
      const up = new THREE.Vector3().crossVectors(right, tan).normalize();
      return { pos, tan, right, up };
    };

    const ISLANDS = [
      { id: 'town',    name: '潮光镇',     sub: 'Saltlight Town',  u: 0.00,  center: new THREE.Vector3(22, 6.0, 128),  rx: 34, rz: 24, yGround: 5.55,  whisper: '清晨的潮光镇醒了，海风吹过面包房的红瓦与晾衣绳。' },
      { id: 'cape',    name: '风车灯塔岬', sub: 'Lighthouse Cape', u: 0.255, center: new THREE.Vector3(134, 9.5, -4),  rx: 26, rz: 36, yGround: 9.05,  whisper: '红白灯塔守着云海航道，风车缓缓转出咸咸的海风。' },
      { id: 'meadow',  name: '瀑谷花田岛', sub: 'Cascade Meadow',  u: 0.50,  center: new THREE.Vector3(0, 12.0, -132), rx: 38, rz: 28, yGround: 11.55, whisper: '电车穿过瀑布的水雾，阳光在湿润石桥上折射出彩虹。' },
      { id: 'atelier', name: '夕照画坊岛', sub: 'Sunset Atelier',  u: 0.755, center: new THREE.Vector3(-134, 7.6, 2),  rx: 28, rz: 32, yGround: 7.15,  whisper: '画坊的老人总爱等黄昏，把整片金色海面留进画框里。' },
    ];

    const isNearStationU = (u, halfSpan = 0.013) =>
      ISLANDS.some(isl => { const d = Math.abs(u - isl.u); return Math.min(d, 1 - d) < halfSpan; });

    const isInsideIslandXZ = (x, z, shrink = 0.85) =>
      ISLANDS.some(isl => {
        const dx = (x - isl.center.x) / (isl.rx * shrink);
        const dz = (z - isl.center.z) / (isl.rz * shrink);
        return dx * dx + dz * dz < 1.0;
      });

    // ---------------------------------------------------------------
    // 2. Curved Stone-Arch Viaduct, Ballast, Twin Rails, Parapets (CORRECT WINDING + METRIC UVs!)
    // ---------------------------------------------------------------
    const viaductGroup = new THREE.Group();
    const SEG = 260;
    const deckPos = [], deckUv = [], deckIdx = [];
    const balPos = [], balUv = [], balIdx = [];
    const parPos = [], parUv = [], parIdx = [];
    const railLPos = [], railLUv = [], railLIdx = [];
    const railRPos = [], railRUv = [], railRIdx = [];
    const railHalf = 0.72;
    const uvScaleLen = totalLength / 4.2;

    const frames = [];
    for (let i = 0; i <= SEG; i++) frames.push(sampleFrame(i / SEG));

    for (let i = 0; i < SEG; i++) {
      const f0 = frames[i], f1 = frames[i + 1];
      const uMid = (i + 0.5) / SEG;
      const v0 = (i / SEG) * uvScaleLen, v1 = ((i + 1) / SEG) * uvScaleLen;

      // Deck slab: top y = -0.18, bottom y = -1.35, width = 5.6m (-2.8..+2.8)
      const dTopL0 = f0.pos.clone().addScaledVector(f0.right, -2.8).add(new THREE.Vector3(0, -0.18, 0));
      const dTopR0 = f0.pos.clone().addScaledVector(f0.right,  2.8).add(new THREE.Vector3(0, -0.18, 0));
      const dTopL1 = f1.pos.clone().addScaledVector(f1.right, -2.8).add(new THREE.Vector3(0, -0.18, 0));
      const dTopR1 = f1.pos.clone().addScaledVector(f1.right,  2.8).add(new THREE.Vector3(0, -0.18, 0));
      const dBotL0 = dTopL0.clone().add(new THREE.Vector3(0, -1.17, 0));
      const dBotR0 = dTopR0.clone().add(new THREE.Vector3(0, -1.17, 0));
      const dBotL1 = dTopL1.clone().add(new THREE.Vector3(0, -1.17, 0));
      const dBotR1 = dTopR1.clone().add(new THREE.Vector3(0, -1.17, 0));

      // Top (+UP), Left (-right), Right (+right), Bottom (-UP)
      pushQuad(deckPos, deckUv, deckIdx, dTopL0, dTopR0, dTopL1, dTopR1, 0, v0, 1.35, v1);
      pushQuad(deckPos, deckUv, deckIdx, dTopL1, dTopL0, dBotL1, dBotL0, v1, 0.35, v0, 0);
      pushQuad(deckPos, deckUv, deckIdx, dTopR0, dTopR1, dBotR0, dBotR1, v0, 0.35, v1, 0);
      pushQuad(deckPos, deckUv, deckIdx, dBotL1, dBotR1, dBotL0, dBotR0, 0, v1, 1.35, v0);

      // Gravel track ballast bed between parapets under sleepers (y = -0.16)
      const bL0 = f0.pos.clone().addScaledVector(f0.right, -1.45).add(new THREE.Vector3(0, -0.16, 0));
      const bR0 = f0.pos.clone().addScaledVector(f0.right,  1.45).add(new THREE.Vector3(0, -0.16, 0));
      const bL1 = f1.pos.clone().addScaledVector(f1.right, -1.45).add(new THREE.Vector3(0, -0.16, 0));
      const bR1 = f1.pos.clone().addScaledVector(f1.right,  1.45).add(new THREE.Vector3(0, -0.16, 0));
      pushQuad(balPos, balUv, balIdx, bL0, bR0, bL1, bR1, 0, v0 * 2.2, 1.4, v1 * 2.2);

      // Stone parapets: ALWAYS ordered left->right (-right to +right) so winding is uniform & outward!
      // Skip right parapet (+1) at station platforms so it never cuts across platform stone bases.
      const parSides = isNearStationU(uMid, 0.014) ? [-1] : [-1, 1];
      for (const s of parSides) {
        const inner = s < 0 ? -2.86 : 2.58;
        const outer = s < 0 ? -2.58 : 2.86;
        const pTL0 = f0.pos.clone().addScaledVector(f0.right, inner).add(new THREE.Vector3(0, 0.24, 0));
        const pTR0 = f0.pos.clone().addScaledVector(f0.right, outer).add(new THREE.Vector3(0, 0.24, 0));
        const pTL1 = f1.pos.clone().addScaledVector(f1.right, inner).add(new THREE.Vector3(0, 0.24, 0));
        const pTR1 = f1.pos.clone().addScaledVector(f1.right, outer).add(new THREE.Vector3(0, 0.24, 0));
        const pBL0 = pTL0.clone().add(new THREE.Vector3(0, -0.44, 0));
        const pBR0 = pTR0.clone().add(new THREE.Vector3(0, -0.44, 0));
        const pBL1 = pTL1.clone().add(new THREE.Vector3(0, -0.44, 0));
        const pBR1 = pTR1.clone().add(new THREE.Vector3(0, -0.44, 0));
        // Top (+UP), Left (-right), Right (+right)
        pushQuad(parPos, parUv, parIdx, pTL0, pTR0, pTL1, pTR1, 0, v0, 0.14, v1);
        pushQuad(parPos, parUv, parIdx, pTL1, pTL0, pBL1, pBL0, v1, 0.18, v0, 0);
        pushQuad(parPos, parUv, parIdx, pTR0, pTR1, pBR0, pBR1, v0, 0.18, v1, 0);
      }

      // Twin gleaming steel rails (top face EXACTLY at y = 0.0 -> tram wheel tread!)
      for (const [rPos, rUv, rIdx, s] of [[railLPos, railLUv, railLIdx, -1], [railRPos, railRUv, railRIdx, 1]]) {
        const hw = 0.048;
        const rL0 = f0.pos.clone().addScaledVector(f0.right, s * railHalf - hw);
        const rR0 = f0.pos.clone().addScaledVector(f0.right, s * railHalf + hw);
        const rL1 = f1.pos.clone().addScaledVector(f1.right, s * railHalf - hw);
        const rR1 = f1.pos.clone().addScaledVector(f1.right, s * railHalf + hw);
        const rbL0 = rL0.clone().add(new THREE.Vector3(0, -0.11, 0));
        const rbR0 = rR0.clone().add(new THREE.Vector3(0, -0.11, 0));
        const rbL1 = rL1.clone().add(new THREE.Vector3(0, -0.11, 0));
        const rbR1 = rR1.clone().add(new THREE.Vector3(0, -0.11, 0));
        pushQuad(rPos, rUv, rIdx, rL0, rR0, rL1, rR1, 0, v0, 0.2, v1);
        pushQuad(rPos, rUv, rIdx, rL1, rL0, rbL1, rbL0, 0, v1, 0.2, v0);
        pushQuad(rPos, rUv, rIdx, rR0, rR1, rbR0, rbR1, 0, v0, 0.2, v1);
      }
    }

    const mkBufMesh = (pos, uv, idx, mat, cast = true) => {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
      g.setIndex(idx); g.computeVertexNormals();
      const m = new THREE.Mesh(g, mat);
      m.receiveShadow = true; m.castShadow = cast;
      return m;
    };
    viaductGroup.add(
      mkBufMesh(deckPos, deckUv, deckIdx, mats.viaductStone, true),
      mkBufMesh(balPos, balUv, balIdx, mats.ballast, false),
      mkBufMesh(parPos, parUv, parIdx, mats.parapetWet, true),
      mkBufMesh(railLPos, railLUv, railLIdx, mats.railSteel, false),
      mkBufMesh(railRPos, railRUv, railRIdx, mats.railSteel, false)
    );

    // Instanced wooden sleepers (resting squarely on ballast, under rails!)
    const slCount = 620;
    const slGeo = new THREE.BoxGeometry(2.15, 0.08, 0.24);
    const sleepers = new THREE.InstancedMesh(slGeo, mats.wood, slCount);
    sleepers.receiveShadow = true; sleepers.castShadow = false;
    const dummy = new THREE.Object3D();
    for (let i = 0; i < slCount; i++) {
      const f = sampleFrame(i / slCount);
      dummy.position.copy(f.pos).add(new THREE.Vector3(0, -0.125, 0));
      dummy.scale.set(1, 1, 1);
      dummy.lookAt(dummy.position.clone().add(f.tan));
      dummy.updateMatrix();
      sleepers.setMatrixAt(i, dummy.matrix);
    }
    sleepers.instanceMatrix.needsUpdate = true;
    viaductGroup.add(sleepers);

    // Dynamic-height stone piers plunging solidly BELOW ocean surface (y = -28.0) & skipping island interiors!
    const pierPts = [];
    for (let i = 0; i < 52; i++) {
      const f = sampleFrame(i / 52);
      if (!isInsideIslandXZ(f.pos.x, f.pos.z, 0.86)) pierPts.push(f);
    }
    const pierGeo = new THREE.BoxGeometry(4.6, 1.0, 2.1);
    const piers = new THREE.InstancedMesh(pierGeo, mats.pierStone, pierPts.length);
    piers.castShadow = true; piers.receiveShadow = true;
    pierPts.forEach((f, i) => {
      const yTopP = f.pos.y - 1.25;
      const yBotP = -28.5;
      const h = yTopP - yBotP;
      dummy.position.set(f.pos.x, (yTopP + yBotP) * 0.5, f.pos.z);
      dummy.scale.set(1, h, 1);
      dummy.lookAt(dummy.position.clone().add(f.tan));
      dummy.updateMatrix();
      piers.setMatrixAt(i, dummy.matrix);
    });
    piers.instanceMatrix.needsUpdate = true;
    viaductGroup.add(piers);

    // Wooden catenary poles, arms, ceramic insulators, overhead sagging wire & warm lanterns!
    const poleCount = 30;
    const poleGeo = new THREE.CylinderGeometry(0.11, 0.15, 6.2, 7);
    const poles = new THREE.InstancedMesh(poleGeo, mats.wood, poleCount);
    poles.castShadow = true; poles.receiveShadow = true;
    const armGeo = new THREE.BoxGeometry(3.2, 0.10, 0.10);
    const arms = new THREE.InstancedMesh(armGeo, mats.wood, poleCount);
    arms.castShadow = true;
    const insGeo = new THREE.CylinderGeometry(0.08, 0.09, 0.24, 7);
    const insMat = new THREE.MeshStandardMaterial({ color: 0xe6efe9, roughness: 0.28, metalness: 0.08 });
    const insulators = new THREE.InstancedMesh(insGeo, insMat, poleCount);
    const bulbGeo = new THREE.SphereGeometry(0.13, 8, 6);
    const bulbMat = new THREE.MeshStandardMaterial({ color: 0xffe8a6, emissive: 0xffaa38, emissiveIntensity: 0.25 });
    const bulbs = new THREE.InstancedMesh(bulbGeo, bulbMat, poleCount);
    const viaductHalos = [];
    const wireAnchors = [];
    for (let i = 0; i < poleCount; i++) {
      const u = i / poleCount;
      const f = sampleFrame(u);
      const base = f.pos.clone().addScaledVector(f.right, -2.62);
      dummy.scale.set(1, 1, 1);
      dummy.position.set(base.x, base.y + 3.0, base.z);
      dummy.lookAt(dummy.position.clone().add(f.tan));
      dummy.updateMatrix(); poles.setMatrixAt(i, dummy.matrix);

      const armPos = f.pos.clone().addScaledVector(f.right, -1.08);
      dummy.position.set(armPos.x, armPos.y + 5.15, armPos.z);
      dummy.lookAt(dummy.position.clone().add(f.tan));
      dummy.updateMatrix(); arms.setMatrixAt(i, dummy.matrix);

      const tip = f.pos.clone().add(new THREE.Vector3(0, 5.02, 0));
      dummy.position.copy(tip); dummy.updateMatrix(); insulators.setMatrixAt(i, dummy.matrix);
      wireAnchors.push(tip.clone().add(new THREE.Vector3(0, -0.10, 0)));

      const bp = base.clone().addScaledVector(f.right, 0.52).add(new THREE.Vector3(0, 4.72, 0));
      dummy.position.copy(bp); dummy.updateMatrix(); bulbs.setMatrixAt(i, dummy.matrix);

      if (i % 2 === 0) {
        const sp = new THREE.Sprite(new THREE.SpriteMaterial({
          map: mats.warmHaloTex, transparent: true, opacity: 0.0,
          blending: THREE.AdditiveBlending, depthWrite: false
        }));
        sp.position.copy(bp); sp.scale.setScalar(2.6);
        viaductGroup.add(sp);
        viaductHalos.push(sp);
      }
    }
    viaductGroup.add(poles, arms, insulators, bulbs);

    // Subtle sagging overhead catenary wire connecting every pole insulator
    const wirePts = [];
    for (let i = 0; i < wireAnchors.length; i++) {
      const a = wireAnchors[i], b = wireAnchors[(i + 1) % wireAnchors.length];
      for (let s = 0; s < 4; s++) {
        const t = s / 4;
        const p = new THREE.Vector3().lerpVectors(a, b, t);
        p.y -= Math.sin(t * Math.PI) * 0.24;
        wirePts.push(p);
      }
    }
    wirePts.push(wireAnchors[0].clone());
    const wireGeo = new THREE.BufferGeometry().setFromPoints(wirePts);
    const wireLine = new THREE.Line(wireGeo, new THREE.LineBasicMaterial({ color: 0x363b40, transparent: true, opacity: 0.72 }));
    viaductGroup.add(wireLine);
    root.add(viaductGroup);

    // ---------------------------------------------------------------
    // 3. Camera-Centered Sky Dome, Stars & Molten-Gold Mirror Ocean (ZERO far-clip!)
    // ---------------------------------------------------------------
    const skyGeo = new THREE.SphereGeometry(620, 32, 20);
    const skyMat = new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false,
      uniforms: {
        uTop: { value: new THREE.Color(0x2472c2) },
        uMid: { value: new THREE.Color(0x76c0eb) },
        uHorizon: { value: new THREE.Color(0xd6eef8) },
        uBottom: { value: new THREE.Color(0x52a0bc) },
        uSunDir: { value: new THREE.Vector3(0.4, 0.55, -0.7).normalize() },
        uSunCol: { value: new THREE.Color(0xfff0c4) },
        uMoonDir: { value: new THREE.Vector3(-0.4, 0.35, -0.7).normalize() },
        uNight: { value: 0.0 },
      },
      vertexShader: `varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
      fragmentShader: `
        uniform vec3 uTop, uMid, uHorizon, uBottom, uSunDir, uSunCol, uMoonDir;
        uniform float uNight;
        varying vec3 vD;
        void main(){
          float h = vD.y;
          vec3 col = h >= 0.0
            ? mix(mix(uHorizon, uMid, smoothstep(0.0, 0.18, h)), uTop, smoothstep(0.15, 0.62, h))
            : mix(uHorizon, uBottom, smoothstep(0.0, -0.25, h));
          // Crisp realistic Sun disc + soft atmospheric corona
          float sd = max(dot(vD, uSunDir), 0.0);
          col += uSunCol * pow(sd, 12.0) * 0.28;
          col += uSunCol * pow(sd, 140.0) * 0.55;
          col += uSunCol * smoothstep(0.9990, 0.9996, sd) * 1.85;
          // Crisp Moon disc + gentle lunar glow (no dinner-plate!)
          float md = max(dot(vD, uMoonDir), 0.0);
          col += vec3(0.68, 0.80, 1.0) * pow(md, 18.0) * 0.22 * uNight;
          col += vec3(0.94, 0.97, 1.0) * smoothstep(0.9991, 0.99965, md) * 1.45 * uNight;
          gl_FragColor = vec4(col, 1.0);
        }`
    });
    const skyMesh = new THREE.Mesh(skyGeo, skyMat);
    skyMesh.frustumCulled = false;
    scene.add(skyMesh);

    const starCount = 720;
    const starPos = new Float32Array(starCount * 3);
    const rs = rng(991);
    for (let i = 0; i < starCount; i++) {
      const th = rs() * Math.PI * 2;
      const ph = Math.acos(0.08 + rs() * 0.92);
      const rad = 560;
      starPos[i * 3] = Math.sin(ph) * Math.cos(th) * rad;
      starPos[i * 3 + 1] = Math.cos(ph) * rad;
      starPos[i * 3 + 2] = Math.sin(ph) * Math.sin(th) * rad;
    }
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3));
    const starMat = new THREE.PointsMaterial({
      size: 2.6, map: mats.starTex, color: 0xfff8e6, transparent: true, opacity: 0.0,
      depthWrite: false, blending: THREE.AdditiveBlending, fog: false,
    });
    const stars = new THREE.Points(starGeo, starMat);
    stars.frustumCulled = false;
    scene.add(stars);

    // Custom GLSL Ocean Shader — Ghibli Turquoise Day / Molten-Gold Mirror Dusk / Moonlit Night!
    const oceanGeo = new THREE.CircleGeometry(950, 72);
    oceanGeo.rotateX(-Math.PI / 2);
    const oceanMat = new THREE.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 },
        uShallow: { value: new THREE.Color(0x2ca2ba) },
        uDeep: { value: new THREE.Color(0x15527a) },
        uSkyReflect: { value: new THREE.Color(0x9ed4f0) },
        uHorizon: { value: new THREE.Color(0xd6eef8) },
        uSunDir: { value: new THREE.Vector3(0.4, 0.55, -0.7).normalize() },
        uSunCol: { value: new THREE.Color(0xfff1cc) },
        uDuskGold: { value: 0.0 },
        uNight: { value: 0.0 },
      },
      vertexShader: `
        varying vec3 vWorld;
        void main(){
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorld = wp.xyz;
          gl_Position = projectionMatrix * viewMatrix * wp;
        }`,
      fragmentShader: `
        uniform float uTime, uDuskGold, uNight;
        uniform vec3 uShallow, uDeep, uSkyReflect, uHorizon, uSunDir, uSunCol;
        varying vec3 vWorld;
        void main(){
          vec2 p = vWorld.xz * 0.042;
          float w1 = sin(p.x * 2.1 + uTime * 0.85 + sin(p.y * 1.4 - uTime * 0.4));
          float w2 = cos(p.y * 2.9 - uTime * 0.72 + cos(p.x * 1.9 + uTime * 0.52));
          float w3 = sin((p.x * 1.3 - p.y * 0.9) * 5.8 + uTime * 1.45) * 0.45;
          float w4 = cos((p.x * 0.7 + p.y * 1.4) * 9.5 - uTime * 1.9) * 0.25;
          vec3 N = normalize(vec3((w1 + w3 + w4) * 0.115, 1.0, (w2 - w3 + w4) * 0.115));
          vec3 V = normalize(cameraPosition - vWorld);
          float dist = length(cameraPosition.xz - vWorld.xz);
          float fres = pow(1.0 - max(dot(N, V), 0.0), 3.4);

          vec3 base = mix(uShallow, uDeep, smoothstep(55.0, 320.0, dist));
          // Shadowed troughs vs warm gilded wave crests at dusk
          base *= mix(1.0, 0.34, uNight);
          vec3 duskRefl = mix(vec3(0.24, 0.22, 0.44), uSunCol * 1.18, smoothstep(-0.1, 0.85, fres));
          vec3 refl = mix(uSkyReflect, duskRefl, uDuskGold * 0.82);
          refl = mix(refl, vec3(0.10, 0.16, 0.32), uNight * 0.80);

          vec3 col = mix(base, refl, clamp(0.16 + fres * (0.58 + uDuskGold * 0.30), 0.0, 0.92));

          // Crisp dual-lobe sparkling sun/moon glitter path across waves
          vec3 H = normalize(normalize(uSunDir) + V);
          float ndh = max(dot(N, H), 0.0);
          float glintSharp = pow(ndh, 170.0) * (1.4 + uDuskGold * 3.0 + uNight * 1.1);
          float glintBroad = pow(ndh, 26.0) * (0.22 + uDuskGold * 0.95 + uNight * 0.25);
          col += uSunCol * (glintSharp + glintBroad);

          // Subtle sunlit sea-foam sparkle ripples in daytime
          float crest = smoothstep(0.95, 1.38, w1 + w2) * (1.0 - smoothstep(140.0, 420.0, dist));
          col += mix(vec3(0.85, 0.96, 1.0), uSunCol, uDuskGold) * crest * (0.14 * (1.0 - uNight * 0.8));

          // Soft atmospheric horizon blend far out (380m..880m)
          col = mix(col, uHorizon, smoothstep(380.0, 880.0, dist) * 0.88);
          gl_FragColor = vec4(col, 1.0);
        }`
    });
    const ocean = new THREE.Mesh(oceanGeo, oceanMat);
    ocean.position.y = -26;
    ocean.frustumCulled = false;
    scene.add(ocean);

    // Multi-puff fluffy clouds (1 draw call InstancedMesh, clear of waterfall drop!)
    const cloudInstGeo = createFluffyCloudGeo();
    const cloudCount = 135;
    const clouds = new THREE.InstancedMesh(cloudInstGeo, mats.cloud, cloudCount);
    const cloudData = [];
    const rc = rng(606);
    for (let i = 0; i < cloudCount; i++) {
      let ang, rad, x, z, y;
      for (let tries = 0; tries < 10; tries++) {
        ang = rc() * Math.PI * 2;
        rad = 68 + rc() * 270;
        x = Math.cos(ang) * rad; z = Math.sin(ang) * rad;
        if (Math.hypot(x + 12, z + 108) > 30) break; // keep waterfall drop clear!
      }
      y = i < 82 ? (-18.5 + rc() * 5.5) : (32 + rc() * 38);
      const sx = 8.5 + rc() * 14, sy = 5.0 + rc() * 5.5, sz = 7.0 + rc() * 11;
      cloudData.push({ ang, rad, y, sx, sy, sz, spd: (0.004 + rc() * 0.009) * (i % 2 ? 1 : -1) });
    }
    root.add(clouds);

    // Soft Fresnel Volumetric God-Rays high in open sky gaps (never intersecting lawns!)
    const rayMat = makeVolumetricBeamMat(0xfff0c4, 0.06, 2.3);
    const godRays = [];
    const rayAnchors = [
      new THREE.Vector3(58, 56, 78),
      new THREE.Vector3(168, 58, -42),
      new THREE.Vector3(-42, 62, -162),
      new THREE.Vector3(-164, 54, 48),
      new THREE.Vector3(82, 56, -124),
    ];
    for (const a of rayAnchors) {
      const rg = new THREE.CylinderGeometry(4.5, 22.0, 88, 16, 1, true);
      const rm = new THREE.Mesh(rg, rayMat);
      rm.position.copy(a);
      rm.rotation.z = 0.28; rm.rotation.x = 0.14;
      root.add(rm);
      godRays.push(rm);
    }

    // ---------------------------------------------------------------
    // 4. Four Themed Floating Islands + Stations + Vignettes + Interactables!
    // ---------------------------------------------------------------
    const interactables = [];
    const stationDoorsInfo = [];
    const windmills = [];
    const lighthouseBeacons = [];
    const townspeople = [];
    const riverLanterns = [];
    const worldGlowMats = []; // cloned Mat_WindowGlow / Mat_WarmLampGlow for day->night modulation!
    let easelCanvasTex = null;
    let fishermanBobber = null;
    let fishingLine = null;
    let islandCat = null;
    let islandCatTail = null;
    let kidChase = null;
    let catChase = null;
    let harborBellPivot = null;
    let harborBellSwing = 0;
    const bellStandPos = new THREE.Vector3(133.5, 9.05, -13);
    const warmWindowHalos = [];

    function collectWorldGlowMats(obj) {
      obj.traverse(o => {
        if (o.isMesh && o.material && (o.material.name.includes('WindowGlow') || o.material.name.includes('WarmLampGlow'))) {
          const isLamp = o.material.name.includes('WarmLampGlow');
          o.material = o.material.clone();
          worldGlowMats.push({ mat: o.material, isLamp });
        }
      });
    }

    function addHaloAt(pos, scale = 4.2) {
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({
        map: mats.warmHaloTex, transparent: true, opacity: 0.0,
        blending: THREE.AdditiveBlending, depthWrite: false
      }));
      sp.position.copy(pos); sp.scale.setScalar(scale);
      root.add(sp);
      warmWindowHalos.push(sp);
    }

    function placeStationAt(island) {
      const f = sampleFrame(island.u);
      const st = models.station ? models.station.clone(true) : new THREE.Group();
      collectWorldGlowMats(st);
      // Offset +1.66 right leaves a clean ~7.5cm boarding gap from tram footsteps!
      const pos = f.pos.clone().addScaledVector(f.right, 1.66).add(new THREE.Vector3(0, -0.05, 0));
      st.position.copy(pos);
      const m = new THREE.Matrix4().makeBasis(f.right, UP, f.tan.clone().negate());
      st.quaternion.setFromRotationMatrix(m);
      root.add(st);
      // Exterior warm lantern spill halos flanking canopy (clear of walls!)
      addHaloAt(pos.clone().addScaledVector(f.right, 0.35).addScaledVector(f.tan, -1.85).add(new THREE.Vector3(0, 2.82, 0)), 4.6);
      addHaloAt(pos.clone().addScaledVector(f.right, 0.35).addScaledVector(f.tan,  1.85).add(new THREE.Vector3(0, 2.82, 0)), 4.6);
      stationDoorsInfo.push({ islandId: island.id, u: island.u, pos, right: f.right, tan: f.tan, stationObj: st });
      return { f, st, pos };
    }

    function placeHouse(name, x, y, z, rotY, scale = 1.0) {
      const h = cloneHouse(models.town_houses, name);
      if (!h) return null;
      collectWorldGlowMats(h);
      h.position.set(x, y, z); h.rotation.y = rotY; h.scale.setScalar(scale);
      root.add(h);
      // Exterior facade glow halo (front direction -Z rotated by rotY)
      const fx = -Math.sin(rotY) * (3.1 * scale);
      const fz = -Math.cos(rotY) * (3.1 * scale);
      addHaloAt(new THREE.Vector3(x + fx, y + 2.4 * scale, z + fz), 5.8 * scale);
      return h;
    }

    // ---- ISLAND 1: 潮光镇 · Saltlight Town (u = 0.00)
    const isl1 = createFloatingIsland(mats, 34, 24, 30, 5.55, 11);
    isl1.position.set(22, 0, 128);
    root.add(isl1);
    const st1 = placeStationAt(ISLANDS[0]);
    placeHouse('House_Bakery', 10, 5.5, 134, 0.2, 1.05);
    placeHouse('House_Villa',  20, 5.55, 138, -0.35, 1.1); // grounded at 5.55!
    placeHouse('House_Cafe',   31, 5.5, 133, 0.45, 1.0);
    placeHouse('House_Bakery', 38, 5.4, 124, -1.1, 0.92);
    placeHouse('House_Cafe',    1, 5.4, 136, 0.65, 0.95);
    [[14, 5.5, 144, 'pine', 1.1], [27, 5.5, 145, 'sakura', 1.0], [42, 5.4, 132, 'broad', 1.05], [-4, 5.5, 130, 'pine', 0.95]].forEach(([x, y, z, t, s], k) => {
      const tr = createTree(mats, t, s, 200 + k); tr.position.set(x, y, z); root.add(tr);
    });
    // Interactive #1: Curled orange cat beside Saltlight Station steps
    const catPos = st1.pos.clone().addScaledVector(st1.f.right, 2.1).addScaledVector(st1.f.tan, -5.8).add(new THREE.Vector3(0, 0.72, 0));
    islandCat = new THREE.Group();
    const oCatMat = new THREE.MeshStandardMaterial({ color: 0xde8239, roughness: 0.78 });
    const cBody = new THREE.Mesh(new THREE.SphereGeometry(0.26, 12, 10), oCatMat);
    cBody.scale.set(1.0, 0.68, 1.3); cBody.position.y = 0.16;
    const cHead = new THREE.Mesh(new THREE.SphereGeometry(0.16, 10, 8), oCatMat);
    cHead.position.set(0, 0.30, 0.24);
    for (const sx of [-0.09, 0.09]) {
      const ear = new THREE.Mesh(new THREE.ConeGeometry(0.055, 0.12, 6), oCatMat);
      ear.position.set(sx, 0.44, 0.24); islandCat.add(ear);
    }
    islandCatTail = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.04, 0.34, 6), oCatMat);
    islandCatTail.position.set(0.12, 0.20, -0.22); islandCatTail.rotation.x = 0.9;
    islandCat.add(cBody, cHead, islandCatTail);
    islandCat.position.copy(catPos);
    root.add(islandCat);
    interactables.push({ id: 'cat', label: '轻抚橘猫', pos: catPos.clone(), radius: 4.5, doneCount: 0, node: islandCat });

    // Vignette: Child chasing cat in open plaza (clear of café wall!)
    kidChase = createPerson(0xd96846, 0xf2e3c2, 0.78);
    catChase = new THREE.Mesh(new THREE.SphereGeometry(0.20, 8, 6), oCatMat);
    catChase.scale.set(0.85, 0.75, 1.4);
    root.add(kidChase, catChase);
    // Townspeople standing cleanly on open boarding deck (zero bench/wall overlap!)
    [0.95, 1.15, 0.95].forEach((rOff, i) => {
      const tOff = [-3.8, 0.2, 3.8][i];
      const p = createPerson([0x3b6e87, 0xba5c42, 0x4b8262][i], i === 1 ? 0xe9cf8d : null, 1.0);
      p.position.copy(st1.pos.clone().addScaledVector(st1.f.right, rOff).addScaledVector(st1.f.tan, tOff).add(new THREE.Vector3(0, 0.72, 0)));
      p.rotation.y = Math.atan2(-st1.f.right.x, -st1.f.right.z);
      p.userData.home = p.position.clone(); p.userData.waveTimer = 0;
      root.add(p); townspeople.push(p);
    });

    // ---- ISLAND 2: 风车灯塔岬 · Windmill & Lighthouse Cape (u = 0.255)
    const isl2 = createFloatingIsland(mats, 26, 36, 32, 9.05, 22);
    isl2.position.set(134, 0, -4);
    root.add(isl2);
    placeStationAt(ISLANDS[1]);
    const lh = models.lighthouse ? models.lighthouse.clone(true) : new THREE.Group();
    collectWorldGlowMats(lh);
    lh.position.set(142, 9.0, -18); lh.rotation.y = -0.8;
    root.add(lh);
    const lhBeacon = lh.getObjectByName('LighthouseBeacon');
    const lhBeamGroup = new THREE.Group();
    if (lhBeacon) {
      const beamG = new THREE.ConeGeometry(14, 132, 20, 1, true);
      beamG.translate(0, -66, 0); beamG.rotateX(Math.PI / 2);
      const beamM = makeVolumetricBeamMat(0xffe69c, 0.08, 2.1);
      const b1 = new THREE.Mesh(beamG, beamM); b1.rotation.x = 0.09; // sweep downward across sea mist!
      const b2 = new THREE.Mesh(beamG, beamM); b2.rotation.y = Math.PI; b2.rotation.x = 0.09;
      lhBeamGroup.add(b1, b2);
      lhBeacon.add(lhBeamGroup);
      lighthouseBeacons.push({ group: lhBeamGroup, mat: beamM });
    }
    addHaloAt(new THREE.Vector3(142, 26.2, -18), 14.0);

    const wm = models.windmill ? models.windmill.clone(true) : new THREE.Group();
    collectWorldGlowMats(wm);
    wm.position.set(140, 9.0, 16); wm.rotation.y = -1.25;
    root.add(wm);
    const blades = wm.getObjectByName('WindmillBlades');
    if (blades) windmills.push(blades);

    // Wooden cloud-sea fishing jetty with sturdy support pilings + rocky tidepool below bobber!
    const pier = new THREE.Mesh(new THREE.BoxGeometry(12, 0.35, 3.0), mats.wood);
    pier.position.set(152, 8.95, 2); pier.receiveShadow = true; pier.castShadow = true;
    root.add(pier);
    for (const px of [147.2, 151.5, 156.5]) {
      for (const pz of [0.85, 3.15]) {
        const pile = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.20, 12.0, 7), mats.wood);
        pile.position.set(px, 3.1, pz); pile.castShadow = true; root.add(pile);
      }
    }
    const coveRock = new THREE.Mesh(new THREE.CylinderGeometry(3.8, 2.6, 1.4, 14), mats.cliff);
    coveRock.position.set(160.2, 6.75, 2.0); coveRock.receiveShadow = true; root.add(coveRock);
    const covePool = new THREE.Mesh(new THREE.CircleGeometry(3.2, 16), mats.lagoon);
    covePool.rotation.x = -Math.PI / 2; covePool.position.set(160.2, 7.49, 2.0); root.add(covePool);
    const fisher = createPerson(0x3f6b7c, 0xd8bd86, 1.0);
    fisher.position.set(156.5, 9.12, 2.0); fisher.rotation.y = Math.PI / 2;
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.05, 4.2, 6), mats.wood);
    rod.position.set(1.5, 1.85, 0); rod.rotation.z = -1.05;
    fisher.add(rod);
    root.add(fisher);
    fishermanBobber = new THREE.Mesh(new THREE.SphereGeometry(0.14, 8, 6), new THREE.MeshStandardMaterial({ color: 0xe6533c, roughness: 0.3 }));
    fishermanBobber.position.set(160.2, 7.62, 2.0);
    const lineGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(159.4, 11.4, 2.0), fishermanBobber.position]);
    fishingLine = new THREE.Line(lineGeo, new THREE.LineBasicMaterial({ color: 0xeef5f8, transparent: true, opacity: 0.65 }));
    root.add(fishermanBobber, fishingLine);

    // Interactive #2: Hanging bronze Harbor Bell
    const bStand = new THREE.Group();
    bStand.position.copy(bellStandPos);
    const postL = new THREE.Mesh(new THREE.BoxGeometry(0.22, 3.1, 0.22), mats.wood); postL.position.set(-0.9, 1.55, 0); postL.castShadow = true;
    const postR = postL.clone(); postR.position.x = 0.9;
    const cross = new THREE.Mesh(new THREE.BoxGeometry(2.3, 0.24, 0.24), mats.wood); cross.position.set(0, 3.05, 0); cross.castShadow = true;
    harborBellPivot = new THREE.Group(); harborBellPivot.position.set(0, 2.9, 0);
    const bellCone = new THREE.Mesh(new THREE.CylinderGeometry(0.20, 0.48, 0.72, 14), new THREE.MeshStandardMaterial({ color: 0xd49d3a, metalness: 0.85, roughness: 0.26 }));
    bellCone.position.y = -0.52; bellCone.castShadow = true;
    harborBellPivot.add(bellCone);
    bStand.add(postL, postR, cross, harborBellPivot);
    root.add(bStand);
    interactables.push({ id: 'harborBell', label: '敲响海港铜钟', pos: bellStandPos.clone(), radius: 4.8, doneCount: 0, node: bStand });

    [[138, 9.0, 24, 'pine', 1.2], [148, 9.0, -8, 'pine', 1.0], [134, 9.0, 12, 'broad', 0.95]].forEach(([x, y, z, t, s], k) => {
      const tr = createTree(mats, t, s, 260 + k); tr.position.set(x, y, z); root.add(tr);
    });

    // ---- ISLAND 3: 瀑谷花田岛 · Cascade Meadow (u = 0.50) — Sculpted Terraced Cliff + Soft Waterfall!
    const isl3 = createFloatingIsland(mats, 38, 28, 34, 11.55, 33);
    isl3.position.set(0, 0, -132);
    root.add(isl3);
    placeStationAt(ISLANDS[2]);

    // 3 overlapping terraced limestone crags anchored cleanly BEHIND station & track (z = -146..-154)
    const crags = [
      { x: -16, z: -148, rx: 14, rz: 9, h: 19, yTop: 30.0 },
      { x: -4,  z: -151, rx: 11, rz: 8, h: 15, yTop: 26.2 },
      { x: -26, z: -145, rx: 10, rz: 8, h: 14, yTop: 24.8 },
    ];
    crags.forEach((cr, k) => {
      const cg = new THREE.CylinderGeometry(cr.rx * 0.88, cr.rx, cr.h, 14, 2);
      const cp = cg.attributes.position;
      const rc2 = rng(340 + k);
      for (let i = 0; i < cp.count; i++) {
        const vx = cp.getX(i), vz = cp.getZ(i);
        const a = Math.atan2(vz, vx);
        const wob = 0.90 + 0.14 * Math.sin(a * 4 + k) + 0.08 * Math.cos(a * 7 - k) + (rc2() - 0.5) * 0.04;
        cp.setX(i, vx * wob); cp.setZ(i, vz * (cr.rz / cr.rx) * wob);
      }
      cg.computeVertexNormals();
      const rock = new THREE.Mesh(cg, mats.cliff);
      rock.position.set(cr.x, cr.yTop - cr.h * 0.5 - 0.6, cr.z);
      rock.receiveShadow = true; rock.castShadow = true;
      root.add(rock);

      const capG = new THREE.CylinderGeometry(cr.rx * 0.90, cr.rx * 0.93, 1.4, 14, 1);
      const capP = capG.attributes.position;
      for (let i = 0; i < capP.count; i++) {
        const vx = capP.getX(i), vz = capP.getZ(i);
        const a = Math.atan2(vz, vx);
        const wob = 0.90 + 0.14 * Math.sin(a * 4 + k) + 0.08 * Math.cos(a * 7 - k);
        capP.setX(i, vx * wob); capP.setZ(i, vz * (cr.rz / cr.rx) * wob);
      }
      capG.computeVertexNormals();
      const cap = new THREE.Mesh(capG, mats.grassLush);
      cap.position.set(cr.x, cr.yTop - 0.6, cr.z);
      cap.receiveShadow = true;
      root.add(cap);
    });
    // Pine grove perched solidly atop the terraced cliffs
    [[-22, 29.8, -149], [-14, 30.0, -147], [-4, 26.2, -152], [-27, 24.8, -145]].forEach(([x, y, z], k) => {
      const tr = createTree(mats, 'pine', 0.95, 310 + k); tr.position.set(x, y, z); root.add(tr);
    });

    // Clear lagoon tucked behind track & station (-15, -136, r=7.8) + overflow creek passing beneath viaduct!
    const lagoon = new THREE.Mesh(new THREE.CircleGeometry(7.8, 24), mats.lagoon);
    lagoon.rotation.x = -Math.PI / 2; lagoon.position.set(-15, 11.66, -136);
    root.add(lagoon);
    const creek = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 28.0), mats.lagoon);
    creek.rotation.x = -Math.PI / 2; creek.position.set(-12, 11.64, -121.0);
    root.add(creek);
    // Mossy boulders lining creek banks (avoiding viaduct track corridor z=-125..-119)
    for (let k = 0; k < 6; k++) {
      const bz = -109.5 - (k < 3 ? k * 3.1 : (k - 3) * 2.5 + 17.5);
      for (const sx of [-1, 1]) {
        const b = new THREE.Mesh(new THREE.DodecahedronGeometry(0.85 + (k % 2) * 0.28, 1), mats.cliff);
        b.position.set(-12 + sx * (2.85 + (k % 2) * 0.25), 11.72, bz);
        b.scale.set(1.25, 0.62, 1.1); b.receiveShadow = true; root.add(b);
      }
    }
    // Mossy boulders ringing lagoon edge
    for (let k = 0; k < 10; k++) {
      const a = (k / 10) * Math.PI * 2;
      if (Math.sin(a) > 0.45 && Math.abs(Math.cos(a)) < 0.6) continue; // leave creek channel open
      const b = new THREE.Mesh(new THREE.DodecahedronGeometry(0.95 + (k % 3) * 0.35, 1), mats.cliff);
      b.position.set(-15 + Math.cos(a) * 7.8, 11.82, -136 + Math.sin(a) * 7.2);
      b.scale.set(1.2, 0.72, 1.0); b.receiveShadow = true; root.add(b);
    }

    // Soft-edged custom-shader waterfalls: two cliff cascades into lagoon + uninterrupted cliff plunge to sea (-26.5)!
    const fall1 = new THREE.Mesh(new THREE.PlaneGeometry(6.8, 19.5), mats.waterFall);
    fall1.position.set(-13.0, 21.0, -140.2); fall1.rotation.y = 0.10;
    const fall2 = new THREE.Mesh(new THREE.PlaneGeometry(4.6, 15.5), mats.waterFall);
    fall2.position.set(-22.0, 18.8, -138.8); fall2.rotation.y = 0.32;
    const fallDrop = new THREE.Mesh(new THREE.PlaneGeometry(7.2, 38.6), mats.waterFall);
    fallDrop.position.set(-12.0, -7.4, -107.0); // top y=+11.9 -> bottom y=-26.7 (into ocean!)
    const lipMist = new THREE.Sprite(new THREE.SpriteMaterial({ map: mats.mistTex, transparent: true, opacity: 0.56, depthWrite: false }));
    lipMist.position.set(-12.0, 12.1, -107.8); lipMist.scale.set(10.5, 4.8, 1);
    root.add(fall1, fall2, fallDrop, lipMist);

    // Billowing waterfall mist veil across track & splash pool at sea surface
    const mistSprites = [];
    const rmist = rng(707);
    for (let i = 0; i < 18; i++) {
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({
        map: mats.mistTex, transparent: true, opacity: 0.30 + rmist() * 0.22, depthWrite: false
      }));
      const base = new THREE.Vector3(-18 + rmist() * 16, 12.2 + rmist() * 5.2, -132 + rmist() * 16);
      sp.position.copy(base);
      const s = 5.0 + rmist() * 5.5; sp.scale.set(s * 1.4, s, 1);
      sp.userData = { base, phase: rmist() * 10, s };
      root.add(sp); mistSprites.push(sp);
    }
    for (let i = 0; i < 6; i++) {
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({
        map: mats.mistTex, transparent: true, opacity: 0.48, depthWrite: false
      }));
      const base = new THREE.Vector3(-12 + (rmist() - 0.5) * 8, -24.5 + rmist() * 3.5, -107 + (rmist() - 0.5) * 4);
      sp.position.copy(base); sp.scale.set(11, 7, 1);
      sp.userData = { base, phase: rmist() * 10, s: 7 };
      root.add(sp); mistSprites.push(sp);
    }

    // Wildflower meadow strictly excluding track corridor, station, lagoon & cliff!
    const flGeo = new THREE.DodecahedronGeometry(0.24, 0);
    const flMat = new THREE.MeshStandardMaterial({ roughness: 0.78 });
    const flCols = [new THREE.Color(0xf4b6c2), new THREE.Color(0xffe17d), new THREE.Color(0x9bd7f2), new THREE.Color(0xffffff), new THREE.Color(0xee8a6e)];
    const rfl = rng(808);
    const flPositions = [];
    for (let attempt = 0; attempt < 900 && flPositions.length < 240; attempt++) {
      const a = rfl() * Math.PI * 2, rad = 4 + rfl() * 26;
      const fx = 6 + Math.cos(a) * rad, fz = -134 + Math.sin(a) * rad * 0.68;
      // Keep inside island 3 ellipse
      const ix = (fx - 0) / 34, iz = (fz + 132) / 24;
      if (ix * ix + iz * iz > 0.90) continue;
      // Exclude track corridor & creek
      if (fz > -126.5 && fz < -117.5) continue;
      if (Math.abs(fx + 12) < 4.5 && fz > -136 && fz < -108) continue;
      // Exclude lagoon & cliffs
      if (Math.hypot(fx + 15, fz + 136) < 9.2) continue;
      if (fz < -141 && fx < 4) continue;
      // Exclude station area
      if (fx > -9 && fx < 9 && fz > -131 && fz < -118) continue;
      flPositions.push([fx, fz]);
    }
    const flowers = new THREE.InstancedMesh(flGeo, flMat, flPositions.length);
    flPositions.forEach(([fx, fz], i) => {
      dummy.position.set(fx, 11.70, fz);
      dummy.scale.set(1, 0.55 + rfl() * 0.55, 1);
      dummy.rotation.set(0, rfl() * 6, 0);
      dummy.updateMatrix(); flowers.setMatrixAt(i, dummy.matrix);
      flowers.setColorAt(i, flCols[Math.floor(rfl() * flCols.length)]);
    });
    flowers.instanceMatrix.needsUpdate = true;
    if (flowers.instanceColor) flowers.instanceColor.needsUpdate = true;
    root.add(flowers);

    // Interactive #3: Lagoon Wooden Dock with 4 sturdy wooden support pilings!
    const dockPos = new THREE.Vector3(-7.8, 11.72, -132.5);
    const dock = new THREE.Group(); dock.position.copy(dockPos);
    const deck = new THREE.Mesh(new THREE.BoxGeometry(4.2, 0.24, 3.0), mats.wood); deck.castShadow = true; deck.receiveShadow = true;
    dock.add(deck);
    for (const px of [-1.7, 1.7]) {
      for (const pz of [-1.1, 1.1]) {
        const pile = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.13, 1.2, 6), mats.wood);
        pile.position.set(px, -0.55, pz); dock.add(pile);
      }
    }
    root.add(dock);
    interactables.push({ id: 'riverLantern', label: '放一盏河灯', pos: dockPos.clone(), radius: 5.2, doneCount: 0, node: dock });

    // ---- ISLAND 4: 夕照画坊岛 · Sunset Atelier Isle (u = 0.755)
    const isl4 = createFloatingIsland(mats, 28, 32, 30, 7.15, 44);
    isl4.position.set(-134, 0, 2);
    root.add(isl4);
    placeStationAt(ISLANDS[3]);
    placeHouse('House_Cafe',   -144, 7.15, -10, 1.35, 1.05);
    placeHouse('House_Bakery', -144, 7.15,  14, 1.72, 1.0);
    [[-138, 7.15, -20, 'sakura', 1.15], [-136, 7.15, 22, 'sakura', 1.1], [-150, 7.15, 4, 'pine', 1.05]].forEach(([x, y, z, t, s], k) => {
      const tr = createTree(mats, t, s, 410 + k); tr.position.set(x, y, z); root.add(tr);
    });

    // Interactive #4: Seaside Painter with Wooden Easel
    const easelPos = new THREE.Vector3(-135, 7.15, 12);
    const painter = createPerson(0x6c5178, 0xc75e42, 1.0);
    painter.position.set(-134.1, 7.15, 12.6); painter.rotation.y = -0.85;
    root.add(painter);
    const easel = new THREE.Group(); easel.position.copy(easelPos); easel.rotation.y = 0.65;
    const legL = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 2.2, 6), mats.wood); legL.position.set(-0.42, 1.0, 0); legL.rotation.z = -0.15; legL.castShadow = true;
    const legR = legL.clone(); legR.position.x = 0.42; legR.rotation.z = 0.15;
    const easelC = document.createElement('canvas'); easelC.width = 128; easelC.height = 96;
    const ectx = easelC.getContext('2d');
    const drawEasel = (vivid) => {
      const g = ectx.createLinearGradient(0, 0, 0, 96);
      g.addColorStop(0, vivid ? '#2b326c' : '#d8d2c6');
      g.addColorStop(0.55, vivid ? '#e88b58' : '#e6dfd2');
      g.addColorStop(1, vivid ? '#f5cb75' : '#cfc6b5');
      ectx.fillStyle = g; ectx.fillRect(0, 0, 128, 96);
      if (vivid) {
        ectx.fillStyle = '#3b6a7a'; ectx.fillRect(0, 62, 128, 34);
        ectx.fillStyle = '#fff0b8'; ectx.beginPath(); ectx.arc(64, 54, 14, 0, Math.PI * 2); ectx.fill();
        ectx.fillStyle = '#f8d278'; ectx.fillRect(54, 62, 20, 34);
        ectx.fillStyle = '#244736'; ectx.fillRect(10, 48, 22, 14);
      } else {
        ectx.strokeStyle = '#998f80'; ectx.strokeRect(12, 14, 104, 68);
      }
      if (easelCanvasTex) easelCanvasTex.needsUpdate = true;
    };
    easelCanvasTex = new THREE.CanvasTexture(easelC);
    easelCanvasTex.colorSpace = THREE.SRGBColorSpace;
    drawEasel(false);
    const canvasMesh = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.85, 0.05), new THREE.MeshStandardMaterial({ map: easelCanvasTex, roughness: 0.72 }));
    canvasMesh.position.set(0, 1.45, 0.08); canvasMesh.rotation.x = -0.18; canvasMesh.castShadow = true;
    easel.add(legL, legR, canvasMesh);
    root.add(easel);
    interactables.push({
      id: 'painter', label: '递上晴海蓝颜料', pos: easelPos.clone(), radius: 4.8, doneCount: 0, node: painter,
      onUse: () => { drawEasel(true); }
    });

    // Distant horizon silhouette islets topped with pine groves!
    [[-175, -180, 26, 22, -2], [188, -172, 30, 26, 2], [198, 165, 22, 18, 6], [-198, 152, 28, 24, 10]].forEach(([x, z, r, h, yT], k) => {
      const d = createFloatingIsland(mats, r, r * 0.85, h, yT, 800 + k);
      d.position.set(x, 0, z);
      for (let ti = 0; ti < 3; ti++) {
        const tr = createTree(mats, ti === 2 ? 'broad' : 'pine', 1.15, 850 + k * 7 + ti);
        tr.position.set((ti - 1) * 7.5, yT - 0.1, (ti % 2 === 0 ? -4 : 5));
        d.add(tr);
      }
      root.add(d);
    });

    // ---------------------------------------------------------------
    // 5. Three Blender Sky-Whales on Collision-Free Scenic Orbits!
    // ---------------------------------------------------------------
    const whales = [];
    const whalePaths = [
      { rx: 86,  rz: 88,  y: 13.5, phase: 0.9, spd:  0.046, scale: 1.12, hero: true },
      { rx: 194, rz: 190, y: 22.0, phase: 2.8, spd: -0.028, scale: 0.96, hero: false },
      { rx: 74,  rz: 76,  y: 24.5, phase: 4.6, spd:  0.036, scale: 0.78, hero: false },
    ];
    for (const wp of whalePaths) {
      const w = models.sky_whale ? models.sky_whale.clone(true) : new THREE.Group();
      w.scale.setScalar(wp.scale);
      const glowMeshes = [];
      w.traverse(o => {
        if (o.isMesh && o.material && o.material.name.includes('WhaleGlow')) {
          o.material = o.material.clone();
          glowMeshes.push(o.material);
        }
      });
      const tail = w.getObjectByName('WhaleTail');
      root.add(w);
      whales.push({ obj: w, tail, glowMeshes, ...wp, boost: 0 });
    }
    const spoutGeo = new THREE.SphereGeometry(0.45, 6, 5);
    const spoutMat = new THREE.MeshBasicMaterial({ color: 0xe6fbff, transparent: true, opacity: 0.72 });
    const spoutMeshes = [];
    for (let i = 0; i < 16; i++) {
      const m = new THREE.Mesh(spoutGeo, spoutMat); m.visible = false;
      m.userData = { vel: new THREE.Vector3(), life: 0 };
      root.add(m); spoutMeshes.push(m);
    }

    // ---------------------------------------------------------------
    // 6. 5 Blender Vintage Hot Air Balloons + Double Pastel Rainbow + Seagulls
    // ---------------------------------------------------------------
    const balloons = [];
    const rbal = rng(909);
    for (let i = 0; i < 5; i++) {
      const b = models.balloon ? models.balloon.clone(true) : new THREE.Group();
      const ang = (i / 5) * Math.PI * 2 + 0.4;
      const rad = 75 + (i % 2) * 85;
      const baseY = 26 + rbal() * 14;
      b.position.set(Math.cos(ang) * rad, baseY, Math.sin(ang) * rad);
      b.scale.setScalar(0.9 + rbal() * 0.35);
      const flameLights = [];
      b.traverse(o => {
        if (o.isMesh && o.material && o.material.name.includes('Burner')) {
          o.material = o.material.clone(); flameLights.push(o.material);
        }
      });
      addHaloAt(b.position.clone().add(new THREE.Vector3(0, 4.5, 0)), 8.5);
      root.add(b);
      balloons.push({ obj: b, ang, rad, baseY, spd: (0.015 + rbal() * 0.012) * (i % 2 ? 1 : -1), phase: rbal() * 6, flameLights });
    }

    // Double Pastel Rainbow Arch framed behind Cascade Meadow (true radial GLSL shader!)
    const makeRainbowMat = (alpha, rIn, rOut, flip = false) => new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
      uniforms: { uAlpha: { value: alpha }, uRIn: { value: rIn }, uROut: { value: rOut }, uFlip: { value: flip ? 1.0 : 0.0 } },
      vertexShader: `varying vec3 vPos; void main(){ vPos=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
      fragmentShader: `
        uniform float uAlpha, uRIn, uROut, uFlip; varying vec3 vPos;
        void main(){
          float rad = length(vPos.xy);
          float t = clamp((rad - uRIn) / (uROut - uRIn), 0.0, 1.0);
          if (uFlip > 0.5) t = 1.0 - t;
          vec3 c = mix(vec3(0.62,0.46,0.96), vec3(0.32,0.72,1.0), smoothstep(0.0,0.22,t));
          c = mix(c, vec3(0.40,0.92,0.68), smoothstep(0.22,0.42,t));
          c = mix(c, vec3(1.0,0.92,0.44), smoothstep(0.42,0.62,t));
          c = mix(c, vec3(1.0,0.64,0.36), smoothstep(0.62,0.82,t));
          c = mix(c, vec3(0.96,0.42,0.46), smoothstep(0.82,1.0,t));
          float edge = sin(t * 3.14159);
          float ang = atan(vPos.y, vPos.x);
          float ends = smoothstep(0.02, 0.28, ang) * smoothstep(3.12, 2.86, ang);
          gl_FragColor = vec4(c, edge * ends * uAlpha);
        }`
    });
    const rb1Mat = makeRainbowMat(0.48, 54.0, 62.0, false), rb2Mat = makeRainbowMat(0.26, 67.0, 73.0, true);
    const rb1 = new THREE.Mesh(new THREE.RingGeometry(54, 62, 56, 1, 0, Math.PI), rb1Mat);
    const rb2 = new THREE.Mesh(new THREE.RingGeometry(67, 73, 56, 1, 0, Math.PI), rb2Mat);
    const rbGroup = new THREE.Group();
    rbGroup.add(rb1, rb2);
    rbGroup.position.set(-8, 4, -172);
    rbGroup.rotation.y = 0.22;
    root.add(rbGroup);

    const gullCount = 18;
    const gulls = [];
    const wingGeo = new THREE.BoxGeometry(0.9, 0.04, 0.28);
    const gullMat = new THREE.MeshBasicMaterial({ color: 0xfffdf6 });
    for (let i = 0; i < gullCount; i++) {
      const gg = new THREE.Group();
      const lw = new THREE.Mesh(wingGeo, gullMat); lw.position.x = -0.45;
      const rw = new THREE.Mesh(wingGeo, gullMat); rw.position.x = 0.45;
      gg.add(lw, rw); root.add(gg);
      gulls.push({ obj: gg, lw, rw, ang: (i / gullCount) * Math.PI * 2, rad: 40 + (i % 4) * 32, y: 20 + (i % 5) * 4.5, spd: 0.14 + (i % 3) * 0.04, phase: i * 1.3 });
    }

    // ---------------------------------------------------------------
    // 7. Soft Gaussian Firefly Points + Twin Silk Ribbons Trailing Tram!
    // ---------------------------------------------------------------
    const fireflyCount = 420;
    const ffPos = new Float32Array(fireflyCount * 3);
    const ffPhase = new Float32Array(fireflyCount);
    const ffSize = new Float32Array(fireflyCount);
    const ffData = [];
    const rff = rng(1212);
    for (let i = 0; i < fireflyCount; i++) {
      const isRibbon = i < 160;
      const isl = ISLANDS[i % ISLANDS.length];
      ffPhase[i] = rff() * Math.PI * 2;
      ffSize[i] = isRibbon ? (130 + rff() * 90) : (95 + rff() * 85);
      ffData.push({
        isRibbon, side: (i % 2 === 0 ? -1 : 1), slot: i / 160,
        baseX: isl.center.x + (rff() - 0.5) * 52,
        baseY: isl.yGround + 1.4 + rff() * 9.0,
        baseZ: isl.center.z + (rff() - 0.5) * 48,
        phase: ffPhase[i],
      });
    }
    const ffGeo = new THREE.BufferGeometry();
    ffGeo.setAttribute('position', new THREE.BufferAttribute(ffPos, 3));
    ffGeo.setAttribute('aPhase', new THREE.BufferAttribute(ffPhase, 1));
    ffGeo.setAttribute('aSize', new THREE.BufferAttribute(ffSize, 1));
    const ffMat = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      uniforms: {
        uOpacity: { value: 0.0 },
        uTime: { value: 0.0 },
        uPixelRatio: { value: Math.min(window.devicePixelRatio || 1, 1.75) },
      },
      vertexShader: `
        attribute float aPhase;
        attribute float aSize;
        uniform float uTime, uPixelRatio;
        varying float vPulse;
        varying float vDistFade;
        void main() {
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          float dist = max(-mv.z, 1.0);
          vPulse = 0.45 + 0.55 * sin(uTime * 3.4 + aPhase);
          vDistFade = smoothstep(2.2, 7.5, dist) * smoothstep(140.0, 50.0, dist);
          gl_PointSize = clamp((aSize * uPixelRatio) / dist, 2.0, 15.0);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform float uOpacity;
        varying float vPulse;
        varying float vDistFade;
        void main() {
          vec2 c = gl_PointCoord - vec2(0.5);
          float r2 = dot(c, c) * 4.0;
          if (r2 > 1.0) discard;
          float glow = exp(-r2 * 7.5) + exp(-r2 * 2.2) * 0.48;
          vec3 col = mix(vec3(0.76, 0.94, 0.42), vec3(1.0, 0.96, 0.72), smoothstep(0.6, 0.0, r2));
          gl_FragColor = vec4(col, glow * vPulse * vDistFade * uOpacity);
        }`,
    });
    const fireflies = new THREE.Points(ffGeo, ffMat);
    fireflies.frustumCulled = false;
    root.add(fireflies);

    // ---------------------------------------------------------------
    // 8. Sunshower Rain Streaks
    // ---------------------------------------------------------------
    const rainCount = 450;
    const rainGeo = new THREE.CylinderGeometry(0.016, 0.016, 2.4, 4);
    const rainMat = new THREE.MeshBasicMaterial({ color: 0xeaf6ff, transparent: true, opacity: 0.0, depthWrite: false });
    const rainMesh = new THREE.InstancedMesh(rainGeo, rainMat, rainCount);
    const rainData = [];
    const rr = rng(1414);
    for (let i = 0; i < rainCount; i++) {
      rainData.push({ ox: (rr() - 0.5) * 70, oy: rr() * 38, oz: (rr() - 0.5) * 70, spd: 26 + rr() * 14 });
    }
    root.add(rainMesh);

    // ---------------------------------------------------------------
    // 9. Player-Launched Paper Sky & River Lanterns (pool of 36, clean isRiver reset!)
    // ---------------------------------------------------------------
    const skyLanterns = [];
    const slanGeo = new THREE.CylinderGeometry(0.32, 0.24, 0.62, 8);
    const slanMat = new THREE.MeshStandardMaterial({
      color: 0xffd284, emissive: 0xff9434, emissiveIntensity: 2.0, roughness: 0.45
    });
    for (let i = 0; i < 36; i++) {
      const m = new THREE.Mesh(slanGeo, slanMat);
      m.visible = false;
      m.userData = { vel: new THREE.Vector3(), age: 0, phase: i * 0.7, isRiver: false };
      root.add(m); skyLanterns.push(m);
    }
    let nextSkyLantern = 0;

    function launchSkyLantern(origin) {
      const l = skyLanterns[nextSkyLantern++ % skyLanterns.length];
      l.visible = true;
      l.userData.isRiver = false; // prevent pool state leak from river lanterns!
      l.position.copy(origin).add(new THREE.Vector3((Math.random() - 0.5) * 1.4, 2.6, (Math.random() - 0.5) * 1.4));
      l.userData.vel.set((Math.random() - 0.5) * 0.9, 1.85 + Math.random() * 0.7, (Math.random() - 0.5) * 0.9);
      l.userData.age = 0;
    }

    function releaseRiverLantern() {
      const l = skyLanterns[nextSkyLantern++ % skyLanterns.length];
      l.visible = true;
      l.position.set(-11.5 + (Math.random() - 0.5) * 1.6, 11.95, -133.5);
      l.userData.vel.set(-0.15, 0.0, 1.15);
      l.userData.age = 0;
      l.userData.isRiver = true;
      riverLanterns.push(l);
    }

    // ---------------------------------------------------------------
    // 10. 12 Optional 「潮光碎片」 (golden contrast kept in daytime!)
    // ---------------------------------------------------------------
    const shards = [];
    const shGeo = new THREE.OctahedronGeometry(0.62, 0);
    const shRingGeo = new THREE.TorusGeometry(0.96, 0.055, 6, 20);
    const shMat = new THREE.MeshStandardMaterial({
      color: 0xffd778, emissive: 0xe8a432, emissiveIntensity: 0.55, metalness: 0.55, roughness: 0.16
    });
    for (let i = 0; i < 12; i++) {
      const u = (i * (1 / 12) + 0.045) % 1;
      const f = sampleFrame(u);
      const grp = new THREE.Group();
      grp.add(new THREE.Mesh(shGeo, shMat), new THREE.Mesh(shRingGeo, shMat));
      const offset = (i % 2 === 0 ? 1 : -1) * 3.4;
      grp.position.copy(f.pos).addScaledVector(f.right, offset).add(new THREE.Vector3(0, 3.0, 0));
      root.add(grp);
      shards.push({ grp, collected: false, phase: i * 0.8 });
    }

    // Bell ripple golden ring expanding from tram or harbor bell
    const rippleMesh = new THREE.Mesh(
      new THREE.RingGeometry(0.8, 1.35, 36),
      new THREE.MeshBasicMaterial({ color: 0xffe296, transparent: true, opacity: 0.0, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false })
    );
    rippleMesh.rotation.x = -Math.PI / 2;
    root.add(rippleMesh);
    let rippleAge = 99;

    function triggerBellRipple(pos) {
      rippleMesh.position.copy(pos).add(new THREE.Vector3(0, 1.4, 0));
      rippleAge = 0;
      // Only swing the Cape harbor bell when rung near Lighthouse Cape!
      if (pos.distanceTo(bellStandPos) < 18.0) harborBellSwing = 1.0;
      whales.forEach(w => {
        w.boost = 5.5;
        const p = w.obj.position.clone().add(new THREE.Vector3(0, 2.8, 0));
        spoutMeshes.forEach((sm, k) => {
          sm.visible = true;
          sm.position.copy(p);
          sm.userData.vel.set((Math.random() - 0.5) * 4.5, 5.5 + Math.random() * 4.5, (Math.random() - 0.5) * 4.5);
          sm.userData.life = 1.6 + k * 0.06;
        });
      });
      townspeople.forEach(tp => tp.userData.waveTimer = 4.0);
    }

    // ---------------------------------------------------------------
    // 11. World Update Loop
    // ---------------------------------------------------------------
    function updateWorld(dt, elapsed, ctx) {
      const t = ctx.timeOfDay;
      const sunAngle = (t - 0.25) * Math.PI * 2;
      const sunY = Math.sin(sunAngle);
      const dayW = THREE.MathUtils.clamp((sunY + 0.12) / 0.55, 0, 1);
      const duskW = Math.exp(-Math.pow((t - 0.74) / 0.075, 2)) + Math.exp(-Math.pow((t - 0.27) / 0.065, 2)) * 0.75;
      const nightW = THREE.MathUtils.clamp(1.0 - (sunY + 0.18) / 0.42, 0, 1);
      const duskClamped = THREE.MathUtils.clamp(duskW, 0, 1);

      const sunDir = new THREE.Vector3(Math.cos(sunAngle) * 0.78, Math.max(0.06, Math.abs(sunY) * 0.85), -0.62).normalize();
      if (sunY < 0) sunDir.y = -0.25;
      // Place dusk sun cleanly low over western-north sea horizon for dazzling golden mirror sea!
      if (duskClamped > 0.35 && t > 0.5) {
        const w = THREE.MathUtils.clamp((duskClamped - 0.35) / 0.5, 0, 1);
        sunDir.lerp(new THREE.Vector3(-0.76, 0.10, -0.64).normalize(), w).normalize();
      }
      const moonDir = new THREE.Vector3(0.45, Math.max(0.32, Math.abs(sunY) * 0.65), -0.82).normalize();

      // Crisp Ghibli azure day / apricot-indigo dusk / deep tranquil night
      const cTopDay = new THREE.Color(0x2472c2), cTopDusk = new THREE.Color(0x212958), cTopNight = new THREE.Color(0x091026);
      const cMidDay = new THREE.Color(0x76c0eb), cMidDusk = new THREE.Color(0x7a5285), cMidNight = new THREE.Color(0x132042);
      const cHorDay = new THREE.Color(0xd6eef8), cHorDusk = new THREE.Color(0xf2a16b), cHorNight = new THREE.Color(0x23345b);

      const top = cTopNight.clone().lerp(cTopDay, dayW).lerp(cTopDusk, duskClamped * 0.88);
      const mid = cMidNight.clone().lerp(cMidDay, dayW).lerp(cMidDusk, duskClamped * 0.88);
      const hor = cHorNight.clone().lerp(cHorDay, dayW).lerp(cHorDusk, duskClamped * 0.94);

      const fogColor = new THREE.Color(0x1d2b4e)
        .lerp(new THREE.Color(0xcde8f5), dayW)
        .lerp(new THREE.Color(0xdfa27a), duskClamped * 0.85);

      // Keep sky dome, stars & ocean centered on camera so horizon & sky never clip!
      if (ctx.camPos) {
        skyMesh.position.copy(ctx.camPos);
        stars.position.copy(ctx.camPos);
        ocean.position.set(ctx.camPos.x, -26, ctx.camPos.z);
      }

      skyMat.uniforms.uTop.value.copy(top);
      skyMat.uniforms.uMid.value.copy(mid);
      skyMat.uniforms.uHorizon.value.copy(hor);
      skyMat.uniforms.uBottom.value.copy(hor.clone().multiplyScalar(0.68));
      skyMat.uniforms.uSunDir.value.copy(sunDir.y > 0.02 ? sunDir : new THREE.Vector3(-0.76, 0.08, -0.64).normalize());
      skyMat.uniforms.uMoonDir.value.copy(moonDir);
      skyMat.uniforms.uNight.value = nightW;
      skyMat.uniforms.uSunCol.value.setHex(duskClamped > 0.35 ? 0xffcf82 : 0xfff5d4);

      starMat.opacity = Math.max(0, nightW * 0.96 - ctx.weatherMix.mist * 0.5);

      oceanMat.uniforms.uTime.value = elapsed;
      oceanMat.uniforms.uDuskGold.value = duskClamped;
      oceanMat.uniforms.uNight.value = nightW;
      oceanMat.uniforms.uSkyReflect.value.copy(mid.clone().lerp(hor, 0.55));
      oceanMat.uniforms.uHorizon.value.copy(fogColor);
      oceanMat.uniforms.uSunDir.value.copy(sunDir.y > 0.04 ? sunDir : moonDir);
      oceanMat.uniforms.uSunCol.value.setHex(duskClamped > 0.3 ? 0xffc86e : nightW > 0.6 ? 0xaecaff : 0xfff1cc);

      // Painterly cloud tinting
      mats.cloud.color.copy(new THREE.Color(0xfffaf2).lerp(new THREE.Color(0xf4ba96), duskClamped * 0.78).lerp(new THREE.Color(0x28385c), nightW * 0.82));
      mats.cloud.emissive.setHex(duskClamped > 0.3 ? 0xc46b48 : 0x16223a);
      mats.cloud.emissiveIntensity = duskClamped * 0.22 + (1 - nightW) * 0.04;

      // Soft waterfall animation
      mats.waterFall.uniforms.uTime.value = elapsed;

      // Dynamic WET STONE glossy reflections during sunshower or near Cascade Meadow waterfall
      const distFall = ctx.tramPos.distanceTo(new THREE.Vector3(-12, 12, -122));
      const inWaterfallMist = THREE.MathUtils.clamp(1.0 - distFall / 24.0, 0, 1);
      const wetness = Math.max(ctx.weatherMix.rain, inWaterfallMist);
      mats.parapetWet.roughness = THREE.MathUtils.lerp(0.84, 0.11, wetness);
      mats.parapetWet.metalness = THREE.MathUtils.lerp(0.05, 0.38, wetness);
      mats.viaductStone.roughness = THREE.MathUtils.lerp(0.84, 0.20, ctx.weatherMix.rain * 0.85);

      mistSprites.forEach(sp => {
        const p = sp.userData;
        sp.position.y = p.base.y + Math.sin(elapsed * 0.7 + p.phase) * 0.9;
        sp.position.x = p.base.x + Math.cos(elapsed * 0.4 + p.phase) * 1.2;
      });

      const rbTarget = Math.max(ctx.weatherMix.rainbow * 0.60, inWaterfallMist * 0.34 * (1 - nightW));
      rb1Mat.uniforms.uAlpha.value = rbTarget * (1 - nightW * 0.88);
      rb2Mat.uniforms.uAlpha.value = rbTarget * 0.56 * (1 - nightW * 0.88);

      // Soft Fresnel god-rays
      rayMat.uniforms.uOpacity.value = (0.045 + duskClamped * 0.09) * (1.0 - nightW * 0.94) * (1.0 - ctx.weatherMix.mist * 0.35);
      rayMat.uniforms.uColor.value.setHex(duskClamped > 0.35 ? 0xffc882 : 0xfff2cc);

      // World GLB windows & lamps: cool reflective glass in daytime -> cozy amber glow at dusk/night!
      const glowW = THREE.MathUtils.clamp(duskClamped * 0.85 + nightW * 1.0, 0, 1);
      bulbMat.emissiveIntensity = 0.22 + glowW * 2.4;
      worldGlowMats.forEach(entry => {
        if (entry.isLamp) {
          entry.mat.color.setHex(glowW > 0.25 ? 0xffdf96 : 0xf4ead2);
          entry.mat.emissive.setHex(0xffae44);
          entry.mat.emissiveIntensity = 0.15 + glowW * 2.8;
        } else {
          const c = new THREE.Color(0x4b6e84).lerp(new THREE.Color(0xffd27c), glowW);
          entry.mat.color.copy(c);
          entry.mat.emissive.setHex(0xffb44c);
          entry.mat.emissiveIntensity = 0.06 + glowW * 2.0;
        }
      });

      // Shards softer in daylight so facets read clearly
      shMat.emissiveIntensity = 0.45 + duskClamped * 0.55 + nightW * 1.05;

      const warmGlowAlpha = THREE.MathUtils.clamp(duskClamped * 0.72 + nightW * 0.92 + ctx.weatherMix.mist * 0.22, 0, 0.92);
      warmWindowHalos.forEach(sp => { sp.material.opacity = warmGlowAlpha * 0.52; });
      viaductHalos.forEach(sp => { sp.material.opacity = warmGlowAlpha * 0.72; });

      for (let i = 0; i < cloudCount; i++) {
        const c = cloudData[i];
        c.ang += c.spd * dt * 0.15;
        dummy.position.set(Math.cos(c.ang) * c.rad, c.y, Math.sin(c.ang) * c.rad);
        dummy.scale.set(c.sx, c.sy, c.sz);
        dummy.rotation.set(0, c.ang, 0);
        dummy.updateMatrix();
        clouds.setMatrixAt(i, dummy.matrix);
      }
      clouds.instanceMatrix.needsUpdate = true;

      windmills.forEach(b => { b.rotation.z -= dt * 0.52; });
      lighthouseBeacons.forEach(lb => {
        lb.group.rotation.y += dt * 0.42;
        lb.mat.uniforms.uOpacity.value = 0.03 + nightW * 0.20 + duskClamped * 0.14;
      });

      whales.forEach((w, idx) => {
        w.boost = Math.max(0, w.boost - dt);
        const a = w.phase + elapsed * w.spd * (1 + w.boost * 0.15);
        const wx = Math.cos(a) * w.rx;
        const wz = Math.sin(a) * w.rz;
        const wy = w.y + Math.sin(elapsed * 0.55 + idx * 2) * 3.4 + (w.boost > 0 ? Math.sin(w.boost) * 2.0 : 0);
        w.obj.position.set(wx, wy, wz);
        const tx = Math.cos(a + (w.spd > 0 ? 0.08 : -0.08)) * w.rx;
        const tz = Math.sin(a + (w.spd > 0 ? 0.08 : -0.08)) * w.rz;
        w.obj.lookAt(tx, wy + Math.cos(elapsed * 0.55 + idx * 2) * 0.4, tz);
        w.obj.rotateY(Math.PI);
        if (w.tail) w.tail.rotation.x = Math.sin(elapsed * 2.2 + idx) * 0.28;
        w.glowMeshes.forEach(gm => { gm.emissiveIntensity = 0.4 + nightW * 2.6 + duskClamped * 1.3 + w.boost * 0.6; });
      });
      spoutMeshes.forEach(sm => {
        if (!sm.visible) return;
        sm.userData.life -= dt;
        if (sm.userData.life <= 0) { sm.visible = false; return; }
        sm.userData.vel.y -= 8.5 * dt;
        sm.position.addScaledVector(sm.userData.vel, dt);
        sm.scale.setScalar(0.5 + sm.userData.life * 0.6);
      });

      balloons.forEach(b => {
        b.ang += b.spd * dt * 0.15;
        b.obj.position.set(Math.cos(b.ang) * b.rad, b.baseY + Math.sin(elapsed * 0.45 + b.phase) * 2.4, Math.sin(b.ang) * b.rad);
        b.obj.rotation.y += dt * 0.08;
        b.flameLights.forEach(fm => { fm.emissiveIntensity = 1.4 + Math.sin(elapsed * 5 + b.phase) * 0.6 + nightW * 2.2; });
      });

      gulls.forEach(g => {
        g.ang += g.spd * dt;
        g.obj.position.set(Math.cos(g.ang) * g.rad, g.y + Math.sin(elapsed * 1.1 + g.phase) * 1.8, Math.sin(g.ang) * g.rad);
        g.obj.rotation.y = -g.ang;
        const flap = Math.sin(elapsed * 5.2 + g.phase) * 0.55;
        g.lw.rotation.z = flap; g.rw.rotation.z = -flap;
      });

      // Child chasing cat in open plaza (clear of Café!)
      if (kidChase && catChase) {
        const ca = elapsed * 0.85;
        catChase.position.set(18.5 + Math.cos(ca) * 3.6, 5.75 + Math.abs(Math.sin(elapsed * 8)) * 0.22, 129.0 + Math.sin(ca) * 2.4);
        catChase.rotation.y = -ca;
        const ka = ca - 0.55;
        kidChase.position.set(18.5 + Math.cos(ka) * 3.6, 5.55 + Math.abs(Math.sin(elapsed * 8)) * 0.08, 129.0 + Math.sin(ka) * 2.4);
        kidChase.rotation.y = -ka;
      }
      if (islandCatTail) islandCatTail.rotation.z = Math.sin(elapsed * 3.2) * 0.35;
      if (fishermanBobber && fishingLine) {
        fishermanBobber.position.y = 7.58 + Math.sin(elapsed * 2.4) * 0.14;
        fishingLine.geometry.attributes.position.array[4] = fishermanBobber.position.y;
        fishingLine.geometry.attributes.position.needsUpdate = true;
      }
      townspeople.forEach((tp, idx) => {
        if (tp.userData.waveTimer > 0) {
          tp.userData.waveTimer -= dt;
          tp.userData.arm.rotation.z = -2.4 + Math.sin(elapsed * 9) * 0.4;
        } else {
          tp.userData.arm.rotation.z = -0.28 + Math.sin(elapsed * 1.4 + idx) * 0.08;
        }
      });
      if (harborBellSwing > 0.01) {
        harborBellSwing *= Math.exp(-dt * 1.4);
        harborBellPivot.rotation.z = Math.sin(elapsed * 9.5) * harborBellSwing * 0.55;
      }

      // Soft luminous Gaussian firefly twin ribbons (0 in daytime!)
      const ffVis = THREE.MathUtils.clamp((duskClamped * 0.78 + nightW * 0.98) * (1.0 - ctx.weatherMix.rain * 0.5), 0, 1);
      ffMat.uniforms.uOpacity.value = ffVis;
      ffMat.uniforms.uTime.value = elapsed;
      if (ffVis > 0.01) {
        const posArr = ffGeo.attributes.position.array;
        for (let i = 0; i < fireflyCount; i++) {
          const d = ffData[i];
          if (d.isRibbon && ctx.tramPos) {
            const back = d.slot * 26.0 - 2.0;
            const wave = Math.sin(elapsed * 2.4 + d.slot * 8.5) * 1.15;
            const spread = 2.4 + Math.sin(elapsed * 1.6 + i) * 0.55;
            posArr[i * 3]     = ctx.tramPos.x - ctx.tramTan.x * back + ctx.tramRight.x * d.side * spread;
            posArr[i * 3 + 1] = ctx.tramPos.y + 1.85 + wave + d.slot * 2.0;
            posArr[i * 3 + 2] = ctx.tramPos.z - ctx.tramTan.z * back + ctx.tramRight.z * d.side * spread;
          } else {
            posArr[i * 3]     = d.baseX + Math.sin(elapsed * 0.7 + d.phase) * 2.2;
            posArr[i * 3 + 1] = d.baseY + Math.cos(elapsed * 1.1 + d.phase) * 1.3;
            posArr[i * 3 + 2] = d.baseZ + Math.cos(elapsed * 0.6 + d.phase) * 2.2;
          }
        }
        ffGeo.attributes.position.needsUpdate = true;
      }

      rainMat.opacity = ctx.weatherMix.rain * 0.48;
      if (rainMat.opacity > 0.01 && ctx.camPos) {
        for (let i = 0; i < rainCount; i++) {
          const rd = rainData[i];
          rd.oy -= rd.spd * dt;
          if (rd.oy < -6) rd.oy = 32;
          dummy.position.set(ctx.camPos.x + rd.ox, rd.oy, ctx.camPos.z + rd.oz);
          dummy.rotation.set(0.08, 0, 0.14);
          dummy.scale.set(1, 1, 1);
          dummy.updateMatrix();
          rainMesh.setMatrixAt(i, dummy.matrix);
        }
        rainMesh.instanceMatrix.needsUpdate = true;
      }

      skyLanterns.forEach(l => {
        if (!l.visible) return;
        l.userData.age += dt;
        l.position.addScaledVector(l.userData.vel, dt);
        l.position.x += Math.sin(elapsed * 1.2 + l.userData.phase) * 0.35 * dt;
        if (l.userData.isRiver && l.position.z > -108.5) l.userData.vel.y = -2.2;
        if (l.userData.age > 42 || l.position.y > 75 || l.position.y < -15) l.visible = false;
      });

      shards.forEach(s => {
        if (s.collected) return;
        s.grp.rotation.y += dt * 1.3;
        s.grp.position.y += Math.sin(elapsed * 2.2 + s.phase) * dt * 0.25;
      });

      if (rippleAge < 2.2) {
        rippleAge += dt;
        rippleMesh.scale.setScalar(1 + rippleAge * 14.0);
        rippleMesh.material.opacity = Math.max(0, 0.65 * (1 - rippleAge / 2.2));
      } else {
        rippleMesh.material.opacity = 0;
      }

      return { dayW, duskW: duskClamped, nightW, sunDir, moonDir, inWaterfallMist, sunHorizon: hor, fogColor };
    }

    return {
      root, mats, curve, totalLength, sampleFrame, ISLANDS,
      interactables, stationDoorsInfo, whales, shards, skyLanterns,
      launchSkyLantern, releaseRiverLantern, triggerBellRipple, updateWorld,
    };
  }

  window.SaltlightWorld = { createWorld, createPerson, makeVolumetricBeamMat };
})();
