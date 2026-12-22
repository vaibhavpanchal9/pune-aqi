// Looks at the live page in a real browser, in every state it can be in, and prints what it sees.
//
//     node page/check.js "$PWD/docs/index.html" /tmp/page-shots
//
// The first argument is the built page (a full path), the second a folder for the screenshots (make it first).
// Needs Node and Playwright, which the project does not otherwise use:
//     npm install playwright && npx playwright install chromium
// The service is never asked: its three answers are played back from the saved copy inside the page.
// States: the saved copy, live, slow to wake, no answer, a service that does not let pages read it,
// odd data (a gap, a smaller model, dirty and clean air, a late station), nothing on file, one answer
// of the three missing (five ways), dark, and a phone. Then the second station, Transport Nagar-Nigdi,
// whose model has one tier: every hour ahead, most hours without a forecast, nothing ahead, nothing
// checked yet, a short record, late readings, an older service, no answer, and back to Pashan.
// Its answers are made up from the saved copy; its test numbers are read from its model file.
// It is a look, not a pass-or-fail test: read what it prints, look at the pictures, and the last
// line must say "errors: none". The pass-or-fail tests of the page are in tests/test_page.py.

const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const file = process.argv[2], out = process.argv[3];
const html = fs.readFileSync(file, 'utf8');
const saved = JSON.parse(/<script type="application\/json" id="saved-copy">([\s\S]*?)<\/script>/.exec(html)[1]);
const URL0 = 'file://' + file;

async function withPage(b, opts, fn) {
  const ctx = await b.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1, colorScheme: 'light', ...opts });
  const p = await ctx.newPage(); const errors = [];
  p.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  p.on('pageerror', e => errors.push('pageerror: ' + e.message));
  await fn(p); await ctx.close(); return errors;
}
// answer the page's three questions from memory, the way the real service would (with the header that lets a page read it)
// block: paths a content blocker stops (the browser never sends them); gone: paths the service does not know (404)
// other: the answers for the second station, given when the address names its sensor; failOther: no answer for it
// refuseOther: a service that does not serve the second station, as in the minutes after a launch while the service
// is still the one from before: /status answers for the first station, /stats and /forecast answer 404
// delay: how long each answer takes, in ms; a function is asked again for every question
function serve(p, data, { delay = 0, fail = false, expose = true, block = [], gone = [], other = null, failOther = false, refuseOther = false } = {}) {
  return p.route('https://pune-aqi-api.onrender.com/**', async route => {
    const ms = typeof delay === 'function' ? delay() : delay;
    if (ms) await new Promise(r => setTimeout(r, ms));
    if (fail) return route.abort('failed');
    const url = new URL(route.request().url()), path = url.pathname, second = url.search.includes('sensor_id=' + NIGDI);
    asked.push(path + url.search);
    if (second && failOther) return route.abort('failed');
    if (second && refuseOther && path !== '/status' && path !== '/health')
      return route.fulfill({ status: 404, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' },
                             body: JSON.stringify({ detail: 'no model for sensor ' + NIGDI + '; served: ' + data.health.data.sensor_id }) });
    if (block.includes(path)) return route.abort('blockedbyclient');
    if (gone.includes(path)) return route.fulfill({ status: 404, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: '{"detail":"Not Found"}' });
    const from = second && other ? other : data;                   // the second station's answers are for its questions only
    const body = { '/health': from.health, '/status': from.health, '/stats': from.stats, '/forecast': from.forecast }[path];
    const headers = { 'access-control-allow-origin': '*', 'server-timing': 'app;dur=1.2' };
    if (expose) headers['access-control-expose-headers'] = 'Server-Timing';
    route.fulfill({ status: 200, contentType: 'application/json', headers, body: JSON.stringify(body) });
  });
}
const T = (p, s) => p.$eval(s, e => e.textContent.replace(/\s+/g, ' ').trim());
const NIGDI = 12236457;
// what is really shown of everything that matches: a part that is hidden, or inside a hidden part, is left out
const seen = (p, s) => p.$$eval(s, els => els.filter(e => e.getClientRects().length > 0).map(e => e.innerText.replace(/\s+/g, ' ').trim()).filter(Boolean).join(' ¶ '));

