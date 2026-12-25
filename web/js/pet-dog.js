/**
 * GestureFlow AI — Micro Pet Dog AI Companion
 * Clean Black & White puppy with clearly visible distinct legs, paws, tail, and ears.
 * Sized ~16-20px (half cursor size).
 * Behavior:
 * - Follows the cursor smoothly (mouse or virtual hand cursor).
 * - Stops where the cursor stops and sits down neatly.
 * - Click on the pet dog: curls up, stays on the spot, and starts sleeping with floating Zzz.
 * - Click on the sleeping dog again: wakes up happily with an alert and resumes following!
 */

class PetDogCompanion {
  constructor() {
    this.container = document.getElementById("pet-dog-companion");
    this.canvas = document.getElementById("dog-canvas");
    this.statusTooltip = document.getElementById("dog-status-tooltip");

    // Coordinates
    this.x = window.innerWidth / 2;
    this.y = window.innerHeight / 2 + 80;
    this.targetX = this.x;
    this.targetY = this.y;

    // Movement physics
    this.size = 24; // Crisp, clearly visible micro puppy mascot
    this.speed = 6.5;
    this.stopRadius = 26;
    this.facingRight = true;

    // States: "FOLLOWING", "SITTING", "SLEEPING"
    this.state = "FOLLOWING";
    this.animTimer = 0;
    this.breathePhase = 0;

    this.init();
  }

  init() {
    if (!this.canvas) return;
    this.ctx = this.canvas.getContext("2d");

    // Set initial size
    this.updateSize(this.size);

    // Track mouse cursor globally
    window.addEventListener("mousemove", (e) => {
      if (!window.virtualCursorActive) {
        this.setTarget(e.clientX, e.clientY);
      }
    });

    // Touch support for mobile / tablet
    window.addEventListener("touchmove", (e) => {
      if (e.touches && e.touches[0] && !window.virtualCursorActive) {
        this.setTarget(e.touches[0].clientX, e.touches[0].clientY);
      }
    }, { passive: true });

    // Handle Pet Dog click to sleep / wake up!
    const toggleSleepWake = (e) => {
      e.stopPropagation();
      e.preventDefault();
      if (this.state === "SLEEPING") {
        this.wakeUp();
      } else {
        this.goToSleep();
      }
    };

    this.container.addEventListener("click", toggleSleepWake);
    this.container.addEventListener("touchend", toggleSleepWake);

    // Start Animation Loop
    this.update = this.update.bind(this);
    requestAnimationFrame(this.update);
  }

  setTarget(tx, ty) {
    if (this.state === "SLEEPING") return; // stays in place while sleeping
    this.targetX = tx;
    this.targetY = ty;
  }

  goToSleep() {
    this.state = "SLEEPING";
    this.container.classList.add("sleeping");
    if (this.statusTooltip) this.statusTooltip.textContent = "Sleeping 💤 (Click to wake)";
    if (window.audioEngine) window.audioEngine.playPetSleep();
  }

  wakeUp() {
    this.state = "FOLLOWING";
    this.container.classList.remove("sleeping");
    if (this.statusTooltip) this.statusTooltip.textContent = "Following 🐕 (Click to sleep)";
    if (window.audioEngine) window.audioEngine.playPetBark();
    this.spawnAlertPop();
  }

  spawnAlertPop() {
    const pop = document.createElement("div");
    pop.textContent = "❤️";
    pop.style.position = "absolute";
    pop.style.top = "-16px";
    pop.style.left = "50%";
    pop.style.transform = "translateX(-50%)";
    pop.style.fontSize = "11px";
    pop.style.pointerEvents = "none";
    pop.style.transition = "all 0.6s ease-out";
    this.container.appendChild(pop);

    setTimeout(() => {
      pop.style.transform = "translateX(-50%) translateY(-18px) scale(1.3)";
      pop.style.opacity = "0";
    }, 10);
    setTimeout(() => pop.remove(), 620);
  }

  updateSize(newSize) {
    this.size = Math.max(16, Math.min(32, newSize));
    this.container.style.width = `${this.size}px`;
    this.container.style.height = `${this.size}px`;
    const sprite = document.getElementById("dog-sprite");
    if (sprite) {
      sprite.style.width = `${this.size}px`;
      sprite.style.height = `${this.size}px`;
    }
  }

