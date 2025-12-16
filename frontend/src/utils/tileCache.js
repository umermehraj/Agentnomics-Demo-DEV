/* eslint-env browser */

const VERSION = 'v1';
const LS_PREFIX = `tileCache:${VERSION}:`;
const MEM = new Map();

const normText = (s) =>
  (s ?? '').toString().trim().replace(/\s+/g, ' ').toLowerCase();

const sortArray = (a) => (Array.isArray(a) ? [...a].sort() : a);

export function stableStringify(value) {
  const seen = new WeakSet();
  const enc = (v) => {
    if (v && typeof v === 'object') {
      if (seen.has(v)) return '"[Circular]"';
      seen.add(v);
      if (Array.isArray(v)) return `[${v.map(enc).join(',')}]`;
      const keys = Object.keys(v).sort();
      return `{${keys.map((k) => `${JSON.stringify(k)}:${enc(v[k])}`).join(',')}}`;
    }
    return JSON.stringify(v);
  };
  return enc(value);
}

export function normalizeSignature(sig) {
  const {
    reportId = null,
    tileId = null,
    prompt = null,
    filters = null,
    sort = null,
    storeIds = [],
    storeVersions = {},
    llmConfigVersion = 1,
    toolsVersion = 1,
    asOfDate = null,
    userScope = null,
  } = sig || {};

  const orderedStoreVersions = Object.fromEntries(
    Object.entries(storeVersions || {}).sort(([a], [b]) => a.localeCompare(b))
  );

  return {
    reportId,
    tileId,
    prompt: normText(prompt),
    filters: filters ?? null,
    sort: sort ?? null,
    storeIds: sortArray(storeIds),
    storeVersions: orderedStoreVersions,
    llmConfigVersion,
    toolsVersion,
    asOfDate,
    userScope,
  };
}

export async function sha256Hex(str) {
  const cryptoObj = (typeof window !== "undefined" && window.crypto) ? window.crypto : null;
  const hasSubtle = !!(cryptoObj && cryptoObj.subtle && typeof cryptoObj.subtle.digest === "function");
  const hasTextEncoder = typeof TextEncoder !== "undefined";

  if (hasSubtle && hasTextEncoder) {
    const enc = new TextEncoder();
    const buf = await cryptoObj.subtle.digest("SHA-256", enc.encode(str));
    return Array.from(new Uint8Array(buf))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  }

  let h = 0;
  for (let i = 0; i < str.length; i++) {
    h = (h << 5) - h + str.charCodeAt(i);
    h |= 0;
  }
  return String(h >>> 0);
}


export async function computeCacheKey(signature) {
  const norm = normalizeSignature(signature);
  const raw = stableStringify(norm);
  const hex = await sha256Hex(raw);
  return { key: `tile:${hex}`, normalized: norm };
}

function readDisk(key) {
  try {
    const raw = localStorage.getItem(LS_PREFIX + key);
    if (!raw) return null;
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function writeDisk(key, record) {
  try {
    localStorage.setItem(LS_PREFIX + key, JSON.stringify(record));
  } catch {}
}

export async function getOrFetchTile({ signature, fetcher, ttlMs = 1000 * 60 * 60 * 12 }) {
  const { key, normalized } = await computeCacheKey(signature);
  const now = Date.now();

  const fromMem = MEM.get(key);
  if (fromMem && now - fromMem.savedAt < ttlMs) {
    return { data: fromMem.data, cacheKey: key, normalizedSignature: normalized, from: 'mem' };
  }

  const fromDisk = readDisk(key);
  if (fromDisk && now - fromDisk.savedAt < ttlMs) {
    MEM.set(key, fromDisk);
    return { data: fromDisk.data, cacheKey: key, normalizedSignature: normalized, from: 'disk' };
  }

  const data = await fetcher();
  const record = { data, savedAt: now };
  MEM.set(key, record);
  writeDisk(key, record);
  return { data, cacheKey: key, normalizedSignature: normalized, from: 'network' };
}

export async function bustTile(signature) {
  const { key } = await computeCacheKey(signature);
  MEM.delete(key);
  try {
    localStorage.removeItem(LS_PREFIX + key);
  } catch {}
}

export function clearAllTiles() {
  const toDelete = [];
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k && k.startsWith(LS_PREFIX)) toDelete.push(k);
  }
  toDelete.forEach((k) => localStorage.removeItem(k));
  MEM.clear();
}
