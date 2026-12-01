# 混动与纯电长期用车成本

在本机比较非插电混动（HEV）与纯电（BEV）的购车和长期使用成本，人民币计价。默认值是预算情景，不是车型报价。

## 直接打开 10 年敏感性分析

用浏览器打开 [离线 HTML](reports/vehicle-cost-sensitivity.html)。单独复制 HTML 也能使用，无需服务器或联网；[情景 JSON](reports/vehicle-cost-sensitivity-data.json) 另附全量扫描结果。切换油价与残值预设，或直接编辑油价、购车价差、两车残值、实际油耗与电耗、充电价格及效率。点击优势地图，或输入年里程与家充占比，即可查看两车成本、等成本里程和低于 4 万 km/年的翻转区间。

家充占比按**充电账单电量**加权，电价含服务费。各扫描档位是预算假设，不是市场实测；编辑页面不会改写默认值或全量扫描数据。地图显示 0–8 万 km/年；等成本点另外搜索至 200 万 km/年，并区分图内、图外和搜索范围内无交点。10 年累计超过 40 万 km 的结果标为外推。

在仓库根目录复算（仅用 Python 标准库）：

```sh
python -m scripts.check_sensitivity          # 独立算式复核 3 组原基准
python -m scripts.export_sensitivity         # 生成 reports/ 下的 HTML 和情景 JSON
python -m unittest discover -s tests -v      # 交叉核对 1,620 组扫描并跑原模型回归
```

可选：在支持 Playwright 浏览器的环境中复跑 `file://` 交互测试。Playwright 只用于测试，不是网页依赖：

```sh
test_tools=$(mktemp -d)
npm install --prefix "$test_tools" playwright@1.56.1
export PLAYWRIGHT_BROWSERS_PATH="$test_tools/browsers"
"$test_tools/node_modules/.bin/playwright" install chromium
NODE_PATH="$test_tools/node_modules" node tests/check_sensitivity_browser.cjs
```

如已安装兼容的 Chromium，可设 `CHROMIUM_EXECUTABLE_PATH` 指向它，跳过浏览器下载。

## 打开原有本机交互页面

在仓库根目录运行（Python 3.9+，无需安装依赖）：

```sh
python -m vehicle_cost.server
```

浏览器打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)。服务只监听本机，页面和计算均不需要联网。若端口被占用，可运行 `python -m vehicle_cost.server --port 8001` 并打开相应端口；用 Ctrl+C 停止服务。

两种车辆的购车价可分别调整，也可以修改持有年限、年里程、油电价格，以及保险、保养、轮胎、残值等成本参数。页面会比较总成本和费用明细，并绘制成本曲线、列出两车等成本的年里程。恢复默认值可回到初始情景；在网页上的修改不会覆盖默认配置。

电耗默认按车端电量输入（kWh/100 km），结算电价按含服务费的元/kWh 输入。如果输入的是充电账单上的结算电耗，则将充电效率设为 1。累计超过 40 万 km 的结果为数学外推，并非车辆寿命上限。

## 目录与复算

- [`vehicle_cost/`](vehicle_cost/)：成本模型、[默认情景与参数](vehicle_cost/defaults.json)、本机服务和网页资源。
- [`scripts/`](scripts/)：从同一模型导出报告。[默认报告](reports/vehicle-cost-report.md)、[JSON](reports/vehicle-cost-data.json) 和 [SVG 曲线](reports/vehicle-cost-curves.svg) 位于 `reports/`。
- [`reports/v1.0/`](reports/v1.0/)：原始版本快照，[历史报告及来源](reports/v1.0/vehicle-cost-report.md) 原样保留。
- [维护与验收](AGENTS.md)；[变更记录](CHANGELOG.md)。

运行回归与本机 HTTP 测试：`python -m unittest discover -s tests`。

重新生成默认快照：

```sh
python -m scripts.export_reports
```

导出自定义情景时，将覆盖值存入 `my-scenario.json`（未列出的字段沿用默认值）：

```json
{
  "scenario": {"km_per_year": 25000, "years": 12},
  "parameters": {"purchase_h": 180000, "purchase_e": 210000}
}
```

```sh
python -m scripts.export_reports --config my-scenario.json --output my-report
```

**基准参照：**持有 10 年、年行驶 2 万 km，汽油 8 元/L、结算电价 0.6 元/kWh 时，混动约 31.98 万元，纯电约 35.25 万元，等成本年里程约 3.26 万 km。默认未扣残值、未预设额外大修。