  update(timestamp) {
    requestAnimationFrame(this.update);
    if (document.hidden) return;

    const time = timestamp * 0.001;
    this.breathePhase += 0.06;

    // Movement Physics
    if (this.state !== "SLEEPING") {
      const dx = this.targetX - this.x;
      const dy = this.targetY - this.y;
      const dist = Math.hypot(dx, dy);

      if (dist > this.stopRadius) {
        this.state = "FOLLOWING";
        const moveRatio = Math.min(1.0, this.speed / dist);
        this.x += dx * moveRatio;
        this.y += dy * moveRatio;

        if (dx > 2) this.facingRight = true;
        else if (dx < -2) this.facingRight = false;

        this.animTimer += 0.28;
      } else {
        this.state = "SITTING";
      }
    }

    // GPU-composited container positioning (zero CSS layout reflow)
    this.container.style.transform = `translate3d(${this.x.toFixed(1)}px, ${this.y.toFixed(1)}px, 0) translate(-50%, -50%)`;

    if (this.facingRight !== this.lastRenderedFacing) {
      this.lastRenderedFacing = this.facingRight;
      const sprite = document.getElementById("dog-sprite");
      if (sprite) {
        sprite.style.transform = `scaleX(${this.facingRight ? 1 : -1})`;
      }
    }

    // Throttle stationary redraws slightly to save battery on phones
    if (this.state === "FOLLOWING" || (Math.floor(this.breathePhase * 3) !== this.lastBreatheTick)) {
      this.lastBreatheTick = Math.floor(this.breathePhase * 3);
      this.drawDog();
    }
  }

