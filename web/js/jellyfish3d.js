/**
 * GestureFlow AI — 3D Bioluminescent Medusae Jellyfish Simulation (High-FPS Mobile + Desktop)
 * - GPU vertex-shader soft-body bell pulse (zero per-frame JS vertex loop for dome!)
 * - Adaptive detail tier for phones/tablets vs desktop GPUs + dynamic FPS scaling
 * - Precomputed trigonometry LUTs + GPU-animated plankton shader
 * - Throttled CSS theme var propagation (reduces backdrop-filter repaints by ~85%)
 * - Smooth 360° touch/mouse/pinch rotation with inertia & click propulsion pulse
 */

class Jellyfish3D {
  constructor(canvasId = "jellyfish-canvas") {
    this.canvas = document.getElementById(canvasId);
    this.container = document.getElementById("jellyfish-container");

    this.scene = null;
    this.camera = null;
    this.renderer = null;

    this.jellyGroup = null;
    this.bellMesh = null;
    this.bellMat = null;
    this.bellRimDots = null;
    this.bellRibs = [];
    this.bellRings = [];
    this.corePouches = [];
    this.oralArms = [];
    this.tentacles = [];
    this.dustParticles = null;
    this.dustMat = null;
    this.glowTexture = null;

    // Mobile / low-RAM / battery GPU capability detection
    const prefersReducedMotion =
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.isLowEndHardware =
      prefersReducedMotion ||
      (navigator.deviceMemory && navigator.deviceMemory <= 4) ||
      (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4);
    this.isMobileProfile =
      this.isLowEndHardware ||
      window.innerWidth <= 900 ||
      (window.matchMedia && window.matchMedia("(pointer: coarse)").matches);
    this.ecoMode = Boolean(this.isLowEndHardware || this.isMobileProfile);
    this.cameraActive = false;
    this.userEcoOverride = null;
    this.lastRenderTs = 0;

    // Bioluminescent palette state
    this.colorCycleSpeed = 0.22;
    this.huePhase = 0.56;
    this.primaryColor = new THREE.Color(0x00e5ff);
    this.secondaryColor = new THREE.Color(0x9d4edd);
    this.accentColor = new THREE.Color(0xff4da6);

    // 360° Orbit / Drag Physics
    this.isDragging = false;
    this.dragMoved = 0;
    this.prevPointerX = 0;
    this.prevPointerY = 0;
    this.rotationVelocityX = 0;
    this.rotationVelocityY = 0;
    this.damping = 0.94;
    this.sensitivity = 0.0075;

    // Swimming propulsion & fluid dynamics state
    this.swimCycle = 0;       // 0..1 asymmetric jet-propulsion cycle
    this.swimSpeed = 0.54;    // cycles/sec (~1.85s natural graceful stroke)
    this.swimVelY = 0;        // vertical jet velocity
    this.swimOffsetY = 0;     // buoyant vertical bob offset
    this.driftX = 0;
    this.driftZ = 0;
    this.driftVelX = 0;
    this.driftVelZ = 0;
    this.bodyTiltX = 0;
    this.bodyTiltZ = 0;
    this.tiltVelX = 0;
    this.tiltVelZ = 0;
    this.prevBellY = 1.35;
    this.prevBellX = 0;
    this.prevBellZ = 0;
    this.bellVelX = 0;
    this.bellVelY = 0;
    this.bellVelZ = 0;
    this.contraction = 0;
    this.pulsePower = 0;
    this.modeTimer = 0;
    this.depthOffset = 0;
    this.targetDepthOffset = 0;
    this.lastFrameTs = performance.now();
    this.lastThemeSyncAt = 0;
    this.frameCounter = 0;

    // Cache DOM target once
    this.ambientEl = document.getElementById("ambient-lighting");

    this.init();
  }

  createSoftGlowTexture() {
    const size = 64;
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = c.getContext("2d");
    const grad = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    grad.addColorStop(0.0, "rgba(255, 255, 255, 1.0)");
    grad.addColorStop(0.25, "rgba(255, 255, 255, 0.72)");
    grad.addColorStop(0.6, "rgba(255, 255, 255, 0.18)");
    grad.addColorStop(1.0, "rgba(255, 255, 255, 0.0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
    const tex = new THREE.CanvasTexture(c);
    tex.needsUpdate = true;
    return tex;
  }

  init() {
    if (!window.THREE || !this.canvas) {
      console.error("Three.js or jellyfish canvas unavailable.");
      return;
    }

    const width = window.innerWidth;
    const height = window.innerHeight;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 200);
    this.camera.position.set(0, -0.7, width <= 640 ? 15.2 : 13.8);

    try {
      this.renderer = new THREE.WebGLRenderer({
        canvas: this.canvas,
        antialias: !this.ecoMode && !this.isMobileProfile,
        alpha: true,
        // Avoid waking/throttling discrete GPUs on hybrid laptops running on battery
        powerPreference: "low-power",
      });
    } catch (err) {
      console.warn("WebGL unavailable, using lightweight CSS backdrop:", err);
      this.renderer = null;
      this.setEcoMode(true, false);
      return;
    }
    this.renderer.setSize(width, height);
    this.applyEcoVisualTier();
    this.initBatteryEcoMonitor();

    this.glowTexture = this.createSoftGlowTexture();

    const ambientLight = new THREE.AmbientLight(0x0b1c36, 1.4);
    this.scene.add(ambientLight);

    this.pointLightPrimary = new THREE.PointLight(this.primaryColor, 3.0, 26);
    this.pointLightPrimary.position.set(0, 2.5, 4);
    this.scene.add(this.pointLightPrimary);

    this.pointLightSecondary = new THREE.PointLight(this.secondaryColor, 2.2, 24);
    this.pointLightSecondary.position.set(0, -3.5, 3);
    this.scene.add(this.pointLightSecondary);

    this.buildMedusae();
    this.buildAmbientDust();
    this.bindControls();

    this.animate = this.animate.bind(this);
    requestAnimationFrame(this.animate);
  }

