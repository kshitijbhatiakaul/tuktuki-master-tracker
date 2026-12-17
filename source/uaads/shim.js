// Stand-in for the Claude dashboard runtime on GitHub Pages: serves the page's datasets from data.json and
// filters them by the page's date pickers in the browser. Snapchat spend has no source here.
window.dash = (function () {
  const DEFAULTS = { ua_view: 'total', ad_group: 'day', ad_off: [] };
  let params = Object.assign({}, DEFAULTS);
  let DATA = null, failed = null;
  const loaders = {}, calcs = {}, draws = new Map(), onDataFns = [];
  let cache = {};
  const objs = (t) => t.rows.map((r) => Object.fromEntries(t.cols.map((c, i) => [c, r[i]])));
  let dayNet = [], ads = [];
  const inRange = (d, f, t) => d >= f && d <= t;
  const sumKeys = ['installs', 'cost', 'purchases', 'amount', 'v1', 'v3', 'v4', 'v5', 'v6', 'v7', 'v8', 'v10'];
  const addDays = (s, n) => { const d = new Date(s + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  // each dataset as the Claude dashboard's loaders hand it to the page
  const SOURCES = {
    ua_today: () => dayNet.filter((r) => r.day === params.today),
    ua_range: () => {
      const g = {};
      for (const r of dayNet) {
        if (!inRange(r.day, params.ua_from, params.ua_to)) continue;
        const k = r.day.slice(0, 7) + '|' + r.network;
        const o = g[k] || (g[k] = Object.assign({ month: r.day.slice(0, 7), network: r.network, _d1: 0, _d7: 0 }, Object.fromEntries(sumKeys.map((s) => [s, 0]))));
        for (const s of sumKeys) o[s] += Number(r[s]) || 0;
        o._d1 += (Number(r.d1) || 0) * (Number(r.installs) || 0);
        o._d7 += (Number(r.d7) || 0) * (Number(r.installs) || 0);
      }
      return Object.values(g).map((o) => { o.d1 = o.installs ? o._d1 / o.installs : 0; o.d7 = o.installs ? o._d7 / o.installs : 0; delete o._d1; delete o._d7; return o; });
    },
    ads_daily: () => ads.filter((r) => inRange(r.day, params.ad_from, params.ad_to)),
    rzp_adjust: () => {
      const g = {};
      const f = addDays(params.today, -15), t = addDays(params.today, -1);
      for (const r of dayNet) if (inRange(r.day, f, t)) g[r.day] = (g[r.day] || 0) + (Number(r.amount) || 0);
      return Object.entries(g).map(([day, amount]) => ({ day, amount }));
    },
    rzp_mail: () => { if (!DATA.rzp || !DATA.rzp.length) throw new Error('Razorpay emails not connected yet'); return DATA.rzp; },
    partner_rates: () => DATA.rates,
    sc_spend: () => { if (!DATA.sc || !DATA.sc.length) throw new Error('ShareChat spend not saved yet'); return DATA.sc; },
    snap_ua: () => { if (!DATA.snap) throw new Error('Snapchat not connected'); return DATA.snap.filter((r) => inRange(r[0], params.ua_from, params.ua_to)).map((r) => ({ day: r[0], spend: r[1] })); },
    snap_ads: () => { if (!DATA.snap) throw new Error('Snapchat not connected'); return DATA.snap.filter((r) => inRange(r[0], params.ad_from, params.ad_to)).map((r) => ({ day: r[0], spend: r[1] })); }
  };
  const api = {
    colors: ['#2f6fd1', '#d9822b', '#1f9d8a', '#b8478f', '#7a5cc4', '#6b8e23'],
    loader(id, o) { loaders[id] = o; },
    calc(id, o) { calcs[id] = o; },
    data(id) {
      if (cache[id]) return cache[id];
      if (failed) return { status: 'error', data: [], message: failed };
      if (!DATA) return { status: 'loading', data: [], refreshing: false, meta: {} };
      let res;
      if (calcs[id]) {
        const c = calcs[id];
        const ins = (c.inputs || []).map((i) => { const d = api.data(i); return d.status === 'ok' ? d.data : []; });
        try { res = { status: 'ok', data: c.fn(...ins), refreshing: false, meta: {} }; }
        catch (e) { console.error(id, e); res = { status: 'error', data: null, message: String(e) }; }
      } else if (SOURCES[id]) {
        try { const rows = SOURCES[id](); res = { status: 'ok', data: rows, columns: rows[0] ? Object.keys(rows[0]) : [], refreshing: false, meta: {} }; }
        catch (e) { res = { status: 'error', data: [], message: String(e.message || e), refreshing: false, meta: {} }; }
      } else res = { status: 'missing', data: [], message: 'Not on the GitHub copy', refreshing: false, meta: {} };
      cache[id] = res;
      return res;
    },
    onData(fn) { onDataFns.push(fn); if (DATA) try { fn(); } catch (e) { console.error(e); } },
    draw(name, fn) { draws.set(name, fn); },
    params() { return Object.assign({}, params); },
    setParams(o) { Object.assign(params, o); cache = {}; render(); },
    resetParams() { params = Object.assign({}, DEFAULTS); cache = {}; render(); },
    refresh() {}, setLink(name) { try { history.replaceState(null, '', '#' + name); } catch (e) {} }
  };
  let ready = false;
  function render() {
    if (!ready) return;
    onDataFns.forEach((fn) => { try { fn(); } catch (e) { console.error(e); } });
    draws.forEach((fn, name) => document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => { try { fn(el); } catch (e) { console.error(name, e); } }));
  }
  const domReady = new Promise((r) => document.addEventListener('DOMContentLoaded', r));
  const got = fetch('data.json', { cache: 'no-store' }).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then((d) => { DATA = d; dayNet = objs(d.day_network); ads = objs(d.ads); })
    .catch((e) => { failed = 'Could not load the data: ' + e.message; });
  Promise.all([domReady, got]).then(() => {
    ready = true; cache = {};
    const u = document.getElementById('gh-updated');
    if (u && DATA) u.textContent = new Date(DATA.updated).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' }) + ' IST';
    const lo = DATA && dayNet.length ? dayNet[0].day : null;
    if (lo) document.querySelectorAll('#ua-from,#ua-to').forEach((el) => { el.min = lo; });
    if (DATA && ads.length) document.querySelectorAll('#ad-from,#ad-to').forEach((el) => { el.min = ads[0].day; });
    render();
  });
  // reload the data every 15 minutes while the page stays open
  setInterval(() => fetch('data.json', { cache: 'no-store' }).then((r) => r.json()).then((d) => { DATA = d; dayNet = objs(d.day_network); ads = objs(d.ads); cache = {}; const u = document.getElementById('gh-updated'); if (u) u.textContent = new Date(d.updated).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' }) + ' IST'; render(); }).catch(() => {}), 15 * 60 * 1000);
  let lastW = 0, t;
  addEventListener('resize', () => { if (innerWidth === lastW) return; lastW = innerWidth; clearTimeout(t); t = setTimeout(render, 150); });
  return api;
})();