  /**
   * Crisp, high-detail Black & White puppy with clearly visible legs, ears, tail, face!
   */
  drawDog() {
    const ctx = this.ctx;
    ctx.clearRect(0, 0, 32, 32);

    const cWhite = "#ffffff";
    const cBlack = "#18191c";
    const cGrey = "#42464d";
    const cNose = "#0a0a0c";
    const cCollar = "#ffffff"; // White collar

    if (this.state === "SLEEPING") {
      // SLEEPING: Curled into a ball with visible tucked paws and closed eyes
      const breathe = Math.sin(this.breathePhase) * 0.6;

      // Body (Black patch with white underbelly)
      ctx.fillStyle = cBlack;
      ctx.beginPath();
      ctx.ellipse(16, 17 + breathe, 9, 6, 0, 0, Math.PI * 2);
      ctx.fill();

      // White chest & belly
      ctx.fillStyle = cWhite;
      ctx.beginPath();
      ctx.ellipse(15, 18 + breathe, 6, 3.8, 0, 0, Math.PI * 2);
      ctx.fill();

      // Head tucked
      ctx.fillStyle = cBlack;
      ctx.beginPath();
      ctx.arc(10, 15 + breathe, 5.5, 0, Math.PI * 2);
      ctx.fill();

      // White face blaze stripe
      ctx.fillStyle = cWhite;
      ctx.beginPath();
      ctx.ellipse(11, 15 + breathe, 2.2, 4.5, 0.2, 0, Math.PI * 2);
      ctx.fill();

      // Closed curved sleeping eye
      ctx.strokeStyle = cNose;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(9, 14.5 + breathe, 1.8, 0.2, Math.PI - 0.2);
      ctx.stroke();

      // Little black nose
      ctx.fillStyle = cNose;
      ctx.fillRect(6, 15 + breathe, 1.8, 1.6);

      // Floppy ear
      ctx.fillStyle = cBlack;
      ctx.beginPath();
      ctx.ellipse(13, 11 + breathe, 2.5, 4, -0.4, 0, Math.PI * 2);
      ctx.fill();

      // Tucked white paws (clearly visible legs/paws resting)
      ctx.fillStyle = cWhite;
      ctx.beginPath();
      ctx.arc(10, 21 + breathe, 2, 0, Math.PI * 2); // front paw
      ctx.arc(14, 21 + breathe, 2, 0, Math.PI * 2); // front-mid paw
      ctx.arc(22, 19 + breathe, 2.2, 0, Math.PI * 2); // back paw
      ctx.fill();

      // White tip tail curled
      ctx.fillStyle = cWhite;
      ctx.beginPath();
      ctx.arc(24, 15 + breathe, 2.2, 0, Math.PI * 2);
      ctx.fill();
      return;
    }

    // ACTIVE: RUNNING / TROTTING OR SITTING
    const wag = Math.sin(this.breathePhase * 3.5) * 3.5;
    const legPhase = this.animTimer;

    // Body (Black back, white belly)
    ctx.fillStyle = cBlack;
    ctx.beginPath();
    ctx.ellipse(15, 15, 7.5, 5.5, 0, 0, Math.PI * 2);
    ctx.fill();

    // White belly and chest patch
    ctx.fillStyle = cWhite;
    ctx.beginPath();
    ctx.ellipse(17, 16.5, 5, 4, 0, 0, Math.PI * 2);
    ctx.fill();

    // Glowing Cyan Collar
    ctx.fillStyle = cCollar;
    ctx.fillRect(19, 12, 2.5, 5.5);

    // Head (Black with white blaze stripe)
    ctx.fillStyle = cBlack;
    ctx.beginPath();
    ctx.arc(22, 11, 5.5, 0, Math.PI * 2);
    ctx.fill();

    // White face muzzle & blaze
    ctx.fillStyle = cWhite;
    ctx.beginPath();
    ctx.ellipse(25, 12.5, 3.2, 2.6, 0, 0, Math.PI * 2);
    ctx.fill();

    // White center forehead blaze
    ctx.beginPath();
    ctx.moveTo(21, 6.5);
    ctx.lineTo(23.5, 6.5);
    ctx.lineTo(24, 11);
    ctx.lineTo(21, 11);
    ctx.closePath();
    ctx.fill();

    // Eye and Nose
    ctx.fillStyle = cNose;
    ctx.fillRect(27, 11.5, 1.8, 1.8); // nose
    ctx.fillRect(23, 9.5, 1.6, 2.0); // eye

    // Perky Ear with white tip
    ctx.fillStyle = cBlack;
    ctx.beginPath();
    ctx.moveTo(18, 8);
    ctx.lineTo(20, 2);
    ctx.lineTo(23, 7);
    ctx.closePath();
    ctx.fill();

    // Tail (Black with white tip)
    ctx.fillStyle = cBlack;
    ctx.beginPath();
    ctx.moveTo(8, 13);
    ctx.quadraticCurveTo(4, 8 + wag, 3, 5 + wag);
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = cBlack;
    ctx.stroke();

    ctx.fillStyle = cWhite;
    ctx.beginPath();
    ctx.arc(3, 5 + wag, 2, 0, Math.PI * 2);
    ctx.fill();

    // DISTINCT 4 LEGS RENDERING (Clean, clearly visible legs and white paws)
    if (this.state === "FOLLOWING") {
      // Dynamic trotting: front-left, front-right, back-left, back-right
      const flOffset = Math.sin(legPhase) * 4;
      const frOffset = Math.sin(legPhase + Math.PI) * 4;
      const blOffset = Math.sin(legPhase + Math.PI) * 4;
      const brOffset = Math.sin(legPhase) * 4;

      // Far legs (darker/grey for depth)
      ctx.fillStyle = cGrey;
      ctx.fillRect(10 + blOffset * 0.7, 18, 2.2, 5); // back-left
      ctx.fillRect(18 + flOffset * 0.7, 18, 2.2, 5); // front-left

      // Near legs (Crisp black with white paws)
      ctx.fillStyle = cBlack;
      ctx.fillRect(12 + brOffset, 18, 2.5, 6); // back-right
      ctx.fillRect(20 + frOffset, 18, 2.5, 6); // front-right

      // White paws
      ctx.fillStyle = cWhite;
      ctx.fillRect(11.5 + brOffset, 23, 3.2, 2.2);
      ctx.fillRect(19.5 + frOffset, 23, 3.2, 2.2);
    } else {
      // SITTING POSE: 4 clean distinct legs & paws planted neatly
      ctx.fillStyle = cBlack;
      // Front legs straight down
      ctx.fillRect(18, 18, 2.6, 7);
      ctx.fillRect(21, 18, 2.6, 7);

      // Folded back legs
      ctx.beginPath();
      ctx.ellipse(11, 20, 4.2, 3.2, -0.2, 0, Math.PI * 2);
      ctx.fill();

      // White paws cleanly visible
      ctx.fillStyle = cWhite;
      ctx.fillRect(17.5, 24, 3.2, 2.2);
      ctx.fillRect(20.5, 24, 3.2, 2.2);
      ctx.fillRect(9, 22.5, 3.8, 2.5);
    }
  }
}

// Global instance
window.PetDogCompanion = PetDogCompanion;
