const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

async function main() {
  const sourcePath = path.resolve(__dirname, '../api/web/history-store.js');
  const source = fs.readFileSync(sourcePath, 'utf8');
  const moduleUrl = `data:text/javascript;base64,${Buffer.from(source).toString('base64')}`;
  const { createHistoryStore } = await import(moduleUrl);
  const connectionSource = fs.readFileSync(path.resolve(__dirname, '../api/web/connection-status.js'), 'utf8');
  const connectionUrl = `data:text/javascript;base64,${Buffer.from(connectionSource).toString('base64')}`;
  const { createConnectionStatus } = await import(connectionUrl);
  const resultSource = fs.readFileSync(path.resolve(__dirname, '../api/web/result-format.js'), 'utf8');
  const resultUrl = `data:text/javascript;base64,${Buffer.from(resultSource).toString('base64')}`;
  const { createResultFormatting, normalizeModelInfo } = await import(resultUrl);
  const apiSource = fs.readFileSync(path.resolve(__dirname, '../api/web/api-client.js'), 'utf8');
  const apiUrl = `data:text/javascript;base64,${Buffer.from(apiSource).toString('base64')}`;
  const { createApiClient, activeRequestCount } = await import(apiUrl);
  const shellSource = fs.readFileSync(path.resolve(__dirname, '../api/web/shell-updates.js'), 'utf8');
  const shellUrl = `data:text/javascript;base64,${Buffer.from(shellSource).toString('base64')}`;
  const { shouldAutoReload, createShellUpdates, RELOAD_GUARD_PREFIX } = await import(shellUrl);
  const donationSource = fs.readFileSync(path.resolve(__dirname, '../api/web/donate.js'), 'utf8');
  const donationUrl = `data:text/javascript;base64,${Buffer.from(donationSource).toString('base64')}`;
  const { buildDonationPayload, createDonationForm, formatPiiFinding, PRIVACY_NOTICE_VERSION } = await import(donationUrl);
  assert.equal(PRIVACY_NOTICE_VERSION, '2026-11-01-v4');
  assert.deepEqual(buildDonationPayload({
    message: 'Synthetic local fixture', labelHint: 'spam', language: 'tl', consent: true,
    authorizedToShare: true,
  }), {
    message: 'Synthetic local fixture', label_hint: 'spam', language: 'tl', consent: true,
    authorized_to_share: true, model_research_consent: false,
    notice_version: '2026-11-01-v4',
  });
  assert.throws(() => buildDonationPayload({ message: 'Fixture', consent: false }), /Consent is required/);
  assert.throws(() => buildDonationPayload({ message: 'Fixture', consent: true }), /authorized to share/);
  assert.equal(formatPiiFinding({ category: 'phone', value: '0917-123-4567' }), 'phone: 0917-123-4567');

  function donationDocument() {
    const selectors = [
      '#donation-form', '#donation-message', '#donation-label-hint', '#donation-language',
      '#donation-consent', '#donation-authorized', '#donation-research-consent',
      '#donation-submit', '#donation-status', '#withdrawal-status', '#donation-pii-findings',
      '#donation-withdrawal-form', '#donation-withdrawal-id', '#donation-withdraw',
    ];
    const nodes = Object.fromEntries(selectors.map((selector) => [selector, {
      value: selector === '#donation-message' ? 'Synthetic local fixture' : '',
      checked: selector === '#donation-consent' || selector === '#donation-authorized',
      disabled: false,
      hidden: selector === '#donation-pii-findings',
      dataset: {},
      handlers: {},
      attributes: {},
      setAttribute(name, value) { this.attributes[name] = value; },
      removeAttribute(name) { delete this.attributes[name]; },
      focus() { this.focused = true; },
      addEventListener(type, callback) { this.handlers[type] = callback; },
      replaceChildren() {},
      append() {},
      reportValidity() { return true; },
    }]));
    return {
      nodes,
      querySelector(selector) { return nodes[selector] || null; },
      createElement() { return { textContent: '' }; },
    };
  }

  async function submit(element) {
    await element.handlers.submit({ preventDefault() {} });
  }

  const stalledSubmitDocument = donationDocument();
  let stalledSubmitRequests = 0;
  createDonationForm({
    documentRef: stalledSubmitDocument,
    timeoutMs: 5,
    fetchImpl: (_url, { signal }) => {
      stalledSubmitRequests += 1;
      return new Promise((_resolve, reject) => signal.addEventListener('abort', () => {
        const error = new Error('aborted');
        error.name = 'AbortError';
        reject(error);
      }, { once: true }));
    },
  });
  stalledSubmitDocument.nodes['#donation-withdrawal-id'].value = 'b'.repeat(32);
  await submit(stalledSubmitDocument.nodes['#donation-form']);
  assert.equal(stalledSubmitRequests, 1, 'a timed-out donation request is never automatically resent');
  assert.equal(stalledSubmitDocument.nodes['#donation-submit'].disabled, false,
    'submission control is restored after timeout');
  assert.equal(stalledSubmitDocument.nodes['#donation-submit'].focused, true);
  assert.match(stalledSubmitDocument.nodes['#donation-status'].textContent, /outcome may be uncertain/i,
    'timeout explains that server-side acceptance may have happened');
  assert.equal(stalledSubmitDocument.nodes['#donation-message'].value, 'Synthetic local fixture',
    'the user retains control of text after an uncertain timeout');
  assert.equal(stalledSubmitDocument.nodes['#donation-withdrawal-id'].value, '',
    'a stale withdrawal ID is cleared when a new valid submission begins');

  const retryDocument = donationDocument();
  const sent = [];
  createDonationForm({
    documentRef: retryDocument,
    fetchImpl: async (_url, options) => {
      assert.equal(options.redirect, 'error', 'private donation body must not follow redirects');
      sent.push(JSON.parse(options.body));
      if (sent.length === 1) throw new Error('simulated lost receipt');
      return { ok: true, status: 201, json: async () => ({ status: 'received', record_id: 'c'.repeat(32), notice_version: '2026-11-01-v4', retention_days: 90 }) };
    },
  });
  await submit(retryDocument.nodes['#donation-form']);
  retryDocument.nodes['#donation-message'].value = 'Edited fictional fixture';
  await submit(retryDocument.nodes['#donation-form']);
  assert.equal(sent.length, 1, 'uncertain request cannot be replaced by an edited retry');
  retryDocument.nodes['#donation-message'].value = 'Synthetic local fixture';
  await submit(retryDocument.nodes['#donation-form']);
  assert.equal(sent.length, 2);
  assert.match(sent[0].submission_key, /^[a-f0-9]{32}$/);
  assert.deepEqual(sent[0], sent[1], 'manual retry reuses the opaque key and exact choices');

  for (const invalid of [
    { status: 'received', record_id: 'a'.repeat(32), notice_version: 'wrong', retention_days: 90 },
    { status: 'received', record_id: 'a'.repeat(32), notice_version: '2026-11-01-v4', retention_days: 900 },
    { status: 'unknown', record_id: 'a'.repeat(32), notice_version: '2026-11-01-v4', retention_days: 90 },
  ]) {
    const document = donationDocument();
    createDonationForm({
      documentRef: document,
      fetchImpl: async () => ({ ok: true, status: 201, json: async () => invalid }),
    });
    await submit(document.nodes['#donation-form']);
    assert.match(document.nodes['#donation-status'].textContent, /could not confirm/i);
    assert.equal(document.nodes['#donation-message'].value, 'Synthetic local fixture');
    assert.equal(document.nodes['#donation-withdrawal-id'].value, '');
  }

  for (const failure of [
    { status: 400, json: async () => { throw new SyntaxError("fictional proxy HTML"); } },
    { status: 422, json: async () => ({ error: { code: "unknown", message: "Fictional gateway failure" } }) },
    { status: 400, json: async () => ({ error: { code: "notice_version_mismatch" } }) },
  ]) {
    const document = donationDocument();
    const requests = [];
    createDonationForm({
      documentRef: document,
      fetchImpl: async (_url, options) => {
        requests.push(JSON.parse(options.body));
        if (requests.length === 1) return { ok: false, ...failure };
        return { ok: true, status: 201, json: async () => ({
          status: 'received', record_id: 'e'.repeat(32), notice_version: '2026-11-01-v4', retention_days: 90,
        }) };
      },
    });
    await submit(document.nodes['#donation-form']);
    assert.match(document.nodes['#donation-status'].textContent, /uncertain/i);
    document.nodes['#donation-message'].value = 'Edited fictional fixture';
    await submit(document.nodes['#donation-form']);
    assert.equal(requests.length, 1);
    document.nodes['#donation-message'].value = 'Synthetic local fixture';
    await submit(document.nodes['#donation-form']);
    assert.deepEqual(requests[0], requests[1]);
  }

  const definitiveDocument = donationDocument();
  const definitiveRequests = [];
  createDonationForm({
    documentRef: definitiveDocument,
    fetchImpl: async (_url, options) => {
      definitiveRequests.push(JSON.parse(options.body));
      return { ok: false, status: 422, json: async () => ({
        error: { code: 'validation_error', message: 'Fictional validation rejection' },
      }) };
    },
  });
  await submit(definitiveDocument.nodes['#donation-form']);
  definitiveDocument.nodes['#donation-message'].value = 'Edited fictional fixture';
  await submit(definitiveDocument.nodes['#donation-form']);
  assert.equal(definitiveRequests.length, 2);
  assert.notEqual(definitiveRequests[0].submission_key, definitiveRequests[1].submission_key);

  const uncertainDocument = donationDocument();
  const uncertainRequests = [];
  createDonationForm({
    documentRef: uncertainDocument,
    fetchImpl: async (_url, options) => {
      uncertainRequests.push(JSON.parse(options.body));
      for (const selector of ['#donation-message', '#donation-consent', '#donation-withdraw']) {
        assert.equal(uncertainDocument.nodes[selector].disabled, true, 'pending form inputs are locked');
      }
      if (uncertainRequests.length === 1) {
        return { ok: true, status: 201, json: async () => ({ record_id: 'invalid-receipt' }) };
      }
      if (uncertainRequests.length === 2) {
        return { ok: false, status: 422, json: async () => ({ error: { message: 'Fixture rejection' } }) };
      }
      return { ok: true, status: 201, json: async () => ({ status: 'received', record_id: 'd'.repeat(32), notice_version: '2026-11-01-v4', retention_days: 90 }) };
    },
  });
  await submit(uncertainDocument.nodes['#donation-form']);
  assert.equal(uncertainDocument.nodes['#donation-message'].disabled, false);
  assert.equal(uncertainDocument.nodes['#donation-withdrawal-id'].value, '');
  await submit(uncertainDocument.nodes['#donation-form']);
  assert.match(uncertainDocument.nodes['#donation-status'].textContent, /earlier submission outcome may still be uncertain/);
  uncertainDocument.nodes['#donation-message'].value = 'Different fictional text';
  await submit(uncertainDocument.nodes['#donation-form']);
  assert.equal(uncertainRequests.length, 2);
  uncertainDocument.nodes['#donation-message'].value = 'Synthetic local fixture';
  await submit(uncertainDocument.nodes['#donation-form']);
  assert.equal(uncertainRequests.length, 3);
  assert.deepEqual(uncertainRequests[0], uncertainRequests[2]);
  assert.equal(uncertainDocument.nodes['#donation-withdrawal-id'].value, 'd'.repeat(32));

  const stalledWithdrawalDocument = donationDocument();
  let stalledWithdrawalRequests = 0;
  createDonationForm({
    documentRef: stalledWithdrawalDocument,
    timeoutMs: 5,
    fetchImpl: (url, { method, body, signal, redirect }) => {
      assert.equal(redirect, 'error');
      stalledWithdrawalRequests += 1;
      if (url === '/donate' && method === 'POST') {
        return Promise.resolve({
          ok: true,
          status: 201,
          json: async () => ({ status: 'received', record_id: 'a'.repeat(32), notice_version: '2026-11-01-v4', retention_days: 90 }),
        });
      }
      assert.equal(url, '/donate', 'withdrawal capability is not placed in a URL path');
      assert.equal(method, 'DELETE');
      assert.deepEqual(JSON.parse(body), { record_id: 'a'.repeat(32) },
        'withdrawal ID is sent only in the JSON request body');
      return new Promise((_resolve, reject) => signal.addEventListener('abort', () => {
        const error = new Error('aborted');
        error.name = 'AbortError';
        reject(error);
      }, { once: true }));
    },
  });
  await submit(stalledWithdrawalDocument.nodes['#donation-form']);
  assert.equal(stalledWithdrawalDocument.nodes['#donation-withdrawal-id'].value, 'a'.repeat(32),
    'withdrawal ID is displayed in a user-copyable field');
  assert.equal(stalledWithdrawalDocument.nodes['#donation-withdrawal-id'].focused, true);
  assert.equal(stalledWithdrawalDocument.nodes['#donation-consent'].checked, false,
    'review consent must be re-selected for each donation');
  assert.equal(stalledWithdrawalDocument.nodes['#donation-authorized'].checked, false,
    'sharing authorization must be re-selected for each donation');
  assert.equal(stalledWithdrawalDocument.nodes['#donation-research-consent'].checked, false,
    'optional research consent must reset after submission');
  await submit(stalledWithdrawalDocument.nodes['#donation-withdrawal-form']);
  assert.equal(stalledWithdrawalRequests, 2, 'a timed-out withdrawal is never automatically resent');
  assert.equal(stalledWithdrawalDocument.nodes['#donation-withdraw'].disabled, false,
    'withdrawal control is restored after timeout');
  assert.equal(stalledWithdrawalDocument.nodes['#donation-withdraw'].focused, true);
  assert.match(stalledWithdrawalDocument.nodes['#withdrawal-status'].textContent, /could not confirm/i,
    'withdrawal timeout does not claim deletion failed or succeeded');

  for (const payload of [null, { status: "ok" }, { status: "withdrawn" }]) {
    const document = donationDocument();
    document.nodes['#donation-withdrawal-id'].value = 'c'.repeat(32);
    createDonationForm({
      documentRef: document,
      fetchImpl: async () => ({
        ok: true,
        json: async () => {
          if (payload === null) throw new SyntaxError("fictional non-JSON response");
          return payload;
        },
      }),
    });
    await submit(document.nodes['#donation-withdrawal-form']);
    const status = document.nodes['#withdrawal-status'].textContent;
    assert.match(status, payload?.status === 'withdrawn' ? /erasure is not confirmed/i : /could not confirm/i);
    assert.equal(document.nodes['#donation-withdrawal-id'].value, 'c'.repeat(32));
    assert.equal(document.nodes['#donation-withdraw'].disabled, false);
  }

  const researchConsentDocument = donationDocument();
  researchConsentDocument.nodes['#donation-research-consent'].checked = true;
  let submittedDonation = null;
  createDonationForm({
    documentRef: researchConsentDocument,
    fetchImpl: async (_url, options) => {
      submittedDonation = JSON.parse(options.body);
      return { ok: true, status: 201, json: async () => ({ status: 'received', record_id: 'c'.repeat(32), notice_version: '2026-11-01-v4', retention_days: 90 }) };
    },
  });
  await submit(researchConsentDocument.nodes['#donation-form']);
  assert.equal(submittedDonation.model_research_consent, true,
    'optional research consent is sent only when selected');
  assert.match(researchConsentDocument.nodes['#donation-status'].textContent,
    /separate model-research choice was recorded/i,
    'success wording must match the submitted consent choice');
  assert.equal(researchConsentDocument.nodes['#donation-research-consent'].checked, false,
    'optional research consent resets after a successful submission');

  const values = new Map();
  const storage = {
    getItem(key) { return values.has(key) ? values.get(key) : null; },
    setItem(key, value) { values.set(key, value); },
    removeItem(key) { values.delete(key); },
  };
  const store = createHistoryStore(() => storage, { limit: 2 });
  assert.deepEqual(store.load(), [], 'history starts disabled');
  store.save([{ message: 'must not persist' }]);
  assert.equal(values.has('smsd_history_v1'), false, 'save while disabled removes legacy content');
  assert.equal(store.setEnabled(true), true);
  assert.deepEqual(store.save([{ message: 'one' }, { message: 'two' }, { message: 'three' }]), [
    { message: 'one' }, { message: 'two' },
  ], 'saved history is capped at the configured limit');
  assert.deepEqual(store.load(), [{ message: 'one' }, { message: 'two' }]);
  store.setEnabled(false);
  assert.equal(values.has('smsd_history_v1'), false, 'disabling history erases stored message text');
  const unavailable = createHistoryStore(() => { throw new Error('storage denied'); });
  assert.deepEqual(unavailable.load(), [], 'blocked browser storage fails closed');
  const nodes = Object.fromEntries(['api-status', 'readiness-status', 'browser-status'].map((id) => [id, { textContent: '', dataset: {} }]));
  const banner = { classes: new Set(['hidden']), classList: {
    remove(name) { banner.classes.delete(name); }, add(name) { banner.classes.add(name); },
  } };
  const status = createConnectionStatus({
    element: (id) => nodes[id], translate: (key) => key,
    browserOnline: () => false, offlineBanner: banner,
  });
  status.setApiAvailability(true, 2);
  status.setModelReadiness(false, 2);
  assert.equal(status.setModelReadiness(true, 1), false, 'stale readiness response is ignored');
  assert.equal(status.setApiAvailability('timeout', 1), false, 'stale reachability response is ignored');
  assert.equal(nodes['api-status'].textContent, 'service.apiAvailable');
  assert.equal(nodes['readiness-status'].textContent, 'service.modelUnavailable');
  assert.equal(nodes['browser-status'].textContent, 'service.browserOffline');
  status.showOfflineBanner();
  assert.equal(banner.classes.has('hidden'), false);
  status.hideOfflineBanner();
  assert.equal(banner.classes.has('hidden'), true);
  const validFraction = (value) => typeof value === 'number' && value >= 0 && value <= 1 ? value : null;
  const modelInfo = normalizeModelInfo({
    model_version: 'fixture-v1', decision_threshold: 0.7,
    bands: { likely_scam: 0.7, suspicious: 0.4 }, probability_calibrated: false,
  }, validFraction);
  const results = createResultFormatting({
    translate: (key) => key, validFraction, getModelInfo: () => modelInfo,
    matchesLoadedModel: (analysis) => analysis.model_version === modelInfo.model_version,
  });
  assert.equal(results.bandOf({ model_version: 'fixture-v1', spam_probability: 0.55 }), 'suspicious');
  assert.equal(results.bandOf({ model_version: 'old-v0', spam_probability: 0.55 }), 'unavailable',
    'metadata from a different model cannot supply missing thresholds');
  assert.equal(results.bandOf({ risk_band: 'likely_scam', spam_probability: 0.1 }), 'likely_scam',
    'the API verdict remains authoritative when present');
  assert.equal(results.scoreLabel({ probability_calibrated: false }), 'verdict.score.uncalibrated');
  assert.equal(results.isKnownBand('unsafe'), false);
  const previousFetch = globalThis.fetch;
  const previousWindow = globalThis.window;
  const timeoutStatuses = [];
  globalThis.window = { navigator: { onLine: true } };
  globalThis.fetch = (_url, { signal }) => new Promise((_resolve, reject) => {
    signal.addEventListener('abort', () => {
      const error = new Error('aborted');
      error.name = 'AbortError';
      reject(error);
    }, { once: true });
  });
  try {
    const api = createApiClient({
      translate: (key) => key,
      setApiAvailability: (value) => timeoutStatuses.push(['api', value]),
      setModelReadiness: (value) => timeoutStatuses.push(['model', value]),
      hideOfflineBanner() {}, showOfflineBanner() {}, timeoutMs: 5,
    });
    const before = activeRequestCount();
    await assert.rejects(api.requestJson('/model-info'), (error) => error.timeout === true);
    assert.equal(activeRequestCount(), before, 'timeout before headers releases shell-update admission');
  } finally {
    globalThis.fetch = previousFetch;
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  }
  assert.deepEqual(timeoutStatuses, [['api', 'timeout'], ['model', 'unknown']],
    'request timeout marks reachability as slow and model readiness as unknown');
  const outageStatuses = [];
  globalThis.window = { navigator: { onLine: true } };
  let nextResponse = new Response(JSON.stringify({
    error: { code: 'rate_limiter_unavailable', message: 'Request protection is temporarily unavailable.' },
  }), { status: 503, headers: { 'Content-Type': 'application/json' } });
  globalThis.fetch = async () => nextResponse;
  try {
    const api = createApiClient({
      translate: (key) => key,
      setApiAvailability: (value) => outageStatuses.push(['api', value]),
      setModelReadiness: (value) => outageStatuses.push(['model', value]),
      hideOfflineBanner() {}, showOfflineBanner() {},
    });
    await assert.rejects(api.requestJson('/ready'), (error) => error.code === 'rate_limiter_unavailable');
    assert.deepEqual(outageStatuses, [['api', true], ['model', 'unknown']],
      'request protection outage is neither browser offline nor a proven model failure');
    outageStatuses.length = 0;
    nextResponse = new Response(JSON.stringify({ error: { code: 'service_busy', message: 'Busy' } }),
      { status: 503, headers: { 'Content-Type': 'application/json' } });
    await assert.rejects(api.postJson('/analyze', { message: 'fictional' }),
      (error) => error.code === 'service_busy' && error.message === 'error.busy503');
    assert.deepEqual(outageStatuses, [['api', true], ['model', 'unknown']]);
    outageStatuses.length = 0;
    nextResponse = new Response('Gateway unavailable', { status: 503 });
    await assert.rejects(api.requestJson('/ready'), (error) => error.message === 'error.service503');
    assert.deepEqual(outageStatuses, [['api', true], ['model', 'unknown']]);
    outageStatuses.length = 0;
    nextResponse = new Response(JSON.stringify({ error: { code: 'model_unavailable', message: 'No model' } }),
      { status: 503, headers: { 'Content-Type': 'application/json' } });
    await assert.rejects(api.requestJson('/ready'), (error) => error.code === 'model_unavailable');
    assert.deepEqual(outageStatuses, [['api', true], ['model', false]]);
    outageStatuses.length = 0;
    nextResponse = new Response(JSON.stringify({ status: 'ready', model_loaded: true, model_version: 'fixture' }),
      { status: 200, headers: { 'Content-Type': 'application/json' } });
    await api.requestJson('/ready');
    assert.deepEqual(outageStatuses, [['api', true], ['model', true]], 'readiness recovers on success');
    outageStatuses.length = 0;
    nextResponse = new Response(JSON.stringify({ status: 'ready', model_loaded: false, model_version: 'fixture' }),
      { status: 200, headers: { 'Content-Type': 'application/json' } });
    await assert.rejects(api.requestJson('/ready'), (error) => error.staleShell === true);
    assert.deepEqual(outageStatuses, [['api', true], ['model', 'unknown']]);
    outageStatuses.length = 0;
    nextResponse = new Response('<html>Fictional gateway page</html>', { status: 200 });
    await assert.rejects(api.requestJson('/ready'), (error) => error.staleShell === true);
    assert.deepEqual(outageStatuses, [['api', true], ['model', 'unknown']]);
  } finally {
    globalThis.fetch = previousFetch;
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  }

  // Network failure and caller cancellation before headers must not keep an
  // otherwise idle tab permanently in the in-flight state.
  globalThis.window = { navigator: { onLine: false } };
  try {
    const api = createApiClient({
      translate: (key) => key,
      setApiAvailability: () => true, setModelReadiness() {},
      hideOfflineBanner() {}, showOfflineBanner() {},
    });
    const before = activeRequestCount();
    globalThis.fetch = async () => { throw new TypeError('fictional network failure'); };
    await assert.rejects(api.requestJson('/ready'), (error) => error.apiUnavailable === true);
    assert.equal(activeRequestCount(), before);
    const controller = new AbortController();
    globalThis.fetch = (_url, { signal }) => new Promise((_resolve, reject) => {
      signal.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')), { once: true });
    });
    const pending = api.requestJson('/ready', { signal: controller.signal });
    assert.equal(activeRequestCount(), before + 1);
    controller.abort();
    await assert.rejects(pending, (error) => error.aborted === true);
    assert.equal(activeRequestCount(), before);
  } finally {
    globalThis.fetch = previousFetch;
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  }

  /* ---------- shell update discovery (stale-shell self-healing) ---------- */
  assert.equal(shouldAutoReload({ documentHidden: true, activeRequests: 0, reloadKey: 'v9', hasReloadedBefore: false }),
    true, 'hidden idle tab auto-reloads once per shell generation');
  assert.equal(shouldAutoReload({ documentHidden: false, activeRequests: 0, reloadKey: 'v9', hasReloadedBefore: false }),
    false, 'visible tabs always get the banner, never an auto-reload');
  assert.equal(shouldAutoReload({ documentHidden: true, activeRequests: 2, reloadKey: 'v9', hasReloadedBefore: false }),
    false, 'auto-reload never interrupts an in-flight analysis');
  assert.equal(shouldAutoReload({ documentHidden: true, activeRequests: 0, reloadKey: 'v9', hasReloadedBefore: true }),
    false, 'the reload guard suppresses repeat reloads for the same generation');
  assert.equal(shouldAutoReload({ documentHidden: true, activeRequests: 0, reloadKey: '', hasReloadedBefore: false }),
    false, 'an unknown shell generation must not auto-reload; it shows the banner');

  function shellFakeServiceWorker(initialController) {
    const listeners = {};
    return {
      controller: initialController || null,
      addEventListener(type, callback) { (listeners[type] ||= []).push(callback); },
      removeEventListener(type, callback) {
        listeners[type] = (listeners[type] || []).filter((entry) => entry !== callback);
      },
      emit(type, event) { for (const callback of listeners[type] || []) callback(event); },
    };
  }

  function shellBannerDocument(hidden) {
    return { hidden: hidden === true, addEventListener() {}, removeEventListener() {} };
  }

  function shellStorage() {
    const map = new Map();
    return {
      getItem: (key) => (map.has(key) ? map.get(key) : null),
      setItem: (key, value) => map.set(key, String(value)),
    };
  }

  function shellBannerNodes() {
    return {
      banner: { classList: { add() {}, remove() {} } },
      reloadButton: { textContent: '', handlers: {}, addEventListener(type, callback) { this.handlers[type] = callback; } },
    };
  }

  {
    // Scenario 1: a tab whose first claim arrives after attach is a fresh load,
    // not an update. The next claim (with a known generation) auto-reloads it
    // because the document fixture is hidden and idle.
    const worker = shellFakeServiceWorker(null);
    const { banner, reloadButton } = shellBannerNodes();
    const storage = shellStorage();
    let reloads = 0;
    const updates = createShellUpdates({
      serviceWorker: worker,
      documentRef: shellBannerDocument(true),
      sessionStorageRef: storage,
      activeRequestCount: () => 0,
      translate: (key) => key,
      onReload: () => { reloads += 1; },
      banner,
      reloadButton,
      updateIntervalMs: 60_000,
    });
    const registration = { update: async () => {} };
    try {
      updates.attach(registration);
      worker.emit('controllerchange', {});
      assert.equal(updates.snapshot().bannerShown, false, 'initial claim must not be reported as an update');
      assert.equal(reloads, 0, 'initial claim must not reload');
      worker.emit('message', { data: { type: 'shell-activated', cache: 'smsd-shell-v99' } });
      worker.emit('controllerchange', {});
      assert.equal(reloads, 1, 'hidden idle tab reloads for a known new shell generation');
      assert.equal(storage.getItem(RELOAD_GUARD_PREFIX + 'smsd-shell-v99'), '1',
        'the reload guard marker is scoped to the shell generation');
      worker.emit('controllerchange', {});
      assert.equal(reloads, 1, 'reload guard suppresses a repeat reload for the same generation');
      updates.showBanner();
      assert.equal(updates.snapshot().bannerShown, true, 'banner can be forced (stale-shell API responses)');
    } finally {
      updates.dispose();
    }
  }

  {
    // Initial control can arrive before registration resolves and attach runs.
    const worker = shellFakeServiceWorker(null);
    const { banner, reloadButton } = shellBannerNodes();
    const updates = createShellUpdates({
      serviceWorker: worker,
      documentRef: shellBannerDocument(false),
      sessionStorageRef: shellStorage(),
      translate: (key) => key,
      banner,
      reloadButton,
      updateIntervalMs: 60_000,
    });
    try {
      worker.controller = { scriptURL: 'first' };
      updates.attach({ update: async () => {} });
      worker.controller = { scriptURL: 'second' };
      worker.emit('controllerchange', {});
      assert.equal(updates.snapshot().bannerShown, true, 'claim before attach must not hide the next update');
    } finally {
      updates.dispose();
    }
  }

  {
    // Scenario 2: a visible tab and an in-flight analysis never auto-reload.
    const worker = shellFakeServiceWorker({ scriptURL: 'old' });
    const { banner, reloadButton } = shellBannerNodes();
    let reloads = 0;
    const updates = createShellUpdates({
      serviceWorker: worker,
      documentRef: shellBannerDocument(false),
      sessionStorageRef: shellStorage(),
      activeRequestCount: () => 1,
      translate: (key) => key,
      onReload: () => { reloads += 1; },
      banner,
      reloadButton,
      updateIntervalMs: 60_000,
    });
    const registration = { update: async () => {} };
    try {
      updates.attach(registration);
      worker.emit('message', { data: { type: 'shell-activated', cache: 'smsd-shell-v100' } });
      worker.emit('controllerchange', {});
      assert.equal(reloads, 0, 'visible or busy tabs must not auto-reload');
      assert.equal(updates.snapshot().bannerShown, true, 'busy tabs get the banner instead');
      assert.equal(reloadButton.textContent, 'update.reloadButton', 'banner labels its reload action via i18n');
    } finally {
      updates.dispose();
    }
  }

  {
    // Scenario 3: the in-flight counter tracks concurrent API client requests
    // (isolated client; the earlier suite leaves one fire-and-forget request).
    const previousFetch = globalThis.fetch;
    let releasePending;
    const pending = new Promise((resolve) => { releasePending = resolve; });
    globalThis.fetch = () => pending.then(() => new Response(JSON.stringify({
        model_version: 'fixture', risk_band: 'looks_safe', spam_probability: 0.1, prediction: 'ham',
      }), { status: 200 }));
    const previousWindow = globalThis.window;
    globalThis.window = { navigator: { onLine: true } };
    try {
      const client = createApiClient({
        translate: (key) => key,
        setApiAvailability() {}, setModelReadiness() {},
        hideOfflineBanner() {}, showOfflineBanner() {},
      });
      const before = activeRequestCount();
      const inFlight = client.requestJson('/analyze');
      assert.equal(activeRequestCount(), before + 1, 'a started request raises the in-flight count');
      releasePending();
      await inFlight;
      assert.equal(activeRequestCount(), before, 'a settled request restores the in-flight count');
    } finally {
      globalThis.fetch = previousFetch;
      if (previousWindow === undefined) delete globalThis.window;
      else globalThis.window = previousWindow;
    }
  }

  console.log('ui-modules: privacy, result formatting, timeout, dependency-outage and shell-update recovery passed');
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
