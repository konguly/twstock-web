// 證交所：每年 4 月底收盤價、除權息、減資、面額變更、分割 → twse.json
// 用法：在瀏覽器開 https://www.twse.com.tw/zh/ ，貼上執行，看 window.TLOG。約 10 分鐘（每次查詢間隔 3 秒，避免被擋）。
(async () => {
  const FIRST = 2005, NOW = new Date();
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const num = s => parseFloat(String(s).replace(/,/g, ''));
  const ymd = d => d.toISOString().slice(0, 10).replace(/-/g, '');
  const out = {px: {}, ex: [], red: [], chg: [], split: []}; window.TLOG = [];
  async function closes(ds) {
    const j = await (await fetch(`/exchangeReport/MI_INDEX?response=json&date=${ds}&type=ALLBUT0999`)).json(); await sleep(3000);
    const t = (j.tables || []).find(t => t.title && t.title.includes('每日收盤行情'));
    if (!t || !t.data || !t.data.length) return null;
    const o = {}; t.data.forEach(x => { const p = num(x[8]); if (p) o[x[0]] = p; }); return o;
  }
  // 每年 4 月最後一個交易日
  for (let Y = FIRST; Y <= NOW.getFullYear(); Y++) for (let d = 30; d >= 24; d--) {
    const ds = `${Y}04${d}`; if (new Date(Y, 3, d) > NOW) continue;
    const o = await closes(ds); if (o) { out.px[ds] = o; TLOG.push(ds + ':' + Object.keys(o).length); break; }
  }
  // 最近一個交易日（今年持有中的報酬）
  for (let k = 1; k <= 7; k++) { const d = new Date(NOW - k * 864e5); const o = await closes(ymd(d)); if (o) { out.px[ymd(d)] = o; TLOG.push('latest ' + ymd(d)); break; } }
  // 除權息：民國 103/05 以前的資料欄位不固定，配發金額用「除權息前收盤價 − 參考價」
  for (let Y = FIRST - 1; Y <= NOW.getFullYear(); Y++) {
    const s = `${Y}0501`, e = `${Y + 1}0430`;
    const j = await (await fetch(`/rwd/zh/exRight/TWT49U?startDate=${s}&endDate=${e}&response=json`)).json(); await sleep(3000);
    (j.data || []).forEach(r => { const old = Y < 2014; const v = old ? Math.round((num(r[3]) - num(r[4])) * 1e6) / 1e6 : (num(r[7]) || 0);
      out.ex.push([r[0], r[1], r[2], r[3], r[4], v]); });
    TLOG.push('ex' + Y + ':' + (j.data || []).length);
    if (Y >= 2011) {   // 減資資料從 2011 年起
      const k = await (await fetch(`/rwd/zh/reducation/TWTAUU?startDate=${Y === 2011 ? '20110101' : s}&endDate=${e}&response=json`)).json(); await sleep(3000);
      out.red.push(...(k.data || []));
    }
    const c = await (await fetch(`/rwd/zh/change/TWTB8U?startDate=${s}&endDate=${e}&response=json`)).json(); await sleep(3000);
    out.chg.push(...(c.data || []));
    const sp = await (await fetch(`/rwd/zh/split/TWTCAU?startDate=${s}&endDate=${e}&response=json`)).json(); await sleep(3000);
    (sp.data || []).forEach(r => out.split.push([r[0], r[1], r[2], r[4], r[5]]));   // 欄位：日期、代號、名稱、(分割/反分割)、前收盤、參考價
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], {type: 'application/json'})); a.download = 'twse.json'; document.body.appendChild(a); a.click();
  TLOG.push('saved');
})();
