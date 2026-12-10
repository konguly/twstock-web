// 抓月股價（含還原股價、配息、分割）→ 下載 px.json，放進 tools/us/raw/
// 用法：在 https://query1.finance.yahoo.com/v8/finance/chart/SPY 頁面先設定
//       window.TICKERS = [...]（raw/pairs.json 的代號 + data/newl.json 的代號），再貼上執行。看 window.PXLOG。
(async () => {
  const FIRST = 2015;                       // 跟 config.py 一樣
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const p1 = Math.floor(Date.UTC(FIRST - 2, 0, 1) / 1000);
  const list = [...new Set([...TICKERS, 'SPY', 'RSP'])];
  const out = {}; window.PXLOG = [];
  for (let i = 0; i < list.length; i++) {
    const t = list[i];
    try {
      const j = await (await fetch(`/v8/finance/chart/${encodeURIComponent(t.replace('.', '-'))}?interval=1mo&period1=${p1}&period2=9999999999&events=div,split`)).json();
      const r = j.chart.result && j.chart.result[0];
      if (r) out[t] = { ts: r.timestamp, c: r.indicators.quote[0].close, a: (r.indicators.adjclose || [{}])[0].adjclose, ev: r.events || {} };
    } catch (e) {}
    if (i % 200 === 0) PXLOG.push(i);
    await sleep(250);
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], {type: 'application/json'})); a.download = 'px.json'; document.body.appendChild(a); a.click();
  PXLOG.push('saved ' + Object.keys(out).length);
})();
