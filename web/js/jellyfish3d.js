/**
 * GestureFlow AI â€” 3D Bioluminescent Medusae Jellyfish Simulation
 * Referenced from Particulate-Medusae & Lively Wallpaper:
 * - Real-time 3D Three.js soft-body translucent bell with sinusoidal rhythmic pulse
 * - Cascading trailing multi-joint tentacles and undulating oral arms
 * - Complete 360Â° Trackball / Orbit Cursor Control:
 *   Hold and drag with mouse or virtual hand cursor to rotate 360Â° across any axis with smooth inertia!
 * - Automatic flowing RGB bioluminescent color cycling every second
 * - Synchronized auto ambient lighting & auto ambient background flowing in real-time
 * - High-performance WebGL rendering optimized for 60-120 FPS
 */

class Jellyfish3D {
  constructor(canvasId = "jellyfish-canvas") {
    this.canvas = document.getElementById(canvasId);
    this.container = document.getElementById("jellyfish-container");

    // Three.js Core
    this.scene = null;
    this.camera = null;
    this.renderer = null;

    // Jellyfish components
    this.jellyGroup = null;
    this.bellMesh = null;
    this.innerCoreMesh = null;
    this.oralArms = [];
    this.tentacles = [];
    this.dustParticles = null;

    // Flowing RGB Colors
    this.hue = 0; // Monochrome black-white
    this.colorCycleSpeed = 1.0; // Cycles flowing every second
    this.primaryColor = new THREE.Color("#ffffff");
    this.secondaryColor = new THREE.Color("#ffffff");

    // 360Â° Trackball / Drag Interaction Physics
    this.isDragging = false;
    this.prevPointerX = 0;
    this.prevPointerY = 0;
    this.rotationVelocityX = 0;
    this.rotationVelocityY = 0;
    this.damping = 0.94;
    this.sensitivity = 0.0075;

    // Swimming Stroke Physics
    this.swimPhase = 0;
    this.swimSpeed = 1.5;
    this.pulsePower = 0;
    this.secondaryPulse = 0;
    this.modeTimer = 0;

    this.init();
  }

  init() {
    if (!window.THREE) {
      console.error("Three.js not loaded.");
      return;
    }

    const width = window.innerWidth;
    const height = window.innerHeight;

    // 1. Scene
    this.scene = new THREE.Scene();

    // 2. Camera with deep perspective
    this.camera = new THREE.PerspectiveCamera(36, width / height, 0.1, 1000);
    this.camera.position.set(0, 0, 15);

    // 3. Renderer with antialiasing and alpha
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    this.renderer.setSize(width, height);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

    // 4. Bioluminescent Underwater Lighting
    const ambientLight = new THREE.AmbientLight(0x06121f, 1.8);
    this.scene.add(ambientLight);

    this.pointLightPrimary = new THREE.PointLight(this.primaryColor, 3.8, 32);
    this.pointLightPrimary.position.set(0, 2, 4);
    this.scene.add(this.pointLightPrimary);

    this.pointLightSecondary = new THREE.PointLight(this.secondaryColor, 2.8, 28);
    this.pointLightSecondary.position.set(0, -3, 2);
    this.scene.add(this.pointLightSecondary);

    // 5. Build Medusae Jellyfish Geometry
    this.buildMedusae();

    // 6. Ambient Bio-luminescent Plankton / Dust
    this.buildAmbientDust();

    // 7. Event Listeners for 360Â° Cursor interaction
    this.bindControls();

    // 8. Start High-Performance Animation Loop
    this.animate = this.animate.bind(this);
    requestAnimationFrame(this.animate);
  }