// Made-up answers for Transport Nagar-Nigdi: the saved hours with a wide range, wider above, and its test numbers
// from its model file. keep: which of the saved hours have a forecast; checked: how many hours have been checked.
function nigdi(saved, { keep = () => true, checked = 0, status = 'ok', about = NIGDI } = {}) {
  const tier = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'models', 'v3_' + NIGDI + '.json'), 'utf8')).tiers[0];
  const all = saved.forecast.forecasts.map(f => ({ ...f, point: f.point * 1.8, lower: f.point * 1.8 * 0.643, upper: f.point * 1.8 * 1.941, tier: 'full' }));
  const hours = all.filter((f, i) => keep(i, all.length));
  const live = checked ? { ...saved.stats.live, scored_hours: checked, mae: 21.4, persistence_mae: 19.8, coverage_80: 0.8 }
    : { scored_hours: 0, mae: null, bias: null, coverage_80: null, mean_width: null, persistence_mae: null, first_scored: null, last_scored: null };
  return {
    health: { ...saved.health, status, data: { ...saved.health.data, sensor_id: about },
              forecasts: { model_version: 'v3', hours_ahead_on_file: hours.length, newest_target: all[5].target_time, last_issued: all[5].issued_at } },
    stats: { sensor_id: NIGDI, model_version: 'v3', live, live_by_tier: checked ? [{ tier: 'full', ...live }] : [], live_by_version: [],
             lead_time: { forecasts_issued: 6, mean_issue_delay_hours: 5.0, mean_lead_hours: 19.0, min_lead_hours: 16.5 },
             availability_7d: { hours_with_forecast: checked, hours: 168, share: checked / 168 },
             tiers: [{ name: 'full', features: tier.features.length, needs_hours: tier.needs_hours, walk_forward: tier.walk_forward }],
             walk_forward: tier.walk_forward, trained_on: tier.trained_on },
    forecast: { ...saved.forecast, sensor_id: NIGDI, station: 'Transport Nagar-Nigdi, Pune - IITM', model_version: 'v3', forecasts: hours },
  };
}
const asked = [];          // every path the page asked for, in order
const shown = (p, s) => p.$eval(s, e => !e.hidden && getComputedStyle(e).display !== 'none');

