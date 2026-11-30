"use strict";

const byId = (id) => document.getElementById(id);
const inputs = new Map();
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const currency = new Intl.NumberFormat("zh-CN", { style: "currency", currency: "CNY", maximumFractionDigits: 2 });
const tableAmount = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const displayNumber = (value) => number.format(value === 0 ? 0 : value);
const positive = new Set(["years", "charging_efficiency", "oil_service_km", "other_service_km",
  "tire_life_km_h", "tire_life_km_e", "tire_life_years"]);

const purchaseFields = [
  ["purchase_h", "混动 HEV", "元", "hev-label"],
  ["purchase_e", "纯电 BEV", "元", "bev-label"],
];
const scenarioFields = [
  ["km_per_year", "年行驶里程", "km"],
  ["years", "持有年限", "年"],
  ["electricity", "结算电价（含服务费）", "元/kWh"],
  ["gasoline", "油价", "元/L"],
];
const advancedGroups = [
  ["能耗与充电", [
    ["fuel_l_per_100km", "混动油耗", "L/100 km"],
    ["energy_kwh_per_100km", "纯电车端电耗", "kWh/100 km"],
    ["charging_efficiency", "充电效率", "0–1"],
    ["charger_extra", "新增充电设施费用", "元"],
  ], "若电耗已按结算电量计，充电效率填 1，避免重复计入损耗。"],
  ["保险与税费", [
    ["insurance_h", "混动保险", "元/年"], ["insurance_e", "纯电保险", "元/年"],
    ["annual_tax_h", "混动车船税", "元/年"], ["annual_tax_e", "纯电车船税", "元/年"],
  ]],
  ["保养", [
    ["oil_service_cost", "混动机油机滤单次费用", "元"],
    ["oil_service_km", "机油机滤里程间隔", "km"],
    ["other_service_cost", "其他常规保养单次费用", "元"],
    ["other_service_km", "常规保养里程间隔", "km"],
    ["engine_other_per_km", "发动机低频保养", "元/km"],
    ["other_common_per_year", "其他共同年费（各车）", "元/年"],
  ]],
  ["轮胎与悬挂", [
    ["tire_set_h", "混动每套轮胎费用", "元"], ["tire_set_e", "纯电每套轮胎费用", "元"],
    ["tire_life_km_h", "混动轮胎里程预算", "km"], ["tire_life_km_e", "纯电轮胎里程预算", "km"],
    ["tire_life_years", "轮胎更换年限预算（两车）", "年"],
    ["suspension_h_per_km", "混动悬挂维修准备金", "元/km"],
    ["suspension_e_per_km", "纯电悬挂维修准备金", "元/km"],
  ]],
  ["额外大修与残值", [
    ["repair_extra_h", "混动额外大修", "元"], ["repair_extra_e", "纯电额外大修", "元"],
    ["resale_h", "混动期末残值", "元"], ["resale_e", "纯电期末残值", "元"],
  ], "大修和残值填持有期总额，残值会从成本中扣除。"],
];

function element(tag, label, style) {
  const node = document.createElement(tag);
  if (label) node.textContent = label;
  if (style) node.className = style;
  return node;
}

function validateInput(input) {
  const mustBePositive = positive.has(input.name) && input.valueAsNumber === 0;
  input.setCustomValidity(mustBePositive ? "请输入大于 0 的数值。" : "");
}

function addFields(parent, fields, defaults) {
  fields.forEach(([key, title, unit, style]) => {
    const group = key in defaults.scenario ? "scenario" : "parameters";
    const label = element("label", null, "field");
    const wrapper = element("span", null, "input-wrap");
    const input = element("input");
    input.type = "number";
    input.id = key;
    input.name = key;
    input.min = "0";
    input.step = "any";
    input.required = true;
    if (key === "charging_efficiency") input.max = "1";
    input.value = defaults[group][key];
    const unitLabel = element("span", unit, "unit");
    unitLabel.id = key + "-unit";
    input.setAttribute("aria-describedby", unitLabel.id);
    wrapper.append(input, unitLabel);
    const titleLabel = element("span", title, style);
    titleLabel.id = key + "-label";
    input.setAttribute("aria-labelledby", titleLabel.id);
    label.append(titleLabel, wrapper);
    parent.append(label);
    inputs.set(key, { input, group });
  });
}

