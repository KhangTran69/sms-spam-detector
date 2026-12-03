const { chromium } = require('playwright');
const AxeBuilder = require('@axe-core/playwright').default;
const { spawn } = require('node:child_process');
const fs = require('node:fs/promises');
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');

const root = path.resolve(__dirname, '..');

async function settleFiniteAnimations(page) {
  await page.evaluate(() => Promise.all(
    document.getAnimations()
      .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
      .map((animation) => animation.finished.catch(() => {})),
  ));
}

async function assertAxeSeriousViolations(page, label) {
  // Axe blends an animating element's opacity into its computed contrast.
  // Wait for reveals to finish so the check measures the settled design.
  await settleFiniteAnimations(page);
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
  const serious = results.violations.filter((violation) => ['serious', 'critical'].includes(violation.impact));
  if (serious.length) {
    const summary = serious.map((violation) => {
      const targets = violation.nodes.flatMap((node) => node.target).join(' ');
      return `${violation.id}: ${violation.impact} [${targets}]`;
    }).join(', ');
    throw new Error(`axe ${label}: ${serious.length} serious/critical violation(s): ${summary}`);
  }
}

async function assertDomAccessibility(page, mainId) {
  const audit = await page.evaluate((expectedMain) => {
    const ids = [...document.querySelectorAll('[id]')].map((node) => node.id);
    const duplicates = ids.filter((id, index) => ids.indexOf(id) !== index);
    const fields = [...document.querySelectorAll('input, textarea, select')]
      .filter((node) => node.type !== 'hidden' && node.getClientRects().length)
      .filter((node) => !(node.labels && node.labels.length)
        && !node.getAttribute('aria-label') && !node.getAttribute('aria-labelledby'))
      .map((node) => node.id || node.tagName);
    const invalidReferences = [];
    for (const attribute of ['aria-labelledby', 'aria-describedby', 'aria-controls']) {
      for (const node of document.querySelectorAll('[' + attribute + ']')) {
        for (const id of node.getAttribute(attribute).trim().split(/\s+/).filter(Boolean)) {
          if (!document.getElementById(id)) invalidReferences.push(attribute + ':' + id);
        }
      }
    }
    const main = document.getElementById(expectedMain);
    const skip = document.querySelector('a.skip-link[href="#' + expectedMain + '"]');
    return { duplicates, fields, invalidReferences,
      validSkip: Boolean(skip && main && main.tagName === 'MAIN'),
      mainCount: document.querySelectorAll('main').length };
  }, mainId);
  if (audit.duplicates.length || audit.fields.length || audit.invalidReferences.length
    || !audit.validSkip || audit.mainCount !== 1) {
    throw new Error('Accessibility DOM audit failed: ' + JSON.stringify(audit));
  }
}

async function freePort() {
  const server = net.createServer();
  await new Promise((resolve, reject) => server.listen(0, '127.0.0.1', resolve).once('error', reject));
  const { port } = server.address();
  await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
  return port;
}

async function waitForServer(base, process) {
  const startupTimeoutMs = 30_000;
  const deadline = Date.now() + startupTimeoutMs;
  while (Date.now() < deadline) {
    if (process.exitCode !== null) throw new Error(`uvicorn exited early with ${process.exitCode}`);
    try {
      const response = await fetch(`${base}/health`);
      if (response.ok) return;
    } catch { /* retry while the local server starts */ }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  throw new Error(`local FastAPI server did not start within ${startupTimeoutMs}ms`);
}

async function stopServer(process) {
  if (!process || process.exitCode !== null) return;
  const exited = new Promise((resolve) => process.once('exit', resolve));
  process.kill('SIGTERM');
  await Promise.race([exited, new Promise((resolve) => setTimeout(resolve, 5000))]);
  if (process.exitCode === null) {
    process.kill('SIGKILL');
    await exited;
  }
}

async function trainSyntheticFixture(modelPath, python) {
  const args = [
    '-m', 'src.train',
    '--data', 'data/raw/ph_supplement.csv',
    '--supplement', 'data/raw/ph_supplement_2.csv', 'data/raw/ph_supplement_3.csv',
    'data/raw/ph_supplement_4.csv', 'data/raw/ph_supplement_5.csv',
    '--holdout', 'none', '--output', modelPath,
    '--model-version', 'browser-synthetic-e2e', '--text-features', 'combined',
  ];
  await new Promise((resolve, reject) => {
    const trainer = spawn(python, args, { cwd: root, stdio: 'ignore' });
    trainer.once('error', reject);
    trainer.once('exit', (code) => code === 0 ? resolve() : reject(new Error(`synthetic fixture training exited with ${code}`)));
  });
}

function startDetector(port, modelPath, python, donationPath = null) {
  return spawn(python, [
    '-m', 'api.cli', '--host', '127.0.0.1', '--port', String(port),
  ], {
    cwd: root,
    stdio: 'ignore',
    env: {
      ...process.env,
      SMSD_MODEL_PATH: modelPath,
      SMSD_DONATIONS_ENABLED: donationPath ? '1' : '0',
      SMSD_DONATIONS_OPERATOR_CONTACT: donationPath ? 'Synthetic browser test operator' : '',
      SMSD_DONATIONS_PATH: donationPath || path.join(os.tmpdir(), 'smsd-donations-disabled.sqlite3'),
    },
  });
}

async function assertPortConflictIsActionable(port, modelPath, python) {
  const process = spawn(python, [
    '-m', 'api.cli', '--host', '127.0.0.1', '--port', String(port),
  ], {
    cwd: root,
    env: { ...global.process.env, SMSD_MODEL_PATH: modelPath },
    stdio: ['ignore', 'ignore', 'pipe'],
  });
  let stderr = '';
  process.stderr.setEncoding('utf8').on('data', (chunk) => { stderr += chunk; });
  const code = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      process.kill('SIGKILL');
      reject(new Error('second server did not exit on the occupied port'));
    }, 10000);
    process.once('error', reject);
    process.once('exit', (status) => { clearTimeout(timer); resolve(status); });
  });
  if (code !== 1 || !stderr.includes('port is already in use')) {
    throw new Error(`occupied-port startup was not actionable (exit ${code}): ${stderr}`);
  }
}

function analysis(message) {
  const modelMismatch = message.includes('[different-model]');
  const lowScoreSensitive = message.includes('[low-score-sensitive]');
  const matches = [];
  const brandStart = message.indexOf('BDO.example');
  if (brandStart >= 0) {
    const start = Array.from(message.slice(0, brandStart)).length;
    matches.push({ type: 'url', start, end: start + Array.from('BDO.example').length });
    matches.push({ type: 'brand', start, end: start + 3 });
  }
  const urgency = message.toLowerCase().indexOf('today');
  if (urgency >= 0) {
    const start = Array.from(message.slice(0, urgency)).length;
    matches.push({ type: 'urgency', start, end: start + 5 });
  }
  return {
    message,
    prediction: modelMismatch || lowScoreSensitive ? 'ham' : 'spam',
    spam_probability: modelMismatch ? 0.15 : lowScoreSensitive || /official app|never share|out for delivery/i.test(message) ? 0.08 : 0.82,
    probability: modelMismatch || lowScoreSensitive ? 0.08 : 0.82,
    probability_calibrated: !modelMismatch,
    decision_threshold: modelMismatch ? 0.55 : 0.6,
    suspicious_threshold: modelMismatch ? 0.3 : 0.4,
    margin: 0.22,
    confidence: 'high',
    risk_band: modelMismatch || lowScoreSensitive || /official app|never share|out for delivery/i.test(message) ? 'looks_safe' : 'likely_scam',
    flags: [],
    matches,
    brands: [],
    model_version: modelMismatch ? 'browser-fixture-v2' : 'browser-fixture-v1',
  };
}

