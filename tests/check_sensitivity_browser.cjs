// From repo root; Playwright is only an optional test tool, not a page dependency.
// NODE_PATH=/path/to/playwright/node_modules node tests/check_sensitivity_browser.cjs
// Optional: CHROMIUM_EXECUTABLE_PATH, SENSITIVITY_SCREENSHOTS, or a path to an exported HTML.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const { tmpdir } = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

const root = path.resolve(__dirname, '..');
const report = path.resolve(process.argv[2] || path.join(root, 'reports/vehicle-cost-sensitivity.html'));
const initial = {
  km: 35000, share: 1, gasoline: 8, purchase_gap: 75000, resale_h: 0, resale_e: 0,
  fuel: 4.5, energy: 20, efficiency: .9, home_price: .6, public_price: 1.8
};

function reference(scenario) {
  return JSON.parse(execFileSync(process.env.PYTHON || 'python', ['-c', `
import json, sys
from scripts.check_sensitivity import DEFAULTS, baseline_cases, reference_totals
s = json.load(sys.stdin)
p = dict(DEFAULTS['parameters'])
p.update(purchase_e=p['purchase_h'] + s['purchase_gap'], resale_h=s['resale_h'],
         resale_e=s['resale_e'], gasoline=s['gasoline'], fuel_l_per_100km=s['fuel'],
         energy_kwh_per_100km=s['energy'], charging_efficiency=s['efficiency'])
price = s['share'] * s['home_price'] + (1 - s['share']) * s['public_price']
hev, bev = reference_totals(s['km'], price, p)
def delta(km, rate):
    h, e = reference_totals(km, rate, p)
    return e - h
d0, d1 = (delta(s['km'], s[key]) for key in ('public_price', 'home_price'))
tail, tail_next = delta(80000, price), delta(100000, price)
print(json.dumps(dict(hev=hev, bev=bev, delta=bev-hev, price=price,
      threshold=d0/(d0-d1) if d0 != d1 else None,
      tail_root=80000+20000*tail/(tail-tail_next) if tail != tail_next else None,
      baseline=list(baseline_cases()))))
`], { cwd: root, input: JSON.stringify(scenario), encoding: 'utf8' }));
}

function close(actual, expected, label, tolerance = 1e-7) {
  assert.ok(Number.isFinite(actual) && Math.abs(actual - expected) <= tolerance,
    `${label}: expected ${expected}, got ${actual}`);
}