function buildForm(defaults) {
  addFields(byId("purchase-fields"), purchaseFields, defaults);
  addFields(byId("scenario-fields"), scenarioFields, defaults);
  for (const [heading, fields, note] of advancedGroups) {
    const section = element("section", null, "input-group");
    const grid = element("div", null, "field-grid");
    section.append(element("h3", heading), grid);
    addFields(grid, fields, defaults);
    if (note) section.append(element("p", note, "footnote"));
    byId("advanced-fields").append(section);
  }
  byId("input-fields").disabled = false;
  byId("reset").disabled = false;
}

function formValues() {
  const values = { scenario: {}, parameters: {} };
  for (const [key, { input, group }] of inputs) values[group][key] = input.valueAsNumber;
  return values;
}

function feedback(message, error = false) {
  const output = byId("feedback");
  output.textContent = message;
  output.classList.toggle("error", error);
}

function renderResults(data) {
  const { totals, difference, scenario, cumulative_km, extrapolation_km, break_even, search_limit } = data;
  byId("total-hev").textContent = currency.format(totals.hev);
  byId("total-bev").textContent = currency.format(totals.bev);
  byId("total-gap").textContent = currency.format(Math.abs(difference));
  byId("gap-detail").textContent = difference === 0 ? "两车成本相同" :
    Math.abs(difference) < 0.005 ? "两车成本差不到 0.01 元" : difference > 0 ? "混动更省" : "纯电更省";
  byId("scenario-summary").textContent = `${displayNumber(scenario.years)} 年 · ${displayNumber(scenario.km_per_year)} km/年 · 累计 ${displayNumber(cumulative_km)} km`;

  byId("break-even").textContent = break_even.length ?
    "同成本年里程：" + break_even.map(({ start, end }) => {
      const distance = start === end ? displayNumber(start) : `${displayNumber(start)}–${displayNumber(end)}`;
      const note = start > data.chart.limit ? "（图外）" : end > data.chart.limit ? "（部分图外）" : "";
      return `${distance} km/年${note}`;
    }).join("；") :
    `同成本年里程：在 0–${displayNumber(search_limit)} km/年内未找到。`;
  byId("extrapolation").textContent =
    (cumulative_km > extrapolation_km ? "当前情景已进入外推区间。" : "") +
    `累计超过 ${displayNumber(extrapolation_km)} km 为外推（并非车辆寿命上限）。`;

  byId("breakdown").replaceChildren(...data.breakdown.map(({ item, hev, bev }) => {
    const row = element("tr");
    const heading = element("th", item);
    heading.scope = "row";
    row.append(heading, element("td", tableAmount.format(hev || 0)), element("td", tableAmount.format(bev || 0)));
    return row;
  }));
  byId("sum-hev").textContent = tableAmount.format(totals.hev);
  byId("sum-bev").textContent = tableAmount.format(totals.bev);
  renderChart(data);
}

