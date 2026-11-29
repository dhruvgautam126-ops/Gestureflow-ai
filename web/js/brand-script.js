/* ================================================================
   GestureFlow AI â€” Brand Script: Xpress Pixel Art + Tech Stack
   ================================================================ */

/* Xpress Pixel Art Canvas Draw */
(function drawXpress() {
  const canvas = document.getElementById('xpress-canvas');
  if (!canvas) return;

  const ctx = canvas.getContext('2d');
  const size = 44;
  const block = 4;

  ctx.clearRect(0, 0, size, size);

  // Palette (pixel art friendly)
  const BLACK = '#0b1220';
  const WHITE = '#ffffff';
  const PINK  = '#ffffff';
  const PURP  = '#ffffff';

  function px(x, y, color) {
    ctx.fillStyle = color;
    ctx.fillRect(x * block, y * block, block, block);
  }

  // Draw Xpress mascot (simple pixel dog/character face)
  // Frame 1 (standing)
  // Head
  px(4, 4, PINK);   px(5, 4, PINK);   px(6, 4, PINK);   px(7, 4, PINK);   px(8, 4, PINK);   px(9, 4, PINK);   px(10, 4, PINK);
  px(3, 5, PINK);   px(11, 5, PINK);
  px(3, 6, WHITE);  px(4, 6, BLACK);   px(5, 6, WHITE);   px(6, 6, BLACK);   px(7, 6, WHITE);   px(8, 6, BLACK);   px(9, 6, WHITE);   px(10, 6, BLACK);   px(11, 6, WHITE);
  px(3, 7, PINK);   px(4, 7, BLACK);   px(5, 7, WHITE);   px(6, 7, BLACK);   px(7, 7, WHITE);   px(8, 7, BLACK);   px(9, 7, WHITE);   px(10, 7, BLACK);   px(11, 7, PINK);
  px(3, 8, WHITE);  px(4, 8, PINK);    px(5, 8, PINK);    px(6, 8, PINK);    px(7, 8, PINK);    px(8, 8, PINK);    px(9, 8, PINK);    px(10, 8, PINK);   px(11, 8, WHITE);
  px(3, 9, PINK);   px(11, 9, PINK);
  px(4, 10, PINK);  px(5, 10, PINK);   px(6, 10, PINK);   px(7, 10, PINK);   px(8, 10, PINK);   px(9, 10, PINK);   px(10, 10, PINK);

  // Body
  px(5, 11, BLACK);   px(6, 11, WHITE);   px(7, 11, WHITE);   px(8, 11, WHITE);   px(9, 11, BLACK);
  px(4, 12, WHITE);   px(5, 12, BLACK);   px(6, 12, WHITE);   px(7, 12, BLACK);   px(8, 12, WHITE);   px(9, 12, BLACK);   px(10, 12, WHITE);
  px(3, 13, WHITE);   px(4, 13, BLACK);   px(5, 13, WHITE);   px(6, 13, WHITE);   px(7, 13, WHITE);   px(8, 13, WHITE);   px(9, 13, WHITE);   px(10, 13, BLACK);   px(11, 13, WHITE);
  px(2, 14, WHITE);   px(3, 14, BLACK);   px(4, 14, WHITE);   px(5, 14, BLACK);   px(6, 14, WHITE);   px(7, 14, BLACK);   px(8, 14, WHITE);   px(9, 14, BLACK);   px(10, 14, WHITE);   px(11, 14, BLACK);   px(12, 14, WHITE);

  // Ears
  px(6, 3, PINK);   px(7, 3, PINK);
  px(5, 3, WHITE);  px(8, 3, WHITE);

  // Feet
  px(5, 15, PURP);   px(6, 15, PURP);   px(7, 15, PURP);   px(8, 15, PURP);
  px(4, 15, PURP);   px(9, 15, PURP);

  // Tail
  px(10, 12, PINK);  px(11, 13, PINK);
}());

/* Tech Stack Drawer Toggle */
(function initTechDrawer() {
  const btn = document.getElementById('btn-tech-stack');
  const drawer = document.getElementById('tech-stack-drawer');
  if (!btn || !drawer) return;

  let open = false;

  function toggle() {
    open = !open;
    if (open) {
      drawer.removeAttribute('hidden');
      setTimeout(() => {
        drawer.style.opacity = '1';
        drawer.style.transform = 'translateY(0) scale(1)';
      }, 10);
    } else {
      drawer.style.opacity = '0';
      drawer.style.transform = 'translateY(8px) scale(0.98)';
      setTimeout(() => drawer.setAttribute('hidden', ''), 300);
    }
  }

  btn.addEventListener('click', toggle);
  btn.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') toggle();
  });

  // Click outside to close
  document.addEventListener('click', (e) => {
    if (open && !drawer.contains(e.target) && !btn.contains(e.target)) toggle();
  });
})();
