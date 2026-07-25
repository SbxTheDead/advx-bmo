const agentSection = document.createElement("section");
agentSection.className = "agent-board card panel";
agentSection.innerHTML = `
  <div class="head">
    <div><p class="label">MULTI-AGENT CONFERENCE</p><h2>AI 决策协作链</h2></div>
    <span id="agent-verdict">分析中</span>
  </div>
  <div class="agent-goal"><small>当前任务</small><strong id="agent-goal">—</strong></div>
  <div id="agent-flow" class="agent-flow"></div>
  <div class="agent-footer">
    <div><small>风险评分</small><strong id="risk-score">—</strong></div>
    <div><small>最终动作</small><strong id="next-action">—</strong></div>
  </div>`;
document.querySelector(".bottom").before(agentSection);

async function refreshAgents() {
  try {
    const response = await fetch(`/agent/decision?symbol=${symbol}`);
    const decision = await response.json();
    document.querySelector("#agent-goal").textContent = decision.goal;
    const verdict = document.querySelector("#agent-verdict");
    verdict.textContent = decision.approved ? `APPROVED · ${decision.decision.toUpperCase()}` : "WAIT · 风控未通过";
    verdict.className = decision.approved ? "agent-approved" : "agent-wait";
    document.querySelector("#risk-score").textContent = `${decision.risk_score} / 100`;
    document.querySelector("#next-action").textContent = decision.next_action;
    document.querySelector("#agent-flow").innerHTML = decision.agents.map((agent, index) => `
      <article class="agent-step ${agent.status}">
        <div class="agent-index">0${index + 1}</div>
        <div><small>${agent.agent}</small><strong>${agent.title}</strong>
          <ul>${agent.detail.map(item => `<li>${item}</li>`).join("")}</ul>
        </div>
      </article>`).join("");
  } catch (error) {
    document.querySelector("#agent-goal").textContent = `Agent 服务连接失败：${error.message}`;
  }
}

refreshAgents();
setInterval(refreshAgents, 3000);
