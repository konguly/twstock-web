// 公開資訊觀測站：財務比率（fa.json）、營益分析（op.json）、12 月累計月營收（rev.json）
// 用法：在瀏覽器開 https://mopsov.twse.com.tw/mops/web/t51sb02 ，貼上執行，看 window.MLOG。約 5~10 分鐘。
(async () => {
  const FROM = 89;                                  // 民國年（89 = 2000，最早有資料的一年）
  const TO = new Date().getFullYear() - 1912;       // 最近一個完整會計年度（民國）
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const rowsOf = (html, minLen) => [...new DOMParser().parseFromString(html, 'text/html').querySelectorAll('tr')]
    .map(tr => [...tr.querySelectorAll('td')].map(td => td.textContent.trim()))
    .filter(r => r.length >= minLen && /^\d{4}$/.test(r[0]));
  const fa = {}, op = {}, rev = {}; window.MLOG = [];
  for (let y = FROM; y <= TO; y++) for (const m of ['sii', 'otc']) {
    // 財務比率分析（年報）
    let fd = new URLSearchParams({encodeURIComponent: 1, run: 'Y', step: 1, TYPEK: m, year: String(y), isnew: 'false', firstin: 1, off: 1, ifrs: 'N'});
    fa[`${y}_${m}`] = rowsOf(await (await fetch('/mops/web/ajax_t51sb02', {method: 'POST', body: fd})).text(), 20);
    await sleep(1500);
    // 營益分析（第四季＝全年，民國 102 年 IFRS 起）
    if (y >= 102) {
      fd = new URLSearchParams({encodeURIComponent: 1, step: 1, firstin: 1, off: 1, isQuery: 'Y', TYPEK: m, year: String(y), season: '04'});
      op[`${y}_${m}`] = rowsOf(await (await fetch('/mops/web/ajax_t163sb06', {method: 'POST', body: fd})).text(), 5);
      await sleep(1500);
    }
    // 12 月月營收（本年累計、去年累計）：只在 2014 年以前需要（之後用營益分析）
    if (y >= 93 && y <= 103) {
      const b = await (await fetch(`/nas/t21/${m}/t21sc03_${y}_12.html`)).arrayBuffer();
      rev[`${y}_${m}`] = rowsOf(new TextDecoder('big5').decode(b), 10).map(r => [r[0], r[1], r[7], r[8]]);
      await sleep(800);
    }
    MLOG.push(`${y}_${m} fa ${fa[`${y}_${m}`].length}`);
  }
  const save = (o, n) => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(o)], {type: 'application/json'})); a.download = n; document.body.appendChild(a); a.click(); };
  save(fa, 'fa.json'); save(op, 'op.json'); save(rev, 'rev.json'); MLOG.push('saved');
})();