  buildMedusae() {
    this.jellyGroup = new THREE.Group();
    this.jellyGroup.position.set(0, 0.6, 0);
    this.scene.add(this.jellyGroup);

    // A. Outer Bell (Umbrella) with soft-body dome curve
    const bellRadius = 3.4;
    const radialSegments = 96;
    const heightSegments = 56;

    const bellGeom = new THREE.SphereGeometry(
      bellRadius,
      radialSegments,
      heightSegments,
      0,
      Math.PI * 2,
      0,
      Math.PI * 0.58
    );
    bellGeom.userData.basePositions = bellGeom.attributes.position.clone();

    this.bellMaterial = new THREE.MeshPhysicalMaterial({
      color: this.primaryColor,
      emissive: this.primaryColor,
      emissiveIntensity: 0.30,
      roughness: 0.06,
      metalness: 0.02,
      transmission: 0.94, // glass-like liquid refraction
      ior: 1.36,
      transparent: true,
      opacity: 0.42,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });

    this.bellMesh = new THREE.Mesh(bellGeom, this.bellMaterial);
    this.jellyGroup.add(this.bellMesh);

    // B. Inner Glowing Core & Gastric Pouches
    const innerGeom = new THREE.SphereGeometry(1.5, 28, 28, 0, Math.PI * 2, 0, Math.PI * 0.52);
    this.innerMaterial = new THREE.MeshBasicMaterial({
      color: this.secondaryColor,
      transparent: true,
      opacity: 0.72,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.innerCoreMesh = new THREE.Mesh(innerGeom, this.innerMaterial);
    this.innerCoreMesh.position.y = 0.35;
    this.jellyGroup.add(this.innerCoreMesh);

    // C. 4 Central Undulating Frilly Oral Arms
    this.oralArms = [];
    const armCount = 8;
    for (let i = 0; i < armCount; i++) {
      const angle = (i / armCount) * Math.PI * 2;
      const armGeom = new THREE.CylinderGeometry(0.12, 0.012, 6.4, 10, 48);
      armGeom.userData.basePositions = armGeom.attributes.position.clone();

      const armMat = new THREE.MeshPhysicalMaterial({
        color: this.secondaryColor,
        emissive: this.secondaryColor,
        emissiveIntensity: 0.28,
        transmission: 0.9,
        transparent: true,
        opacity: 0.38,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });

      const armMesh = new THREE.Mesh(armGeom, armMat);
      armMesh.position.set(Math.cos(angle) * 0.45, -2.2, Math.sin(angle) * 0.45);
      armMesh.userData = { angleOffset: angle, speedOffset: i * 0.6 };
      this.jellyGroup.add(armMesh);
      this.oralArms.push(armMesh);
    }

    // D. Marginal Cascading Tentacles (Ring of 28 flowing strands)
    this.tentacles = [];
    const tentacleCount = 64;
    const segments = 40;
    const baseLength = 7.0;

    for (let i = 0; i < tentacleCount; i++) {
      const angle = (i / tentacleCount) * Math.PI * 2;
      // Alternate rim radius slightly + stagger length for a natural curtain
      const isInner = i % 3 === 0;
      const rimRadius = bellRadius * (isInner ? 0.72 : 0.9) * (0.95 + Math.random() * 0.1);
      const originX = Math.cos(angle) * rimRadius;
      const originZ = Math.sin(angle) * rimRadius;
      const length = baseLength * (0.7 + Math.random() * 0.75);
      const sway = 0.25 + Math.random() * 0.5;

      const points = [];
      for (let s = 0; s <= segments; s++) {
        const t = s / segments;
        // Curl outward gently as it descends
        const spread = 1 + t * 0.18;
        points.push(new THREE.Vector3(
          originX * spread + Math.sin(t * Math.PI * 2 + angle) * 0.05,
          -t * length,
          originZ * spread + Math.cos(t * Math.PI * 2 + angle) * 0.05
        ));
      }

      const curve = new THREE.CatmullRomCurve3(points);
      const tubeGeom = new THREE.TubeGeometry(curve, 40, isInner ? 0.018 : 0.026, 5, false);

      const tentacleMat = new THREE.MeshBasicMaterial({
        color: this.primaryColor,
        transparent: true,
        opacity: isInner ? 0.30 : 0.48,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });

      const tentacleMesh = new THREE.Mesh(tubeGeom, tentacleMat);
      tentacleMesh.userData = {
        angle: angle,
        originX: originX,
        originZ: originZ,
        length: length,
        segments: segments,
        sway: sway,
        isInner: isInner,
        curve: curve,
        tubeGeom: tubeGeom,
      };

      this.jellyGroup.add(tentacleMesh);
      this.tentacles.push(tentacleMesh);
    }

    // E. White wireframe overlay (lines) + vertex dots â€” "nothing UI" look
    const wireMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      wireframe: true,
      transparent: true,
      opacity: 0.20,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    this.wireMaterial = wireMat;

    const bellWireGeom = bellGeom.clone();
    this.bellWire = new THREE.Mesh(bellWireGeom, wireMat);
    this.bellWire.scale.setScalar(1.012);
    this.jellyGroup.add(this.bellWire);

    // Concentric rim ribs (ellipse rings) for the skeletal medusa look
    this.bellRings = [];
    const ringSpecs = [
      { r: bellRadius * 0.98, y: -0.05, op: 0.55 },
      { r: bellRadius * 0.72, y: 0.35, op: 0.42 },
      { r: bellRadius * 0.46, y: 0.78, op: 0.32 },
      { r: bellRadius * 0.22, y: 1.18, op: 0.26 },
    ];
    ringSpecs.forEach((spec) => {
      const ringPts = [];
      const N = 128;
      for (let i = 0; i <= N; i++) {
        const a = (i / N) * Math.PI * 2;
        ringPts.push(new THREE.Vector3(Math.cos(a) * spec.r, spec.y, Math.sin(a) * spec.r));
      }
      const ringGeom = new THREE.BufferGeometry().setFromPoints(ringPts);
      const ringMat = new THREE.LineBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: spec.op,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const ring = new THREE.Line(ringGeom, ringMat);
      ring.userData.baseR = spec.r;
      ring.userData.baseY = spec.y;
      this.jellyGroup.add(ring);
      this.bellRings.push(ring);
    });

    // Radial spokes from apex to rim (bell "veins")
    const spokeCount = 24;
    this.bellSpokes = [];
    for (let s = 0; s < spokeCount; s++) {
      const a = (s / spokeCount) * Math.PI * 2;
      const sp = [];
      const steps = 24;
      for (let k = 0; k <= steps; k++) {
        const t = k / steps;
        // Latitude arc from apex (top) down to rim
        const phi = t * Math.PI * 0.58;
        const r = Math.sin(phi) * bellRadius;
        const y = Math.cos(phi) * bellRadius * 1.0 - (bellRadius * 0.42);
        sp.push(new THREE.Vector3(Math.cos(a) * r, y + 1.4, Math.sin(a) * r));
      }
      const spGeom = new THREE.BufferGeometry().setFromPoints(sp);
      const spMat = new THREE.LineBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.16,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      });
      const spoke = new THREE.Line(spGeom, spMat);
      this.jellyGroup.add(spoke);
      this.bellSpokes.push(spoke);
    }

    // Vertex point cloud over the bell (dots)
    const dotPositions = bellGeom.attributes.position;
    const dotGeom = new THREE.BufferGeometry();
    const dotArr = new Float32Array(dotPositions.count * 3);
    for (let i = 0; i < dotPositions.count; i++) {
      dotArr[i * 3] = dotPositions.getX(i);
      dotArr[i * 3 + 1] = dotPositions.getY(i);
      dotArr[i * 3 + 2] = dotPositions.getZ(i);
    }
    dotGeom.setAttribute('position', new THREE.BufferAttribute(dotArr, 3));
    this.dotsMaterial = new THREE.PointsMaterial({
      color: 0xffffff,
      size: 0.026,
      transparent: true,
      opacity: 0.9,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      sizeAttenuation: true,
    });
    this.bellDots = new THREE.Points(dotGeom, this.dotsMaterial);
    this.bellDots.scale.setScalar(1.014);
    this.jellyGroup.add(this.bellDots);
  }