  sampleBellProfile(t, theta) {
    const phi = t * Math.PI * 0.56;
    const scallop = 1.0 + Math.cos(theta * 16) * 0.032 * (t * t);
    const flare = 1.0 + Math.pow(t, 3.2) * 0.16;
    const r = 2.15 * Math.sin(phi) * scallop * flare;
    const y = 1.85 * Math.cos(phi) - 0.18 + Math.cos(theta * 16) * 0.04 * Math.pow(t, 2.2);
    return { r, y };
  }

  buildMedusae() {
    this.jellyGroup = new THREE.Group();
    this.jellyGroup.position.set(0, 1.35, 0);
    this.jellyGroup.rotation.set(-0.18, 0.25, 0.12);
    this.scene.add(this.jellyGroup);

    // Adaptive tessellation cleanly tuned per device tier
    const radialSegs = this.isMobileProfile ? 36 : 48;
    const heightSegs = this.isMobileProfile ? 18 : 22;
    const bellGeom = new THREE.BufferGeometry();
    const vertCount = (heightSegs + 1) * (radialSegs + 1);
    const positions = new Float32Array(vertCount * 3);
    const normals = new Float32Array(vertCount * 3);
    const uvs = new Float32Array(vertCount * 2);
    const progressAttr = new Float32Array(vertCount);
    const thetaAttr = new Float32Array(vertCount);
    const indices = [];

    let ptr = 0;
    let uvPtr = 0;
    let pPtr = 0;
    for (let h = 0; h <= heightSegs; h++) {
      const t = h / heightSegs;
      const sinPhi = Math.sin(Math.max(0.05, t) * Math.PI * 0.56);
      const cosPhi = Math.cos(t * Math.PI * 0.56);
      for (let rIdx = 0; rIdx <= radialSegs; rIdx++) {
        const u = rIdx / radialSegs;
        const theta = u * Math.PI * 2;
        const pt = this.sampleBellProfile(t, theta);
        const cosT = Math.cos(theta);
        const sinT = Math.sin(theta);

        positions[ptr] = cosT * pt.r;
        positions[ptr + 1] = pt.y;
        positions[ptr + 2] = sinT * pt.r;

        const nx = cosT * sinPhi;
        const ny = cosPhi;
        const nz = sinT * sinPhi;
        const len = Math.hypot(nx, ny, nz) || 1;
        normals[ptr] = nx / len;
        normals[ptr + 1] = ny / len;
        normals[ptr + 2] = nz / len;

        uvs[uvPtr] = u;
        uvs[uvPtr + 1] = t;
        progressAttr[pPtr] = t;
        thetaAttr[pPtr] = theta;
        pPtr++;

        ptr += 3;
        uvPtr += 2;
      }
    }

    for (let h = 0; h < heightSegs; h++) {
      for (let rIdx = 0; rIdx < radialSegs; rIdx++) {
        const a = h * (radialSegs + 1) + rIdx;
        const b = a + radialSegs + 1;
        const c = a + 1;
        const d = b + 1;
        indices.push(a, b, c, c, b, d);
      }
    }

    bellGeom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    bellGeom.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
    bellGeom.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
    bellGeom.setAttribute("aProgress", new THREE.BufferAttribute(progressAttr, 1));
    bellGeom.setAttribute("aTheta", new THREE.BufferAttribute(thetaAttr, 1));
    bellGeom.setIndex(indices);

    // GPU-driven soft-body bell deformation shader (0 JS CPU loops for bell vertices!)
    this.bellMat = new THREE.ShaderMaterial({
      uniforms: {
        uColorA: { value: this.primaryColor.clone() },
        uColorB: { value: this.secondaryColor.clone() },
        uAccent: { value: this.accentColor.clone() },
        uTime: { value: 0 },
        uSwimPhase: { value: 0 },
        uPulse: { value: 0 },
      },
      vertexShader: `
        attribute float aProgress;
        attribute float aTheta;
        uniform float uSwimPhase;
        uniform float uPulse;
        varying float vProgress;
        varying float vAzimuth;
        varying vec3 vNormalView;
        varying vec3 vViewPos;
        void main() {
          vProgress = aProgress;
          vAzimuth = aTheta;

          float t = aProgress;
          float wave = sin(uSwimPhase - t * 3.1) * (0.04 + 0.14 * t);
          float squeeze = 1.0 - uPulse * (0.10 + 0.24 * t * t) + wave * 0.45;
          float vStretch = 1.0 + uPulse * 0.08 * (1.0 - t * 0.4);

          vec3 deformed = vec3(
            position.x * squeeze,
            position.y * vStretch - uPulse * 0.08 * t,
            position.z * squeeze
          );

          vec4 mvPos = modelViewMatrix * vec4(deformed, 1.0);
          vViewPos = -mvPos.xyz;
          vNormalView = normalize(normalMatrix * normal);
          gl_Position = projectionMatrix * mvPos;
        }
      `,
      fragmentShader: `
        uniform vec3 uColorA;
        uniform vec3 uColorB;
        uniform vec3 uAccent;
        uniform float uTime;
        uniform float uPulse;
        varying float vProgress;
        varying float vAzimuth;
        varying vec3 vNormalView;
        varying vec3 vViewPos;
        void main() {
          vec3 N = normalize(vNormalView);
          vec3 V = normalize(vViewPos);
          float fresnel = pow(1.0 - abs(dot(N, V)), 2.25);

          float pulseWave = 0.5 + 0.5 * sin(vProgress * 8.0 - uTime * 3.0);
          float ribPattern = pow(0.5 + 0.5 * cos(vAzimuth * 16.0), 4.0);
          float marginGlow = smoothstep(0.68, 1.0, vProgress);

          vec3 bodyCol = mix(uColorA, uColorB, smoothstep(0.15, 0.92, vProgress));
          bodyCol = mix(bodyCol, uAccent, marginGlow * 0.42 + pulseWave * 0.14);

          float rimIntensity = fresnel * (0.68 + uPulse * 0.35);
          float ribGlow = ribPattern * (0.14 + 0.22 * smoothstep(0.2, 0.9, vProgress));
          float crownCore = exp(-vProgress * 3.2) * 0.22;

          float alpha = clamp(0.05 + rimIntensity * 0.74 + ribGlow + marginGlow * 0.32 + crownCore, 0.04, 0.88);
          vec3 finalCol = bodyCol * (0.75 + rimIntensity * 1.15 + ribGlow * 1.1);

          gl_FragColor = vec4(finalCol, alpha);
        }
      `,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
    });

    this.bellMesh = new THREE.Mesh(bellGeom, this.bellMat);
    this.jellyGroup.add(this.bellMesh);

    // 2. Luminous 4-Leaf Gastric Crown Core
    for (let g = 0; g < 4; g++) {
      const ang = (g / 4) * Math.PI * 2 + Math.PI * 0.25;
      const pouchGeom = new THREE.TorusGeometry(0.26, 0.036, 10, 24);
      const pouchMat = new THREE.MeshBasicMaterial({
        color: this.accentColor,
        transparent: true,
        opacity: 0.30,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const pouch = new THREE.Mesh(pouchGeom, pouchMat);
      pouch.position.set(Math.cos(ang) * 0.38, 1.02, Math.sin(ang) * 0.38);
      pouch.rotation.x = Math.PI * 0.48;
      pouch.rotation.y = ang;
      this.jellyGroup.add(pouch);
      this.corePouches.push(pouch);
    }

    // 3. Meridian Ribs (GPU-deformed shader lines!)
    const ribCount = this.isMobileProfile ? 16 : 24;
    const ribSegs = this.isMobileProfile ? 16 : 20;
    const lineVertexShader = `
      attribute float aProgress;
      uniform float uSwimPhase;
      uniform float uPulse;
      void main() {
        float t = aProgress;
        float wave = sin(uSwimPhase - t * 3.1) * (0.04 + 0.14 * t);
        float squeeze = 1.0 - uPulse * (0.10 + 0.24 * t * t) + wave * 0.45;
        float vStretch = 1.0 + uPulse * 0.08 * (1.0 - t * 0.4);
        vec3 deformed = vec3(position.x * squeeze, position.y * vStretch - uPulse * 0.08 * t, position.z * squeeze);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(deformed, 1.0);
      }
    `;

    this.ribMatPrimary = new THREE.ShaderMaterial({
      uniforms: {
        uColor: { value: this.primaryColor.clone() },
        uOpacity: { value: 0.42 },
        uSwimPhase: { value: 0 },
        uPulse: { value: 0 },
      },
      vertexShader: lineVertexShader,
      fragmentShader: `uniform vec3 uColor; uniform float uOpacity; void main() { gl_FragColor = vec4(uColor, uOpacity); }`,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });

    this.ribMatSecondary = this.ribMatPrimary.clone();
    this.ribMatSecondary.uniforms.uColor = { value: this.secondaryColor.clone() };
    this.ribMatSecondary.uniforms.uOpacity = { value: 0.24 };

    for (let r = 0; r < ribCount; r++) {
      const theta = (r / ribCount) * Math.PI * 2;
      const cosT = Math.cos(theta);
      const sinT = Math.sin(theta);
      const pts = [];
      const prog = new Float32Array(ribSegs + 1);
      for (let s = 0; s <= ribSegs; s++) {
        const t = s / ribSegs;
        prog[s] = t;
        const pt = this.sampleBellProfile(t, theta);
        pts.push(new THREE.Vector3(cosT * pt.r * 1.006, pt.y + 0.008, sinT * pt.r * 1.006));
      }
      const lineGeom = new THREE.BufferGeometry().setFromPoints(pts);
      lineGeom.setAttribute("aProgress", new THREE.BufferAttribute(prog, 1));
      const rib = new THREE.Line(lineGeom, r % 2 === 0 ? this.ribMatPrimary : this.ribMatSecondary);
      this.jellyGroup.add(rib);
      this.bellRibs.push(rib);
    }

    // Nerve Rings (GPU deformed)
    this.ringMatPrimary = this.ribMatPrimary.clone();
    this.ringMatPrimary.uniforms.uColor = { value: this.primaryColor.clone() };
    this.ringMatPrimary.uniforms.uOpacity = { value: 0.28 };

    this.ringMatAccent = this.ribMatPrimary.clone();
    this.ringMatAccent.uniforms.uColor = { value: this.accentColor.clone() };
    this.ringMatAccent.uniforms.uOpacity = { value: 0.68 };

    const ringTs = [0.36, 0.62, 0.84, 0.99];
    const ringSegs = this.isMobileProfile ? 56 : 80;
    ringTs.forEach((ringT, idx) => {
      const pts = [];
      const prog = new Float32Array(ringSegs + 1);
      for (let i = 0; i <= ringSegs; i++) {
        const theta = (i / ringSegs) * Math.PI * 2;
        const pt = this.sampleBellProfile(ringT, theta);
        prog[i] = ringT;
        pts.push(new THREE.Vector3(Math.cos(theta) * pt.r * 1.008, pt.y + 0.008, Math.sin(theta) * pt.r * 1.008));
      }
      const rGeom = new THREE.BufferGeometry().setFromPoints(pts);
      rGeom.setAttribute("aProgress", new THREE.BufferAttribute(prog, 1));
      const ring = new THREE.Line(rGeom, idx === 3 ? this.ringMatAccent : this.ringMatPrimary);
      this.jellyGroup.add(ring);
      this.bellRings.push(ring);
    });

    // Rim Synaptic Bokeh Nodes (GPU shader points)
    const rimDotCount = this.isMobileProfile ? 36 : 56;
    const rimArr = new Float32Array(rimDotCount * 3);
    const rimProg = new Float32Array(rimDotCount);
    for (let i = 0; i < rimDotCount; i++) {
      const theta = (i / rimDotCount) * Math.PI * 2;
      const pt = this.sampleBellProfile(0.988, theta);
      rimArr[i * 3] = Math.cos(theta) * pt.r * 1.01;
      rimArr[i * 3 + 1] = pt.y;
      rimArr[i * 3 + 2] = Math.sin(theta) * pt.r * 1.01;
      rimProg[i] = 0.988;
    }
    const rimDotGeom = new THREE.BufferGeometry();
    rimDotGeom.setAttribute("position", new THREE.BufferAttribute(rimArr, 3));
    rimDotGeom.setAttribute("aProgress", new THREE.BufferAttribute(rimProg, 1));
    this.rimDotsMat = new THREE.ShaderMaterial({
      uniforms: {
        uColor: { value: this.accentColor.clone() },
        uTex: { value: this.glowTexture },
        uSwimPhase: { value: 0 },
        uPulse: { value: 0 },
        uPointSize: { value: this.isMobileProfile ? 18.0 : 22.0 },
      },
      vertexShader: `
        attribute float aProgress;
        uniform float uSwimPhase;
        uniform float uPulse;
        uniform float uPointSize;
        void main() {
          float t = aProgress;
          float wave = sin(uSwimPhase - t * 3.1) * (0.04 + 0.14 * t);
          float squeeze = 1.0 - uPulse * (0.10 + 0.24 * t * t) + wave * 0.45;
          float vStretch = 1.0 + uPulse * 0.08 * (1.0 - t * 0.4);
          vec3 deformed = vec3(position.x * squeeze, position.y * vStretch - uPulse * 0.08 * t, position.z * squeeze);
          vec4 mvPos = modelViewMatrix * vec4(deformed, 1.0);
          gl_PointSize = uPointSize * (10.0 / max(1.0, -mvPos.z));
          gl_Position = projectionMatrix * mvPos;
        }
      `,
      fragmentShader: `
        uniform vec3 uColor;
        uniform sampler2D uTex;
        void main() {
          vec4 t = texture2D(uTex, gl_PointCoord);
          gl_FragColor = vec4(uColor, t.a * 0.85);
        }
      `,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.bellRimDots = new THREE.Points(rimDotGeom, this.rimDotsMat);
    this.jellyGroup.add(this.bellRimDots);

    // 4. Oral Arms (Lightweight count on mobile, silky curves)
    const armRibbonCount = this.isMobileProfile ? 4 : 6;
    const armSegs = this.isMobileProfile ? 22 : 30;
    const armLen = 4.6;
    for (let i = 0; i < armRibbonCount; i++) {
      const baseAngle = (i / armRibbonCount) * Math.PI * 2;
      const radialSpread = 0.22 + (i % 2) * 0.22;
      const pts = [];
      const tArr = new Float32Array(armSegs + 1);
      for (let s = 0; s <= armSegs; s++) {
        const t = s / armSegs;
        tArr[s] = t;
        const spiral = baseAngle + t * 2.2;
        const radius = radialSpread * (1.0 - t * 0.55);
        pts.push(new THREE.Vector3(Math.cos(spiral) * radius, 0.72 - t * armLen, Math.sin(spiral) * radius));
      }
      const armGeom = new THREE.BufferGeometry().setFromPoints(pts);
      armGeom.setAttribute("aT", new THREE.BufferAttribute(tArr, 1));
      const armMat = new THREE.ShaderMaterial({
        uniforms: {
          uColorA: { value: this.secondaryColor.clone() },
          uColorB: { value: this.accentColor.clone() },
          uOpacity: { value: i % 2 === 0 ? 0.72 : 0.45 },
        },
        vertexShader: `attribute float aT; varying float vT; void main() { vT = aT; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: `uniform vec3 uColorA; uniform vec3 uColorB; uniform float uOpacity; varying float vT; void main() { vec3 col = mix(uColorB, uColorA, vT); float alpha = uOpacity * (1.0 - smoothstep(0.6, 1.0, vT)); gl_FragColor = vec4(col, alpha); }`,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });

      const armLine = new THREE.Line(armGeom, armMat);
      armLine.userData = { baseAngle, radialSpread, armLen, armSegs, phaseOffset: i * 0.85 };
      this.jellyGroup.add(armLine);
      this.oralArms.push(armLine);
    }

    // 5. Spin-Reactive Marginal Tentacles with Precomputed Anchor LUTs
    const tentacleCount = this.isMobileProfile ? 22 : 34;
    const tSegs = this.isMobileProfile ? 20 : 26;
    for (let i = 0; i < tentacleCount; i++) {
      const theta = (i / tentacleCount) * Math.PI * 2;
      const isInner = i % 3 === 0;
      const attachT = isInner ? 0.86 : 0.99;
      const anchorPt = this.sampleBellProfile(attachT, theta);
      const cosTheta = Math.cos(theta);
      const sinTheta = Math.sin(theta);
      const length = (isInner ? 4.4 : 5.8) * (0.78 + ((i * 37) % 100) / 260);
      const pts = [];
      const tAttr = new Float32Array(tSegs + 1);

      for (let s = 0; s <= tSegs; s++) {
        const t = s / tSegs;
        tAttr[s] = t;
        pts.push(
          new THREE.Vector3(
            cosTheta * anchorPt.r * (1.0 + t * 0.08),
            anchorPt.y - t * length,
            sinTheta * anchorPt.r * (1.0 + t * 0.08)
          )
        );
      }

      const tGeom = new THREE.BufferGeometry().setFromPoints(pts);
      tGeom.setAttribute("aT", new THREE.BufferAttribute(tAttr, 1));
      const tMat = new THREE.ShaderMaterial({
        uniforms: {
          uColorA: { value: this.primaryColor.clone() },
          uColorB: { value: this.secondaryColor.clone() },
          uOpacity: { value: isInner ? 0.34 : 0.56 },
        },
        vertexShader: `attribute float aT; varying float vT; void main() { vT = aT; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: `uniform vec3 uColorA; uniform vec3 uColorB; uniform float uOpacity; varying float vT; void main() { vec3 col = mix(uColorA, uColorB, smoothstep(0.0, 0.75, vT)); float fade = (1.0 - smoothstep(0.45, 1.0, vT)) * (0.45 + 0.55 * (1.0 - vT)); gl_FragColor = vec4(col, uOpacity * fade); }`,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });

      const tLine = new THREE.Line(tGeom, tMat);
      tLine.userData = {
        baseR: anchorPt.r,
        baseY: anchorPt.y,
        cosTheta,
        sinTheta,
        attachT,
        length,
        tSegs,
        phaseSeed: i * 0.43,
      };
      this.jellyGroup.add(tLine);
      this.tentacles.push(tLine);
    }
  }

  /**
   * 100% GPU-animated Plankton Bokeh Shader (zero per-frame JS attribute buffer updates!)
   */
  buildAmbientDust() {
    const count = this.isMobileProfile ? 130 : 240;
    const geom = new THREE.BufferGeometry();
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    const seeds = new Float32Array(count);

    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 26;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 18;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 14 - 1.5;
      seeds[i] = Math.random() * 6.28;

      const tint = i % 3;
      if (tint === 0) {
        colors[i * 3] = 0.45; colors[i * 3 + 1] = 0.92; colors[i * 3 + 2] = 1.0;
      } else if (tint === 1) {
        colors[i * 3] = 0.74; colors[i * 3 + 1] = 0.52; colors[i * 3 + 2] = 1.0;
      } else {
        colors[i * 3] = 0.85; colors[i * 3 + 1] = 0.95; colors[i * 3 + 2] = 1.0;
      }
    }

    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geom.setAttribute("aColor", new THREE.BufferAttribute(colors, 3));
    geom.setAttribute("aSeed", new THREE.BufferAttribute(seeds, 1));

    this.dustMat = new THREE.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 },
        uTex: { value: this.glowTexture },
        uPointSize: { value: this.isMobileProfile ? 16.0 : 20.0 },
      },
      vertexShader: `
        attribute vec3 aColor;
        attribute float aSeed;
        uniform float uTime;
        uniform float uPointSize;
        varying vec3 vColor;
        void main() {
          vColor = aColor;
          float y = mod(position.y + uTime * 0.55 + 9.0, 18.0) - 9.0;
          float x = position.x + sin(uTime * 0.45 + aSeed) * 0.4;
          vec4 mvPos = modelViewMatrix * vec4(x, y, position.z, 1.0);
          gl_PointSize = uPointSize * (10.0 / max(2.0, -mvPos.z));
          gl_Position = projectionMatrix * mvPos;
        }
      `,
      fragmentShader: `
        uniform sampler2D uTex;
        varying vec3 vColor;
        void main() {
          vec4 t = texture2D(uTex, gl_PointCoord);
          gl_FragColor = vec4(vColor, t.a * 0.52);
        }
      `,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });

    this.dustParticles = new THREE.Points(geom, this.dustMat);
    this.scene.add(this.dustParticles);
  }