async function main() {
  const venvPython = path.join(root, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
  let python = process.env.PYTHON;
  if (!python) {
    try { await fs.access(venvPython); python = venvPython; } catch { python = 'python'; }
  }
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const fixtureDir = await fs.mkdtemp(path.join(os.tmpdir(), 'smsd-browser-fixture-'));
  const fixtureModel = path.join(fixtureDir, 'synthetic-model.pkl');
  const donationDatabase = path.join(fixtureDir, 'donations.sqlite3');
  let server = startDetector(port, path.join(fixtureDir, 'missing-model.pkl'), python);
  let browser;
  try {
    await waitForServer(base, server);
    if ((await fetch(`${base}/donate`)).status !== 404) throw new Error('donation collection must be disabled by default');
    if ((await fetch(`${base}/privacy-notice`)).status !== 200) throw new Error('versioned privacy notice did not load');
    browser = await chromium.launch({ headless: true });
    const missingModelContext = await browser.newContext({ viewport: { width: 360, height: 800 }, serviceWorkers: 'block' });
    const missingModelPage = await missingModelContext.newPage();
    let missingModelAnalysisStatus = null;
    await missingModelPage.route('**/*', (route) => new URL(route.request().url()).origin === base
      ? route.continue() : route.abort());
    missingModelPage.on('response', (response) => {
      if (new URL(response.url()).pathname === '/analyze') missingModelAnalysisStatus = response.status();
    });
    await missingModelPage.goto(base, { waitUntil: 'domcontentloaded' });
    await missingModelPage.emulateMedia({ reducedMotion: 'reduce' });
    const reducedTransition = await missingModelPage.locator('#btn-check').evaluate((item) =>
      getComputedStyle(item).transitionDuration.split(',').map((value) => Number.parseFloat(value)));
    if (reducedTransition.some((seconds) => seconds > 0.001)) {
      throw new Error(`reduced-motion preference did not shorten UI transitions: ${reducedTransition}`);
    }
    await missingModelPage.waitForFunction(() => document.querySelector('#api-status').textContent.trim() === 'Available'
      && document.querySelector('#readiness-status').textContent.trim() === 'Unavailable');
    await missingModelPage.locator('#message-input').fill('Fictional test only: model unavailable response.');
    await missingModelPage.locator('#btn-check').click();
    await missingModelPage.waitForFunction(() => document.querySelector('#error-banner').textContent.includes('model'));
    if (missingModelAnalysisStatus !== 503) {
      throw new Error(`missing-model analysis should return a real API 503, saw ${missingModelAnalysisStatus}`);
    }
    if ((await missingModelPage.locator('#api-status').textContent()).trim() !== 'Available'
      || (await missingModelPage.locator('#readiness-status').textContent()).trim() !== 'Unavailable') {
      throw new Error('a model 503 incorrectly changed API reachability status');
    }
    await missingModelContext.close();

    const context = await browser.newContext({
      viewport: { width: 360, height: 800 },
      deviceScaleFactor: 1,
      isMobile: true,
      hasTouch: true,
      acceptDownloads: true,
      serviceWorkers: 'block',
    });
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    page.on('pageerror', (error) => console.error('browser page error:', error.message));
    let releaseModelInfo;
    let delayNextAnalysis = false;
    let delayNextBatch = false;
    const analysisRequestBodies = [];
    const batchRequestBodies = [];
    await page.route('**/model-info', async (route) => {
      await new Promise((resolve) => { releaseModelInfo = resolve; });
      await route.fulfill({ json: {
        model_version: 'late-metadata-model',
        decision_threshold: 0.9,
        suspicious_threshold: 0.8,
        bands: { likely_scam: 0.9, suspicious: 0.8, looks_safe: 0 },
        data_note: 'Synthetic browser fixture only.',
        probability_calibrated: false,
        feedback_enabled: false,
      } });
    });
    await page.route('**/analyze/batch', async (route) => {
      const requestBody = route.request().postDataJSON();
      batchRequestBodies.push(requestBody);
      const { messages } = requestBody;
      if (delayNextBatch) {
        delayNextBatch = false;
        await new Promise((resolve) => setTimeout(resolve, 700));
      }
      try {
        await route.fulfill({ json: {
          count: messages.length,
          results: messages.map(analysis),
          model_version: 'browser-fixture-v1',
          decision_threshold: 0.6,
        } });
      } catch { /* request may have been aborted after input editing or tab switch */ }
    });
    await page.route('**/analyze', async (route) => {
      const requestBody = route.request().postDataJSON();
      analysisRequestBodies.push(requestBody);
      const { message } = requestBody;
      if (delayNextAnalysis) {
        delayNextAnalysis = false;
        await new Promise((resolve) => setTimeout(resolve, 700));
      }
      try {
        await route.fulfill({ json: analysis(message) });
      } catch { /* a slower request may have been aborted by the newer input */ }
    });

    await page.goto(base, { waitUntil: 'domcontentloaded' });
    console.log('browser-smoke: initial page loaded');
    const cspHeader = (await page.request.get(base)).headers()['content-security-policy'] || '';
    if (!cspHeader.includes("script-src 'self';") || cspHeader.includes("script-src 'self' 'unsafe-inline'")) {
      throw new Error('inline JavaScript remains enabled in CSP');
    }
    const themeResponse = await page.request.get(base + '/static/theme-init.js');
    if (!themeResponse.ok()) throw new Error('external prepaint theme initializer failed to load');

    // DOM regressions supplement, but do not replace, screen-reader review.
    await assertDomAccessibility(page, 'main-content');
    await assertAxeSeriousViolations(page, 'main page');
    const modelDetails = page.locator('#model-details');
    if (await modelDetails.evaluate((element) => element.open)) {
      throw new Error('model metadata should be collapsed until requested');
    }
    const modelDetailsSummary = page.locator('#model-details > summary');
    await modelDetailsSummary.focus();
    await modelDetailsSummary.press('Enter');
    if (!(await modelDetails.evaluate((element) => element.open))) {
      throw new Error('keyboard activation did not open model details');
    }
    await modelDetailsSummary.press('Space');
    if (await modelDetails.evaluate((element) => element.open)) {
      throw new Error('keyboard activation did not close model details');
    }
    await page.locator('#readiness-status').getByText('Unavailable').waitFor();
    if ((await page.locator('#api-status').textContent()).trim() !== 'Available') {
      throw new Error('missing-model readiness failure was confused with API reachability');
    }
    await page.locator('#message-input').fill('Fixture check completes before model info.');
    await page.locator('#btn-check').click();
    await page.locator('#result').waitFor({ state: 'visible' });
    await page.waitForFunction(() => typeof window.currentAnalysis === 'object');
    const analysisStatus = page.locator('#analysis-status');
    if (await page.locator('#result').getAttribute('role') !== 'region'
      || await page.locator('#result').getAttribute('aria-live') !== null
      || await analysisStatus.getAttribute('role') !== 'status'
      || await analysisStatus.textContent() !== `Analysis complete. ${await page.locator('#verdict-title').textContent()}.`) {
      throw new Error('single results must announce the verdict without including the message or result controls');
    }
    await assertAxeSeriousViolations(page, 'single-message result');
    console.log('browser-smoke: delayed metadata did not block result');
    releaseModelInfo();
    await page.waitForTimeout(50);
    if ((await page.locator('#risk-meter').getAttribute('aria-label')) !== 'Calibrated spam score') {
      throw new Error('late model-info response overwrote the calibration wording of the displayed result');
    }
    if (!(await page.locator('#model-version').textContent()).includes('browser-fixture-v1')) {
      throw new Error('late model-info response overwrote the result model version');
    }
    if (!(await page.locator('#model-thresholds').textContent()).includes('60%')) {
      throw new Error('late model-info response overwrote the result thresholds');
    }
    if (!(await page.locator('#model-note').textContent()).includes('unavailable')) {
      throw new Error('provenance from a different model version was attached to the existing result');
    }
    const resultBands = await page.locator('#risk-meter').evaluate((meter) => ({
      likely: meter.style.getPropertyValue('--scam'),
      suspicious: meter.style.getPropertyValue('--suspect'),
    }));
    if (resultBands.likely !== '60%' || resultBands.suspicious !== '40%') {
      throw new Error(`meter zones did not use the analysis thresholds: ${JSON.stringify(resultBands)}`);
    }
    if ((await page.locator('#history-list li').count()) !== 0) throw new Error('history must start opt-in and empty');

    const scam = page.locator('[data-example="scam"]');
    const safe = page.locator('[data-example="safe"]');
    delayNextAnalysis = true;
    await scam.click();
    const firstScam = await page.locator('#message-input').inputValue();
    await safe.click();
    if ((await page.locator('#message-input').inputValue()) === firstScam) throw new Error('safe cycle did not advance independently');
    await scam.click();
    const secondScam = await page.locator('#message-input').inputValue();
    if (firstScam === secondScam) throw new Error('scam examples did not advance on repeated clicks');
    const latestScam = await page.locator('#message-input').inputValue();
    await page.waitForFunction((expected) => document.querySelector('#highlighted').textContent === expected, latestScam);
    await page.waitForTimeout(750);
    if (await page.locator('#highlighted').textContent() !== latestScam) throw new Error('slow stale response replaced the latest example result');

    await page.locator('#message-input').fill('[low-score-sensitive] Please share your OTP [CODE].');
    await page.locator('#btn-check').click();
    await page.locator('#result').waitFor({ state: 'visible' });
    if ((await page.locator('#meter-value').textContent()) !== '8%') throw new Error('low-score safety fixture did not stay low-scoring');
    if (Object.keys(analysisRequestBodies.at(-1)).join(',') !== 'message') {
      throw new Error('analysis request included fields beyond the SMS message');
    }
    const guide = page.locator('#safety-guidance details');
    await guide.locator('summary').focus();
    await page.keyboard.press('Enter');
    if (!(await guide.evaluate((item) => item.open))) throw new Error('keyboard could not open optional safety guidance');
    if (await guide.locator('fieldset').count() !== 6) throw new Error('checklist questions are not grouped in semantic fieldsets');
    await guide.locator('input[data-guidance-field="sensitive"][value="yes"]').check();
    if (!(await guide.locator('.guidance-advice').textContent()).includes('asks for a secret code or password')) {
      throw new Error('low spam score overrode the user-selected credential warning');
    }
    if (!(await guide.locator('.sr-only[role="status"]').textContent()).includes('guidance updated')) {
      throw new Error('screen readers were not given a concise guidance update');
    }
    await guide.locator('input[data-guidance-field="payment"][value="yes"]').check();
    await guide.locator('input[data-guidance-field="expected"][value="no"]').check();
    await guide.locator('input[data-guidance-field="verified"][value="unsure"]').check();
    if (!(await guide.locator('.guidance-advice').textContent()).includes('You were not expecting it')) {
      throw new Error('unexpected-message context did not update recommendations');
    }
    await assertAxeSeriousViolations(page, 'expanded safety guidance');
    for (const [action, phrase] of [
      ['notInteracted', 'Pause before acting'],
      ['openedLink', 'Opening a link alone does not prove'],
      ['sharedSensitive', 'Act promptly'],
      ['sentMoney', 'recovery is not guaranteed'],
    ]) {
      await guide.locator(`input[data-guidance-field="action"][value="${action}"]`).check();
      if (!(await guide.locator('.guidance-advice').textContent()).includes(phrase)) {
        throw new Error(`safety guidance did not cover scenario ${action}`);
      }
    }
    await context.grantPermissions(['clipboard-read', 'clipboard-write']);
    await guide.locator('.guidance-copy-row button').click();
    await page.waitForFunction(() => document.querySelector('#safety-guidance .guidance-copy-row [role="status"]').textContent.includes('Guidance copied'));
    const copiedGuidance = await page.evaluate(() => navigator.clipboard.readText());
    if (copiedGuidance.includes('[low-score-sensitive]') || /\byes\b|\bno\b|not sure/i.test(copiedGuidance)) {
      throw new Error('copied guidance included SMS text or raw checklist answers');
    }
    if (await page.evaluate(() => Object.keys(localStorage).some((key) => /guidance|checklist/i.test(key)))) {
      throw new Error('checklist answers were persisted in localStorage');
    }
    await page.locator('#btn-lang').click();
    if (!(await guide.locator('summary').textContent()).includes('Checklist ng kaligtasan')) throw new Error('safety checklist title did not translate to Taglish');
    if (!(await guide.locator('.guidance-advice').textContent()).includes('Kontakin agad')) throw new Error('Taglish next-step guidance did not render');
    await page.locator('#btn-lang').click();
    if (!(await guide.locator('input[data-guidance-field="sensitive"][value="yes"]').isChecked())) {
      throw new Error('language change discarded answers for the displayed result');
    }
    await page.locator('#btn-theme').click();
    const darkGuidanceContrast = await guide.locator('summary').evaluate((item) => {
      const rgb = (value) => value.match(/\d+(\.\d+)?/g).slice(0, 3).map(Number);
      const luminance = (color) => {
        const channels = rgb(color).map((channel) => channel / 255).map((channel) =>
          channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
      };
      const foreground = luminance(getComputedStyle(item).color);
      const background = luminance(getComputedStyle(item.parentElement).backgroundColor);
      return (Math.max(foreground, background) + 0.05) / (Math.min(foreground, background) + 0.05);
    });
    if (darkGuidanceContrast < 4.5) throw new Error(`safety guidance summary contrast is too low in dark mode: ${darkGuidanceContrast}`);
    await page.locator('#btn-theme').click();
    const lightGuidanceContrast = await guide.locator('summary').evaluate((item) => {
      const rgb = (value) => value.match(/\d+(\.\d+)?/g).slice(0, 3).map(Number);
      const luminance = (color) => {
        const channels = rgb(color).map((channel) => channel / 255).map((channel) =>
          channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2];
      };
      const foreground = luminance(getComputedStyle(item).color);
      const background = luminance(getComputedStyle(item.parentElement).backgroundColor);
      return (Math.max(foreground, background) + 0.05) / (Math.min(foreground, background) + 0.05);
    });
    if (lightGuidanceContrast < 4.5) throw new Error(`safety guidance summary contrast is too low in light mode: ${lightGuidanceContrast}`);
    if (!(await guide.locator('input[data-guidance-field="sensitive"][value="yes"]').isChecked())) {
      throw new Error('theme change discarded the displayed result’s checklist answers');
    }

    await page.locator('#btn-lang').click();
    if ((await page.locator('#risk-meter').getAttribute('aria-label')) !== 'Calibrated na spam score') {
      throw new Error('language change lost the displayed score calibration state');
    }
    if (await page.evaluate(() => localStorage.getItem('smsd_lang_v1')) !== 'taglish') {
      throw new Error('language preference was not persisted');
    }
    await page.locator('#btn-lang').click();
    await page.locator('#btn-theme').click();
    if (await page.locator('html').getAttribute('data-theme') !== 'dark') throw new Error('dark theme did not activate');
    if (await page.evaluate(() => localStorage.getItem('smsd_theme_v1')) !== 'dark') {
      throw new Error('dark theme preference was not persisted');
    }
    if ((await page.locator('#btn-theme').getAttribute('aria-label')) !== 'Switch to light mode') throw new Error('dark theme control name is wrong');
    await page.locator('#btn-theme').click();
    if (await page.locator('html').getAttribute('data-theme') !== 'light') throw new Error('light theme did not restore');

    await page.locator('#message-input').fill('Old result should clear after editing.');
    if (await page.locator('#result').isVisible()) throw new Error('editing left a stale result visible');
    if (await page.locator('#safety-guidance details').count()) throw new Error('editing left stale checklist answers visible');
    await page.locator('#btn-clear').click();
    if (await page.locator('#message-input').inputValue()) throw new Error('clear button left old input');
    if (await page.locator('#result').isVisible()) throw new Error('clear button left a stale result visible');

    await page.locator('#tab-history').click();
    await page.locator('#history-optin').check();
    await page.locator('#tab-check').click();
    await page.locator('#message-input').fill('Lunch costs ₱500 on 2026-10-21.');
    const singleReviewTrigger = page.locator('#btn-privacy-review');
    await singleReviewTrigger.press('Enter');
    const emptyPrivacyReview = page.locator('#single-privacy-review');
    await emptyPrivacyReview.waitFor({ state: 'visible' });
    if (!(await emptyPrivacyReview.locator('.privacy-none').textContent()).includes('No likely')) throw new Error('privacy preview did not explain an empty detection set');
    const singleDraft = emptyPrivacyReview.locator('textarea').first();
    if (await singleReviewTrigger.getAttribute('aria-controls') !== 'single-privacy-review'
      || await singleReviewTrigger.getAttribute('aria-expanded') !== 'true'
      || !await singleDraft.evaluate((node) => node === document.activeElement)) {
      throw new Error('keyboard opening did not describe and focus the privacy preview');
    }
    await singleDraft.fill('   ');
    if (await singleDraft.getAttribute('aria-invalid') !== 'true'
      || !await emptyPrivacyReview.getByRole('button', { name: 'Analyze this reviewed text' }).isDisabled()) {
      throw new Error('single preview accepted an empty draft');
    }
    await emptyPrivacyReview.getByRole('button', { name: 'Cancel review' }).press('Enter');
    if (await singleReviewTrigger.getAttribute('aria-expanded') !== 'false'
      || !await singleReviewTrigger.evaluate((node) => node === document.activeElement)) {
      throw new Error('closing a privacy review did not return focus to its trigger');
    }
    if (await page.locator('#message-input').inputValue() !== 'Lunch costs ₱500 on 2026-10-21.') {
      throw new Error('cancelling a preview changed the source message');
    }
    const privateFixture = '😀 OTP is 123456. Call 0917-123-4567 or email user@example.test. Reference no: TX-12345; amount ₱500 on 2026-10-21. Secret Name. <img src=x onerror=alert(1)>';
    await page.locator('#message-input').fill(privateFixture);
    await page.locator('#btn-privacy-review').click();
    const privacyReview = page.locator('#single-privacy-review');
    await privacyReview.waitFor({ state: 'visible' });
    await assertDomAccessibility(page, 'main-content');
    await assertAxeSeriousViolations(page, 'open single privacy preview');
    const maskedPreview = privacyReview.locator('textarea').nth(1);
    const expectedMasked = '😀 OTP is [CODE]. Call [PHONE] or email [EMAIL]. Reference no: [REFERENCE]; amount ₱500 on 2026-10-21. Secret Name. <img src=x onerror=alert(1)>';
    if (await maskedPreview.inputValue() !== expectedMasked) throw new Error('privacy preview did not mask contextual identifiers while preserving amounts, dates, Unicode, and untrusted text');
    const otpSuggestion = privacyReview.locator('.privacy-suggestions input[type="checkbox"]').first();
    await otpSuggestion.uncheck();
    if (!(await maskedPreview.inputValue()).includes('OTP is 123456')) throw new Error('users could not reject an automated masking suggestion');
    await otpSuggestion.check();
    if (await maskedPreview.inputValue() !== expectedMasked) throw new Error('accepting a suggestion did not restore its placeholder');
    if (await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)) throw new Error('privacy preview overflows the 360px viewport');
    await page.locator('#btn-lang').click();
    if (await privacyReview.isVisible()) throw new Error('language change did not discard temporary preview state');
    if (await page.locator('#message-input').inputValue() !== privateFixture) throw new Error('discarding the preview changed the original editable message');
    await page.locator('#btn-privacy-review').click();
    if (!(await privacyReview.locator('h3').textContent()).includes('Privacy preview sa browser')) throw new Error('privacy preview did not use Taglish strings');
    await page.locator('#btn-lang').click();
    if (await privacyReview.isVisible()) throw new Error('switching language left stale translated review state open');
    await page.locator('#btn-privacy-review').click();
    if (!(await privacyReview.locator('h3').textContent()).includes('Local privacy preview')) throw new Error('English privacy preview copy did not render');
    await privacyReview.locator('textarea').nth(0).waitFor({ state: 'visible' });
    const manualDraft = privacyReview.locator('textarea').first();
    const manualStart = privateFixture.indexOf('Secret Name');
    await manualDraft.focus();
    await manualDraft.evaluate((element, range) => element.setSelectionRange(range, range), manualStart);
    for (let i = 0; i < 'Secret Name'.length; i += 1) await manualDraft.press('Shift+ArrowRight');
    await privacyReview.locator('select').selectOption('reference');
    await privacyReview.getByRole('button', { name: 'Mask selected text' }).click();
    const expectedWithManual = expectedMasked.replace('Secret Name', '[REFERENCE]');
    if (await maskedPreview.inputValue() !== expectedWithManual) throw new Error('manual keyboard-selectable masking did not update the exact preview');
    await page.locator('#btn-theme').click();
    if (await page.locator('html').getAttribute('data-theme') !== 'dark' || !(await privacyReview.isVisible())) throw new Error('privacy review did not remain usable in dark mode');
    await page.locator('#btn-theme').click();
    await page.setViewportSize({ width: 1280, height: 900 });
    if (await privacyReview.evaluate((item) => item.getBoundingClientRect().width < 500)) throw new Error('desktop privacy preview is unexpectedly constrained');
    await page.setViewportSize({ width: 360, height: 800 });
    await privacyReview.getByRole('button', { name: 'Analyze this reviewed text' }).press('Enter');
    await page.locator('#result').waitFor({ state: 'visible' });
    await page.waitForFunction(() => document.activeElement?.id === 'verdict-title');
    if (await page.locator('#message-input').inputValue() !== expectedWithManual) throw new Error('confirmed masked text did not replace the raw input');
    if (analysisRequestBodies.at(-1).message !== expectedWithManual) throw new Error('API received text different from the confirmed masked preview');
    if (JSON.stringify(analysisRequestBodies.at(-1)).includes('123456') || JSON.stringify(analysisRequestBodies.at(-1)).includes('0917-123-4567') || JSON.stringify(analysisRequestBodies.at(-1)).includes('Secret Name')) {
      throw new Error('original sensitive values were sent after confirming the masked preview');
    }
    if (!(await page.locator('#privacy-result-note').textContent()).includes('privacy masks')) throw new Error('masked result was not identified as such');
    await context.grantPermissions(['clipboard-read', 'clipboard-write']);
    await page.locator('#btn-copy-summary').click();
    const copiedMaskedSummary = await page.evaluate(() => navigator.clipboard.readText());
    if (!copiedMaskedSummary.includes('[PHONE]') || copiedMaskedSummary.includes('0917-123-4567') || copiedMaskedSummary.includes('Secret Name')) {
      throw new Error('copied result summary did not match the masked text that was analyzed');
    }
    await page.locator('#result').waitFor({ state: 'visible' });
    await page.locator('#tab-history').click();
    const historyEntry = page.locator('#history-list li').first();
    await historyEntry.waitFor({ state: 'visible' });
    const savedPrivacyHistory = await page.evaluate(() => JSON.parse(localStorage.getItem('smsd_history_v1') || '[]'));
    if (!savedPrivacyHistory[0].masked_input || savedPrivacyHistory[0].message !== expectedWithManual
      || JSON.stringify(savedPrivacyHistory).includes('0917-123-4567') || JSON.stringify(savedPrivacyHistory).includes('Secret Name')) {
      throw new Error('opt-in history did not retain only the submitted masked message');
    }
    const historyLabel = await historyEntry.getAttribute('aria-label');
    if (!historyLabel || !historyLabel.includes('calibrated spam score') || /\{[^}]+\}/.test(historyLabel)) {
      const markup = await historyEntry.evaluate((item) => item.outerHTML);
      throw new Error(`history accessible label is incomplete: ${historyLabel}; ${markup}`);
    }
    if (!(await historyEntry.textContent()).includes('Masked before analysis')) throw new Error('history did not label the masked result');
    await historyEntry.press('Enter');
    await page.locator('#result').waitFor({ state: 'visible' });
    await page.waitForFunction(() => document.activeElement?.id === 'verdict-title');
    if (!(await page.locator('#privacy-result-note').textContent()).includes('privacy masks')) throw new Error('reopened history lost masked result context');
    await page.locator('#tab-history').click();
    page.on('dialog', (dialog) => dialog.accept());
    await page.locator('#btn-clear-history').click();
    if (await page.locator('#history-list li').count()) throw new Error('clear history did not delete saved entries');

    await page.locator('#tab-compare').click();
    await page.locator('#btn-compare-run').click();
    if (!(await page.locator('#compare-error').textContent()).includes('Enter both messages')) {
      throw new Error('empty comparison did not provide a clear validation message');
    }
    await page.locator('#compare-message-a').fill('😀 BDO.example says act today. <img src=x onerror=alert(1)>');
    await page.locator('#compare-message-b').fill('Your OTP is [CODE]. Never share it; use the official app.');
    if ((await page.locator('#compare-count-a').textContent()) !== '58 / 10000') throw new Error('Unicode code-point counter is incorrect');
    delayNextBatch = true;
    await page.locator('#btn-compare-run').click();
    if (!(await page.locator('#btn-compare-run').isDisabled())) throw new Error('comparison button was not disabled during submission');
    await page.waitForTimeout(100);
    await page.locator('#compare-message-b').fill('Edited while request was running.');
    if (await page.locator('#compare-results').isVisible()) throw new Error('editing left stale comparison results visible');
    await page.waitForTimeout(750);
    if (await page.locator('#compare-results').isVisible()) throw new Error('stale comparison response restored edited results');

    await page.locator('[data-compare-example="delivery"]').click();
    const exampleA = await page.locator('#compare-message-a').inputValue();
    const exampleB = await page.locator('#compare-message-b').inputValue();
    if (!exampleA.includes('official courier app') || !exampleB.includes('parcel-release.example')) {
      throw new Error('fictional delivery comparison pair did not load');
    }
    delayNextBatch = true;
    await page.locator('#btn-compare-run').click();
    await page.waitForTimeout(100);
    await page.locator('#tab-check').click();
    await page.waitForTimeout(750);
    if (await page.locator('#compare-results').isVisible()) throw new Error('tab switch allowed a stale partial comparison');
    await page.locator('#tab-compare').click();
    await page.locator('[data-compare-example="account"]').click();
    await page.locator('#btn-compare-run').click();
    await page.locator('#compare-result-cards').waitFor({ state: 'visible' });
    if (await page.locator('#compare-result-cards article').count() !== 2) throw new Error('comparison did not render both result cards');
    await assertAxeSeriousViolations(page, 'comparison results');
    if (!(await page.locator('#compare-summary').textContent()).includes('percentage points')) throw new Error('compatible scores did not show a difference');
    if (await page.locator('#compare-result-cards img').count()) throw new Error('untrusted SMS markup created an image element');
    if ((await page.locator('.compare-provenance').allTextContents()).some((text) => text.includes('Synthetic browser fixture only'))) {
      throw new Error('comparison borrowed provenance from a different model version');
    }
    const mobileColumns = await page.locator('#compare-result-cards').evaluate((item) => getComputedStyle(item).gridTemplateColumns.split(' ').length);
    if (mobileColumns !== 1) throw new Error(`comparison cards do not stack at 360px: ${mobileColumns} columns`);
    const compareCards = page.locator('#compare-result-cards article');
    await compareCards.nth(0).locator('.safety-guidance summary').click();
    await compareCards.nth(1).locator('.safety-guidance summary').click();
    await compareCards.nth(0).locator('input[data-guidance-field="sensitive"][value="yes"]').check();
    const leftGuidance = await compareCards.nth(0).locator('.guidance-advice').textContent();
    const rightGuidance = await compareCards.nth(1).locator('.guidance-advice').textContent();
    if (!leftGuidance.includes('asks for a secret code or password') || rightGuidance.includes('asks for a secret code or password')) {
      throw new Error('comparison cards shared checklist answers instead of keeping independent state');
    }
    if (Object.keys(batchRequestBodies.at(-1)).join(',') !== 'messages') {
      throw new Error('batch/comparison request included checklist answers');
    }
    await page.locator('#btn-compare-clear').click();
    await page.locator('#compare-message-a').fill('Your OTP is 987654. Call 0917-123-4567.');
    await page.locator('#compare-message-b').fill('Contact me at private.user@example.test.');
    const requestCountBeforeCompareReview = analysisRequestBodies.length + batchRequestBodies.length;
    const compareTriggerA = page.locator('#btn-compare-review-a');
    const compareTriggerB = page.locator('#btn-compare-review-b');
    await compareTriggerA.press('Enter');
    const compareReviewA = page.locator('#compare-review-a');
    const compareDraftA = compareReviewA.locator('textarea').first();
    const compareApplyA = compareReviewA.getByRole('button', { name: 'Apply reviewed text' });
    const compareOriginal = await compareDraftA.inputValue();
    await compareDraftA.fill('x'.repeat(10001));
    if (!await compareApplyA.isDisabled() || await compareDraftA.getAttribute('aria-invalid') !== 'true') {
      throw new Error('compare preview accepted a draft over the message limit');
    }
    await compareDraftA.fill(compareOriginal);
    await compareApplyA.press('Enter');
    if (await compareTriggerA.getAttribute('aria-expanded') !== 'false'
      || !await compareTriggerA.evaluate((node) => node === document.activeElement)) {
      throw new Error('applying a comparison preview lost focus');
    }
    await compareTriggerB.press('Enter');
    await page.locator('#compare-review-b').getByRole('button', { name: 'Apply reviewed text' }).press('Enter');
    if (analysisRequestBodies.length + batchRequestBodies.length !== requestCountBeforeCompareReview) {
      throw new Error('applying a comparison preview sent a request before Compare was activated');
    }
    const expectedCompareA = 'Your OTP is [CODE]. Call [PHONE].';
    const expectedCompareB = 'Contact me at [EMAIL].';
    await page.locator('#btn-compare-run').click();
    await page.locator('#compare-result-cards').waitFor({ state: 'visible' });
    if (JSON.stringify(batchRequestBodies.at(-1).messages) !== JSON.stringify([expectedCompareA, expectedCompareB])) {
      throw new Error('comparison did not submit exactly the two independently reviewed texts');
    }
    if ((await page.locator('#compare-result-cards .privacy-result-note').evaluateAll((items) => items.filter((item) => !item.classList.contains('hidden')).length)) !== 2) {
      throw new Error('comparison cards did not identify both masked results');
    }
    await page.setViewportSize({ width: 1280, height: 900 });
    const desktopColumns = await page.locator('#compare-result-cards').evaluate((item) => getComputedStyle(item).gridTemplateColumns.split(' ').length);
    if (desktopColumns !== 2) throw new Error(`comparison cards are not side-by-side at desktop width: ${desktopColumns} columns`);
    const beforeSwapA = await page.locator('#compare-message-a').inputValue();
    const beforeSwapB = await page.locator('#compare-message-b').inputValue();
    await page.locator('#btn-compare-swap').click();
    if (await page.locator('#compare-results').isVisible()) throw new Error('swapping comparison messages kept stale guidance/results');
    if (await page.locator('#compare-message-a').inputValue() !== beforeSwapB
      || await page.locator('#compare-message-b').inputValue() !== beforeSwapA) {
      throw new Error('comparison swap did not exchange message inputs');
    }
    await page.setViewportSize({ width: 360, height: 800 });
    if (await page.locator('#history-list li').count()) throw new Error('comparison was unexpectedly saved to history');
    await page.locator('#btn-lang').click();
    if (!(await page.locator('#compare-results-heading').textContent()).includes('paghahambing')) throw new Error('comparison title did not switch to Taglish');
    await page.locator('#btn-lang').click();
    await page.locator('#btn-compare-clear').click();
    if (await page.locator('#compare-message-a').inputValue() || await page.locator('#compare-message-b').inputValue()) throw new Error('clear-all did not clear both fields');
    if (await page.locator('#compare-results').isVisible()) throw new Error('clear-all left a stale comparison');
    await page.locator('#compare-message-a').fill('x'.repeat(10001));
    await page.locator('#compare-message-b').fill('valid');
    await page.locator('#btn-compare-run').click();
    if (!(await page.locator('#compare-error').textContent()).includes('limit is 10,000')) throw new Error('oversized comparison was not rejected');
    await page.locator('#btn-compare-clear').click();

    // Model-version/calibration mismatch must suppress percentage-point arithmetic.
    await page.locator('#compare-message-a').fill('😀 BDO.example alert <img src=x onerror=alert(1)>');
    await page.locator('#compare-message-b').fill('[different-model] old fixture');
    await page.locator('#btn-compare-run').click();
    await page.locator('#compare-result-cards').waitFor({ state: 'visible' });
    if (!(await page.locator('#compare-summary').textContent()).includes('cannot be compared directly')) {
      throw new Error('incompatible model scores were compared directly');
    }
    await page.locator('#btn-compare-copy').click();
    await page.waitForFunction(() => Boolean(document.querySelector('#compare-copy-status').textContent));
    if (!await page.locator('#compare-copy-status').textContent()) throw new Error('explicit copy action did not report status');
    await page.locator('#btn-compare-clear').click();

    await page.locator('#tab-batch').click();
    await page.locator('#batch-input').fill('=SUM(1,1) "quoted"\nOrdinary fixture message');
    await page.locator('#btn-batch').click();
    await page.locator('#batch-results').waitFor({ state: 'visible' });
    await page.locator('#batch-tbody tr[aria-label]').first().waitFor({ state: 'visible' });
    const rowLabel = await page.locator('#batch-tbody tr[aria-label]').first().getAttribute('aria-label');
    await assertAxeSeriousViolations(page, 'batch results');
    if (!rowLabel || !rowLabel.includes('calibrated spam score') || /\{[^}]+\}/.test(rowLabel)) {
      const markup = await page.locator('#batch-tbody tr[aria-label]').first().evaluate((item) => item.outerHTML);
      throw new Error(`batch accessible label is incomplete: ${rowLabel}; ${markup}`);
    }
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.locator('#btn-csv').click(),
    ]);
    const csv = await fs.readFile(await download.path(), 'utf8');
    if (!csv.includes("'=SUM(1,1) \"\"quoted\"\"")) throw new Error('CSV did not protect formula-like SMS content and escape quotes');
    if (!csv.includes('calibrated spam score')) throw new Error('CSV omitted the score interpretation');
    if (!csv.includes('60%') || !csv.includes('40%') || !csv.includes('browser-fixture-v1')) {
      throw new Error('CSV omitted the result-specific thresholds or model version');
    }
    await page.locator('#batch-tbody tr').first().press('Enter');
    await page.locator('#result').waitFor({ state: 'visible' });
    await page.waitForFunction(() => document.activeElement?.id === 'verdict-title');
    const batchDetailGuide = page.locator('#safety-guidance details');
    if (!(await batchDetailGuide.count())) throw new Error('batch row details did not reuse the safety guidance component');
    // A real-pointer click here is flaky under Playwright's point computation on the
    // long result page (hit-tests land on tips/verdict-actions while elementFromPoint
    // at the same coordinates returns the summary); a DOM click exercises the same
    // toggle behavior. Pointer hit-testing stays covered by every other click.
    await batchDetailGuide.locator('summary').evaluate((item) => item.click());
    if (await batchDetailGuide.locator('input[data-guidance-field="sensitive"][value="yes"]').isChecked()) {
      throw new Error('batch detail inherited answers from a different result');
    }
    const savedHistory = await page.evaluate(() => JSON.parse(localStorage.getItem('smsd_history_v1') || '[]'));
    if (savedHistory.some((entry) => Object.keys(entry).some((key) => /guidance|checklist|answer/i.test(key)))) {
      throw new Error('checklist data was stored in opt-in history');
    }

    await page.locator('#tab-batch').click();
    await page.locator('#batch-input').fill('Your OTP is 246810 and reference no: REF-98765.\n\n  Ordinary delivery update for today.  ');
    const requestCountBeforeBatchReview = analysisRequestBodies.length + batchRequestBodies.length;
    const batchReviewTrigger = page.locator('#btn-batch-review');
    await batchReviewTrigger.press('Enter');
    const batchReview = page.locator('#batch-privacy-review');
    await batchReview.waitFor({ state: 'visible' });
    const batchFirstTrigger = batchReview.getByRole('button', { name: 'Review message 1' });
    const batchSecondTrigger = batchReview.getByRole('button', { name: 'Review message 2' });
    await batchFirstTrigger.press('Enter');
    await batchSecondTrigger.press('Enter');
    const secondReview = page.locator('#batch-privacy-entry-2');
    const secondDraft = secondReview.locator('textarea').first();
    const secondApply = secondReview.getByRole('button', { name: 'Apply reviewed text' });
    await secondDraft.fill('Fictional line one\nFictional line two');
    const batchValidation = secondReview.getByRole('status').filter({ hasText: 'Keep the preview to one line' });
    if (!await secondApply.isDisabled() || await secondDraft.getAttribute('aria-invalid') !== 'true'
      || !await batchValidation.isVisible()) {
      throw new Error('batch preview accepted a draft that would shift message rows');
    }
    await assertDomAccessibility(page, 'main-content');
    await assertAxeSeriousViolations(page, 'open batch privacy previews');
    await page.locator('#batch-privacy-entry-1').getByRole('button', { name: 'Apply reviewed text' }).press('Enter');
    if (!await batchFirstTrigger.evaluate((node) => node === document.activeElement) || !await secondApply.isDisabled()) {
      throw new Error('batch apply lost focus or discarded the draft for a different entry');
    }
    await secondDraft.press('Escape');
    if (await batchSecondTrigger.getAttribute('aria-expanded') !== 'false'
      || !await batchSecondTrigger.evaluate((node) => node === document.activeElement)) {
      throw new Error('Escape did not close the focused batch preview and restore its trigger');
    }
    const expectedBatchMasked = 'Your OTP is [CODE] and reference no: [REFERENCE].';
    if (await page.locator('#batch-input').inputValue() !== `${expectedBatchMasked}\n\n  Ordinary delivery update for today.  `) {
      throw new Error('batch review did not replace only the confirmed entry');
    }
    if (analysisRequestBodies.length + batchRequestBodies.length !== requestCountBeforeBatchReview) {
      throw new Error('applying a batch review sent a request before Check all was activated');
    }
    await page.locator('#btn-batch').click();
    await page.locator('#batch-results').waitFor({ state: 'visible' });
    await page.locator('#batch-tbody tr[aria-label]').first().waitFor({ state: 'visible' });
    if (JSON.stringify(batchRequestBodies.at(-1).messages) !== JSON.stringify([expectedBatchMasked, 'Ordinary delivery update for today.'])) {
      throw new Error('batch submitted an original sensitive value or changed an unreviewed entry');
    }
    if (!(await page.locator('#batch-tbody tr').first().textContent()).includes('Masked before analysis')) {
      throw new Error(`batch result did not identify the masked entry: ${await page.locator('#batch-tbody tr').first().evaluate((row) => row.outerHTML)}; error=${await page.locator('#batch-error').textContent()}; request=${JSON.stringify(batchRequestBodies.at(-1))}`);
    }
    const [maskedBatchDownload] = await Promise.all([
      page.waitForEvent('download'),
      page.locator('#btn-csv').click(),
    ]);
    const maskedCsv = await fs.readFile(await maskedBatchDownload.path(), 'utf8');
    if (!maskedCsv.includes('Masked before analysis') || !maskedCsv.includes('[REFERENCE]') || maskedCsv.includes('246810') || maskedCsv.includes('REF-98765')) {
      throw new Error('batch export did not reflect only the masked message text and status');
    }

    const touchSizes = await page.locator('.btn, .tab, .example-chip, #history-optin, .guidance-option, .safety-guidance > summary').evaluateAll((items) =>
      items.filter((item) => item.getClientRects().length).map((item) => {
        const rect = item.getBoundingClientRect();
        return { name: item.id || item.textContent.trim(), width: rect.width, height: rect.height };
      }));
    if (touchSizes.some((item) => item.width < 44 || item.height < 44)) throw new Error(`small touch target at 360px: ${JSON.stringify(touchSizes)}`);
    const horizontalOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    if (horizontalOverflow) throw new Error('360px mobile view has horizontal overflow');

    await page.locator('#tab-check').focus();
    await page.keyboard.press('ArrowRight');
    if (await page.locator('#tab-batch').getAttribute('aria-selected') !== 'true') throw new Error('arrow-key tab navigation failed');
    if (await page.locator('#tab-batch').getAttribute('aria-current') !== 'true') throw new Error('active tab must set aria-current');
    const focusOutline = await page.locator('#tab-batch').evaluate((item) => getComputedStyle(item).outlineWidth);
    if (focusOutline === '0px') throw new Error('keyboard focus outline is not visible');
    // Guidance-review zoom requirements: 200% and 400% must not overflow at 360px.
    for (const scale of [2, 4]) {
      const zoomSession = await context.newCDPSession(page);
      await zoomSession.send('Emulation.setPageScaleFactor', { pageScaleFactor: scale });
      const overflowed = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
      if (overflowed) throw new Error(`${scale * 100}% zoom overflows horizontally at 360px`);
      await zoomSession.send('Emulation.setPageScaleFactor', { pageScaleFactor: 1 });
    }
    await context.close();
    console.log('browser-smoke: interactions, privacy, and mobile checks passed');

    // Exercise the actual API with a trained, tracked synthetic fixture model.
    await stopServer(server);
    server = null;
    await trainSyntheticFixture(fixtureModel, python);
    server = startDetector(port, fixtureModel, python);
    await waitForServer(base, server);
    await assertPortConflictIsActionable(port, fixtureModel, python);
    const liveContext = await browser.newContext({ viewport: { width: 720, height: 900 }, serviceWorkers: 'block' });
    const livePage = await liveContext.newPage();
    livePage.setDefaultTimeout(10000);
    const externalRequests = [];
    let analysisRequests = 0;
    let delayNextLiveAnalysis = false;
    let liveAnalysisResponseReady = false;
    livePage.on('request', (request) => {
      if (new URL(request.url()).origin !== base) externalRequests.push(new URL(request.url()).origin);
      if (new URL(request.url()).pathname === '/analyze') analysisRequests += 1;
    });
    await livePage.route('**/*', (route) => new URL(route.request().url()).origin === base
      ? route.continue() : route.abort());
    await livePage.route('**/analyze', async (route) => {
      if (!delayNextLiveAnalysis) return route.continue();
      delayNextLiveAnalysis = false;
      const response = await route.fetch();
      liveAnalysisResponseReady = true;
      await new Promise((resolve) => setTimeout(resolve, 700));
      try { await route.fulfill({ response }); } catch { /* the browser canceled this pending response */ }
    });
    await livePage.goto(base, { waitUntil: 'domcontentloaded' });
    await livePage.waitForFunction(() => document.querySelector('#api-status').textContent.trim() === 'Available');
    await livePage.waitForFunction(() => document.querySelector('#readiness-status').textContent.trim() === 'Ready');
    if (!(await livePage.locator('#model-version').textContent()).includes('browser-synthetic-e2e')) {
      throw new Error('real API browser run did not load the trained synthetic fixture model');
    }
    await livePage.locator('#message-input').fill('Fictional fixture message: review this test alert in the official app.');
    await livePage.locator('#btn-check').click();
    await livePage.locator('#result').waitFor({ state: 'visible' });
    if (analysisRequests !== 1) throw new Error(`expected one real analysis request, saw ${analysisRequests}`);
    if (externalRequests.length) throw new Error(`localhost-only run attempted external requests: ${externalRequests.join(', ')}`);

    // Fetch a second real response, hold it at the browser boundary, then edit
    // the input. The stale request must be canceled without rendering a result.
    delayNextLiveAnalysis = true;
    await livePage.locator('#message-input').fill('Fictional interrupted fixture: no response should render after edit.');
    await livePage.locator('#btn-check').click();
    for (let attempt = 0; attempt < 100 && !liveAnalysisResponseReady; attempt += 1) {
      await new Promise((resolve) => setTimeout(resolve, 25));
    }
    if (!liveAnalysisResponseReady) throw new Error('real API did not answer the interrupted fixture request');
    await livePage.locator('#message-input').fill('Edited while the test response is pending.');
    await livePage.waitForTimeout(800);
    if (analysisRequests !== 2 || !(await livePage.locator('#result').evaluate((node) => node.classList.contains('hidden')))) {
      throw new Error('an interrupted analysis response was rendered or unexpectedly retried');
    }

    // A stopped API produces a reachability error; retrying after restart only
    // checks service state and never resends the SMS.
    await stopServer(server);
    server = null;
    await livePage.locator('#btn-retry-status').click();
    await livePage.waitForFunction(() => document.querySelector('#api-status').textContent.trim() === 'Could not reach API');
    server = startDetector(port, fixtureModel, python, donationDatabase);
    await waitForServer(base, server);
    await livePage.locator('#btn-retry-status').click();
    await livePage.waitForFunction(() => document.querySelector('#api-status').textContent.trim() === 'Available'
      && document.querySelector('#readiness-status').textContent.trim() === 'Ready');
    if (analysisRequests !== 2) throw new Error('service recovery automatically resubmitted SMS text');

    // Verify overload is announced as an alert, keeps the text editable, and
    // does not claim the model is broken or automatically retry the request.
    const busyRoute = (route) => route.fulfill({
      status: 503,
      headers: { 'Retry-After': '5', 'Cache-Control': 'no-store' },
      json: { error: { code: 'service_busy', message: 'The detector is busy.' } },
    });
    await livePage.route('**/analyze', busyRoute);
    await livePage.locator('#message-input').fill('Fictional capacity fixture');
    await livePage.locator('#btn-check').click();
    const alert = livePage.locator('#error-banner[role="alert"]');
    await alert.waitFor({ state: 'visible' });
    if (!(await alert.textContent()).includes('busy') || (await alert.textContent()).includes('src.train')) {
      throw new Error('overload alert incorrectly instructs model training');
    }
    await livePage.waitForFunction(() => !document.querySelector('#btn-check').disabled);
    if ((await livePage.locator('#message-input').inputValue()) !== 'Fictional capacity fixture'
      || analysisRequests !== 3) throw new Error('overload changed input or automatically resent SMS');
    await livePage.unroute('**/analyze', busyRoute);

    const donationPage = await liveContext.newPage();
    donationPage.setDefaultTimeout(10000);
    const donationRequests = [];
    donationPage.on('request', (request) => {
      if (new URL(request.url()).pathname.startsWith('/donate')) donationRequests.push(request);
    });
    await donationPage.route('**/*', (route) => new URL(route.request().url()).origin === base
      ? route.continue() : route.abort());
    await donationPage.goto(`${base}/donate`, { waitUntil: 'domcontentloaded' });
    await donationPage.setViewportSize({ width: 360, height: 800 });
    if (await donationPage.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) {
      throw new Error('donation form overflows a 360px mobile viewport');
    }
    await assertDomAccessibility(donationPage, 'donation-main');
    await assertAxeSeriousViolations(donationPage, 'donation form');
    const donationMessage = donationPage.locator('#donation-message');
    const donationConsent = donationPage.locator('#donation-consent');
    const donationAuthorization = donationPage.locator('#donation-authorized');
    await donationMessage.fill('Fictional fixture: please review this message at https://bit.ly/example-link');
    await donationPage.locator('#donation-submit').click();
    if (donationRequests.filter((request) => request.method() === 'POST').length) {
      throw new Error('donation was sent without explicit consent');
    }
    await donationConsent.focus();
    await donationPage.keyboard.press('Space');
    if (!(await donationConsent.isChecked())) throw new Error('keyboard could not grant explicit donation consent');
    await donationPage.locator('#donation-submit').click();
    if (donationRequests.filter((request) => request.method() === 'POST').length) {
      throw new Error('donation was sent without sharing authorization');
    }
    await donationAuthorization.focus();
    await donationPage.keyboard.press('Space');
    if (!(await donationAuthorization.isChecked())) throw new Error('keyboard could not confirm sharing authorization');
    await donationPage.locator('#donation-submit').click();
    await donationPage.locator('#donation-pii-findings li').waitFor({ state: 'visible' });
    if (!(await donationPage.locator('#donation-pii-findings').textContent()).includes('https://bit.ly/example-link')) {
      throw new Error('PII warning did not render the exact flagged URL for manual redaction');
    }
    if (donationRequests.filter((request) => request.method() === 'POST').length !== 1) {
      throw new Error('PII rejection caused more than one explicit donation request');
    }
    if (await donationMessage.getAttribute('aria-invalid') !== 'true'
      || !(await donationMessage.getAttribute('aria-describedby')).includes('donation-pii-findings')
      || !(await donationMessage.evaluate((item) => document.activeElement === item))) {
      throw new Error('PII rejection did not associate correction guidance with the focused input');
    }
    await assertDomAccessibility(donationPage, 'donation-main');
    await assertAxeSeriousViolations(donationPage, 'donation PII correction');
    await donationMessage.fill('Fictional fixture: a message I received that has been reviewed and redacted.');
    if (await donationMessage.getAttribute('aria-invalid') !== null
      || await donationPage.locator('#donation-pii-findings').isVisible()) {
      throw new Error('editing the donation did not clear stale PII correction state');
    }
    let abortOneSubmission = true;
    let lostReceipt = null;
    await donationPage.route('**/donate', async (route) => {
      if (route.request().method() === 'POST' && abortOneSubmission) {
        abortOneSubmission = false;
        if (!(await donationMessage.isDisabled()) || !(await donationConsent.isDisabled())) {
          throw new Error('pending donation choices remained editable');
        }
        const stored = await route.fetch();
        if (stored.status() !== 201) throw new Error('lost receipt fixture was not saved');
        lostReceipt = (await stored.json()).record_id;
        await route.abort('failed');
      } else {
        await route.continue();
      }
    });
    await donationPage.locator('#donation-submit').click();
    await donationPage.waitForFunction(() => document.querySelector('#donation-status').textContent.includes('not automatically resent'));
    await donationPage.waitForTimeout(250);
    if (donationRequests.filter((request) => request.method() === 'POST').length !== 2) {
      throw new Error('failed donation was automatically retried');
    }
    await donationPage.locator('#donation-submit').click();
    await donationPage.waitForFunction(() => document.querySelector('#donation-status').textContent.includes('Received for local review'));
    if (donationRequests.filter((request) => request.method() === 'POST').length !== 3) {
      throw new Error('manual retry did not produce exactly one new donation request');
    }
    if (await donationPage.locator('#donation-message').inputValue()) {
      throw new Error('accepted message remained in the donation form after submission');
    }
    const savedWithdrawalId = await donationPage.locator('#donation-withdrawal-id').inputValue();
    if (!/^[a-f0-9]{32}$/.test(savedWithdrawalId)) throw new Error('withdrawal ID was not displayed for donor control');
    if (savedWithdrawalId !== lostReceipt) throw new Error('retry did not recover the original stored receipt');
    if (!(await donationPage.locator('#donation-withdrawal-id').evaluate((item) => document.activeElement === item))) {
      throw new Error('successful donation did not move focus to its withdrawal ID');
    }
    for (const selector of ['#donation-consent', '#donation-authorized', '#donation-research-consent']) {
      if (await donationPage.locator(selector).isChecked()) {
        throw new Error('donation consent choices remained selected after successful submission');
      }
    }
    await donationMessage.fill('Second synthetic fixture for the donation form reset check.');
    await donationConsent.check();
    await donationAuthorization.check();
    let abortSecondSubmission = true;
    await donationPage.route('**/donate', async (route) => {
      if (route.request().method() === 'POST' && abortSecondSubmission) {
        abortSecondSubmission = false;
        await route.abort('failed');
      } else {
        await route.continue();
      }
    });
    await donationPage.locator('#donation-submit').click();
    await donationPage.waitForFunction(() => document.querySelector('#donation-status').textContent.includes('not automatically resent'));
    if (await donationPage.locator('#donation-withdrawal-id').inputValue()) {
      throw new Error('a failed new donation left an older withdrawal ID visible');
    }
    if (!(await donationPage.locator('#donation-submit').evaluate((item) => document.activeElement === item))) {
      throw new Error('failed donation did not restore keyboard focus to the retry trigger');
    }
    if (donationRequests.filter((request) => request.method() === 'POST').length !== 4) {
      throw new Error('a failed new donation was retried or generated an unexpected request');
    }
    await donationPage.reload({ waitUntil: 'domcontentloaded' });
    await donationPage.locator('#donation-withdrawal-id').fill(savedWithdrawalId);
    let malformedWithdrawal = true;
    await donationPage.route('**/donate', async (route) => {
      if (route.request().method() === 'DELETE' && malformedWithdrawal) {
        malformedWithdrawal = false;
        await route.fulfill({ status: 200, contentType: 'text/html', body: '<p>Fictional gateway response</p>' });
      } else {
        await route.continue();
      }
    });
    await donationPage.locator('#donation-withdraw').click();
    await donationPage.waitForFunction(() => document.querySelector('#withdrawal-status').textContent.includes('Could not confirm'));
    if (await donationPage.locator('#donation-withdrawal-id').inputValue() !== savedWithdrawalId) {
      throw new Error('ambiguous withdrawal response discarded its receipt');
    }
    let redirectedWithdrawal = false;
    await donationPage.route('**/fictional-redirect-target', async (route) => {
      redirectedWithdrawal = true;
      await route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"withdrawn"}' });
    });
    let sendRedirect = true;
    await donationPage.route('**/donate', async (route) => {
      if (route.request().method() === 'DELETE' && sendRedirect) {
        sendRedirect = false;
        await route.fulfill({ status: 307, headers: { location: '/fictional-redirect-target' }, body: '' });
      } else {
        await route.continue({ url: route.request().url() });
      }
    });
    await donationPage.locator('#donation-withdraw').click();
    await donationPage.waitForFunction(() => document.querySelector('#withdrawal-status').textContent.includes('Could not confirm'));
    if (redirectedWithdrawal) throw new Error('private withdrawal was forwarded by a redirect');
    if (await donationPage.locator('#donation-withdrawal-id').inputValue() !== savedWithdrawalId) {
      throw new Error('redirect discarded the withdrawal receipt');
    }
    await donationPage.locator('#donation-withdraw').click();
    await donationPage.waitForFunction(() => document.querySelector('#withdrawal-status').textContent.includes('Erasure is not confirmed'));
    if (!(await donationPage.locator('#withdrawal-status').isVisible())) {
      throw new Error('withdrawal outcome not visible near withdrawal controls');
    }
    if (await donationPage.locator('#withdrawal-status').getAttribute('role') !== 'status'
      || await donationPage.locator('#withdrawal-status').getAttribute('aria-atomic') !== 'true') {
      throw new Error('withdrawal status lacks an atomic live region');
    }
    await assertDomAccessibility(donationPage, 'donation-main');
    const withdrawalRequest = donationRequests.find((request) => request.method() === 'DELETE');
    if (!withdrawalRequest) {
      throw new Error('donation withdrawal did not call the delete endpoint');
    }
    if (new URL(withdrawalRequest.url()).pathname !== '/donate') {
      throw new Error('withdrawal ID was exposed in the request URL');
    }
    if (await donationPage.evaluate(() => Object.keys(localStorage).some((key) => /donat/i.test(key)))) {
      throw new Error('donation content or ID was persisted in browser storage');
    }
    await donationPage.close();
    console.log('browser-smoke: disabled donation route, explicit consent, PII correction, manual retry, and withdrawal passed');

    // Browser page-scale emulates 200% zoom while checking the reflowed area.
    const zoomSession = await livePage.context().newCDPSession(livePage);
    await zoomSession.send('Emulation.setPageScaleFactor', { pageScaleFactor: 2 });
    const zoomState = await livePage.evaluate(() => ({ scale: visualViewport.scale, width: visualViewport.width }));
    if (zoomState.scale !== 2 || zoomState.width >= 720) throw new Error('200% browser zoom was not applied');
    await livePage.setViewportSize({ width: 360, height: 900 });
    if (await livePage.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) {
      throw new Error('live-model page overflows at the zoomed mobile width');
    }
    await liveContext.close();
    console.log('browser-smoke: real-model localhost analysis and API recovery passed');

    // Test the actual service worker cache and offline reload in a clean context.
    const pwaContext = await browser.newContext({ viewport: { width: 360, height: 800 } });
    const offlinePage = await pwaContext.newPage();
    await offlinePage.goto(base, { waitUntil: 'domcontentloaded' });
    await Promise.race([
      offlinePage.evaluate(() => navigator.serviceWorker.ready),
      new Promise((_, reject) => setTimeout(() => reject(new Error('service worker did not become ready')), 10000)),
    ]);
    await offlinePage.waitForFunction(() => Boolean(navigator.serviceWorker.controller));
    await pwaContext.setOffline(true);
    await offlinePage.reload({ waitUntil: 'domcontentloaded' });
    // Static HTML alone is insufficient: every versioned module must execute
    // from the offline shell, including its transitive imports.
    await offlinePage.waitForFunction(() => Boolean(window.phSmsd));
    if (!(await offlinePage.locator('.brand').isVisible())) {
      throw new Error('offline reload did not render the cached shell');
    }
    if (!(await offlinePage.locator('#tab-compare').isVisible())) {
      throw new Error('offline cached shell does not include the comparison release');
    }
    await pwaContext.close();
    console.log('browser-smoke: offline reload passed');

    // Shell-update drill: a redeployed shell (new cache generation served from
    // the same origin) must announce itself in a long-lived tab instead of
    // silently taking over. Simulated by briefly swapping the served sw.js for
    // a bumped generation, then restoring it.
    const swPath = path.join(root, 'api', 'web', 'sw.js');
    const originalSw = await fs.readFile(swPath, 'utf8');
    const cacheMatch = originalSw.match(/smsd-shell-v(\d+)/);
    if (!cacheMatch) throw new Error('could not derive the current shell generation');
    const bumpedSw = originalSw.replace(/smsd-shell-v\d+/, `smsd-shell-v${Number(cacheMatch[1]) + 1}`);
    const updateContext = await browser.newContext({ viewport: { width: 360, height: 800 } });
    try {
      const updatePage = await updateContext.newPage();
      await updatePage.goto(base, { waitUntil: 'domcontentloaded' });
      // The registration object appears only after this page's own register()
      // resolves, so wait for the registered state, not just a controller.
      await updatePage.waitForFunction(async () => {
        const registration = await navigator.serviceWorker.getRegistration();
        return Boolean(registration && registration.active?.state === 'activated' && navigator.serviceWorker.controller);
      });
      // Complete any initial discovery before changing the fixture bytes.
      await updatePage.evaluate(async () => {
        const registration = await navigator.serviceWorker.getRegistration();
        await registration.update();
      });
      await fs.writeFile(swPath, bumpedSw);
      await updatePage.evaluate(async () => {
        const registration = await navigator.serviceWorker.getRegistration();
        if (!registration) throw new Error('shell registration disappeared before the update drill');
        await registration.update();
      });
      await updatePage.waitForSelector('#update-banner:not(.hidden)', { timeout: 15000 });
      if (!(await updatePage.locator('#btn-apply-update').isVisible())) {
        throw new Error('update banner appeared without a keyboard-reachable reload action');
      }
      await updatePage.click('#btn-apply-update');
      await updatePage.waitForLoadState('domcontentloaded');
      await updatePage.waitForFunction(() => Boolean(navigator.serviceWorker.controller));
      await updatePage.waitForTimeout(500);
      if (await updatePage.locator('#update-banner').isVisible()) {
        throw new Error('update banner re-appeared after applying the update (reload loop)');
      }
      const cacheNames = await updatePage.evaluate(async () => (await caches.keys()).filter((name) => name.startsWith('smsd-shell-')));
      if (cacheNames.length !== 1) {
        throw new Error(`expected exactly one shell cache after update, found ${cacheNames}`);
      }
      console.log('browser-smoke: shell update banner and reload drill passed');
    } finally {
      await fs.writeFile(swPath, originalSw);
      await updateContext.close();
    }
    await browser.close();
    browser = null;
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
    await fs.rm(fixtureDir, { recursive: true, force: true });
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