(async () => {
  const b = await chromium.launch(); let errs = [];

  // 1. the saved copy, light, desktop
  errs.push(...await withPage(b, {}, async p => {
    await p.goto(URL0 + '?saved'); await p.waitForTimeout(400);
    console.log('SAVED  banner :', await T(p, '#saved-text'));
    console.log('       pulse  :', await T(p, '#pulse'));
    console.log('       hero   :', await T(p, '#f-when'), '|', await T(p, '.about'), '|', await T(p, '#f-range'), '|', await T(p, '#f-written'));
    console.log('       haze   :', await p.$eval('#sky', e => e.style.getPropertyValue('--haze')), '| sky colour', await p.$eval('#sky', e => getComputedStyle(e).backgroundColor));
    console.log('       title  :', await T(p, '#plot-title'), '| rows in table', await p.$$eval('#hours tr', r => r.length));
    console.log('       record :', await T(p, '#rec-intro'));
    console.log('       miss   :', await T(p, '#miss'), '|| inside:', await T(p, '#inside'));
    console.log('       avail  :', await T(p, '#avail'));
    console.log('       tiers  :', await T(p, '#by-tier'));
    console.log('       facts  :', await T(p, '#facts'));
    console.log('       asked  :', await T(p, '.asked'));
    console.log('       fonts  :', await p.evaluate(() => [document.fonts.check('600 20px Khand'), document.fonts.check('400 16px Hind')].join(',')));
    await p.screenshot({ path: out + '/01_saved_desktop.png', fullPage: true });
    // keyboard: first hour, then two to the right
    await p.focus('#chart'); await p.keyboard.press('Home');
    console.log('KEYS   Home   :', await T(p, '#f-when'), '|', await T(p, '.about'), '|', await p.getAttribute('#chart', 'aria-valuetext'));
    await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight');
    console.log('       2 right:', await T(p, '#f-when'), '|', await T(p, '.about'), '| haze', await p.$eval('#sky', e => e.style.getPropertyValue('--haze')));
    await p.keyboard.press('End');
    // pointer: a third of the way along the plot
    const box = await (await p.$('#chart')).boundingBox();
    await p.mouse.move(box.x + box.width * 0.33, box.y + box.height / 2); await p.waitForTimeout(100);
    console.log('MOUSE  at 33% :', await T(p, '#f-when'), '|', await T(p, '.about'));
    await p.screenshot({ path: out + '/02_saved_hover.png', clip: { x: 0, y: 0, width: 1280, height: 900 } });
    await p.click('summary >> nth=0'); await p.waitForTimeout(100);
    await (await p.$('.plot details')).screenshot({ path: out + '/03_table.png' });
    await (await p.$('.record')).screenshot({ path: out + '/04_record.png' });
  }));

  // 2. live, answered at once
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, saved); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('LIVE   banner hidden:', await p.$eval('#saved', e => e.hidden), '| asked:', await T(p, '.asked'), '| body class "' + await p.evaluate(() => document.body.className) + '"');
    await p.click('#again'); await p.waitForTimeout(400);
    console.log('       after "Ask again":', await T(p, '#asked'));
  }));

  // 3. live, slow to wake: the waiting words, then the forecast
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, saved, { delay: 4600 }); await p.goto(URL0); await p.waitForTimeout(600);
    console.log('SLOW   at 0.6 s:', await T(p, '#waiting'));
    await p.waitForTimeout(3300);
    console.log('       at 3.9 s:', await T(p, '#waiting'));
    await p.screenshot({ path: out + '/05_waking.png', clip: { x: 0, y: 0, width: 1280, height: 620 } });
    await p.waitForTimeout(1600);
    console.log('       at 5.5 s:', await T(p, '#f-when'), '| waiting hidden', await p.$eval('#waiting', e => e.hidden));
  }));

  // 4. live, no answer: the failure words, then the saved copy by hand, then live again
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, saved, { fail: true }); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('FAIL   :', await T(p, '#waiting'), '| sections shown', await p.$$eval('main > section', s => s.filter(e => getComputedStyle(e).display !== 'none').length));
    await p.screenshot({ path: out + '/06_failed.png', clip: { x: 0, y: 0, width: 1280, height: 620 } });
    await p.click('#show-saved'); await p.waitForTimeout(200);
    console.log('       after "Show a saved copy":', await T(p, '#saved-text'), '|', await T(p, '#f-when'));
    await p.unroute('https://pune-aqi-api.onrender.com/**'); await serve(p, saved, { expose: false });
    await p.click('#go-live'); await p.waitForTimeout(400);
    console.log('       after "Try the live service": banner hidden', await p.$eval('#saved', e => e.hidden), '|', await T(p, '#asked'));
  }).then(e => e.filter(x => !/Failed to load resource/.test(x))));      // the three requests were stopped on purpose

  // 5. the real situation today: the service does not yet allow pages to read it
  errs.push(...await withPage(b, {}, async p => {
    await p.route('https://pune-aqi-api.onrender.com/**', r => r.fulfill({ status: 200, contentType: 'application/json', body: '{}' }));   // no allow header
    await p.goto(URL0); await p.waitForTimeout(600);
    console.log('NO-CORS:', await T(p, '#wait-1'));
  }).then(e => e.filter(x => !/CORS|Access-Control|Failed to load resource/.test(x))));

  // 6. odd data: a gap, a smaller model, dirty air, clean air, late station, stopped job, nothing on file
  const odd = JSON.parse(JSON.stringify(saved));
  odd.forecast.forecasts.splice(8, 3);                                   // three hours missing
  odd.forecast.forecasts[3].tier = 'day';
  odd.forecast.forecasts.slice(12).forEach((f, k) => { f.point = 150 + 12 * k; f.lower = f.point * 0.747; f.upper = f.point * 1.416; });
  odd.forecast.forecasts.slice(0, 3).forEach((f, k) => { f.point = 9 + k; f.lower = f.point * 0.747; f.upper = f.point * 1.416; });
  odd.health.status = 'upstream_lag';
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, odd); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('ODD    pulse:', await T(p, '#pulse'), '| hero:', await T(p, '#f-when'), '|', await T(p, '.about'), '|', await T(p, '#f-range'));
    console.log('       title :', await T(p, '#plot-title'), '| gaps:', await seen(p, '#gaps'));
    console.log('       table :', await p.$$eval('#hours tr', r => r.length), 'rows,', await p.$$eval('#hours tr', r => r.filter(x => x.textContent.includes('no forecast')).length), 'of them "no forecast" | chart label:', await p.$eval('#chart svg', e => e.getAttribute('aria-label')));
    await p.focus('#chart'); await p.keyboard.press('Home');
    console.log('       clean hour:', await T(p, '.about'), '|', await T(p, '#f-range'), '| haze', await p.$eval('#sky', e => e.style.getPropertyValue('--haze')));
    await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight');
    console.log('       day model :', await T(p, '#f-written'));
    await (await p.$('.forecast')).screenshot({ path: out + '/07_odd.png' });
    await p.keyboard.press('End');
    await (await p.$('.forecast')).screenshot({ path: out + '/08_odd_high.png' });
  }));
  const none = JSON.parse(JSON.stringify(saved)); none.forecast.forecasts = []; none.health.status = 'broken';
  errs.push(...await withPage(b, {}, async p => {
    await serve(p, none); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('EMPTY  :', await T(p, '#waiting'), '| pulse:', await T(p, '#pulse'), '| record still shown:', await p.$eval('.record', e => getComputedStyle(e).display));
    await p.screenshot({ path: out + '/09_empty.png', clip: { x: 0, y: 0, width: 1280, height: 700 } });
  }));

  // 6b. one of the three answers does not arrive (28 Nov: Brave stopped /health on its first day)
  for (const [label, opts] of [
    ['a blocker stops /health (today\'s rule)', { block: ['/health'] }],
    ['a blocker stops /status              ', { block: ['/status'] }],
    ['the service has no /status yet (404) ', { gone: ['/status'] }],
    ['a blocker stops /stats               ', { block: ['/stats'] }],
    ['a blocker stops /forecast            ', { block: ['/forecast'] }],
  ]) {
    errs.push(...await withPage(b, {}, async p => {
      asked.length = 0;
      await serve(p, saved, opts); await p.goto(URL0); await p.waitForTimeout(500);
      const failed = await p.$eval('body', e => e.className === 'failed');
      console.log('PART   ' + label + ':', failed ? 'FAILURE SCREEN: ' + await T(p, '#wait-1')
        : 'forecast ' + await T(p, '.about') + ' | status line shown ' + await shown(p, '#pulse') + ' | record shown ' + await shown(p, '#rec-body') +
          ' | record note shown ' + await shown(p, '#rec-missing') + ' | ' + await T(p, '#asked'), '| asked:', asked.join(' '));
      if (label.includes('/stats')) await p.screenshot({ path: out + '/13_no_record.png', fullPage: true });
      if (label.includes('/status   ')) await p.screenshot({ path: out + '/14_no_status.png', fullPage: true });
    }).then(e => e.filter(x => !/Failed to load resource|ERR_BLOCKED_BY_CLIENT|404/.test(x))));
  }

  // 6c. the second station, chosen in the drop-down. Its model has one tier: an hour without all its readings has no forecast.
  const second = async (p, data, opts = {}) => {
    asked.length = 0;
    await serve(p, saved, { other: data, ...opts }); await p.goto(URL0); await p.waitForTimeout(400);
    const first = asked.join(' ');
    asked.length = 0;
    await p.selectOption('#station', '1'); await p.waitForTimeout(500);
    return first;
  };
  const say = async (p, label) => {
    console.log(label + ' title    :', await T(p, '#title'), '| tab:', await p.title(), '| chosen:', await p.$eval('#station', e => e.selectedOptions[0].textContent));
    console.log('       pulse    :', await seen(p, '#pulse'));
    console.log('       card     :', await seen(p, '#reading'), '||', await seen(p, '#waiting .wait'));
    console.log('       plot     :', await seen(p, '#plot-title'), '| gaps:', await seen(p, '#gaps'));
    console.log('       table    :', await p.$$eval('#hours tr', r => r.length), 'rows,', await p.$$eval('#hours tr', r => r.filter(x => x.textContent.includes('no forecast')).length), 'of them "no forecast"');
    console.log('       record   :', await seen(p, '#rec-intro'), '| short:', await seen(p, '#rec-short'));
    console.log('       miss     :', await seen(p, '#miss'), '||', await seen(p, '#rule-miss'));
    console.log('       inside   :', await seen(p, '#inside'), '||', await seen(p, '#rule-inside'));
    console.log('       notes    :', await seen(p, '.record .note[data-station]'), '||', await seen(p, '#avail'));
    console.log('       loses    :', await seen(p, '.limits > p[data-station]'));
    console.log('       own      :', await seen(p, '#own p'));
    console.log('       facts    :', await seen(p, '#facts'));
  };
  errs.push(...await withPage(b, {}, async p => {                                       // every hour ahead, five hours checked
    const first = await second(p, nigdi(saved, { checked: 5 }));
    console.log('NIGDI  asked for Pashan:', first, '| asked for Nigdi:', asked.join(' '));
    await say(p, 'NIGDI ');
    await p.screenshot({ path: out + '/15_nigdi_all_hours.png', fullPage: true });
    asked.length = 0;
    await p.selectOption('#station', '0'); await p.waitForTimeout(500);
    console.log('BACK   asked for Pashan:', asked.join(' '), '| title:', await T(p, '#title'), '| Nigdi\'s parts shown:', await seen(p, '[data-station="' + NIGDI + '"]') || 'none',
      '| Pashan\'s parts shown:', await p.$$eval('[data-station="12238693"]', e => e.filter(x => x.getClientRects().length > 0).length));
  }));
  errs.push(...await withPage(b, {}, async p => {                                       // most hours without a forecast, nothing checked yet
    await second(p, nigdi(saved, { keep: (i, n) => i >= n - 5 }));
    await say(p, 'HOLE  ');
    await p.screenshot({ path: out + '/16_nigdi_hole.png', fullPage: true });
    await p.click('summary >> nth=0'); await p.waitForTimeout(100);
    await (await p.$('.plot details')).screenshot({ path: out + '/17_nigdi_hole_table.png' });
  }));
  errs.push(...await withPage(b, {}, async p => {                                       // nothing ahead: the reason, and the last forecast
    await second(p, nigdi(saved, { keep: () => false }));
    console.log('NONE   card :', await seen(p, '#waiting .wait'), '| plot shown:', await shown(p, '.plot'), '| record:', await seen(p, '#rec-intro'), '| range example: "' + await T(p, '#own-range') + '"');
    await p.screenshot({ path: out + '/18_nigdi_nothing.png', clip: { x: 0, y: 0, width: 1280, height: 760 } });
  }));
  errs.push(...await withPage(b, {}, async p => {                                       // its readings are late
    await second(p, nigdi(saved, { status: 'upstream_lag' }));
    console.log('LATE   pulse:', await seen(p, '#pulse'), '| facts:', await seen(p, '#facts'));
  }));
  errs.push(...await withPage(b, {}, async p => {                                       // an older service: /status answers for Pashan
    await second(p, nigdi(saved, { keep: () => false, about: saved.health.data.sensor_id }));
    console.log('OLDER  pulse:', await seen(p, '#pulse'), '| card:', await seen(p, '#waiting .wait'), '| facts:', await seen(p, '#facts'));
  }));
  errs.push(...await withPage(b, {}, async p => {                                       // no answer for the second station
    await second(p, nigdi(saved), { failOther: true });
    console.log('NO ANS :', await seen(p, '#waiting .wait'), '| status line:', await seen(p, '#pulse') || 'none', '| saved-copy button shown:', await shown(p, '#show-saved'), '| body class "' + await p.evaluate(() => document.body.className) + '"');
  }).then(e => e.filter(x => !/Failed to load resource/.test(x))));
  errs.push(...await withPage(b, {}, async p => {                                       // the service does not serve the second station (yet)
    await second(p, null, { refuseOther: true });
    console.log('REFUSED:', await seen(p, '#waiting .wait'), '| status line:', await seen(p, '#pulse') || 'none', '| title:', await T(p, '#title'),
      '| card shown:', await shown(p, '#reading'), '| saved-copy button shown:', await shown(p, '#show-saved'), '| asked:', asked.join(' '));
    await p.screenshot({ path: out + '/20_nigdi_refused.png', clip: { x: 0, y: 0, width: 1280, height: 760 } });
    await p.selectOption('#station', '0'); await p.waitForTimeout(500);
    console.log('        then back to Pashan, status line:', await seen(p, '#pulse') || 'none', '| card:', (await seen(p, '#reading')).slice(0, 46));
  }).then(e => e.filter(x => !/Failed to load resource|404/.test(x))));
  errs.push(...await withPage(b, {}, async p => {                                       // the wait after a change of station: nothing of the station before
    let wait = 0;
    const lines = async () => '"' + (await seen(p, '#pulse') || 'none') + '" | ' + (await seen(p, '#waiting .wait') || (await seen(p, '#reading')).slice(0, 46)) + ' | body class "' + await p.evaluate(() => document.body.className) + '"';
    await serve(p, saved, { other: nigdi(saved, { status: 'upstream_lag' }), delay: () => wait }); await p.goto(URL0); await p.waitForTimeout(400);
    console.log('SWITCH  Pashan, before       :', await lines());
    wait = 1500;
    await p.selectOption('#station', '1'); await p.waitForTimeout(400);
    console.log('        to Nigdi, waiting    :', await lines());
    await p.waitForTimeout(1700);
    console.log('        Nigdi, answered      :', await lines());
    await p.selectOption('#station', '0'); await p.waitForTimeout(400);
    console.log('        to Pashan, waiting   :', await lines());
    await p.waitForTimeout(1700);
    console.log('        Pashan, answered     :', await lines());
  }));
  errs.push(...await withPage(b, { viewport: { width: 390, height: 844 }, colorScheme: 'dark' }, async p => {
    await second(p, nigdi(saved, { keep: (i, n) => i >= n - 5 }));
    console.log('PHONE  Nigdi, sideways overflow px:', await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth));
    await p.screenshot({ path: out + '/19_nigdi_phone_dark.png', fullPage: true });
  }));

  // 7. dark, and a phone
  errs.push(...await withPage(b, { colorScheme: 'dark' }, async p => {
    await serve(p, saved); await p.goto(URL0); await p.waitForTimeout(500);
    await p.screenshot({ path: out + '/10_dark_desktop.png', fullPage: true });
  }));
  errs.push(...await withPage(b, { viewport: { width: 390, height: 844 } }, async p => {
    await serve(p, saved); await p.goto(URL0); await p.waitForTimeout(500);
    console.log('PHONE  sideways overflow px:', await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth));
    await p.screenshot({ path: out + '/11_phone.png', fullPage: true });
    await p.touchscreen?.tap(200, 600).catch(() => {});
  }));
  errs.push(...await withPage(b, { viewport: { width: 390, height: 844 }, colorScheme: 'dark' }, async p => {
    await p.goto(URL0 + '?saved'); await p.waitForTimeout(400);
    await p.screenshot({ path: out + '/12_phone_dark_saved.png', clip: { x: 0, y: 0, width: 390, height: 844 } });
  }));

  console.log('errors:', errs.length ? errs : 'none');
  await b.close();
})();
