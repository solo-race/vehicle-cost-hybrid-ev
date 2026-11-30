# 混动与纯电长期用车成本

比较非插电混动（HEV）与纯电（BEV）的购车及长期使用成本。v1.0 基准：混动 17.5 万元、4.5 L/100 km、整备质量为纯电的 70%；纯电 25 万元、20 kWh/100 km（车端）、充电效率 90%。人民币计价。

- [完整分析报告](vehicle-cost-report.md)：假设、成本拆分、曲线、临界点、敏感性与来源。
- [成本曲线](vehicle-cost-curves.png)；[机器可读结果](vehicle-cost-data.json)。
- [变更记录](CHANGELOG.md)；[维护与后续变更说明](AGENTS.md)。

## 复算

Python 3.9+；数值计算和报告生成使用标准库。绘图使用 NumPy 和 Matplotlib，并建议系统安装 Noto Sans CJK SC（中文字体）。Windows 若缺少时区数据库，安装 `tzdata`。

在仓库根目录运行：

```sh
python -m pip install -r requirements.txt
python vehicle_cost_model.py
python plot_vehicle_costs.py
python build_vehicle_report.py
```

三个脚本分别覆盖生成同目录下的 JSON、PNG、Markdown。报告生成时间随运行变化，图像可能因字体和 Matplotlib 版本不同而有像素差异。

## 基准验收

10 年、8 元/L 汽油、0.6 元/kWh 结算电价：年均 2 万 km 时两车总支出约为 31.98 万元（HEV）与 35.25 万元（BEV）；相等年里程约 3.26 万 km。1.2 元/kWh 时理论交点约 6.70 万 km/年；1.8 元/kWh 时基准模型无交点。基准不扣残值、不预设大修；超过累计 40 万 km 的结果标记为数学外推。

费用为情景预算，不代表具体车型报价或未来能源价格预测。原始基准和假设见报告。