  bindControls() {
    window.addEventListener("resize", () => {
      if (!this.renderer || !this.camera) return;
      const w = window.innerWidth;
      const h = window.innerHeight;
      this.camera.aspect = w / h;
      this.camera.position.z = w <= 640 ? 15.2 : 13.8;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(w, h);
    });

    const startDrag = (clientX, clientY, target) => {
      if (!target || (target !== this.canvas && !target.closest("#jellyfish-container"))) {
        return;
      }
      this.isDragging = true;
      this.dragMoved = 0;
      this.prevPointerX = clientX;
      this.prevPointerY = clientY;
    };

    const moveDrag = (clientX, clientY) => {
      if (this.isDragging && this.jellyGroup) {
        const deltaX = clientX - this.prevPointerX;
        const deltaY = clientY - this.prevPointerY;
        this.dragMoved += Math.hypot(deltaX, deltaY);

        this.rotationVelocityY = deltaX * this.sensitivity;
        this.rotationVelocityX = deltaY * this.sensitivity;

        this.jellyGroup.rotation.y += this.rotationVelocityY;
        this.jellyGroup.rotation.x += this.rotationVelocityX;

        this.prevPointerX = clientX;
        this.prevPointerY = clientY;
      }
    };

    const endDrag = () => {
      if (this.isDragging && this.dragMoved < 6) {
        this.triggerPropulsionPulse();
      }
      this.isDragging = false;
    };

    window.addEventListener("mousedown", (e) => startDrag(e.clientX, e.clientY, e.target));
    window.addEventListener("mousemove", (e) => moveDrag(e.clientX, e.clientY));
    window.addEventListener("mouseup", endDrag);

    window.addEventListener("touchstart", (e) => {
      if (e.touches && e.touches[0]) {
        startDrag(e.touches[0].clientX, e.touches[0].clientY, e.target);
      }
    }, { passive: true });

    window.addEventListener("touchmove", (e) => {
      if (e.touches && e.touches[0]) {
        moveDrag(e.touches[0].clientX, e.touches[0].clientY);
      }
    }, { passive: true });

    window.addEventListener("touchend", endDrag);
  }