async function run() {
  const scratch = fs.mkdtempSync(path.join(tmpdir(), 'sensitivity-browser-'));
  const detached = path.join(scratch, 'standalone.html');
  let browser;
  try {
    fs.copyFileSync(report, detached);
    browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE_PATH || undefined });
    const browserVersion = browser.version();
    const page = await browser.newPage({ viewport: { width: 1320, height: 980 }, offline: true, locale: 'zh-CN' });
    page.setDefaultTimeout(5000);
    const requests = [], errors = [];
    page.on('request', request => requests.push(request.url()));
    page.on('pageerror', error => errors.push(error.message));
    const requested = [report, detached].map(file => pathToFileURL(file).href);
    const field = id => page.locator(`#${id}`);
    const read = id => field(id).textContent();
    const number = async id => Number(await field(id).inputValue());
    const intervals = async id => JSON.parse(await field(id).getAttribute('data-intervals'));
    const fill = async values => {
      for (const [id, value] of Object.entries(values)) await field(id).fill(String(value));
    };
    const probe = async (label, patch = {}) => {
      const expect = reference({ ...initial, ...patch });
      for (const kind of ['hev', 'bev', 'delta']) {
        const value = await field(`probe-${kind}`).getAttribute('data-value');
        assert.notEqual(value, null, `${label}: missing probe ${kind}`);
        close(Number(value), expect[kind], `${label}: ${kind}`);
      }
      const winner = Math.abs(expect.delta) < 1e-8 ? 'equal' : expect.delta > 0 ? 'hev' : 'bev';
      assert.equal(await field('delta-card').getAttribute('data-winner'), winner, label);
      const price = /：([\d.,]+) 元/.exec(await read('probe-tariff'));
      assert.ok(price, `${label}: blended tariff is missing`);
      close(Number(price[1].replaceAll(',', '')), expect.price, `${label}: blended tariff`, .000050001);
      return expect;
    };
    const singleTie = async expected => {
      const list = await intervals('tie-results');
      assert.equal(list.length, 1, 'expected a single equality point');
      close(list[0].start, expected, 'equality point');
      close(list[0].end, expected, 'equality point');
    };
    const screenshot = async name => {
      const target = process.env.SENSITIVITY_SCREENSHOTS;
      if (target) await page.screenshot({ path: path.join(target, name), fullPage: true });
    };

    await page.goto(requested[0]);
    assert.match(await page.title(), /敏感性分析/);
    const baseline = await probe('initial offline render');
    const roots = baseline.baseline.map(([, , , tie]) => tie);
    await singleTie(roots[0]);
    const flip = await intervals('flip-results');
    assert.equal(flip.length, 1);
    close(flip[0].start, roots[0], 'strict flip starts at equality');
    assert.equal(flip[0].end, 40000);
    close(Number(await field('share-condition').getAttribute('data-threshold')), baseline.threshold,
      'required home share at 35,000 km/year');
    assert.match(await read('share-condition'), /高于约 93\.27%/);
    assert.match(await read('top-drivers'), /家充占比.*购车价差/);
    const baselineTable = await field('baseline-rows').locator('tr').evaluateAll(rows =>
      rows.map(row => [...row.cells].map(cell => cell.textContent)));
    assert.equal(baselineTable.length, 3);
    baseline.baseline.forEach(([rate, hev, bev, tie], i) => {
      const [tableRate, tableHev, tableBev, tableTie] = baselineTable[i];
      const printed = value => Number(value.replaceAll(',', '').split('（')[0]);
      close(printed(tableRate), rate, 'baseline table tariff');
      close(printed(tableHev), hev, 'baseline table HEV total', .005001);
      close(printed(tableBev), bev, 'baseline table BEV total', .005001);
      if (tie === null) assert.match(tableTie, /范围内未找到/);
      else close(printed(tableTie), tie, 'baseline table equality point', .005001);
    });

    const zoneAt = async (km, share) => page.evaluate(({ km, share }) => {
      const map = document.getElementById('advantage-map');
      const plot = document.getElementById('map-plot');
      const p = map.createSVGPoint();
      p.x = plot.x.baseVal.value + (km / 80000) * plot.width.baseVal.value;
      p.y = plot.y.baseVal.value + (1 - share) * plot.height.baseVal.value;
      return [...map.querySelectorAll('.zone')].filter(area => area.isPointInFill(p))
        .map(area => area.getAttribute('class'));
    }, { km, share });
    assert.deepEqual(await zoneAt(35000, .99), ['zone bev']);
    assert.deepEqual(await zoneAt(35000, .5), ['zone hev']);
    await screenshot('sensitivity-desktop.png');

    await fill({ mileage: 20000 });
    const original = await probe('original 20,000 km baseline', { km: 20000 });
    close(original.hev, baseline.baseline[0][1], 'original HEV total');
    close(original.bev, baseline.baseline[0][2], 'original BEV total');
    await fill({ mileage: 35000, 'home-share': 50 });
    await probe('half home charging', { share: .5 });
    await singleTie(roots[1]);
    assert.match(await read('tie-results'), /图中出现.*外推/);
    assert.deepEqual(await intervals('flip-results'), []);

    await fill({ 'home-share': 37.5 });
    const beyond = await probe('equality beyond plot', { share: .375 });
    assert.ok(beyond.tail_root > 80000);
    await singleTie(beyond.tail_root);
    assert.match(await read('tie-results'), /超出图示范围/);

    await fill({ 'home-share': 0 });
    await probe('no equality in search', { share: 0 });
    assert.equal(roots[2], null);
    assert.deepEqual(await intervals('tie-results'), []);
    assert.match(await read('tie-results'), /0–2,000,000.*未找到/);

    await fill({ 'home-share': 50 });
    await field('gasoline-preset').selectOption('9.5');
    assert.equal(await number('gasoline'), 9.5);
    await probe('oil preset', { share: .5, gasoline: 9.5 });
    await field('resale-preset').selectOption('2');
    assert.equal(await number('resale-h'), 20000);
    assert.equal(await number('resale-e'), 45000);
    await probe('oil and BEV resale presets', { share: .5, gasoline: 9.5, resale_h: 20000, resale_e: 45000 });
    assert.deepEqual(await zoneAt(35000, .5), ['zone bev']);

    const custom = {
      share: .625, gasoline: 7.25, purchase_gap: 42000, resale_h: 31000, resale_e: 37000,
      fuel: 4.25, energy: 17.4, home_price: .82, public_price: 1.45, efficiency: 1
    };
    await fill({
      'home-share': 100 * custom.share, gasoline: custom.gasoline, 'purchase-gap': custom.purchase_gap,
      'resale-h': custom.resale_h, 'resale-e': custom.resale_e, fuel: custom.fuel, energy: custom.energy,
      'home-price': custom.home_price, 'public-price': custom.public_price, efficiency: custom.efficiency
    });
    await probe('fully edited scenario', custom);
    assert.equal(await field('gasoline-preset').inputValue(), 'custom');
    assert.equal(await field('resale-preset').inputValue(), 'custom');
    await fill({ efficiency: 0 });
    assert.equal(await field('input-error').isVisible(), true);
    assert.equal(await field('efficiency').getAttribute('aria-invalid'), 'true');
    await probe('invalid edit retains last valid result', custom);
    await fill({ efficiency: 1 });
    assert.equal(await field('input-error').isVisible(), false);

    const box = await field('map-plot').boundingBox();
    await field('map-plot').click({ position: { x: box.width * 55000 / 80000, y: box.height * .275 } });
    const clicked = { km: await number('mileage'), share: await number('home-share') / 100 };
    close(clicked.km, 55000, 'chart click mileage', 180);
    close(clicked.share, .725, 'chart click home share', .007);
    await probe('clicked point', { ...custom, ...clicked });
    assert.equal(await field('probe-extrapolation').isVisible(), true);

    await field('reset').click();
    await probe('reset from custom');
    assert.equal(await field('gasoline-preset').inputValue(), '8');
    assert.equal(await field('resale-preset').inputValue(), '0');
    assert.equal(await number('mileage'), 35000);
    assert.equal(await number('home-share'), 100);
    await fill({ 'home-price': 1.8, 'public-price': .6 });
    await probe('public tariff cheaper than home', { home_price: 1.8, public_price: .6 });
    assert.match(await read('share-condition'), /低于约 6\.73%/);

    await field('reset').click();
    await fill({ mileage: 40000, 'home-price': .675, 'purchase-gap': 87600 });
    await probe('tie exactly at 40,000', { km: 40000, home_price: .675, purchase_gap: 87600 });
    await singleTie(40000);
    assert.deepEqual(await intervals('flip-results'), []);
    assert.equal(await field('probe-extrapolation').isVisible(), false);

    // These inputs cancel the differential cost intercept and slope after 10,000 km/year.
    await fill({ 'home-price': 1, 'public-price': 1, 'purchase-gap': -9600, energy: 39.3, efficiency: 1 });
    await probe('equal interval', { km: 40000, home_price: 1, public_price: 1, purchase_gap: -9600, energy: 39.3, efficiency: 1 });
    assert.deepEqual(await intervals('tie-results'), [{ start: 10000, end: 2000000 }]);
    assert.match(await read('tie-results'), /区间延伸到图外/);
    assert.deepEqual(await zoneAt(35000, .5), ['zone equal']);

    await page.setViewportSize({ width: 390, height: 844 });
    // Move only the HTML: there is no adjacent JSON, nor any network access.
    await page.goto(requested[1]);
    await probe('standalone narrow viewport');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    const chart = await field('advantage-map').boundingBox();
    const controls = await field('scenario-form').boundingBox();
    assert.ok(chart.width > 250 && chart.width < 390 && controls.y > chart.y + chart.height);
    await fill({ 'home-share': 50 });
    await probe('editable at 390 px', { share: .5 });
    await screenshot('sensitivity-mobile.png');
    assert.deepEqual(errors, [], 'unexpected JavaScript errors');
    assert.deepEqual(requests, requested, 'only the HTML documents should be requested');
    console.log(`Chromium ${browserVersion}: offline file and standalone copy, independent totals, map regions/click, inputs/presets/reset, ties/40k boundary, and narrow layout passed.`);
  } finally {
    if (browser) await browser.close();
    if (fs.existsSync(detached)) fs.unlinkSync(detached);
    fs.rmdirSync(scratch);
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
