// Reads the text parts of a Word file in the browser, refusing ones built to unpack into gigabytes.
const MOST = 150 * 1024 * 1024;
export async function unzip(bytes, want) { // the parts of a Word or Excel file that hold text
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.length), dec = new TextDecoder(), out = new Map(); let e = bytes.length - 22, total = 0;
  while (e >= 0 && v.getUint32(e, true) !== 0x06054b50) e--;
  if (e < 0) throw new Error('not a zip');
  for (let n = v.getUint16(e + 10, true), p = v.getUint32(e + 16, true); n-- > 0;) {
    if (v.getUint32(p, true) !== 0x02014b50) throw new Error('damaged');
    const how = v.getUint16(p + 10, true), size = v.getUint32(p + 20, true), nl = v.getUint16(p + 28, true), name = dec.decode(bytes.subarray(p + 46, p + 46 + nl)), at = v.getUint32(p + 42, true);
    p += 46 + nl + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
    if (!want(name)) continue;
    const from = at + 30 + v.getUint16(at + 26, true) + v.getUint16(at + 28, true), raw = bytes.subarray(from, from + size);
    if (how === 0) { out.set(name, dec.decode(raw)); continue; }
    if (how !== 8) throw new Error('unknown packing');
    const r = new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader(), bits = [], d = new TextDecoder();
    for (let x; !(x = await r.read()).done;) { total += x.value.length; if (total > MOST) { r.cancel(); throw Object.assign(new Error("That file is too big once it's unpacked. Split it, or paste the part you need."), { big: true }); } bits.push(d.decode(x.value, { stream: true })); }
    out.set(name, bits.join('') + d.decode());
  }
  for (const x of out.values()) if (/<!DOCTYPE/i.test(x)) throw new Error('unexpected DOCTYPE');
  return out;
}
const xml = (s) => { const d = new DOMParser().parseFromString(s, 'application/xml'); if (d.querySelector('parsererror')) throw new Error('damaged'); return d; };
const tags = (el, name) => [...el.getElementsByTagNameNS('*', name)];
export async function wordText(bytes) {
  const parts = await unzip(bytes, (n) => n === 'word/document.xml');
  if (!parts.size) throw new Error('no document');
  return tags(xml(parts.get('word/document.xml')), 'p').map((p) => tags(p, 't').map((t) => t.textContent).join('')).join('\n').trim();
}