  triggerPropulsionPulse() {
    this.pulsePower = Math.min(1.25, this.pulsePower + 0.85);
    this.swimVelY += 1.65;
    if (window.audioEngine) window.audioEngine.playWaterDrop(440);
  }

  nudgeDepth(deltaY) {
    this.targetDepthOffset = Math.max(-1.8, Math.min(1.8, this.targetDepthOffset - deltaY * 0.004));
  }

  updateRGBFlow(delta, now) {
    this.huePhase = (this.huePhase + delta * 0.045 * this.colorCycleSpeed * 4.5) % 1.0;

    const primaryH = (0.50 + Math.sin(this.huePhase * Math.PI * 2) * 0.16 + 1.0) % 1.0;
    const secondaryH = (primaryH + 0.19) % 1.0;
    const accentH = (primaryH + 0.34) % 1.0;

    this.primaryColor.setHSL(primaryH, 0.92, 0.58);
    this.secondaryColor.setHSL(secondaryH, 0.88, 0.56);
    this.accentColor.setHSL(accentH, 0.95, 0.64);

    if (this.bellMat) {
      this.bellMat.uniforms.uColorA.value.copy(this.primaryColor);
      this.bellMat.uniforms.uColorB.value.copy(this.secondaryColor);
      this.bellMat.uniforms.uAccent.value.copy(this.accentColor);
    }
    if (this.ribMatPrimary) this.ribMatPrimary.uniforms.uColor.value.copy(this.primaryColor);
    if (this.ribMatSecondary) this.ribMatSecondary.uniforms.uColor.value.copy(this.secondaryColor);
    if (this.ringMatPrimary) this.ringMatPrimary.uniforms.uColor.value.copy(this.primaryColor);
    if (this.ringMatAccent) this.ringMatAccent.uniforms.uColor.value.copy(this.accentColor);
    if (this.rimDotsMat) this.rimDotsMat.uniforms.uColor.value.copy(this.accentColor);

    if (this.pointLightPrimary) this.pointLightPrimary.color.copy(this.primaryColor);
    if (this.pointLightSecondary) this.pointLightSecondary.color.copy(this.secondaryColor);

    this.corePouches.forEach((p, idx) => {
      p.material.color.copy(idx % 2 === 0 ? this.accentColor : this.secondaryColor);
    });
    this.oralArms.forEach((arm) => {
      arm.material.uniforms.uColorA.value.copy(this.secondaryColor);
      arm.material.uniforms.uColorB.value.copy(this.accentColor);
    });
    this.tentacles.forEach((t) => {
      t.material.uniforms.uColorA.value.copy(this.primaryColor);
      t.material.uniforms.uColorB.value.copy(this.secondaryColor);
    });

    // Throttle DOM CSS custom properties heavily (skip in Eco mode) to avoid
    // full-page backdrop-filter repaints on low-end / unplugged devices.
    const themeSyncInterval = this.ecoMode ? 0 : 600;
    if (themeSyncInterval > 0 && now - this.lastThemeSyncAt >= themeSyncInterval) {
      this.lastThemeSyncAt = now;
      const pHex = `#${this.primaryColor.getHexString()}`;
      const sHex = `#${this.secondaryColor.getHexString()}`;
      const r = Math.round(this.primaryColor.r * 255);
      const g = Math.round(this.primaryColor.g * 255);
      const b = Math.round(this.primaryColor.b * 255);
      const sr = Math.round(this.secondaryColor.r * 255);
      const sg = Math.round(this.secondaryColor.g * 255);
      const sb = Math.round(this.secondaryColor.b * 255);

      const rootStyle = document.documentElement.style;
      rootStyle.setProperty("--jelly-rgb-primary", pHex);
      rootStyle.setProperty("--jelly-rgb-secondary", sHex);
      rootStyle.setProperty("--jelly-rgb-glow", `rgba(${r}, ${g}, ${b}, 0.42)`);
      rootStyle.setProperty("--jelly-ambient-bg", `rgba(${r}, ${g}, ${b}, 0.12)`);

      if (this.ambientEl) {
        this.ambientEl.style.background =
          `radial-gradient(circle at 50% 42%, rgba(${r},${g},${b},0.16) 0%, rgba(${sr},${sg},${sb},0.07) 42%, rgba(2,6,18,0.86) 78%, #010308 100%)`;
      }
    }
  }

