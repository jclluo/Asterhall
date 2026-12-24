// Shared full-size character, map icon and chat portrait.
const team = [];
const spriteCache = new Map();
const portraits = new Map();
// Removed agents keep their place in the list, so old messages stay attributed. Pickers and the hall skip them.
const squadSlots = () => team.flatMap((bot, i) => bot.removed ? [] : [i]);

function loadPortraits() {
  portraits.clear();
  for (const bot of team) {
    if (!bot.portrait) continue;
    const image = new Image();
    image.onload = () => {
      portraits.set(bot.id, image);
      spriteCache.clear();
      manor.paint();
    };
    image.src = '/api/portrait/' + encodeURIComponent(bot.id);
  }
}

function asterhallFrame(bot, frame = 0, pose = 'idle', crop = false) {
  const f = crop || (typeof paused !== 'undefined' && paused) ? 0 : frame % 8;
  const key = [bot.id, bot.tint, f, pose, crop].join('/');
  if (spriteCache.has(key)) return spriteCache.get(key);
  const canvas = document.createElement('canvas');
  canvas.width = 224;
  canvas.height = 240;
  const c = canvas.getContext('2d');
  const ink = '#292540', shell = '#faf8ff', shade = '#c5c6e5', accent = bot.tint;
  const lift = [0, 3, 5, 3, 0, -3, -5, -3][f];
  c.lineWidth = 5;
  function box(x, y, w, h, r, color, outline = false) {
    c.beginPath();
    c.roundRect(x, y, w, h, r);
    c.fillStyle = color;
    c.fill();
    if (outline) {
      c.strokeStyle = ink;
      c.stroke();
    }
  }
  c.translate(0, lift);
  const custom = portraits.get(bot.id);
  if (custom) {
    c.drawImage(custom, 0, 0, 224, 240);
    spriteCache.set(key, canvas);
    return canvas;
  }
  // Hover ring, feet and enamel breastplate.
  box(81, 212 - lift, 62, 7, 4, accent);
  for (const x of [72, 121]) box(x, 173, 31, 28, 12, shade, true);
  box(66, 115, 92, 73, 31, shade, true);
  box(73, 120, 78, 58, 25, shell);
  box(95, 144, 34, 24, 10, ink);
  box(102, 151, 20, 9, 5, accent);
  // Antenna and earpieces.
  box(109, 21, 6, 22, 3, ink);
  box(101, 9, 22, 22, 11, accent, true);
  box(105, 13, 7, 7, 4, shell);
  for (const x of [18, 178]) box(x, 70, 28, 47, 13, accent, true);
  box(31, 37, 162, 101, 44, shade, true);
  box(34, 40, 156, 87, 39, shell);
  const glass = c.createLinearGradient(0, 54, 0, 119);
  glass.addColorStop(0, '#393559');
  glass.addColorStop(1, '#14142c');
  box(45, 54, 134, 66, 31, glass, true);
  box(65, 60, 46, 4, 2, '#59567b');
  const closed = f === 7 || pose === 'blink';
  for (const x of [85, 139]) {
    box(x - 7, closed ? 88 : 75, 14, closed ? 4 : 23, 7, accent);
    if (!closed) box(x - 4, 77, 7, 7, 4, shell);
  }
  c.beginPath();
  c.arc(112, 93, 7, .35, Math.PI - .35);
  c.strokeStyle = shell;
  c.lineWidth = 3;
  c.stroke();
  c.lineWidth = 5;
  const busy = pose === 'work' || pose === 'read';
  if (busy) {
    box(57, 148, 110, 49, 8, pose === 'work' ? '#56517b' : '#ffe5aa', true);
    if (pose === 'work') {
      box(103, 164, 18, 18, 9, accent);
      box(52, 192, 120, 10, 5, shade, true);
    } else {
      box(110, 150, 4, 44, 2, '#b08165');
    }
  }
  for (const side of [-1, 1]) {
    const y = 145 + side * (busy ? lift : -lift);
    box(97 + side * (busy ? 53 : 63), y, 30, 36, 15, shade, true);
    box(100 + side * (busy ? 53 : 63), y + 3, 24, 23, 12, shell);
  }
  spriteCache.set(key, canvas);
  return canvas;
}

function doll(id, frame, pose) {
  const art = asterhallFrame(team[id], frame, pose);
  const key = art;
  if (!spriteCache.has(key)) {
    const canvas = document.createElement('canvas');
    canvas.width = 56;
    canvas.height = 60;
    canvas.getContext('2d').drawImage(art, 0, 0, 56, 60);
    spriteCache.set(key, canvas);
  }
  return spriteCache.get(key);
}

function portrait(canvas, id, frame, pose, crop) {
  const custom = portraits.has(team[id].id);
  if (custom && canvas.width === 56) {
    // Preserve the native artwork on large squad cards and high-DPI screens.
    canvas.width = crop ? 136 : 224;
    canvas.height = crop ? 136 : 240;
    canvas.style.imageRendering = 'auto';
  }
  const c = canvas.getContext('2d');
  c.clearRect(0, 0, canvas.width, canvas.height);
  const art = asterhallFrame(team[id], frame, pose, crop);
  const src = crop ? (custom ? [44, 0, 136, 136] : [15, -18, 194, 194]) : [0, 0, 224, 240];
  c.drawImage(art, ...src, 0, 0, canvas.width, canvas.height);
}
