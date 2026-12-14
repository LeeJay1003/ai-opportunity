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

let settlementConnectionTimer;
let settlementAttempt = 0;

function sizeSettlementPanel() {
  const panel = document.getElementById("dingtalk-module-panel");
  if (!panel) return;
  const viewportHeight = window.visualViewport?.height || window.innerHeight;
  const available = viewportHeight - panel.getBoundingClientRect().top - 20;
  const minimum = window.innerWidth <= 700 ? 420 : 480;
  panel.style.height = Math.max(minimum, available) + "px";
}

async function activateDingTalkModule() {
  const panel = document.getElementById("dingtalk-module-panel");
  const status = document.getElementById("dingtalk-module-status");
  const statusTitle = document.getElementById("dingtalk-module-status-title");
  const statusWrap = document.getElementById("dingtalk-module-status-wrap");
  const retry = document.getElementById("dingtalk-module-retry");
  const frame = document.getElementById("dingtalk-settlement-frame");
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || "";
  const attempt = ++settlementAttempt;
  clearTimeout(settlementConnectionTimer);
  panel.dataset.state = "loading";
  panel.setAttribute("aria-busy", "true");
  statusWrap.hidden = false;
  status.hidden = false;
  statusTitle.textContent = "正在安全连接结算工作台";
  retry.hidden = true;
  frame.removeAttribute("src");
  frame.hidden = true;
  frame.classList.remove("is-ready");
  status.textContent = "正在验证主站身份与权限，请稍候…";
  settlementConnectionTimer = setTimeout(() => {
    if (attempt !== settlementAttempt || panel.dataset.state !== "loading") return;
    panel.dataset.state = "error";
    statusTitle.textContent = "连接等待时间较长";
    status.textContent = "网络响应较慢，可继续等待；若长时间无响应，请点击重新进入";
    retry.hidden = false;
  }, 15000);
  try {
    const pendingFrame = {tagName: "IFRAME", src: "about:blank", hidden: true};
    const source = await openSettlementModule({iframe: pendingFrame, ticketHeaders: {"X-CSRF-Token": csrf}});
    if (attempt !== settlementAttempt) return;
    frame.src = source;
    frame.hidden = false;
    status.textContent = "身份验证成功，正在载入工作台…";
  } catch (error) {
    if (attempt !== settlementAttempt) return;
    clearTimeout(settlementConnectionTimer);
    frame.removeAttribute("src");
    frame.hidden = true;
    panel.dataset.state = "error";
    panel.setAttribute("aria-busy", "false");
    statusTitle.textContent = "暂时无法进入结算工作台";
    status.textContent = error.message || "结算模块暂时无法进入，请稍后重试";
    retry.hidden = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const panel = document.getElementById("dingtalk-module-panel");
  if (!panel) return;
  const frame = document.getElementById("dingtalk-settlement-frame");
  frame.addEventListener("load", () => {
    if (!frame.getAttribute("src")?.startsWith("/settlement/")) return;
    clearTimeout(settlementConnectionTimer);
    panel.dataset.state = "ready";
    panel.setAttribute("aria-busy", "false");
    frame.classList.add("is-ready");
    document.getElementById("dingtalk-module-status-wrap").hidden = true;
    document.getElementById("dingtalk-module-retry").hidden = true;
  });
  sizeSettlementPanel();
  window.addEventListener("resize", sizeSettlementPanel);
  window.addEventListener("load", sizeSettlementPanel, {once: true});
  window.visualViewport?.addEventListener("resize", sizeSettlementPanel);
  document.getElementById("dingtalk-module-retry").addEventListener("click", activateDingTalkModule);
  activateDingTalkModule();
});
