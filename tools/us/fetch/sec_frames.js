// 抓 SEC XBRL frames（財報）→ 下載 sec_frames.json 與 sec_gp.json 到「下載」資料夾，再放進 tools/us/raw/
// 用法：在瀏覽器開 https://data.sec.gov/api/xbrl/frames/us-gaap/Assets/USD/CY2020Q4I.json
//       把整段貼進 console（或用 Claude 的 javascript_tool）執行。約 10 分鐘，可看 window.SECLOG 進度。
(async () => {
  const YEAR = 2026;                       // 跟 config.py 的 YEAR 一樣
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  window.SECLOG = [];
  async function frame(tax, c, unit, per) {
    for (let k = 0; k < 3; k++) {
      const r = await fetch(`/api/xbrl/frames/${tax}/${c}/${unit}/${per}.json`);
      if (r.status === 404) return null;
      if (r.ok) {
        const j = await r.json(), m = {};
        for (const x of j.data) m[x.cik] = x.start ? [x.val, x.end, x.start] : [x.val, x.end];
        return m;
      }
      await sleep(2000);
    }
    return null;
  }
  const out = {}, gp = {};
  // 年度（duration）項目
  const DUR = [['NetIncomeLoss','USD'],['ProfitLoss','USD'],['Revenues','USD'],
    ['RevenueFromContractWithCustomerExcludingAssessedTax','USD'],['SalesRevenueNet','USD'],
    ['NetCashProvidedByUsedInOperatingActivities','USD'],['PaymentsToAcquirePropertyPlantAndEquipment','USD'],
    ['PaymentsOfDividends','USD'],['PaymentsOfDividendsCommonStock','USD'],['PaymentsForRepurchaseOfCommonStock','USD'],
    ['CommonStockDividendsPerShareDeclared','USD-per-shares'],['CommonStockDividendsPerShareCashPaid','USD-per-shares']];
  for (let y = 2009; y < YEAR; y++) for (const [c, u] of DUR) {
    const m = await frame('us-gaap', c, u, 'CY' + y); if (m) out[`${c}|CY${y}`] = m; await sleep(150);
  }
  SECLOG.push('duration done');
  // 時點（instant）項目：每季
  const INST = [['us-gaap','StockholdersEquity','USD'],['us-gaap','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest','USD'],
    ['us-gaap','Liabilities','USD'],['us-gaap','Assets','USD'],['dei','EntityPublicFloat','USD'],['dei','EntityCommonStockSharesOutstanding','shares']];
  for (let y = 2009; y <= YEAR; y++) for (let q = 1; q <= 4; q++) for (const [t, c, u] of INST) {
    const m = await frame(t, c, u, `CY${y}Q${q}I`); if (m) out[`${c}|CY${y}Q${q}I`] = m; await sleep(150);
  }
  SECLOG.push('instant done');
  // 成長力道：毛利、成本、營業利益（近 8 年）
  for (let y = YEAR - 8; y < YEAR; y++) for (const c of ['GrossProfit','CostOfRevenue','CostOfGoodsAndServicesSold','OperatingIncomeLoss','OperatingExpenses','CostsAndExpenses']) {
    const m = await frame('us-gaap', c, 'USD', 'CY' + y); if (m) gp[`${c}|CY${y}`] = m; await sleep(150);
  }
  const save = (obj, name) => { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(obj)], {type: 'application/json'})); a.download = name; document.body.appendChild(a); a.click(); };
  save(out, 'sec_frames.json'); save(gp, 'sec_gp.json');
  SECLOG.push('saved ' + Object.keys(out).length + ' / ' + Object.keys(gp).length);
})();
