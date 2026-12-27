// Node test harness helper: expo-secure-store and expo-crypto ship Metro-only
// ESM builds (extension-less relative imports), so any test that transitively
// requires src/api.ts crashes under plain Node resolution. Pre-seed the require
// cache with minimal CJS stubs before the first src/ require.
const fs = require('node:fs');
const path = require('node:path');

function stubPackage(packageName, entryRelative, stub) {
  const entry = path.join(__dirname, '..', '..', 'node_modules', packageName, entryRelative);
  if (!fs.existsSync(entry)) return false;
  if (require.cache[entry]) return true;
  require.cache[entry] = { id: entry, filename: entry, loaded: true, exports: stub, children: [], paths: [] };
  return true;
}

// Minimal surface actually used by src/api.ts and the unit tests.
const secureStoreStub = {
  getItemAsync: async () => null,
  setItemAsync: async () => undefined,
  deleteItemAsync: async () => undefined,
};
const cryptoStub = {
  getRandomBytesAsync: async length => new Uint8Array(Number(length) || 16),
  randomUUID: () => '00000000-0000-4000-8000-000000000001',
};

const secureStoreReady = stubPackage('expo-secure-store', 'build/SecureStore.js', secureStoreStub);
const cryptoReady = stubPackage('expo-crypto', 'build/Crypto.js', cryptoStub);

module.exports = { secureStoreReady, cryptoReady };
