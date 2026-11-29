/**
 * GestureFlow AI â€” Xpress Pixel Dog sprite
 * A black & white pixel-art puppy drawn from a character grid.
 * Used by the Xpress brand bubble and the tech-stack companion mark.
 */
(function (global) {
  'use strict';

  // Palette
  const PAL = {
    '.': null,              // transparent
    '#': '#0a0f18',         // outline / black fur
    'o': '#ffffff',         // white fur
    's': '#aaaaaa',         // soft grey shading
    'p': '#ffffff',         // pink tongue / nose accent
    'e': '#0a0f18'          // eye
  };

  // 20 x 18 side-profile puppy, facing right.
  const DOG = [
    '.......#####........',
    '......#ooooo#.......',
    '.....#ooooooo#......',
    '....#oo#ooo#oo#.....',
    '....#ooooooooo#.....',
    '.....#oo###oo#......',
    '..####.#ooo#.####...',
    '.#oooo##ooo##oooo#..',
    '.#oo##o#ooo#o##oo#..',
    '..#ooo##ooo##ooo#...',
    '...############.....',
    '..#oooooooooooo#....',
    '.#oooooooooooooos#..',
    '.#oooooooooooooos#..',
    '.#oo##ooooooooo##s#.',
    '.#oo##ooooooooo##ss#',
    '.####.##########sss#',
    '.#oo#.#oo##oo#.#sss#'
  ];

  function draw(canvas, opts) {
    if (!canvas) return;
    const scale = (opts && opts.scale) || 3;
    const cols = DOG[0].length;
    const rows = DOG.length;
    canvas.width = cols * scale;
    canvas.height = rows * scale;
    canvas.style.width = (opts && opts.cssWidth) || '44px';
    canvas.style.height = (opts && opts.cssHeight) || '44px';
    canvas.style.imageRendering = 'pixelated';

    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    for (let y = 0; y < rows; y++) {
      const line = DOG[y];
      for (let x = 0; x < cols; x++) {
        const c = PAL[line[x]];
        if (!c) continue;
        ctx.fillStyle = c;
        ctx.fillRect(x * scale, y * scale, scale, scale);
      }
    }
  }

  global.PixelDog = { draw, sprite: DOG };
})(window);
