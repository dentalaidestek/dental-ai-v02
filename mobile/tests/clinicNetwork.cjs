// KlinikArkadaşım mobil kontratları: API istemcisi yolları, ekran sözleşmeleri
// ve kayıt payload kuralları. Gerçek TS kaynakları transpile edilerek yüklenir.
const ts = require('typescript'), fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict'), { test } = require('node:test');

const loadModuleRealm = (code, exports, require = () => { throw Error('unexpected require: ' + arguments[2]); }) => {
  vm.runInThisContext('(function(exports,require,module,__filename,__dirname){' + code + '\n})', { filename: 'synthetic-module.js' })(exports, require, { exports }, 'synthetic-module.js', '.');
};
const transpile = (source, jsx = false) => ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, ...(jsx ? { jsx: ts.JsxEmit.React } : {}) },
}).outputText;

// === clinicApi istemcisi: yollar, gövde ve sorgu kuralları ===
function apiHarness() {
  const calls = [];
  const responses = new Map();
  const fetchStub = async (url, init) => {
    calls.push({ url, init: init || {} });
    const status = responses.has(url) ? responses.get(url).status : 200;
    const body = responses.has(url) ? responses.get(url).body : { ok: true };
    return { ok: status < 400, status, text: async () => JSON.stringify(body) };
  };
  const source = fs.readFileSync(require.resolve('../src/clinicApi.ts'), 'utf8');
  const code = transpile(source);
  const exports = {};
  const requireStub = (name) => {
    if (name === './api') return { ApiError: class ApiError extends Error { constructor(status, message) { super(message); this.status = status; } }, API_BASE: 'https://dentalai.tr/api/mobile/v1' };
    if (name === './apiBase') return { currentApiBase: () => 'https://dentalai.tr/api/mobile/v1' };
    if (name === './sessionExpiry') return { revalidateSession: async () => {} };
    if (name === './apiCompatibility') return { MISSING_API_ROUTE_MESSAGE: 'Sunucu güncellenmeli.' };
    throw Error('unexpected require ' + name);
  };
  // Stub, çağrılar bitene kadar global fetch yerine geçer; dispose ile geri verilir.
  const originalFetch = global.fetch;
  global.fetch = fetchStub;
  loadModuleRealm(code, exports, requireStub);
  return {
    exports, calls, responses,
    dispose() { global.fetch = originalFetch; },
  };
}

test('clinicApi hits the clinic-network routes with bearer headers and JSON bodies', async () => {
  const harness = apiHarness();
  const { exports: clinic, calls } = harness;
  try {
  await clinic.getNetworkMe('tok');
  await clinic.createClinic('tok', { name: 'K', city: 'İstanbul', district: 'Kadıköy', address: 'A' });
  await clinic.getJobListings('tok', { city: 'İstanbul', hekim_type: 'SPECIALIST', q: 'hekim' }, 42);
  await clinic.createOffer('tok', { receiver_user_id: 7, offer_type: 'OTHER', title: 't', description: 'd', idempotency_key: 'k'.repeat(20) });
  await clinic.sendMessage('tok', 3, 'Merhaba', 'm'.repeat(20), { listing_id: 5 });
  assert.equal(calls[0].url, 'https://dentalai.tr/api/mobile/v1/clinic-network/me');
  assert.equal(calls[0].init.headers.Authorization, 'Bearer tok');
  assert.equal(calls[1].init.method, 'POST');
  assert.deepEqual(JSON.parse(calls[1].init.body).clinic_type || null, null);
  const listingsUrl = new URL(calls[2].url);
  assert.equal(listingsUrl.pathname, '/api/mobile/v1/clinic-network/job-listings');
  assert.equal(listingsUrl.searchParams.get('city'), 'İstanbul');
  assert.equal(listingsUrl.searchParams.get('hekim_type'), 'SPECIALIST');
  assert.equal(listingsUrl.searchParams.get('before'), '42');
  assert.equal(listingsUrl.searchParams.get('q'), 'hekim');
  assert.equal(new URL(calls[3].url).pathname, '/api/mobile/v1/clinic-network/offers');
  const messageBody = JSON.parse(calls[4].init.body);
  assert.equal(messageBody.related_listing_id, 5);
  } finally { harness.dispose(); }
});

test('clinicApi maps gateway errors to Turkish messages without leaking internals', async () => {
  const harness = apiHarness();
  try {
    harness.responses.set('https://dentalai.tr/api/mobile/v1/clinic-network/me', { status: 404, body: { detail: 'Not Found' } });
    await assert.rejects(() => harness.exports.getNetworkMe('tok'), (e) => e.status === 404 && e.message === 'Sunucu güncellenmeli.');
    harness.responses.set('https://dentalai.tr/api/mobile/v1/clinic-network/offers', { status: 429, body: { detail: 'Reddedilen teklifin ardından bu kullanıcıya bir süre yeni teklif gönderemezsiniz.' } });
    await assert.rejects(() => harness.exports.createOffer('tok', { receiver_user_id: 1, offer_type: 'OTHER', title: 't', description: 'd', idempotency_key: 'k'.repeat(20) }), (e) => e.status === 429 && /süre/.test(e.message));
  } finally { harness.dispose(); }
});

test('label maps cover every server status and the specialty list stays server-owned', () => {
  const harness = apiHarness();
  const { exports: clinic } = harness;
  try {
  for (const status of ['DRAFT', 'PUBLISHED', 'PAUSED', 'FILLED', 'EXPIRED', 'CLOSED']) {
    assert.ok(clinic.LISTING_STATUS_LABELS[status], 'listing ' + status);
  }
  for (const status of ['SENT', 'REVIEWED', 'ACCEPTED', 'REJECTED']) {
    assert.ok(clinic.APPLICATION_STATUS_LABELS[status], 'application ' + status);
  }
  for (const status of ['PENDING', 'ACCEPTED', 'REJECTED', 'WITHDRAWN', 'EXPIRED']) {
    assert.ok(clinic.OFFER_STATUS_LABELS[status], 'offer ' + status);
  }
  assert.equal(clinic.WORK_TYPES.length, 5);
  assert.ok(clinic.TR_CITIES.includes('Erzurum') && clinic.TR_CITIES.includes('İstanbul'));
  assert.equal(clinic.TR_CITIES.length, 81, '81 il');
  // Branşlar istemcide sabitlenmez; sunucu options'tan gelir.
  assert.ok(!JSON.stringify(clinic).includes('Periodontoloji'));
  } finally { harness.dispose(); }
});