  buildAmbientDust() {
    const count = 420;
    const geom = new THREE.BufferGeometry();
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);

    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 32;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 26;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 18;

      const lum = 0.6 + Math.random() * 0.4;
      colors[i * 3] = lum;
      colors[i * 3 + 1] = lum;
      colors[i * 3 + 2] = lum;
    }

    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geom.setAttribute("color", new THREE.BufferAttribute(colors, 3));

    const mat = new THREE.PointsMaterial({
      size: 0.09,
      vertexColors: true,
      transparent: true,
      opacity: 0.42,
      blending: THREE.AdditiveBlending,
    });

    this.dustParticles = new THREE.Points(geom, mat);
    this.scene.add(this.dustParticles);
  }

  /**
   * 360Â° Cursor Controls: Click, hold, and drag to rotate the jellyfish in any direction!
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
      // Allow drag on canvas or container
      if (target !== this.canvas && !target.closest("#jellyfish-container")) {
        return;
      }
      this.isDragging = true;
      this.prevPointerX = clientX;
      this.prevPointerY = clientY;
    };

    const moveDrag = (clientX, clientY) => {
      if (this.isDragging && this.jellyGroup) {
        const deltaX = clientX - this.prevPointerX;
        const deltaY = clientY - this.prevPointerY;

        this.rotationVelocityY = deltaX * this.sensitivity;
        this.rotationVelocityX = deltaY * this.sensitivity;

        this.jellyGroup.rotation.y += this.rotationVelocityY;
        this.jellyGroup.rotation.x += this.rotationVelocityX;

        this.prevPointerX = clientX;
        this.prevPointerY = clientY;
      }
    };

    const endDrag = () => {
      this.isDragging = false;
    };

    // Mouse Listeners
    window.addEventListener("mousedown", (e) => startDrag(e.clientX, e.clientY, e.target));
    window.addEventListener("mousemove", (e) => moveDrag(e.clientX, e.clientY));
    window.addEventListener("mouseup", endDrag);

    // Touch Listeners for Mobile & Tablet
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
    this.pulsePower = 1.0;
    if (window.audioEngine) window.audioEngine.playWaterDrop(430);
  }

  /**
   * Flowing RGB Colors every second + Auto Ambient Lighting & Background
   */
  updateRGBFlow(delta) {
    // Monochrome: subtle luminance breathing instead of hue cycling.
    // Keeps the "alive" feel while staying strictly black & white.
    this.monoPhase = (this.monoPhase || 0) + delta * 0.9 * this.colorCycleSpeed;
    const lum = 0.72 + Math.sin(this.monoPhase) * 0.16; // 0.56 .. 0.88
    this.primaryColor.setRGB(lum, lum, lum);
    this.secondaryColor.setRGB(lum * 0.94, lum * 0.94, lum * 0.94);

    if (this.bellMaterial) {
      this.bellMaterial.color.copy(this.primaryColor);
      this.bellMaterial.emissive.copy(this.primaryColor);
    }
    if (this.innerMaterial) this.innerMaterial.color.copy(this.secondaryColor);
    if (this.pointLightPrimary) this.pointLightPrimary.color.copy(this.primaryColor);
    if (this.pointLightSecondary) this.pointLightSecondary.color.copy(this.secondaryColor);

    this.oralArms.forEach((arm) => {
      arm.material.color.copy(this.secondaryColor);
      arm.material.emissive.copy(this.secondaryColor);
    });
    this.tentacles.forEach((t) => {
      t.material.color.copy(this.primaryColor);
    });
    if (this.wireMaterial) {
      this.wireMaterial.color.copy(this.primaryColor);
    }
    if (this.dotsMaterial) {
      this.dotsMaterial.color.copy(this.primaryColor);
    }

    // Muted white glow vars so the glass UI stays monochrome
    const v = Math.round(lum * 255);
    document.documentElement.style.setProperty("--jelly-rgb-primary", "#ffffff");
    document.documentElement.style.setProperty("--jelly-rgb-secondary", "#ffffff");
    document.documentElement.style.setProperty("--jelly-rgb-glow", `rgba(255,255,255,${(0.10 + lum * 0.18).toFixed(3)})`);
    document.documentElement.style.setProperty("--jelly-ambient-bg", `rgba(255,255,255,${(0.03 + lum * 0.05).toFixed(3)})`);

    const ambientEl = document.getElementById("ambient-lighting");
    if (ambientEl) {
      ambientEl.style.background =
        'radial-gradient(circle at 50% 45%, rgba(255,255,255,0.07) 0%, rgba(0,0,0,0.86) 72%, #000000 100%)';
    }
  }

  /**
   * Main Render Loop
   */
  animate(timestamp) {
    requestAnimationFrame(this.animate);

    const delta = 0.016;
    const time = timestamp * 0.001;

    // 1. Flow RGB colors and ambient lighting
    this.updateRGBFlow(delta);

    if (!this.jellyGroup) return;

    // Camera slow cinematic orbit
    this.camera.position.x = Math.sin(time * 0.18) * 2.5;
    this.camera.position.z = 15 + Math.cos(time * 0.14) * 2.0;
    this.camera.lookAt(0, 0.6, 0);

    // 2. 360Â° Drag Inertia & Drift
    if (!this.isDragging) {
      this.rotationVelocityX *= this.damping;
      this.rotationVelocityY *= this.damping;
      this.jellyGroup.rotation.x += this.rotationVelocityX;
      this.jellyGroup.rotation.y += this.rotationVelocityY;

      // Gentle natural auto-drift
      this.jellyGroup.rotation.y += 0.0022;
    }

    // 3. Realistic Soft-Body Swimming Stroke Cycle
    this.swimPhase += delta * 2.6 * this.swimSpeed;
    this.modeTimer += delta * 0.5;

    // Primary contraction stroke
    const stroke = Math.sin(this.swimPhase);
    const contractionPower = Math.pow(Math.max(0, stroke), 2.4) + this.pulsePower;
    this.pulsePower *= 0.93;

    // Secondary slow sway (mode drift)
    this.secondaryPulse = Math.sin(this.modeTimer) * 0.15;

    // Up/down rhythmic floating + slow lateral drift
    this.jellyGroup.position.y = 0.5 + Math.sin(this.swimPhase * 0.5) * 0.55 + Math.sin(this.modeTimer * 0.7) * 0.25;
    this.jellyGroup.position.x = Math.sin(this.modeTimer * 0.45) * 0.6;
    this.jellyGroup.position.z = Math.cos(this.modeTimer * 0.38) * 0.5;

    // 4. Undulate Bell Vertices (Pulsating umbrella wave)
    if (this.bellMesh) {
      const pos = this.bellMesh.geometry.attributes.position;
      const base = this.bellMesh.geometry.userData.basePositions;

      for (let i = 0; i < pos.count; i++) {
        const bx = base.getX(i);
        const by = base.getY(i);
        const bz = base.getZ(i);

        const radius = Math.sqrt(bx * bx + bz * bz);
        const marginFactor = Math.min(1.0, radius / 3.0);

        const radialWave = Math.sin(this.swimPhase + radius * 2.4) * (0.3 + marginFactor * 0.3);
        const contraction = 1.0 - contractionPower * (0.30 + marginFactor * 0.28);

        pos.setXYZ(i, bx * contraction + radialWave, by + radialWave * 0.6, bz * contraction + radialWave);
      }
      pos.needsUpdate = true;
    }

    // 5. Billow Central Oral Arms
    this.oralArms.forEach((arm) => {
      const pos = arm.geometry.attributes.position;
      const base = arm.geometry.userData.basePositions;
      const offset = arm.userData.angleOffset;

      for (let i = 0; i < pos.count; i++) {
        const by = base.getY(i);
        const lag = -by * 0.42;
        const wave = Math.sin(time * 4.2 + lag + offset + this.secondaryPulse) * 0.32 * (1.0 - by / 6.4);
        const curl = Math.cos(time * 3.4 + lag + offset + this.secondaryPulse) * 0.22 * (1.0 - by / 6.4);
        pos.setX(i, base.getX(i) + wave);
        pos.setZ(i, base.getZ(i) + curl);
      }
      pos.needsUpdate = true;
    });

    // 6. Flowing Marginal Tentacles Wave Hydrodynamics
    this.tentacles.forEach((tentacle, idx) => {
      const pos = tentacle.geometry.attributes.position;
      const origX = tentacle.userData.originX;
      const origZ = tentacle.userData.originZ;
      const phase = this.swimPhase + idx * 0.32;

      for (let i = 0; i < pos.count; i++) {
        const py = pos.getY(i);
        const depth = Math.abs(py);
        const wave = Math.sin(time * 4.6 - depth * 1.1 + phase + this.secondaryPulse) * 0.24 * (depth * 0.42);
        const curl = Math.cos(time * 3.4 - depth * 0.85 + phase) * 0.16 * (depth * 0.38);
        const lateral = Math.sin(time * 2.8 + depth * 0.4 + phase) * 0.10 * (depth * 0.30);

        pos.setX(i, pos.getX(i) * 0.85 + (origX + wave + lateral) * 0.15);
        pos.setZ(i, pos.getZ(i) * 0.85 + (origZ + curl) * 0.15);
      }
      pos.needsUpdate = true;
    });

    // 6b. Pulsing concentric rim rings (skeletal medusa breath)
    if (this.bellRings) {
      this.bellRings.forEach((ring, rIdx) => {
        const breathe = 1 + Math.sin(this.swimPhase + rIdx * 0.7) * 0.035;
        ring.scale.setScalar(breathe);
        ring.material.opacity = 0.20 + contractionPower * 0.45 + Math.sin(this.swimPhase * 0.8 + rIdx) * 0.10;
      });
    }

    // 6c. Slow counter-rotating spokes for depth
    if (this.bellSpokes) {
      this.bellSpokes.forEach((sp, i) => {
        sp.rotation.y = time * 0.02 * (i % 2 === 0 ? 1 : -1);
        sp.material.opacity = 0.10 + Math.sin(this.swimPhase * 0.7 + i * 0.4) * 0.05;
      });
    }

    // 7. Ambient Plankton drift (slow water-like current)
    if (this.dustParticles) {
      const pPos = this.dustParticles.geometry.attributes.position;
      for (let i = 0; i < pPos.count; i++) {
        let py = pPos.getY(i) - 0.022;
        let px = pPos.getX(i) + Math.sin(time * 0.6 + i) * 0.006;
        if (py < -14) py = 14;
        pPos.setY(i, py);
        pPos.setX(i, px);
      }
      pPos.needsUpdate = true;
      this.dustParticles.rotation.y = time * 0.012;
      this.dustParticles.rotation.x = Math.sin(time * 0.3) * 0.02;
    }

    // 8. Render
    this.renderer.render(this.scene, this.camera);
  }
}

// Global instance
window.Jellyfish3D = Jellyfish3D;
