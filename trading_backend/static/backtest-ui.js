const backtestSection = document.createElement("section");
backtestSection.className = "backtest card panel";
backtestSection.innerHTML = `
  <div class="head">
    <div><p class="label">HISTORICAL VALIDATION</p><h2>策略回测 · 收益与回撤</h2></div>
    <span id="backtest-period">加载历史数据…</span>
  </div>
  <div class="backtest-metrics">
    <div><small>总收益</small><strong id="bt-return">—</strong></div>
    <div><small>最大回撤</small><strong id="bt-drawdown">—</strong></div>
    <div><small>胜率</small><strong id="bt-win-rate">—</strong></div>
    <div><small>交易次数</small><strong id="bt-trades">—</strong></div>
    <div><small>PROFIT FACTOR</small><strong id="bt-pf">—</strong></div>
  </div>
  <div class="curve-grid">
    <div><small>权益曲线</small><canvas id="equity-chart" width="900" height="240"></canvas></div>
    <div><small>回撤曲线</small><canvas id="drawdown-chart" width="900" height="240"></canvas></div>
  </div>
  <p id="bt-method" class="methodology"></p>`;
document.querySelector(".agent-board").after(backtestSection);

function drawLine(canvas, values, color, fill, zeroTop = false) {
  const context = canvas.getContext("2d");
  const width = canvas.width, height = canvas.height;
  const pad = {left: 22, right: 18, top: 18, bottom: 20};
  context.clearRect(0, 0, width, height);
  context.fillStyle = "#091512";
  context.fillRect(0, 0, width, height);
  let min = Math.min(...values), max = Math.max(...values);
  if (zeroTop) max = 0;
  const span = max - min || 1;
  const x = index => pad.left + index / Math.max(1, values.length - 1) * (width - pad.left - pad.right);
  const y = value => pad.top + (max - value) / span * (height - pad.top - pad.bottom);
  context.strokeStyle = "#1b2d28";
  for (let index = 0; index < 4; index++) {
    const lineY = pad.top + index * (height - pad.top - pad.bottom) / 3;
    context.beginPath(); context.moveTo(pad.left, lineY); context.lineTo(width - pad.right, lineY); context.stroke();
  }
  context.beginPath();
  values.forEach((value, index) => index ? context.lineTo(x(index), y(value)) : context.moveTo(x(index), y(value)));
  context.strokeStyle = color; context.lineWidth = 3; context.stroke();
  context.lineTo(x(values.length - 1), height - pad.bottom);
  context.lineTo(x(0), height - pad.bottom); context.closePath();
  context.fillStyle = fill; context.fill();
}

let backtestSymbol = "";
async function refreshBacktest() {
  try {
    const response = await fetch(`/backtest?symbol=${symbol}`);
    if (!response.ok) throw new Error(await response.text());
    const data = await response.json();
    backtestSymbol = symbol;
    const returnNode = document.querySelector("#bt-return");
    returnNode.textContent = `${data.total_return_pct >= 0 ? "+" : ""}${data.total_return_pct}%`;
    returnNode.className = data.total_return_pct >= 0 ? "positive" : "negative";
    document.querySelector("#bt-drawdown").textContent = `-${data.max_drawdown_pct}%`;
    document.querySelector("#bt-win-rate").textContent = `${data.win_rate_pct}%`;
    document.querySelector("#bt-trades").textContent = data.trades;
    document.querySelector("#bt-pf").textContent = data.trades === 0
      ? "N/A"
      : data.profit_factor === null ? "∞" : data.profit_factor;
    document.querySelector("#backtest-period").textContent = `${data.history_points} 根 K 线`;
    document.querySelector("#bt-method").textContent = data.methodology;
    drawLine(document.querySelector("#equity-chart"), data.equity_curve.map(item => item.equity), "#64f5bd", "rgba(100,245,189,.08)");
    drawLine(document.querySelector("#drawdown-chart"), data.equity_curve.map(item => item.drawdown_pct), "#ff6b64", "rgba(255,107,100,.10)", true);
  } catch (error) {
    document.querySelector("#backtest-period").textContent = `回测失败：${error.message}`;
  }
}

refreshBacktest();
setInterval(() => {
  if (backtestSymbol !== symbol) refreshBacktest();
}, 1000);
