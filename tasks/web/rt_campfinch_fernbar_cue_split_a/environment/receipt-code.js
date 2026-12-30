// Version 1-L QR for the short alphanumeric reservation identifier.
// Each canvas includes the four-module quiet zone required for a scanner.
const ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:';

function multiply(a, b) {
  let product = 0;
  while (b) {
    if (b & 1) product ^= a;
    a = a << 1 ^ (a & 128 ? 0x11d : 0);
    b >>= 1;
  }
  return product;
}

function codewords(value) {
  const bits = [];
  function append(n, width) {
    for (let shift = width - 1; shift >= 0; shift--) bits.push(n >> shift & 1);
  }
  append(2, 4);
  append(value.length, 9);
  for (let i = 0; i < value.length; i += 2) {
    const first = ALPHABET.indexOf(value[i]);
    if (i + 1 < value.length) append(first * 45 + ALPHABET.indexOf(value[i + 1]), 11);
    else append(first, 6);
  }
  append(0, Math.min(4, 152 - bits.length));
  while (bits.length % 8) bits.push(0);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(bits.slice(i, i + 8).reduce((n, bit) => (n << 1) | bit, 0));
  for (let pad = 0; data.length < 19; pad++) data.push(pad % 2 ? 0x11 : 0xec);

  let generator = [1], root = 1;
  for (let degree = 0; degree < 7; degree++) {
    const expanded = new Array(generator.length + 1).fill(0);
    generator.forEach((coefficient, i) => {
      expanded[i] ^= coefficient;
      expanded[i + 1] ^= multiply(coefficient, root);
    });
    generator = expanded;
    root = multiply(root, 2);
  }
  const division = data.concat(new Array(7).fill(0));
  for (let i = 0; i < data.length; i++) {
    const lead = division[i];
    for (let j = 1; j < generator.length; j++) division[i + j] ^= multiply(lead, generator[j]);
  }
  return data.concat(division.slice(-7));
}

export function reservationQR(reference) {
  if (!reference || reference.length > 25 || [...reference].some(letter => !ALPHABET.includes(letter))) return null;
  const size = 21;
  const qr = Array.from({length: size}, () => new Array(size).fill(null));
  const set = (x, y, dark) => {
    if (x >= 0 && x < size && y >= 0 && y < size) qr[y][x] = Boolean(dark);
  };
  for (const [cx, cy] of [[3, 3], [17, 3], [3, 17]]) {
    for (let dy = -4; dy <= 4; dy++) {
      for (let dx = -4; dx <= 4; dx++) {
        const distance = Math.max(Math.abs(dx), Math.abs(dy));
        set(cx + dx, cy + dy, distance !== 2 && distance !== 4);
      }
    }
  }
  for (let i = 8; i < 13; i++) {
    set(i, 6, i % 2 === 0);
    set(6, i, i % 2 === 0);
  }

  // Format BCH bits for correction level L and mask pattern 0.
  const formatBit = n => (0x77c4 >> n) & 1;
  for (let i = 0; i <= 5; i++) set(8, i, formatBit(i));
  set(8, 7, formatBit(6));
  set(8, 8, formatBit(7));
  set(7, 8, formatBit(8));
  for (let i = 9; i < 15; i++) set(14 - i, 8, formatBit(i));
  for (let i = 0; i < 8; i++) set(size - 1 - i, 8, formatBit(i));
  for (let i = 8; i < 15; i++) set(8, size - 15 + i, formatBit(i));
  set(8, size - 8, true);

  const data = codewords(reference);
  let i = 0;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    const upward = ((right + 1) & 2) === 0;
    for (let row = 0; row < size; row++) {
      const y = upward ? size - 1 - row : row;
      for (const x of [right, right - 1]) {
        if (qr[y][x] !== null) continue;
        const bit = (data[i >> 3] >> (7 - (i & 7))) & 1;
        set(x, y, bit ^ Number((x + y) % 2 === 0));
        i++;
      }
    }
  }
  return qr;
}

export function paintReceiptCodes(root) {
  for (const canvas of root.querySelectorAll('canvas[data-reservation-code]')) {
    const grid = reservationQR(canvas.dataset.reservationCode);
    if (!grid) continue;
    const ctx = canvas.getContext('2d');
    const moduleSize = canvas.width / (grid.length + 8);
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#18232c';
    grid.forEach((row, y) => row.forEach((dark, x) => {
      if (dark) ctx.fillRect((x + 4) * moduleSize, (y + 4) * moduleSize, moduleSize, moduleSize);
    }));
  }
}