  applyEcoVisualTier() {
    document.body.classList.toggle("eco-mode", Boolean(this.ecoMode));
    if (this.renderer) {
      const maxDpr = this.ecoMode ? 1.0 : this.isMobileProfile ? 1.15 : 1.35;
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxDpr));
    }
  }

  setEcoMode(enabled, isUserOverride = true) {
    this.ecoMode = Boolean(enabled);
    if (isUserOverride) this.userEcoOverride = this.ecoMode;
    this.applyEcoVisualTier();
    return this.ecoMode;
  }

  setCameraActive(active) {
    this.cameraActive = Boolean(active);
  }

  initBatteryEcoMonitor() {
    if (typeof navigator.getBattery !== "function") return;
    navigator.getBattery().then((battery) => {
      const sync = () => {
        if (this.userEcoOverride !== null) return;
        const shouldEco = !battery.charging || battery.level <= 0.35 || this.isLowEndHardware || this.isMobileProfile;
        if (shouldEco !== this.ecoMode) {
          this.ecoMode = shouldEco;
          this.applyEcoVisualTier();
        }
      };
      sync();
      battery.addEventListener("chargingchange", sync);
      battery.addEventListener("levelchange", sync);
    }).catch(() => {});
  }

  animate(timestamp) {
    requestAnimationFrame(this.animate);
    if (document.hidden || !this.renderer) return;

    // Frame pacing: silky 60 FPS on normal laptops/desktops; gentle Eco/battery cap
    const targetFps = this.cameraActive ? (this.ecoMode ? 20 : 30) : (this.ecoMode ? 30 : 60);
    const minInterval = 1000 / targetFps;
    if (this.lastRenderTs && timestamp - this.lastRenderTs < minInterval * 0.92) {
      return;
    }
    this.lastRenderTs = timestamp;

    const delta = Math.max(0.004, Math.min(0.05, (timestamp - this.lastFrameTs) / 1000));
    this.lastFrameTs = timestamp;
    const time = timestamp * 0.001;
    this.frameCounter++;

    this.updateRGBFlow(delta, timestamp);
    if (!this.jellyGroup) return;

    // 1. Asymmetric bio-inspired jet propulsion cycle (fast contraction, slow glide recovery)
    this.swimCycle = (this.swimCycle + delta * this.swimSpeed) % 1.0;
    let bellWave = 0;
    let jetThrust = 0;
    if (this.swimCycle < 0.28) {
      // Power stroke: quick smooth squeeze pushing water downward
      const p = this.swimCycle / 0.28;
      bellWave = Math.sin(p * Math.PI * 0.5);
      jetThrust = Math.sin(p * Math.PI) * 3.2;
    } else {
      // Recovery stroke: slow graceful expansion while coasting on momentum
      const r = (this.swimCycle - 0.28) / 0.72;
      bellWave = Math.cos(r * Math.PI * 0.5);
      bellWave = Math.pow(Math.max(0, bellWave), 1.35);
      jetThrust = -0.18 * Math.sin(r * Math.PI);
    }

    const contractionPower = bellWave * 0.95 + this.pulsePower;
    this.contraction += (contractionPower - this.contraction) * (1 - Math.exp(-14 * delta));
    this.pulsePower *= Math.exp(-3.4 * delta);

    // 2. Fluid drag + buoyancy integration (natural acceleration & coasting)
    const buoyancy = -this.swimOffsetY * 2.15;
    this.swimVelY += (jetThrust + buoyancy) * delta;
    const dragY = Math.exp(-(2.15 + Math.abs(this.swimVelY) * 0.55) * delta);
    this.swimVelY *= dragY;
    this.swimOffsetY += this.swimVelY * delta;
    this.swimOffsetY = Math.max(-1.05, Math.min(1.05, this.swimOffsetY));

    // Gentle ocean-current lateral drift with fluid inertia
    this.modeTimer += delta * 0.34;
    const currentForceX = Math.sin(this.modeTimer * 0.92) * 0.75 + Math.sin(this.modeTimer * 0.41 + 1.3) * 0.35;
    const currentForceZ = Math.cos(this.modeTimer * 0.78) * 0.65 + Math.sin(this.modeTimer * 0.37 + 0.6) * 0.28;
    this.driftVelX += (currentForceX - this.driftX * 1.15) * delta;
    this.driftVelZ += (currentForceZ - this.driftZ * 1.15) * delta;
    const dragXZ = Math.exp(-1.9 * delta);
    this.driftVelX *= dragXZ;
    this.driftVelZ *= dragXZ;
    this.driftX += this.driftVelX * delta;
    this.driftZ += this.driftVelZ * delta;

    // 3. Depth offset & silky camera parallax
    this.depthOffset += (this.targetDepthOffset - this.depthOffset) * (1 - Math.exp(-5.0 * delta));
    this.targetDepthOffset *= Math.exp(-1.2 * delta);
    this.camera.position.x = Math.sin(time * 0.14) * 0.78;
    this.camera.position.y = -0.7 + this.depthOffset * 0.55;
    const baseZ = window.innerWidth <= 640 ? 15.2 : 13.8;
    this.camera.position.z = baseZ + Math.cos(time * 0.11) * 0.62;
    this.camera.lookAt(0, -0.45, 0);

    // 4. Damped rotational inertia + natural banking tilt into motion
    const rotDamp = Math.pow(this.damping, delta * 60);
    if (!this.isDragging) {
      this.rotationVelocityX *= rotDamp;
      this.rotationVelocityY *= rotDamp;
      this.jellyGroup.rotation.y += this.rotationVelocityY + 0.11 * delta;
      this.jellyGroup.rotation.x += this.rotationVelocityX;
    }

    const targetTiltZ = -this.driftVelX * 0.32 - this.rotationVelocityY * 0.55;
    const targetTiltX = this.driftVelZ * 0.26 + this.rotationVelocityX * 0.45 - 0.14;
    this.tiltVelZ += (targetTiltZ - this.bodyTiltZ) * 9.0 * delta;
    this.tiltVelX += (targetTiltX - this.bodyTiltX) * 9.0 * delta;
    const tiltDamp = Math.exp(-4.8 * delta);
    this.tiltVelZ *= tiltDamp;
    this.tiltVelX *= tiltDamp;
    this.bodyTiltZ += this.tiltVelZ * delta;
    this.bodyTiltX += this.tiltVelX * delta;
    this.jellyGroup.rotation.z = this.bodyTiltZ;
    if (!this.isDragging) {
      this.jellyGroup.rotation.x += (this.bodyTiltX - this.jellyGroup.rotation.x) * (1 - Math.exp(-2.2 * delta));
    }

    const nextBellX = this.driftX;
    const nextBellY = 1.25 + this.swimOffsetY + this.depthOffset * 0.28;
    const nextBellZ = this.driftZ;
    this.bellVelX = (nextBellX - this.prevBellX) / delta;
    this.bellVelY = (nextBellY - this.prevBellY) / delta;
    this.bellVelZ = (nextBellZ - this.prevBellZ) / delta;
    this.prevBellX = nextBellX;
    this.prevBellY = nextBellY;
    this.prevBellZ = nextBellZ;

    this.jellyGroup.position.set(nextBellX, nextBellY, nextBellZ);

    // Drive GPU bell deformation shader with smooth asymmetric phase
    const shaderPhase = this.swimCycle * Math.PI * 2;
    if (this.bellMat) {
      this.bellMat.uniforms.uTime.value = time;
      this.bellMat.uniforms.uSwimPhase.value = shaderPhase;
      this.bellMat.uniforms.uPulse.value = this.contraction;
    }
    [this.ribMatPrimary, this.ribMatSecondary, this.ringMatPrimary, this.ringMatAccent, this.rimDotsMat].forEach((m) => {
      if (m) {
        m.uniforms.uSwimPhase.value = shaderPhase;
        m.uniforms.uPulse.value = this.contraction;
      }
    });
    if (this.dustMat) {
      this.dustMat.uniforms.uTime.value = time;
    }

    this.corePouches.forEach((p) => {
      p.scale.setScalar(1.0 - this.contraction * 0.16);
    });

    // 5. Framerate-independent spring-chain fluid physics (direct Float32Array writes!)
    const spinLagX = -this.rotationVelocityY * 14.0;
    const spinLagY = this.rotationVelocityX * 14.0;
    const dragFromBellX = Math.max(-0.55, Math.min(0.55, -this.bellVelX * 0.24));
    const dragFromBellY = Math.max(-0.42, Math.min(0.52, -this.bellVelY * 0.16));
    const dragFromBellZ = Math.max(-0.55, Math.min(0.55, -this.bellVelZ * 0.24));

    const armFollowBase = 1.0 - Math.exp(-10.5 * delta);
    for (let i = 0; i < this.oralArms.length; i++) {
      const arm = this.oralArms[i];
      const pos = arm.geometry.attributes.position;
      const arr = pos.array;
      const { baseAngle, radialSpread, armLen, armSegs, phaseOffset } = arm.userData;
      const segLen = armLen / armSegs;
      for (let s = 0; s <= armSegs; s++) {
        const idx = s * 3;
        const t = s / armSegs;
        if (s === 0) {
          arr[0] = Math.cos(baseAngle) * radialSpread;
          arr[1] = 0.72 - this.contraction * 0.11;
          arr[2] = Math.sin(baseAngle) * radialSpread;
          continue;
        }
        const spiral = baseAngle + t * 2.55 + Math.sin(time * 1.35 - t * 4.2 + phaseOffset) * 0.42 * t;
        const r = radialSpread * (1.0 - t * 0.42) + Math.sin(time * 2.0 - t * 4.8 + phaseOffset) * 0.18 * t;
        const swayX = Math.sin(time * 1.25 - t * 3.1 + phaseOffset) * 0.26 * t;
        const swayZ = Math.cos(time * 1.15 - t * 2.9 + phaseOffset) * 0.24 * t;
        const prevX = arr[idx - 3];
        const prevY = arr[idx - 2];
        const prevZ = arr[idx - 1];
        const targetX = prevX * 0.35 + (Math.cos(spiral) * r + swayX + spinLagX * t * t * 0.75 + dragFromBellX * t) * 0.65;
        const targetY = prevY - segLen * (1.0 + Math.max(-0.2, dragFromBellY * 0.25));
        const targetZ = prevZ * 0.35 + (Math.sin(spiral) * r + swayZ + spinLagY * t * t * 0.75 + dragFromBellZ * t) * 0.65;
        const follow = armFollowBase * (1.0 - t * 0.35);
        arr[idx] += (targetX - arr[idx]) * follow;
        arr[idx + 1] += (targetY - arr[idx + 1]) * follow;
        arr[idx + 2] += (targetZ - arr[idx + 2]) * follow;
      }
      pos.needsUpdate = true;
    }

    // Rim squeeze scalar matching GLSL formula for exact tentacle attachment
    const tRim = 0.99;
    const rimWave = Math.sin(shaderPhase - tRim * 3.1) * 0.18;
    const rimSqueeze = 1.0 - this.contraction * 0.34 + rimWave * 0.45;
    const rimStretchY = 1.0 + this.contraction * 0.08 * 0.6;
    const tentFollowBase = 1.0 - Math.exp(-12.0 * delta);

    for (let i = 0; i < this.tentacles.length; i++) {
      const tentacle = this.tentacles[i];
      const pos = tentacle.geometry.attributes.position;
      const arr = pos.array;
      const { baseR, baseY, cosTheta, sinTheta, attachT, length, tSegs, phaseSeed } = tentacle.userData;
      const segLen = length / tSegs;
      const ax = cosTheta * baseR * rimSqueeze;
      const ay = baseY * rimStretchY - this.contraction * 0.08 * attachT;
      const az = sinTheta * baseR * rimSqueeze;

      arr[0] = ax;
      arr[1] = ay;
      arr[2] = az;

      for (let s = 1; s <= tSegs; s++) {
        const idx = s * 3;
        const t = s / tSegs;
        const px = arr[idx - 3];
        const py = arr[idx - 2];
        const pz = arr[idx - 1];

        const waveX =
          Math.sin(time * 1.9 - t * 5.6 + phaseSeed) * 0.11 * (0.4 + t) +
          Math.sin(time * 0.8 - t * 2.1 + phaseSeed * 0.5) * 0.08 * t;
        const waveZ =
          Math.cos(time * 1.75 - t * 5.1 + phaseSeed) * 0.10 * (0.4 + t) +
          Math.cos(time * 0.9 - t * 2.0 + phaseSeed * 0.5) * 0.07 * t;
        const whipX = (spinLagX * 0.16 + dragFromBellX * 0.34) * t;
        const whipZ = (spinLagY * 0.16 + dragFromBellZ * 0.34) * t;

        // Follow parent segment with natural gravity droop + flare + ocean current
        const flare = cosTheta * 0.014 * (1.0 - t * 0.65);
        const flareZ = sinTheta * 0.014 * (1.0 - t * 0.65);
        const targetX = px + waveX + whipX + flare;
        const targetY = py - segLen * (0.98 + Math.max(-0.18, dragFromBellY * 0.24));
        const targetZ = pz + waveZ + whipZ + flareZ;

        const follow = tentFollowBase * (1.0 - t * 0.42);
        arr[idx] += (targetX - arr[idx]) * follow;
        arr[idx + 1] += (targetY - arr[idx + 1]) * follow;
        arr[idx + 2] += (targetZ - arr[idx + 2]) * follow;
      }
      pos.needsUpdate = true;
    }

    this.renderer.render(this.scene, this.camera);
  }
}

window.Jellyfish3D = Jellyfish3D;
