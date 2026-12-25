// A QR code drawn here, so that what it holds never leaves the page. Byte mode,
// error correction M, one mask (a reader takes the mask from the code itself),
// versions 1 to 15: 412 bytes, far more than an authenticator address.

// Per version: error bytes of a block, blocks, all bytes.
const SIZES = [[10, 1, 26], [16, 1, 44], [26, 1, 70], [18, 2, 100], [24, 2, 134], [16, 4, 172],
  [18, 4, 196], [22, 4, 242], [22, 5, 292], [26, 5, 346], [30, 5, 404], [22, 8, 466], [22, 9, 532],
  [24, 9, 581], [24, 10, 655]];
const ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42],
  [6, 26, 46], [6, 28, 50], [6, 30, 54], [6, 32, 58], [6, 34, 62], [6, 26, 46, 66],
  [6, 26, 48, 70]];

function times(x, y) {
  let z = 0;
  for (let i = 7; i >= 0; i -= 1) z = (z << 1) ^ ((z >>> 7) * 0x11d) ^ (((y >>> i) & 1) * x);
  return z;
}

// The Reed-Solomon bytes of one block.
function check(data, count) {
  const divisor = new Array(count).fill(0);
  divisor[count - 1] = 1;
  let root = 1;
  for (let i = 0; i < count; i += 1) {
    for (let j = 0; j < count; j += 1) divisor[j] = times(divisor[j], root) ^ (divisor[j + 1] || 0);
    root = times(root, 2);
  }
  const rest = new Array(count).fill(0);
  for (const byte of data) {
    const factor = byte ^ rest.shift();
    rest.push(0);
    divisor.forEach((d, i) => { rest[i] ^= times(d, factor); });
  }
  return rest;
}

// The text as bytes with its length, filled up, cut in blocks and interleaved.
function codewords(bytes, version) {
  const [extra, blocks, all] = SIZES[version - 1];
  const room = all - extra * blocks;
  const bits = [];
  const put = (value, length) => {
    for (let i = length - 1; i >= 0; i -= 1) bits.push((value >>> i) & 1);
  };
  put(4, 4);
  put(bytes.length, version < 10 ? 8 : 16);
  bytes.forEach((byte) => put(byte, 8));
  put(0, Math.min(4, room * 8 - bits.length));
  put(0, (8 - (bits.length % 8)) % 8);
  for (let pad = 0xec; bits.length < room * 8; pad ^= 0xec ^ 0x11) put(pad, 8);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(Number.parseInt(bits.slice(i, i + 8).join(""), 2));
  const parts = [];
  for (let i = 0, at = 0; i < blocks; i += 1) {
    const length = Math.floor(room / blocks) + (i < blocks - (room % blocks) ? 0 : 1);
    const part = data.slice(at, at + length);
    at += length;
    parts.push({ part, extra: check(part, extra) });
  }
  const out = [];
  for (let i = 0; i <= Math.floor(room / blocks); i += 1) {
    parts.forEach(({ part }) => { if (i < part.length) out.push(part[i]); });
  }
  for (let i = 0; i < extra; i += 1) parts.forEach((p) => out.push(p.extra[i]));
  return out;
}

// The remainder that protects the format and version numbers.
function guarded(value, length, divisor) {
  let rest = value;
  for (let i = 0; i < length; i += 1) rest = (rest << 1) ^ ((rest >>> (length - 1)) * divisor);
  return (value << length) | rest;
}

// The squares of the code for *text*: rows of true (dark) and false.
export function squares(text) {
  const bytes = [...new TextEncoder().encode(text)];
  const version = SIZES.findIndex(([extra, blocks, all], i) => (
    bytes.length + (i < 9 ? 2 : 3) <= all - extra * blocks)) + 1;
  if (!version) throw new Error("too long");
  const size = version * 4 + 17;
  const dark = Array.from({ length: size }, () => new Array(size).fill(false));
  const fixed = Array.from({ length: size }, () => new Array(size).fill(false));
  const set = (x, y, on) => {
    dark[y][x] = Boolean(on);
    fixed[y][x] = true;
  };
  for (let i = 0; i < size; i += 1) {
    set(6, i, i % 2 === 0);
    set(i, 6, i % 2 === 0);
  }
  for (const [cx, cy] of [[3, 3], [size - 4, 3], [3, size - 4]]) {
    for (let dy = -4; dy <= 4; dy += 1) {
      for (let dx = -4; dx <= 4; dx += 1) {
        const [x, y] = [cx + dx, cy + dy];
        const far = Math.max(Math.abs(dx), Math.abs(dy));
        if (x >= 0 && x < size && y >= 0 && y < size) set(x, y, far !== 2 && far !== 4);
      }
    }
  }
  const spots = ALIGN[version - 1];
  const last = spots.length - 1;
  spots.forEach((cy, i) => spots.forEach((cx, j) => {
    if ((i === 0 && (j === 0 || j === last)) || (i === last && j === 0)) return;
    for (let dy = -2; dy <= 2; dy += 1) {
      for (let dx = -2; dx <= 2; dx += 1) {
        set(cx + dx, cy + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
      }
    }
  }));
  // Error correction M and mask 0.
  const format = guarded(0, 10, 0x537) ^ 0x5412;
  const bit = (value, i) => (value >>> i) & 1;
  for (let i = 0; i <= 5; i += 1) set(8, i, bit(format, i));
  set(8, 7, bit(format, 6));
  set(8, 8, bit(format, 7));
  set(7, 8, bit(format, 8));
  for (let i = 9; i < 15; i += 1) set(14 - i, 8, bit(format, i));
  for (let i = 0; i < 8; i += 1) set(size - 1 - i, 8, bit(format, i));
  for (let i = 8; i < 15; i += 1) set(8, size - 15 + i, bit(format, i));
  set(8, size - 8, true);
  if (version >= 7) {
    const number = guarded(version, 12, 0x1f25);
    for (let i = 0; i < 18; i += 1) {
      const [a, b] = [size - 11 + (i % 3), Math.floor(i / 3)];
      set(a, b, bit(number, i));
      set(b, a, bit(number, i));
    }
  }
  const data = codewords(bytes, version);
  let at = 0;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let step = 0; step < size; step += 1) {
      for (let side = 0; side < 2; side += 1) {
        const x = right - side;
        const y = ((right + 1) & 2) === 0 ? size - 1 - step : step;
        if (fixed[y][x]) continue;
        const on = at < data.length * 8 && bit(data[at >>> 3], 7 - (at & 7)) === 1;
        dark[y][x] = on !== ((x + y) % 2 === 0);
        at += 1;
      }
    }
  }
  return dark;
}

// The picture: black on white in both themes, with the quiet edge a reader needs.
export function qr(text, label) {
  const rows = squares(text);
  const make = (tag, attributes) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, String(value)));
    return node;
  };
  const side = rows.length + 8;
  const picture = make("svg", { viewBox: `0 0 ${side} ${side}`, role: "img", class: "qr",
    "aria-label": label, "shape-rendering": "crispEdges" });
  const path = rows.map((row, y) => row.map((on, x) => (on ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))
    .join("")).join("");
  picture.append(make("rect", { width: side, height: side, fill: "#fff" }),
    make("path", { d: path, fill: "#000" }));
  return picture;
}
