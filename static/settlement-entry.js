async function openSettlementModule({iframe = null, basePath = "/settlement/", ticketEndpoint = "/api/settlement-ticket", ticketHeaders = {}} = {}) {
  if (iframe && iframe.tagName !== "IFRAME") throw new Error("请提供结算栏目内的 iframe 元素");
  if (!/^\/(?:[a-zA-Z0-9_-]+\/)*$/.test(basePath)) throw new Error("模块路径必须是以 / 结尾的本站路径");
  if (typeof ticketEndpoint !== "string" || !ticketEndpoint.startsWith("/") || ticketEndpoint.startsWith("//") || ticketEndpoint.includes("\\")) {
    throw new Error("凭证接口必须使用本站路径");
  }
  const login = await fetch(ticketEndpoint, {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: {...ticketHeaders, "Content-Type": "application/json"},
    body: "{}"
  });
  if (!login.ok) {
    const message = await login.json().then(data => data.error).catch(() => "");
    throw new Error(message || "请先登录网站，或联系管理员检查结算权限");
  }
  const {ticket} = await login.json().catch(() => {
    throw new Error("网站登录接口返回异常，请联系管理员");
  });
  if (typeof ticket !== "string" || !ticket) throw new Error("网站未返回有效的结算模块登录凭证");
  const exchange = await fetch(basePath + "api/sso/exchange", {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: {"Content-Type": "application/json", "X-Requested-With": "SettlementModule"},
    body: JSON.stringify({ticket})
  });
  if (!exchange.ok) throw new Error("结算模块登录失败，请重新进入");
  if (iframe) {
    iframe.src = basePath + "?embed=1";
    iframe.hidden = false;
    return iframe.src;
  }
  window.location.assign(basePath);
  return basePath;
}

function sizeSettlementPanel() {
  const panel = document.getElementById("dingtalk-module-panel");
  if (!panel) return;
  const available = window.innerHeight - panel.getBoundingClientRect().top - 24;
  panel.style.height = Math.max(220, available) + "px";
}

async function activateDingTalkModule() {
  const status = document.getElementById("dingtalk-module-status");
  const statusWrap = document.getElementById("dingtalk-module-status-wrap");
  const retry = document.getElementById("dingtalk-module-retry");
  const frame = document.getElementById("dingtalk-settlement-frame");
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  statusWrap.hidden = false;
  status.hidden = false;
  retry.hidden = true;
  frame.hidden = true;
  status.textContent = "正在安全连接结算工作台…";
  try {
    await openSettlementModule({iframe: frame, ticketHeaders: {"X-CSRF-Token": csrf}});
    status.hidden = true;
    statusWrap.hidden = true;
  } catch (error) {
    frame.removeAttribute("src");
    status.textContent = error.message || "结算模块暂时无法进入，请稍后重试";
    retry.hidden = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const panel = document.getElementById("dingtalk-module-panel");
  if (!panel) return;
  sizeSettlementPanel();
  window.addEventListener("resize", sizeSettlementPanel);
  window.addEventListener("load", sizeSettlementPanel, {once: true});
  window.visualViewport?.addEventListener("resize", sizeSettlementPanel);
  document.getElementById("dingtalk-module-retry").addEventListener("click", activateDingTalkModule);
  activateDingTalkModule();
});
