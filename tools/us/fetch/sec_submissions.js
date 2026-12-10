// 抓每家公司的產業代碼（SIC）→ 下載 sic.json，放進 tools/us/raw/
// 用法：在 https://data.sec.gov/ 任一頁先設定 window.CIKS = [...]（raw/univ.json 所有 CIK + data/newl.json 的 cik），
//       再貼上執行。約 3,000 家、5~8 分鐘，看 window.SICLOG。
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const out = {}; window.SICLOG = [];
  for (let i = 0; i < CIKS.length; i++) {
    const cik = String(CIKS[i]);
    try {
      const r = await fetch(`/submissions/CIK${cik.padStart(10, '0')}.json`);
      if (r.ok) { const j = await r.json(); out[cik] = [j.sic, j.sicDescription, j.tickers, j.exchanges, j.stateOfIncorporation, (j.addresses && j.addresses.business || {}).stateOrCountry]; }
    } catch (e) {}
    if (i % 200 === 0) SICLOG.push(i);
    await sleep(120);
  }
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(out)], {type: 'application/json'})); a.download = 'sic.json'; document.body.appendChild(a); a.click();
  SICLOG.push('saved ' + Object.keys(out).length);
})();
