// 櫃買中心：每年 4 月底收盤價與發行股數、除權息、減資 → tpex.json（資料從 2008 年起）
// 用法：在瀏覽器開 https://www.tpex.org.tw/zh-tw/mainboard/trading/info/pricing.html ，貼上執行，看 window.OLOG。
(async () => {
  const FIRST = 2008, NOW = new Date();
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const num = s => parseFloat(String(s).replace(/,/g, ''));
  const out = {px: {}, sh: {}, ex: [], red: []}; window.OLOG = [];
  async function quotes(d) {   // d: Date
    const q = `${d.getFullYear()}/${String(d.getMonth() + 1).padStart(2, '0')}/${String(d.getDate()).padStart(2, '0')}`;
    const j = await (await fetch('/www/zh-tw/afterTrading/otc?date=' + encodeURIComponent(q) + '&type=EW&response=json')).json(); await sleep(1500);
    const t = j.tables[0]; if (!t.data || !t.data.length) return null;
    const px = {}, sh = {};
    t.data.forEach(x => { const p = num(x[2]); if (p) px[x[0]] = p; const v = num(x[x.length >= 17 ? 14 : 12]); if (v) sh[x[0]] = v; });
    return {px, sh};
  }
  const key = d => `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
  for (let Y = FIRST; Y <= NOW.getFullYear(); Y++) for (let dd = 30; dd >= 24; dd--) {
    const d = new Date(Y, 3, dd); if (d > NOW) continue;
    const r = await quotes(d); if (r) { out.px[key(d)] = r.px; out.sh[key(d)] = r.sh; OLOG.push(key(d)); break; }
  }
  for (let k = 1; k <= 7; k++) { const d = new Date(NOW - k * 864e5); const r = await quotes(d); if (r) { out.px[key(d)] = r.px; out.sh[key(d)] = r.sh; OLOG.push('latest ' + key(d)); break; } }
  for (let Y = FIRST - 1; Y <= NOW.getFullYear(); Y++) {
    const q = `startDate=${Y}%2F05%2F01&endDate=${Y + 1}%2F04%2F30&response=json`;
    const j = await (await fetch('/www/zh-tw/bulletin/exDailyQ?' + q)).json(); await sleep(1500);
    (j.tables[0].data || []).forEach(r => out.ex.push([r[0], r[1], r[2], r[3], r[4], num(r[7]) || 0]));
    const k = await (await fetch('/www/zh-tw/bulletin/revivt?' + q)).json(); await sleep(1500);
    out.red.push(...(k.tables[0].data || []).map(r => r.slice(0, 10)));
    OLOG.push('ex' + Y);
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], {type: 'application/json'})); a.download = 'tpex.json'; document.body.appendChild(a); a.click();
  OLOG.push('saved');
})();
