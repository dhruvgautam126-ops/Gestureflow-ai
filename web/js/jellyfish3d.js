/**
 * GestureFlow AI — 3D Bioluminescent Medusae Jellyfish Simulation
 * Faithful recreation of the Particulate-Medusae / Lively Wallpaper aesthetic:
 * - Translucent Fresnel-shaded glass bell with scalloped rim & propagating stroke wave
 * - Luminous meridian structural ribs & glowing synchrotron margin particles
 * - 4 internal glowing gastric pouches + 4 twisted undulating oral arms
 * - Velocity-reactive silky cascading tentacles with head-to-tail fadeout
 * - Deep ocean bioluminescent plankton bokeh & smooth flowing RGB color cycling
 * - 360° cursor/hand-pinch spin with smooth inertia & click propulsion pulse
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
    this.glowTexture = null;

    // Flowing RGB bioluminescent palette state
    this.colorCycleSpeed = 0.22;
    this.huePhase = 0.56; // Start in electric cyan-cobalt spectrum
    this.primaryColor = new THREE.Color(0x00e5ff);
    this.secondaryColor = new THREE.Color(0x9d4edd);
    this.accentColor = new THREE.Color(0xff4da6);

    // 360° Trackball / Drag Physics
    this.isDragging = false;
    this.dragMoved = 0;
    this.prevPointerX = 0;
    this.prevPointerY = 0;
    this.rotationVelocityX = 0;
    this.rotationVelocityY = 0;
    this.damping = 0.94;
    this.sensitivity = 0.0075;

    // Swimming propulsion & depth drift
    this.swimPhase = 0;
    this.swimSpeed = 1.25;
    this.pulsePower = 0;
    this.modeTimer = 0;
    this.depthOffset = 0;
    this.targetDepthOffset = 0;
    this.lastFrameTs = performance.now();

    this.init();
  }

  /**
   * Procedural soft circular radial glow sprite texture (eliminates harsh square GL points)
   */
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

    // Framed so both glowing bell AND full cascading tentacle skirt fit cleanly inside viewport
    this.camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 200);
    this.camera.position.set(0, -0.7, 13.8);

    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    this.renderer.setSize(width, height);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

    this.glowTexture = this.createSoftGlowTexture();

    // Subtle deep-sea lighting for oral arms & core depth
    const ambientLight = new THREE.AmbientLight(0x0b1c36, 1.4);
    this.scene.add(ambientLight);

    this.pointLightPrimary = new THREE.PointLight(this.primaryColor, 3.2, 26);
    this.pointLightPrimary.position.set(0, 2.5, 4);
    this.scene.add(this.pointLightPrimary);

    this.pointLightSecondary = new THREE.PointLight(this.secondaryColor, 2.4, 24);
    this.pointLightSecondary.position.set(0, -3.5, 3);
    this.scene.add(this.pointLightSecondary);

    this.buildMedusae();
    this.buildAmbientDust();
    this.bindControls();

    this.animate = this.animate.bind(this);
    requestAnimationFrame(this.animate);
  }

  /**
   * Sculpt organic medusa profile height & radius for normalized meridian t in [0..1]
   */
  sampleBellProfile(t, theta) {
    const phi = t * Math.PI * 0.56;
    const scallop = 1.0 + Math.cos(theta * 16) * 0.032 * Math.pow(t, 2.0);
    const flare = 1.0 + Math.pow(t, 3.2) * 0.16;
    const r = 2.15 * Math.sin(phi) * scallop * flare;
    const y = 1.85 * Math.cos(phi) - 0.18 + Math.cos(theta * 16) * 0.04 * Math.pow(t, 2.2);
    return { r, y };
  }

  buildMedusae() {
    this.jellyGroup = new THREE.Group();
    this.jellyGroup.position.set(0, 1.35, 0);
    // Natural graceful pelagic swimming pitch
    this.jellyGroup.rotation.set(-0.18, 0.25, 0.12);
    this.scene.add(this.jellyGroup);

    // 1. Sculpted Translucent Bioluminescent Bell (Custom Fresnel Shader)
    const radialSegs = 64;
    const heightSegs = 28;
    const bellGeom = new THREE.BufferGeometry();
    const vertCount = (heightSegs + 1) * (radialSegs + 1);
    const positions = new Float32Array(vertCount * 3);
    const normals = new Float32Array(vertCount * 3);
    const uvs = new Float32Array(vertCount * 2);
    const progressAttr = new Float32Array(vertCount);
    const indices = [];

    let ptr = 0;
    let uvPtr = 0;
    let pPtr = 0;
    for (let h = 0; h <= heightSegs; h++) {
      const t = h / heightSegs;
      for (let rIdx = 0; rIdx <= radialSegs; rIdx++) {
        const u = rIdx / radialSegs;
        const theta = u * Math.PI * 2;
        const pt = this.sampleBellProfile(t, theta);
        const x = Math.cos(theta) * pt.r;
        const z = Math.sin(theta) * pt.r;
        const y = pt.y;

        positions[ptr] = x;
        positions[ptr + 1] = y;
        positions[ptr + 2] = z;

        // Approximate outward smooth surface normal
        const nx = Math.cos(theta) * Math.sin(Math.max(0.05, t) * Math.PI * 0.56);
        const ny = Math.cos(t * Math.PI * 0.56);
        const nz = Math.sin(theta) * Math.sin(Math.max(0.05, t) * Math.PI * 0.56);
        const len = Math.hypot(nx, ny, nz) || 1;
        normals[ptr] = nx / len;
        normals[ptr + 1] = ny / len;
        normals[ptr + 2] = nz / len;

        uvs[uvPtr] = u;
        uvs[uvPtr + 1] = t;
        progressAttr[pPtr++] = t;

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
        indices.push(a, b, c);
        indices.push(c, b, d);
      }
    }

    bellGeom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    bellGeom.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
    bellGeom.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
    bellGeom.setAttribute("aProgress", new THREE.BufferAttribute(progressAttr, 1));
    bellGeom.setIndex(indices);
    bellGeom.userData.basePositions = bellGeom.attributes.position.clone();
    bellGeom.userData.radialSegs = radialSegs;
    bellGeom.userData.heightSegs = heightSegs;

    this.bellMat = new THREE.ShaderMaterial({
      uniforms: {
        uColorA: { value: this.primaryColor.clone() },
        uColorB: { value: this.secondaryColor.clone() },
        uAccent: { value: this.accentColor.clone() },
        uTime: { value: 0 },
        uPulse: { value: 0 },
      },
      vertexShader: `
        attribute float aProgress;
        varying float vProgress;
        varying float vAzimuth;
        varying vec3 vNormalView;
        varying vec3 vViewPos;
        void main() {
          vProgress = aProgress;
          vAzimuth = uv.x * 6.2831853;
          vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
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

          // Traveling bioluminescent wave from crown to scalloped rim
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

    // 2. Luminous 4-Leaf Gastric Crown Core (delicate glowing organic pouches inside bell)
    for (let g = 0; g < 4; g++) {
      const ang = (g / 4) * Math.PI * 2 + Math.PI * 0.25;
      const pouchGeom = new THREE.TorusGeometry(0.26, 0.036, 12, 32);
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

    // 3. Delicate Meridian Ribs & Synaptic Rim Rings (organic Particulate-Medusae signature)
    const ribCount = 32;
    const ribSegs = 28;
    for (let r = 0; r < ribCount; r++) {
      const theta = (r / ribCount) * Math.PI * 2;
      const pts = [];
      for (let s = 0; s <= ribSegs; s++) {
        const t = s / ribSegs;
        const pt = this.sampleBellProfile(t, theta);
        pts.push(new THREE.Vector3(Math.cos(theta) * pt.r * 1.005, pt.y + 0.006, Math.sin(theta) * pt.r * 1.005));
      }
      const lineGeom = new THREE.BufferGeometry().setFromPoints(pts);
      lineGeom.userData.theta = theta;
      const lineMat = new THREE.LineBasicMaterial({
        color: r % 2 === 0 ? this.primaryColor : this.secondaryColor,
        transparent: true,
        opacity: r % 2 === 0 ? 0.44 : 0.24,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const rib = new THREE.Line(lineGeom, lineMat);
      this.jellyGroup.add(rib);
      this.bellRibs.push(rib);
    }

    // Concentric Structural Nerve Rings
    const ringTs = [0.36, 0.62, 0.84, 0.99];
    ringTs.forEach((ringT, idx) => {
      const ringSegs = 96;
      const pts = [];
      for (let i = 0; i <= ringSegs; i++) {
        const theta = (i / ringSegs) * Math.PI * 2;
        const pt = this.sampleBellProfile(ringT, theta);
        pts.push(new THREE.Vector3(Math.cos(theta) * pt.r * 1.007, pt.y + 0.006, Math.sin(theta) * pt.r * 1.007));
      }
      const rGeom = new THREE.BufferGeometry().setFromPoints(pts);
      rGeom.userData.ringT = ringT;
      const rMat = new THREE.LineBasicMaterial({
        color: idx === 3 ? this.accentColor : this.primaryColor,
        transparent: true,
        opacity: idx === 3 ? 0.68 : 0.28,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const ring = new THREE.Line(rGeom, rMat);
      this.jellyGroup.add(ring);
      this.bellRings.push(ring);
    });

    // Soft Glowing Nodes on Bell Rim & Crown
    const rimDotCount = 64;
    const rimArr = new Float32Array(rimDotCount * 3);
    const rimThetas = [];
    for (let i = 0; i < rimDotCount; i++) {
      const theta = (i / rimDotCount) * Math.PI * 2;
      rimThetas.push(theta);
      const pt = this.sampleBellProfile(0.985, theta);
      rimArr[i * 3] = Math.cos(theta) * pt.r;
      rimArr[i * 3 + 1] = pt.y;
      rimArr[i * 3 + 2] = Math.sin(theta) * pt.r;
    }
    const rimDotGeom = new THREE.BufferGeometry();
    rimDotGeom.setAttribute("position", new THREE.BufferAttribute(rimArr, 3));
    rimDotGeom.userData.thetas = rimThetas;
    this.rimDotsMat = new THREE.PointsMaterial({
      color: this.accentColor,
      map: this.glowTexture,
      size: 0.19,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.bellRimDots = new THREE.Points(rimDotGeom, this.rimDotsMat);
    this.jellyGroup.add(this.bellRimDots);

    // 4. 4 Frilly Undulating Central Oral Arms (Multi-ribbon glowing curtains)
    const armRibbonCount = 8;
    const armSegs = 44;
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
        vertexShader: `
          attribute float aT;
          varying float vT;
          void main() {
            vT = aT;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
        fragmentShader: `
          uniform vec3 uColorA;
          uniform vec3 uColorB;
          uniform float uOpacity;
          varying float vT;
          void main() {
            vec3 col = mix(uColorB, uColorA, vT);
            float alpha = uOpacity * (1.0 - smoothstep(0.6, 1.0, vT));
            gl_FragColor = vec4(col, alpha);
          }
        `,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });

      const armLine = new THREE.Line(armGeom, armMat);
      armLine.userData = {
        baseAngle,
        radialSpread,
        armLen,
        armSegs,
        phaseOffset: i * 0.85,
      };
      this.jellyGroup.add(armLine);
      this.oralArms.push(armLine);
    }

    // 5. 40 Fine Velocity-Reactive Marginal Tentacles (with tip fade-out)
    const tentacleCount = 40;
    const tSegs = 36;
    for (let i = 0; i < tentacleCount; i++) {
      const theta = (i / tentacleCount) * Math.PI * 2;
      const isInner = i % 3 === 0;
      const attachT = isInner ? 0.86 : 0.99;
      const anchorPt = this.sampleBellProfile(attachT, theta);
      const length = (isInner ? 4.4 : 5.8) * (0.78 + ((i * 37) % 100) / 260);
      const pts = [];
      const tAttr = new Float32Array(tSegs + 1);

      for (let s = 0; s <= tSegs; s++) {
        const t = s / tSegs;
        tAttr[s] = t;
        pts.push(
          new THREE.Vector3(
            Math.cos(theta) * anchorPt.r * (1.0 + t * 0.08),
            anchorPt.y - t * length,
            Math.sin(theta) * anchorPt.r * (1.0 + t * 0.08)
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
        vertexShader: `
          attribute float aT;
          varying float vT;
          void main() {
            vT = aT;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
        fragmentShader: `
          uniform vec3 uColorA;
          uniform vec3 uColorB;
          uniform float uOpacity;
          varying float vT;
          void main() {
            vec3 col = mix(uColorA, uColorB, smoothstep(0.0, 0.75, vT));
            float fade = (1.0 - smoothstep(0.45, 1.0, vT)) * (0.45 + 0.55 * (1.0 - vT));
            gl_FragColor = vec4(col, uOpacity * fade);
          }
        `,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });

      const tLine = new THREE.Line(tGeom, tMat);
      tLine.userData = {
        theta,
        attachT,
        length,
        tSegs,
        phaseSeed: i * 0.43,
        isInner,
      };
      this.jellyGroup.add(tLine);
      this.tentacles.push(tLine);
    }
  }

  buildAmbientDust() {
    const count = 320;
    const geom = new THREE.BufferGeometry();
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);

    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 26;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 18;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 14 - 1.5;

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
    geom.setAttribute("color", new THREE.BufferAttribute(colors, 3));

    const mat = new THREE.PointsMaterial({
      size: 0.22,
      map: this.glowTexture,
      vertexColors: true,
      transparent: true,
      opacity: 0.55,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });

    this.dustParticles = new THREE.Points(geom, mat);
    this.scene.add(this.dustParticles);
  }

  /**
   * 360° Cursor Controls + Tap Propulsion Pulse
   */
  bindControls() {
    window.addEventListener("resize", () => {
      if (!this.renderer || !this.camera) return;
      const w = window.innerWidth;
      const h = window.innerHeight;
      this.camera.aspect = w / h;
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
    this.pulsePower = 0.85;
    if (window.audioEngine) window.audioEngine.playWaterDrop(440);
  }

  nudgeDepth(deltaY) {
    this.targetDepthOffset = Math.max(-1.8, Math.min(1.8, this.targetDepthOffset - deltaY * 0.004));
  }

  /**
   * Flowing Bioluminescent Color Cycle (Particulate-Medusae deep ocean hues)
   */
  updateRGBFlow(delta) {
    this.huePhase = (this.huePhase + delta * 0.045 * this.colorCycleSpeed * 4.5) % 1.0;

    // Keep hues inside deep underwater neon range (cyan -> cobalt -> violet -> magenta -> teal)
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

    if (this.pointLightPrimary) this.pointLightPrimary.color.copy(this.primaryColor);
    if (this.pointLightSecondary) this.pointLightSecondary.color.copy(this.secondaryColor);
    if (this.rimDotsMat) this.rimDotsMat.color.copy(this.accentColor);

    this.corePouches.forEach((p, idx) => {
      p.material.color.copy(idx % 2 === 0 ? this.accentColor : this.secondaryColor);
    });

    this.bellRibs.forEach((rib, idx) => {
      rib.material.color.copy(idx % 2 === 0 ? this.primaryColor : this.secondaryColor);
    });
    this.bellRings.forEach((ring, idx) => {
      ring.material.color.copy(idx === this.bellRings.length - 1 ? this.accentColor : this.primaryColor);
    });

    this.oralArms.forEach((arm) => {
      arm.material.uniforms.uColorA.value.copy(this.secondaryColor);
      arm.material.uniforms.uColorB.value.copy(this.accentColor);
    });
    this.tentacles.forEach((t) => {
      t.material.uniforms.uColorA.value.copy(this.primaryColor);
      t.material.uniforms.uColorB.value.copy(this.secondaryColor);
    });

    // Update synchronized CSS theme colors
    const pHex = `#${this.primaryColor.getHexString()}`;
    const sHex = `#${this.secondaryColor.getHexString()}`;
    const r = Math.round(this.primaryColor.r * 255);
    const g = Math.round(this.primaryColor.g * 255);
    const b = Math.round(this.primaryColor.b * 255);
    const sr = Math.round(this.secondaryColor.r * 255);
    const sg = Math.round(this.secondaryColor.g * 255);
    const sb = Math.round(this.secondaryColor.b * 255);

    document.documentElement.style.setProperty("--jelly-rgb-primary", pHex);
    document.documentElement.style.setProperty("--jelly-rgb-secondary", sHex);
    document.documentElement.style.setProperty("--jelly-rgb-glow", `rgba(${r}, ${g}, ${b}, 0.42)`);
    document.documentElement.style.setProperty("--jelly-ambient-bg", `rgba(${r}, ${g}, ${b}, 0.12)`);

    const ambientEl = document.getElementById("ambient-lighting");
    if (ambientEl) {
      ambientEl.style.background =
        `radial-gradient(circle at 50% 42%, rgba(${r},${g},${b},0.16) 0%, rgba(${sr},${sg},${sb},0.07) 42%, rgba(2,6,18,0.86) 78%, #010308 100%)`;
    }
  }

  /**
   * Compute dynamic soft-body deformed bell coordinate for (t, theta)
   */
  evalDeformedBell(t, theta, time, contractionPower) {
    const base = this.sampleBellProfile(t, theta);
    const wave = Math.sin(this.swimPhase - t * 3.1) * (0.04 + 0.14 * t);
    const squeeze = 1.0 - contractionPower * (0.10 + 0.24 * t * t) + wave * 0.45;
    const verticalStretch = 1.0 + contractionPower * 0.08 * (1.0 - t * 0.4);
    const r = base.r * squeeze;
    const y = base.y * verticalStretch - contractionPower * 0.08 * t;
    return { x: Math.cos(theta) * r, y, z: Math.sin(theta) * r };
  }

  animate(timestamp) {
    requestAnimationFrame(this.animate);

    const delta = Math.max(0.004, Math.min(0.04, (timestamp - this.lastFrameTs) / 1000));
    this.lastFrameTs = timestamp;
    const time = timestamp * 0.001;

    this.updateRGBFlow(delta);
    if (!this.jellyGroup) return;

    // Gentle abyssal camera float + depth response
    this.depthOffset += (this.targetDepthOffset - this.depthOffset) * 0.08;
    this.targetDepthOffset *= 0.985;
    this.camera.position.x = Math.sin(time * 0.16) * 0.85;
    this.camera.position.y = -0.7 + this.depthOffset * 0.6;
    this.camera.position.z = 13.8 + Math.cos(time * 0.12) * 0.7;
    this.camera.lookAt(0, -0.45, 0);

    // 360° Drag Inertia & Calm Autonomous Drift
    if (!this.isDragging) {
      this.rotationVelocityX *= this.damping;
      this.rotationVelocityY *= this.damping;
      this.jellyGroup.rotation.x += this.rotationVelocityX;
      this.jellyGroup.rotation.y += this.rotationVelocityY + 0.0020;
    }

    // Rhythmic Jellyfish Contraction Cycle
    this.swimPhase += delta * 2.15 * this.swimSpeed;
    this.modeTimer += delta * 0.45;
    const stroke = Math.sin(this.swimPhase);
    const contractionPower = Math.pow(Math.max(0, stroke), 2.1) + this.pulsePower;
    this.pulsePower *= 0.93;

    // Gentle vertical propulsion bobbing
    this.jellyGroup.position.y =
      1.35 + Math.sin(this.swimPhase - 0.7) * 0.36 + this.pulsePower * 0.45 + this.depthOffset * 0.3;
    this.jellyGroup.position.x = Math.sin(this.modeTimer * 0.55) * 0.45;
    this.jellyGroup.position.z = Math.cos(this.modeTimer * 0.48) * 0.35;

    if (this.bellMat) {
      this.bellMat.uniforms.uTime.value = time;
      this.bellMat.uniforms.uPulse.value = contractionPower;
    }

    // 1. Deform Bell Mesh
    if (this.bellMesh) {
      const pos = this.bellMesh.geometry.attributes.position;
      const radialSegs = this.bellMesh.geometry.userData.radialSegs;
      const heightSegs = this.bellMesh.geometry.userData.heightSegs;
      let idx = 0;
      for (let h = 0; h <= heightSegs; h++) {
        const t = h / heightSegs;
        for (let rIdx = 0; rIdx <= radialSegs; rIdx++) {
          const theta = (rIdx / radialSegs) * Math.PI * 2;
          const pt = this.evalDeformedBell(t, theta, time, contractionPower);
          pos.setXYZ(idx++, pt.x, pt.y, pt.z);
        }
      }
      pos.needsUpdate = true;
    }

    // 2. Deform Meridian Ribs & Rings to hug the bell surface accurately
    this.bellRibs.forEach((rib) => {
      const pos = rib.geometry.attributes.position;
      const theta = rib.geometry.userData.theta;
      const segs = pos.count - 1;
      for (let s = 0; s <= segs; s++) {
        const pt = this.evalDeformedBell(s / segs, theta, time, contractionPower);
        pos.setXYZ(s, pt.x * 1.006, pt.y + 0.008, pt.z * 1.006);
      }
      pos.needsUpdate = true;
    });

    this.bellRings.forEach((ring) => {
      const pos = ring.geometry.attributes.position;
      const ringT = ring.geometry.userData.ringT;
      const segs = pos.count - 1;
      for (let i = 0; i <= segs; i++) {
        const theta = (i / segs) * Math.PI * 2;
        const pt = this.evalDeformedBell(ringT, theta, time, contractionPower);
        pos.setXYZ(i, pt.x * 1.008, pt.y + 0.008, pt.z * 1.008);
      }
      pos.needsUpdate = true;
    });

    if (this.bellRimDots) {
      const pos = this.bellRimDots.geometry.attributes.position;
      const thetas = this.bellRimDots.geometry.userData.thetas;
      for (let i = 0; i < thetas.length; i++) {
        const pt = this.evalDeformedBell(0.988, thetas[i], time, contractionPower);
        pos.setXYZ(i, pt.x * 1.01, pt.y, pt.z * 1.01);
      }
      pos.needsUpdate = true;
    }

    // 3. Pulse Interior Gastric Pouches
    this.corePouches.forEach((p) => {
      const s = 1.0 - contractionPower * 0.16;
      p.scale.setScalar(s);
    });

    // 4. Undulate Central Oral Arms
    const spinLagX = -this.rotationVelocityY * 14.0;
    const spinLagY = this.rotationVelocityX * 14.0;

    this.oralArms.forEach((arm) => {
      const pos = arm.geometry.attributes.position;
      const { baseAngle, radialSpread, armLen, armSegs, phaseOffset } = arm.userData;
      for (let s = 0; s <= armSegs; s++) {
        const t = s / armSegs;
        const spiral = baseAngle + t * 2.4 + Math.sin(time * 1.8 - t * 4.5 + phaseOffset) * 0.45 * t;
        const r = radialSpread * (1.0 - t * 0.45) + Math.sin(time * 2.6 - t * 5.2 + phaseOffset) * 0.16 * t;
        const x = Math.cos(spiral) * r + spinLagX * t * t * 0.8 + Math.sin(time * 1.4 - t * 3.0 + phaseOffset) * 0.24 * t;
        const y = 0.72 - t * armLen - contractionPower * 0.12 * (1.0 - t);
        const z = Math.sin(spiral) * r + spinLagY * t * t * 0.8 + Math.cos(time * 1.3 - t * 2.8 + phaseOffset) * 0.22 * t;
        pos.setXYZ(s, x, y, z);
      }
      pos.needsUpdate = true;
    });

    // 5. Fluid Drag Tentacles anchored cleanly at the deformed bell margin
    this.tentacles.forEach((tentacle) => {
      const pos = tentacle.geometry.attributes.position;
      const { theta, attachT, length, tSegs, phaseSeed } = tentacle.userData;
      const anchor = this.evalDeformedBell(attachT, theta, time, contractionPower);

      for (let s = 0; s <= tSegs; s++) {
        const t = s / tSegs;
        const waveX =
          Math.sin(time * 2.3 - t * 5.4 + phaseSeed) * 0.38 * t +
          Math.sin(time * 0.9 - t * 2.2 + theta) * 0.24 * t * t;
        const waveZ =
          Math.cos(time * 2.0 - t * 4.8 + phaseSeed) * 0.34 * t +
          Math.cos(time * 1.1 - t * 2.0 + theta) * 0.22 * t * t;

        const whipX = spinLagX * t * t * 1.65;
        const whipZ = spinLagY * t * t * 1.65;
        const spread = 1.0 + t * 0.10 - contractionPower * 0.08 * (1.0 - t);

        const targetX = anchor.x * spread + waveX + whipX;
        const targetY = anchor.y - t * length;
        const targetZ = anchor.z * spread + waveZ + whipZ;

        if (s === 0) {
          pos.setXYZ(0, anchor.x, anchor.y, anchor.z);
        } else {
          // Smooth hydrodynamic trail filtering
          const px = pos.getX(s);
          const py = pos.getY(s);
          const pz = pos.getZ(s);
          const follow = 0.24;
          pos.setXYZ(
            s,
            px + (targetX - px) * follow,
            py + (targetY - py) * follow,
            pz + (targetZ - pz) * follow
          );
        }
      }
      pos.needsUpdate = true;
    });

    // 6. Bioluminescent Plankton Bokeh
    if (this.dustParticles) {
      const pPos = this.dustParticles.geometry.attributes.position;
      const boost = 0.015 + contractionPower * 0.018;
      for (let i = 0; i < pPos.count; i++) {
        let py = pPos.getY(i) + boost;
        let px = pPos.getX(i) + Math.sin(time * 0.55 + i) * 0.005;
        if (py > 9.5) py = -9.5;
        pPos.setY(i, py);
        pPos.setX(i, px);
      }
      pPos.needsUpdate = true;
      this.dustParticles.rotation.y = time * 0.014;
    }

    this.renderer.render(this.scene, this.camera);
  }
}

window.Jellyfish3D = Jellyfish3D;
