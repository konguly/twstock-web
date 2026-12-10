# 每年 4 月底換股前，只要改這裡
YEAR = 2026            # 這次換股的年份（以 YEAR-04-30 股價、YEAR-1 會計年度財報選股）
END = (2026, 10)       # 回測最後一年的結束月份（抓到的最新月份）
FIRST = 2015           # 回測起始年（SEC 資料約 2014 年後才完整）
RAW = 'raw'            # 下載的大檔（不放進 GitHub）
DATA = 'data'          # 人工整理的小檔（放進 GitHub）
OUT = 'out'            # 產出的網站資料
SCREEN_DATE = f'{YEAR}-04-30'