function renderChart({ chart, scenario, totals, break_even }) {
  const { limit, points, extrapolation_start: cutoff } = chart;
  const plot = byId("chart-content");
  plot.replaceChildren();
  const left = 80, right = 635, top = 22, bottom = 266;
  const costs = points.flatMap(({ hev, bev }) => [hev, bev]);
  const max = Math.max(...costs);
  const min = Math.min(0, ...costs);
  const span = max - min || 1;
  const low = min < 0 ? min - span * 0.06 : 0;
  const high = max + span * 0.08;
  const x = (km) => left + km / limit * (right - left);
  const y = (cost) => bottom - (cost - low) / (high - low) * (bottom - top);

  function draw(tag, attrs, label) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([name, value]) => node.setAttribute(name, value));
    if (label) node.textContent = label;
    plot.append(node);
    return node;
  }

  function line(className, x1, y1, x2, y2) {
    return draw("line", { class: className, x1, y1, x2, y2 });
  }

  function curve(className, series, segment) {
    if (segment.length < 2) return;
    draw("polyline", {
      class: className,
      points: segment.map((point) => `${x(point.km)},${y(point[series])}`).join(" "),
    });
  }

  function marker(className, km, cost, radius, label) {
    const circle = draw("circle", { class: className, cx: x(km), cy: y(cost), r: radius });
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    title.textContent = label;
    circle.append(title);
  }

  if (cutoff < limit) draw("rect", { class: "plot-extrapolation", x: x(cutoff), y: top,
    width: right - x(cutoff), height: bottom - top });

  for (let i = 0; i <= 4; i += 1) {
    const value = low + (high - low) * i / 4;
    const tick = y(value);
    line("plot-grid", left, tick, right, tick);
    draw("text", { x: left - 9, y: tick + 5, "text-anchor": "end" }, displayNumber(value / 10000));
  }

  line("plot-domain", left, top, left, bottom);
  line("plot-domain", left, bottom, right, bottom);
  for (let i = 0; i <= 4; i += 1) {
    const km = limit * i / 4;
    const tick = x(km);
    line("plot-domain", tick, bottom, tick, bottom + 4);
    draw("text", { x: tick, y: bottom + 22, "text-anchor": "middle" }, displayNumber(km / 10000));
  }
  draw("text", { x: left, y: 14, "text-anchor": "middle" }, "总成本（万元）");
  draw("text", { x: (left + right) / 2, y: bottom + 46, "text-anchor": "middle" }, "年行驶里程（万 km）");
  const selected = x(scenario.km_per_year);
  line("plot-selection", selected, top, selected, bottom);

  const normal = points.filter(({ km }) => km <= cutoff);
  const extrapolated = points.filter(({ km }) => km >= cutoff);
  const seriesNames = { hev: "混动", bev: "纯电" };
  for (const [series, name] of Object.entries(seriesNames)) {
    const style = `plot-${series}`;
    curve(`plot-line ${style}`, series, normal);
    curve(`plot-line ${style} extrapolated`, series, extrapolated);
    marker(`plot-marker ${style}`, scenario.km_per_year, totals[series], 4.5, `${name} ${currency.format(totals[series])}`);
  }

  for (const { start, end } of break_even) {
    if (start > limit) continue;
    if (start !== end) {
      curve("plot-equal-range", "bev", points.filter(({ km }) => km >= start && km <= end));
    } else {
      const point = points.find(({ km }) => km === start);
      if (point) marker("plot-equal", start, point.bev, 4, `同成本：${displayNumber(start)} km/年`);
    }
  }

  byId("chart-desc").textContent = `成本随年里程变化。当前年里程 ${displayNumber(scenario.km_per_year)} km，混动 ${currency.format(totals.hev)}，纯电 ${currency.format(totals.bev)}。 ${byId("break-even").textContent}`;
}

async function json(url, options) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

let defaults;
let revision = 0;
let hasResults = false;

async function compare() {
  const current = ++revision;
  feedback("正在计算…");
  try {
    const data = await json("/api/compare", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(formValues()),
    });
    if (current !== revision) return;
    renderResults(data);
    feedback("已更新对比。");
    hasResults = true;
  } catch (error) {
    if (current !== revision) return;
    feedback("无法计算，请检查参数或本地服务。" + (hasResults ? "右侧仍显示上次结果。" : ""), true);
    if (!hasResults) byId("scenario-summary").textContent = "暂无结果";
    console.error(error);
  }
}

const form = byId("inputs");
form.addEventListener("input", (event) => {
  if (!inputs.has(event.target.name)) return;
  validateInput(event.target);
  revision += 1;
  feedback("参数已修改，点击「更新对比」应用。");
});
form.addEventListener("invalid", (event) => {
  if (event.target.closest("#advanced")) byId("advanced").open = true;
  feedback("请检查输入：所有字段均须填写，费用和里程不能为负。", true);
}, true);
form.addEventListener("submit", (event) => {
  event.preventDefault();
  compare();
});
byId("reset").addEventListener("click", () => {
  for (const [key, { input, group }] of inputs) {
    input.value = defaults[group][key];
    validateInput(input);
  }
  compare();
});

async function initialize() {
  try {
    defaults = await json("/api/defaults");
    buildForm(defaults);
    await compare();
  } catch (error) {
    feedback("无法载入基准，请用本地服务打开此页面，然后刷新。", true);
    byId("scenario-summary").textContent = "暂无结果";
    console.error(error);
  }
}
initialize();
