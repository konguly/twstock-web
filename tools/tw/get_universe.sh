#!/bin/sh
# 公司清單（含產業別，用來排除金融股）：存股雷達每日更新存在 data 分支
git clone -q --depth 1 -b data https://github.com/konguly/twstock-web /tmp/twdata && cp /tmp/twdata/universe.json raw/universe.json && echo ok
