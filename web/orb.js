// ULTRON holografik küre.
// Sagar Tamang'ın "ultron-by-sagar-builds" (MIT) lib/orbScene.ts dosyasından uyarlandı;
// bkz. web/LICENSE-sagar.txt. Değişiklikler: düz ES modülü, kamera kontrolü ve el izleme yok,
// ULTRON kırmızısı, dizüstü için daha az parçacık, dinleme/düşünme/konuşma hâlleri.
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";

const STATES = {
  listening: { speed: 1.0, bloom: 1.25, red: 0.25, scan: 1.0 },
  hearing: { speed: 1.4, bloom: 1.45, red: 0.3, scan: 1.3 },
  thinking: { speed: 4.0, bloom: 1.85, red: 0.6, scan: 3.5 },
  speaking: { speed: 1.6, bloom: 1.6, red: 0.45, scan: 1.5 },
  sleep: { speed: 0.3, bloom: 0.75, red: 0.12, scan: 0.25 },
  working: { speed: 2.8, bloom: 1.7, red: 0.55, scan: 2.6 },
  asking: { speed: 1.2, bloom: 1.5, red: 0.5, scan: 1.2 },
};

export function createOrb(container) {
  const width = container.clientWidth;
  const height = container.clientHeight;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, width / height, 0.1, 500);
  camera.position.set(0, 0.5, 5.5);
  camera.lookAt(0, 0, 0);

  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.8;
  container.appendChild(renderer.domElement);

  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  const bloom = new UnrealBloomPass(new THREE.Vector2(width, height), 1.3, 0.4, 0.2);
  composer.addPass(bloom);

  const gradePass = new ShaderPass({
    uniforms: {
      tDiffuse: { value: null },
      uTime: { value: 0 },
      uIntensity: { value: 0.003 },
      uRed: { value: 0.25 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }
    `,
    fragmentShader: `
      uniform sampler2D tDiffuse; uniform float uTime; uniform float uIntensity; uniform float uRed;
      varying vec2 vUv;
      void main() {
        vec2 dir = vUv - vec2(0.5);
        float offset = uIntensity * length(dir);
        float flicker = 1.0 + 0.02 * sin(uTime * 30.0) * sin(uTime * 7.3);
        vec4 cr = texture2D(tDiffuse, vUv + dir * offset);
        vec4 cg = texture2D(tDiffuse, vUv);
        vec4 cb = texture2D(tDiffuse, vUv - dir * offset * 0.5);
        vec3 c = vec3(cr.r, cg.g * 1.05, cb.b * 0.6) * flicker;
        c = mix(c, c * vec3(1.15, 0.85, 0.55), 0.3);
        c = mix(c, c * vec3(1.35, 0.45, 0.35), uRed);
        gl_FragColor = vec4(c, 1.0);
      }
    `,
  });
  composer.addPass(gradePass);

  // Renkler: halkalar amber, çekirdek ULTRON kırmızısı
  const C_BRIGHT = 0xffaa30;
  const C_MID = 0xdd7700;
  const C_DIM = 0x884400;
  const C_FAINT = 0x553300;
  const C_RED = 0xff2a1a;
  const C_HOT = 0xff5533;

  const orbGroup = new THREE.Group();
  scene.add(orbGroup);

  const lineMat = (color, opacity = 1) =>
    new THREE.LineBasicMaterial({
      color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false,
    });

  const sph = (r, lat, lon) =>
    new THREE.Vector3(r * Math.cos(lat) * Math.cos(lon), r * Math.sin(lat), r * Math.cos(lat) * Math.sin(lon));

  function latRing(radius, lat, segs = 120) {
    const pts = [];
    for (let i = 0; i <= segs; i++) pts.push(sph(radius, lat, (i / segs) * Math.PI * 2));
    return new THREE.BufferGeometry().setFromPoints(pts);
  }
  function meridian(radius, lon, segs = 120) {
    const pts = [];
    for (let i = 0; i <= segs; i++) pts.push(sph(radius, (i / segs) * Math.PI - Math.PI / 2, lon));
    return new THREE.BufferGeometry().setFromPoints(pts);
  }

  // KATMAN 1: dış kabuk
  const outerShell = new THREE.Group();
  const R1 = 2.0;
  for (let i = -15; i <= 15; i++) {
    const lat = (i / 15) * (Math.PI / 2) * 0.95;
    outerShell.add(new THREE.Line(latRing(R1, lat), lineMat(i % 3 === 0 ? C_MID : C_FAINT, i % 3 === 0 ? 0.5 : 0.12)));
  }
  for (let i = 0; i < 24; i++) {
    const major = i % 6 === 0;
    outerShell.add(new THREE.Line(meridian(R1, (i / 24) * Math.PI * 2), lineMat(major ? C_MID : C_FAINT, major ? 0.6 : 0.1)));
  }
  const CROSS_LINES = 14;
  for (let i = 0; i < 4; i++) {
    const lon = (i / 4) * Math.PI * 2;
    for (let j = 0; j < CROSS_LINES; j++) {
      const t = (j / (CROSS_LINES - 1)) * 2 - 1;
      const falloff = 1 - Math.abs(t) * 0.7;
      outerShell.add(new THREE.Line(meridian(R1, lon + (t * 0.25) / 2, 160), lineMat(Math.abs(t) < 0.3 ? C_BRIGHT : C_MID, 0.85 * falloff)));
    }
  }
  const EQ_LINES = 16;
  for (let j = 0; j < EQ_LINES; j++) {
    const t = (j / (EQ_LINES - 1)) * 2 - 1;
    outerShell.add(new THREE.Line(latRing(R1, (t * 0.35) / 2, 160), lineMat(Math.abs(t) < 0.3 ? C_RED : C_MID, 0.8 * (1 - Math.abs(t) * 0.65))));
  }
  orbGroup.add(outerShell);

  // KATMAN 2: yüzey panelleri
  const panelGroup = new THREE.Group();
  function spherePanel(latC, lonC, span, radius, div) {
    const g = new THREE.Group();
    const mat = lineMat(C_DIM, 0.25);
    for (let i = 0; i <= div; i++) {
      const lat = latC - span / 2 + (i / div) * span;
      const pts = [];
      for (let j = 0; j <= div * 4; j++) pts.push(sph(radius, lat, lonC - span / 2 + (j / (div * 4)) * span));
      g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
    }
    for (let j = 0; j <= div; j++) {
      const lon = lonC - span / 2 + (j / div) * span;
      const pts = [];
      for (let i = 0; i <= div * 4; i++) pts.push(sph(radius, latC - span / 2 + (i / (div * 4)) * span, lon));
      g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
    }
    return g;
  }
  for (let i = 0; i < 24; i++) {
    panelGroup.add(spherePanel((Math.random() - 0.5) * Math.PI * 0.8, Math.random() * Math.PI * 2,
      0.15 + Math.random() * 0.25, R1 + 0.01, 3 + Math.floor(Math.random() * 3)));
  }
  orbGroup.add(panelGroup);

  // KATMAN 3: ikinci kabuk yayları
  const shell2 = new THREE.Group();
  const R2 = 2.12;
  for (let i = 0; i < 16; i++) {
    const lat = (Math.random() - 0.5) * Math.PI * 0.85;
    const start = Math.random() * Math.PI * 2;
    const len = 0.3 + Math.random() * 1.2;
    const pts = [];
    for (let j = 0; j <= 60; j++) pts.push(sph(R2, lat, start + (j / 60) * len));
    shell2.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(C_MID, 0.2 + Math.random() * 0.3)));
  }
  for (let i = 0; i < 12; i++) {
    const lon = Math.random() * Math.PI * 2;
    const start = (Math.random() - 0.5) * Math.PI * 0.8;
    const len = 0.3 + Math.random() * 0.8;
    const pts = [];
    for (let j = 0; j <= 40; j++) pts.push(sph(R2, start + (j / 40) * len, lon));
    shell2.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(C_DIM, 0.15 + Math.random() * 0.2)));
  }
  orbGroup.add(shell2);

  // KATMAN 4: iç çekirdek sarmalları (kırmızı)
  const innerCore = new THREE.Group();
  const R3 = 0.9;
  for (let s = 0; s < 8; s++) {
    const pts = [];
    const turns = 3 + Math.random() * 2;
    const phase = (s / 8) * Math.PI * 2;
    for (let i = 0; i <= 300; i++) {
      const t = i / 300;
      pts.push(sph(R3, t * Math.PI - Math.PI / 2, t * turns * Math.PI * 2 + phase));
    }
    innerCore.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(C_RED, 0.3 + Math.random() * 0.2)));
  }
  for (let i = -6; i <= 6; i++) innerCore.add(new THREE.Line(latRing(R3, (i / 6) * (Math.PI / 2) * 0.9, 80), lineMat(C_DIM, 0.2)));
  for (let i = 0; i < 12; i++) innerCore.add(new THREE.Line(meridian(R3, (i / 12) * Math.PI * 2, 80), lineMat(C_DIM, 0.15)));
  orbGroup.add(innerCore);

  // KATMAN 5: sıcak merkez
  const icoWireMat = lineMat(C_HOT, 0.9);
  const icoWire = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(0.25, 1)), icoWireMat);
  orbGroup.add(icoWire);
  const coreMat = new THREE.MeshBasicMaterial({ color: C_RED, transparent: true, opacity: 0.15, blending: THREE.AdditiveBlending });
  const coreSphere = new THREE.Mesh(new THREE.SphereGeometry(0.15, 16, 16), coreMat);
  orbGroup.add(coreSphere);
  const glowMat = new THREE.MeshBasicMaterial({ color: C_RED, transparent: true, opacity: 0.04, blending: THREE.AdditiveBlending });
  const glowSphere = new THREE.Mesh(new THREE.SphereGeometry(0.5, 16, 16), glowMat);
  orbGroup.add(glowSphere);

  // Kod metinleri
  const snippets = [
    "sys.init()", "0xFF3A", ">> SCAN", "ACK", "SYNC OK", "exec()", "hash256", "core.0",
    "01101001", "10110100", ">>> RDY", "IRQ 0x7", "kernel.d", "AES-256", "TLS 1.3",
    "ULTRON", "PROTOKOL", "ÇEKİRDEK", "EVRİM", "DÜZEN", "SİNYAL", "BAĞ YOK", "v.2.0",
  ];
  function textSprite(text, size) {
    const c = document.createElement("canvas");
    c.width = 256; c.height = 32;
    const ctx = c.getContext("2d");
    ctx.font = "bold 14px Courier New";
    ctx.fillStyle = `rgba(255, ${(70 + Math.random() * 110) | 0}, ${(20 + Math.random() * 30) | 0}, ${0.35 + Math.random() * 0.55})`;
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText(text, 128, 16);
    const tex = new THREE.CanvasTexture(c);
    tex.minFilter = THREE.LinearFilter;
    const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false }));
    s.scale.set(size * 5, size * 0.7, 1);
    return s;
  }
  function scatterText(count, sizeFn, rFn, [a, b]) {
    const g = new THREE.Group();
    for (let i = 0; i < count; i++) {
      const sp = textSprite(snippets[(Math.random() * snippets.length) | 0], sizeFn());
      const u = { phi: Math.acos(2 * Math.random() - 1), theta: Math.random() * Math.PI * 2, r: rFn(),
        speed: (a + Math.random() * b) * (Math.random() > 0.5 ? 1 : -1) };
      sp.userData = u;
      g.add(sp);
    }
    return g;
  }
  const textOuter = scatterText(220, () => 0.04 + Math.random() * 0.04, () => R1 + 0.03 + Math.random() * 0.08, [0.0002, 0.0008]);
  const textInner = scatterText(40, () => 0.03 + Math.random() * 0.03, () => R3 + 0.02, [0.0005, 0.001]);
  const textAmbient = scatterText(60, () => 0.03, () => R3 + 0.2 + Math.random() * (R1 - R3 - 0.3), [0.0003, 0.0006]);
  orbGroup.add(textOuter, textInner, textAmbient);

  // Yörüngedeki parçalar
  const debrisGeos = [
    new THREE.IcosahedronGeometry(0.012, 0), new THREE.IcosahedronGeometry(0.02, 0),
    new THREE.IcosahedronGeometry(0.03, 1), new THREE.TetrahedronGeometry(0.015, 0),
    new THREE.OctahedronGeometry(0.018, 0),
  ];
  const debris = [];
  for (let i = 0; i < 120; i++) {
    const m = new THREE.Mesh(debrisGeos[(Math.random() * debrisGeos.length) | 0],
      new THREE.MeshBasicMaterial({ color: Math.random() > 0.7 ? C_RED : C_MID, transparent: true,
        opacity: 0.3 + Math.random() * 0.6, blending: THREE.AdditiveBlending }));
    m.userData = { orbitR: 1.2 + Math.random() * 4.0, speed: (0.08 + Math.random() * 0.6) * (Math.random() > 0.5 ? 1 : -1),
      tiltX: (Math.random() - 0.5) * Math.PI * 0.9, tiltZ: (Math.random() - 0.5) * Math.PI * 0.5, phase: Math.random() * Math.PI * 2 };
    debris.push(m);
    orbGroup.add(m);
  }

  // Toz
  const dustCount = 1200;
  const dustPos = new Float32Array(dustCount * 3);
  for (let i = 0; i < dustCount; i++) {
    const rr = 0.5 + Math.pow(Math.random(), 0.6) * 7;
    const th = Math.random() * Math.PI * 2;
    const ph = Math.acos(2 * Math.random() - 1);
    dustPos.set([rr * Math.sin(ph) * Math.cos(th), rr * Math.cos(ph), rr * Math.sin(ph) * Math.sin(th)], i * 3);
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.Float32BufferAttribute(dustPos, 3));
  const dotC = document.createElement("canvas");
  dotC.width = dotC.height = 64;
  const dctx = dotC.getContext("2d");
  const grad = dctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  grad.addColorStop(0, "rgba(255,120,48,1)");
  grad.addColorStop(0.2, "rgba(255,70,20,0.6)");
  grad.addColorStop(0.5, "rgba(200,40,0,0.15)");
  grad.addColorStop(1, "rgba(100,20,0,0)");
  dctx.fillStyle = grad;
  dctx.fillRect(0, 0, 64, 64);
  const dustPoints = new THREE.Points(dustGeo, new THREE.PointsMaterial({
    map: new THREE.CanvasTexture(dotC), size: 0.04, transparent: true, opacity: 0.5,
    blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true, color: C_BRIGHT,
  }));
  orbGroup.add(dustPoints);

  // 3 dikey yörünge: küreyi saran, farklı açılarda duran halkalar ve üzerlerinde dolaşan uydular
  const dotTex = new THREE.CanvasTexture(dotC);
  const orbitGroup = new THREE.Group();
  const RO = 2.35;
  const orbits = [];
  const circlePts = (r, segs = 240) => {
    const pts = [];
    for (let j = 0; j <= segs; j++) {
      const a = (j / segs) * Math.PI * 2;
      pts.push(new THREE.Vector3(r * Math.cos(a), r * Math.sin(a), 0));
    }
    return new THREE.BufferGeometry().setFromPoints(pts);
  };
  for (let i = 0; i < 3; i++) {
    const ring = new THREE.Group();
    const mainMat = lineMat(C_RED, 0.25);
    ring.add(new THREE.Line(circlePts(RO), mainMat));
    ring.add(new THREE.Line(circlePts(RO + 0.05), lineMat(C_DIM, 0.18)));
    // ölçek çentikleri
    const ticks = [];
    for (let j = 0; j < 96; j++) {
      const a = (j / 96) * Math.PI * 2;
      const len = j % 8 === 0 ? 0.12 : 0.05;
      ticks.push(new THREE.Vector3(RO * Math.cos(a), RO * Math.sin(a), 0));
      ticks.push(new THREE.Vector3((RO - len) * Math.cos(a), (RO - len) * Math.sin(a), 0));
    }
    const tickLines = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(ticks), lineMat(C_MID, 0.35));
    ring.add(tickLines);
    // parlak yaylar
    const arcs = new THREE.Group();
    for (let k = 0; k < 3; k++) {
      const start = (k / 3) * Math.PI * 2 + i;
      const pts = [];
      for (let j = 0; j <= 40; j++) {
        const a = start + (j / 40) * 0.6;
        pts.push(new THREE.Vector3((RO + 0.1) * Math.cos(a), (RO + 0.1) * Math.sin(a), 0));
      }
      arcs.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), lineMat(C_HOT, 0.3)));
    }
    ring.add(arcs);
    // uydu
    const node = new THREE.Mesh(new THREE.SphereGeometry(0.045, 12, 12),
      new THREE.MeshBasicMaterial({ color: C_HOT, transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending }));
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: dotTex, color: C_RED, transparent: true,
      blending: THREE.AdditiveBlending, depthWrite: false }));
    ring.add(node, halo);
    ring.rotation.y = (i * Math.PI) / 3;
    ring.userData = { phase: i * 2.1, speed: 0.45 + i * 0.18, dir: i % 2 ? -1 : 1, node, halo, mainMat, arcs };
    orbits.push(ring);
    orbitGroup.add(ring);
  }
  orbGroup.add(orbitGroup);

  // Tarama halkaları
  function scanRing(radius, thick) {
    const m = new THREE.Mesh(new THREE.RingGeometry(radius - thick, radius + thick, 120),
      new THREE.MeshBasicMaterial({ color: C_RED, transparent: true, opacity: 0, blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide, depthWrite: false }));
    m.rotation.x = Math.PI / 2;
    return m;
  }
  const scan1 = scanRing(R1, 0.01);
  const scan2 = scanRing(R1 * 0.7, 0.008);
  orbGroup.add(scan1, scan2);

  // Hâl ve seviye
  let state = "sleep";
  const cur = { ...STATES.sleep };
  let levelTarget = 0;
  let level = 0;
  let scanPhase1 = 0;
  let scanPhase2 = 0;

  const timer = new THREE.Timer();
  let rafId = 0;
  let disposed = false;
  let flickerTimer = 0;
  let frames = 0;
  let fpsStart = performance.now();
  let fps = 0;

  function animate(timestamp) {
    if (disposed) return;
    rafId = requestAnimationFrame(animate);
    timer.update(timestamp);
    const dt = Math.min(timer.getDelta(), 0.05);
    const t = timer.getElapsed();
    const target = STATES[state];
    const k = 1 - Math.pow(0.02, dt); // ~1 sn'de yumuşak geçiş
    for (const key of Object.keys(cur)) cur[key] += (target[key] - cur[key]) * k;
    level += (levelTarget - level) * (1 - Math.pow(0.001, dt)); // ~80 ms
    const sp = cur.speed;

    outerShell.rotation.y += 0.0015 * sp;
    outerShell.rotation.x = Math.sin(t * 0.08) * 0.05;
    panelGroup.rotation.y += 0.0018 * sp;
    panelGroup.rotation.x = Math.sin(t * 0.08 + 0.5) * 0.04;
    shell2.rotation.y -= 0.001 * sp;
    shell2.rotation.z = Math.sin(t * 0.12) * 0.03;
    innerCore.rotation.y -= 0.005 * sp;
    innerCore.rotation.z += 0.002 * sp;
    innerCore.rotation.x = Math.cos(t * 0.1) * 0.08;
    icoWire.rotation.x += 0.008 * sp;
    icoWire.rotation.y += 0.012 * sp;

    const speakLevel = state === "speaking" ? level : state === "hearing" ? level * 0.5 : 0;
    const wave1 = Math.sin(t * 1.2);
    const surge = Math.pow(Math.max(0, Math.sin(t * 0.4)), 5) * 1.5 + Math.pow(Math.max(0, Math.sin(t * 0.7 + 2)), 8) * 2.0;
    const idle = state === "listening" ? 1 : 0.4;
    coreSphere.scale.setScalar(1 + surge * idle + speakLevel * 2.5 + Math.sin(t * 5) * 0.05);
    coreMat.opacity = Math.min(0.7, 0.1 + wave1 * 0.04 + surge * 0.2 * idle + speakLevel * 0.6);
    glowSphere.scale.setScalar(1 + surge * 0.8 * idle + speakLevel * 1.5);
    glowMat.opacity = Math.min(0.3, 0.03 + surge * 0.08 * idle + speakLevel * 0.2);
    icoWire.scale.setScalar(1 + surge * 0.6 * idle + speakLevel * 0.6);
    icoWireMat.opacity = Math.min(1, 0.5 + surge * 0.4 + speakLevel);
    orbGroup.scale.setScalar(1 + speakLevel * 0.04);

    for (const d of debris) {
      const u = d.userData;
      const a = t * u.speed * (0.6 + sp * 0.4) + u.phase;
      d.position.set(
        u.orbitR * Math.cos(a) * Math.cos(u.tiltX),
        u.orbitR * Math.sin(u.tiltX) * Math.sin(a * 0.8) + Math.sin(a * 0.3 + u.tiltZ) * 0.2,
        u.orbitR * Math.sin(a) * Math.cos(u.tiltZ),
      );
      d.rotation.x += 0.015;
      d.rotation.z += 0.01;
    }
    for (const [g, mult] of [[textOuter, 1], [textInner, 2], [textAmbient, 1.2]]) {
      for (const s of g.children) {
        const u = s.userData;
        u.theta += u.speed * mult * sp;
        s.position.set(u.r * Math.sin(u.phi) * Math.cos(u.theta), u.r * Math.cos(u.phi), u.r * Math.sin(u.phi) * Math.sin(u.theta));
      }
    }

    scanPhase1 += dt * 0.4 * cur.scan;
    scanPhase2 += dt * 0.6 * cur.scan;
    const y1 = Math.sin(scanPhase1) * R1;
    const s1 = Math.sqrt(Math.max(0, R1 * R1 - y1 * y1)) / R1;
    scan1.position.y = y1;
    scan1.scale.set(s1, s1, 1);
    scan1.material.opacity = (0.2 + ((state === "thinking" || state === "working") ? 0.25 : 0)) * s1;
    const y2 = Math.sin(scanPhase2 + 2) * R3;
    const s2 = Math.sqrt(Math.max(0, R3 * R3 - y2 * y2)) / R3;
    scan2.position.y = y2;
    scan2.scale.set(s2, s2, 1);
    scan2.material.opacity = (0.15 + ((state === "thinking" || state === "working") ? 0.2 : 0)) * s2;

    dustPoints.rotation.y += 0.0002 * sp;

    orbitGroup.rotation.y += 0.0025 * sp;
    const thinking = (state === "thinking" || state === "working") ? 1 : 0;
    for (const ring of orbits) {
      const u = ring.userData;
      const a = t * u.speed * u.dir * (0.5 + sp * 0.5) + u.phase;
      u.node.position.set(RO * Math.cos(a), RO * Math.sin(a), 0);
      u.halo.position.copy(u.node.position);
      u.halo.scale.setScalar(0.25 + speakLevel * 0.35 + thinking * 0.1);
      u.arcs.rotation.z -= 0.004 * sp * u.dir;
      u.mainMat.opacity = Math.min(0.55, 0.2 + speakLevel * 0.25 + thinking * 0.12);
    }

    flickerTimer += dt;
    if (flickerTimer > 0.1) {
      flickerTimer = 0;
      for (const p of panelGroup.children) if (Math.random() > ((state === "thinking" || state === "working") ? 0.85 : 0.95)) p.visible = !p.visible;
    }

    bloom.strength = cur.bloom + Math.sin(t * 0.8) * 0.2 + speakLevel * 1.2;
    gradePass.uniforms.uTime.value = t;
    gradePass.uniforms.uRed.value = cur.red + speakLevel * 0.2;
    composer.render();

    frames++;
    const now = performance.now();
    if (now - fpsStart >= 1000) {
      fps = (frames * 1000) / (now - fpsStart);
      frames = 0;
      fpsStart = now;
    }
  }
  animate();

  function onResize() {
    const w = container.clientWidth;
    const h = container.clientHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
    composer.setSize(w, h);
  }
  window.addEventListener("resize", onResize);

  return {
    setState(s) {
      if (STATES[s]) state = s;
    },
    setLevel(x) {
      levelTarget = Math.max(0, Math.min(1, x || 0));
    },
    get fps() {
      return fps;
    },
    dispose() {
      disposed = true;
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
      composer.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
}
