import {readFile} from "node:fs/promises";
import vm from "node:vm";
import {test} from "node:test";
import assert from "node:assert/strict";

const source = await readFile(new URL("../static/settlement-entry.js", import.meta.url), "utf8");
const documentStub = {addEventListener() {}};
const flush = () => new Promise(resolve => setImmediate(resolve));

function createEntryPage(fetchImpl) {
  const elements = {};
  const documentEvents = {};
  const timers = new Map();
  let timerId = 0;
  class Element {
    constructor(id, tagName = "DIV") {
      this.id = id;
      this.tagName = tagName;
      this.hidden = false;
      this.dataset = {};
      this.attributes = {};
      this.events = {};
      this.style = {};
      this.src = "";
      this.textContent = "";
      const classes = new Set();
      this.classList = {
        add: name => classes.add(name),
        remove: name => classes.delete(name),
        contains: name => classes.has(name)
      };
    }
    setAttribute(name, value) {
      this.attributes[name] = String(value);
      if (name === "src") this.src = String(value);
    }
    getAttribute(name) {
      if (name === "src") return this.src || null;
      return this.attributes[name] ?? null;
    }
    removeAttribute(name) {
      delete this.attributes[name];
      if (name === "src") this.src = "";
    }
    addEventListener(name, callback) { this.events[name] = callback; }
    getBoundingClientRect() { return {top: 120}; }
  }
  for (const id of ["dingtalk-module-panel", "dingtalk-module-status", "dingtalk-module-status-title", "dingtalk-module-status-wrap", "dingtalk-module-retry"]) {
    elements[id] = new Element(id, id === "dingtalk-module-retry" ? "BUTTON" : "DIV");
  }
  elements["dingtalk-settlement-frame"] = new Element("dingtalk-settlement-frame", "IFRAME");
  const document = {
    getElementById: id => elements[id] || null,
    querySelector: selector => selector === 'meta[name="csrf-token"]' ? {content: "host-csrf"} : null,
    addEventListener: (name, callback) => {documentEvents[name] = callback;}
  };
  const window = {
    innerHeight: 900,
    innerWidth: 1280,
    location: {assign: () => assert.fail("不应离开主站")},
    addEventListener() {},
    visualViewport: {height: 800, addEventListener() {}}
  };
  const context = vm.createContext({
    document,
    window,
    fetch: fetchImpl,
    setTimeout: callback => {const id = ++timerId;timers.set(id, callback);return id;},
    clearTimeout: id => timers.delete(id)
  });
  vm.runInContext(source, context);
  documentEvents.DOMContentLoaded();
  return {context, elements, timers};
}

test("主站入口携带现有CSRF，票据交换成功后才加载同源iframe", async () => {
  const calls = [];
  const frame = {tagName: "IFRAME", src: "about:blank", hidden: true};
  let finishExchange;
  const context = vm.createContext({
    document: documentStub,
    window: {location: {assign: () => assert.fail("不应离开主站")}},
    fetch: async (url, options) => {
      calls.push({url, options});
      if (url === "/api/settlement-ticket") return {ok: true, json: async () => ({ticket: "test-ticket"})};
      assert.equal(frame.src, "about:blank");
      return new Promise(resolve => {finishExchange = () => resolve({ok: true});});
    }
  });
  vm.runInContext(source, context);
  const pending = context.openSettlementModule({iframe: frame, ticketHeaders: {"X-CSRF-Token": "host-csrf"}});
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(frame.hidden, true);
  finishExchange();
  await pending;
  assert.equal(calls[0].options.headers["X-CSRF-Token"], "host-csrf");
  assert.equal(calls[1].options.credentials, "same-origin");
  assert.deepEqual(JSON.parse(calls[1].options.body), {ticket: "test-ticket"});
  assert.equal(frame.src, "/settlement/?embed=1");
  assert.equal(frame.hidden, false);
});

test("主站未登录或没有权限时显示服务端原因且不加载iframe", async () => {
  const frame = {tagName: "IFRAME", src: "about:blank", hidden: true};
  const context = vm.createContext({
    document: documentStub,
    window: {location: {}},
    fetch: async () => ({ok: false, json: async () => ({error: "请先登录AI商机管理平台"})})
  });
  vm.runInContext(source, context);
  await assert.rejects(context.openSettlementModule({iframe: frame}), /请先登录AI商机管理平台/);
  assert.equal(frame.src, "about:blank");
  assert.equal(frame.hidden, true);
});

test("结算模块交换失败时不加载iframe", async () => {
  const frame = {tagName: "IFRAME", src: "about:blank", hidden: true};
  const context = vm.createContext({
    document: documentStub,
    window: {location: {}},
    fetch: async url => url === "/api/settlement-ticket"
      ? {ok: true, json: async () => ({ticket: "test-ticket"})}
      : {ok: false, json: async () => ({})}
  });
  vm.runInContext(source, context);
  await assert.rejects(context.openSettlementModule({iframe: frame}), /结算模块登录失败/);
  assert.equal(frame.src, "about:blank");
  assert.equal(frame.hidden, true);
});

test("主站加载层等待iframe真实加载后才隐藏", async () => {
  const page = createEntryPage(async () => ({ok: true, json: async () => ({ticket: "test-ticket"})}));
  await flush();
  await flush();
  const {elements, timers} = page;
  const panel = elements["dingtalk-module-panel"];
  const frame = elements["dingtalk-settlement-frame"];
  assert.equal(frame.src, "/settlement/?embed=1");
  assert.equal(frame.hidden, false);
  assert.equal(frame.classList.contains("is-ready"), false);
  assert.equal(elements["dingtalk-module-status-wrap"].hidden, false);
  assert.equal(panel.dataset.state, "loading");
  frame.events.load();
  assert.equal(frame.classList.contains("is-ready"), true);
  assert.equal(elements["dingtalk-module-status-wrap"].hidden, true);
  assert.equal(panel.dataset.state, "ready");
  assert.equal(panel.attributes["aria-busy"], "false");
  assert.equal(timers.size, 0);
});

test("连接较慢时保留当前尝试，迟到但正常的iframe仍可恢复", async () => {
  let finishExchange;
  const page = createEntryPage(async url => {
    if (url === "/api/settlement-ticket") return {ok: true, json: async () => ({ticket: "slow-ticket"})};
    return new Promise(resolve => {finishExchange = () => resolve({ok: true});});
  });
  await flush();
  const {elements, timers} = page;
  const panel = elements["dingtalk-module-panel"];
  const frame = elements["dingtalk-settlement-frame"];
  assert.equal(timers.size, 1);
  [...timers.values()][0]();
  assert.equal(panel.dataset.state, "error");
  assert.equal(panel.attributes["aria-busy"], "true");
  assert.equal(elements["dingtalk-module-retry"].hidden, false);
  assert.match(elements["dingtalk-module-status"].textContent, /可继续等待/);
  finishExchange();
  await flush();
  await flush();
  assert.equal(frame.src, "/settlement/?embed=1");
  assert.equal(frame.hidden, false);
  assert.match(elements["dingtalk-module-status"].textContent, /身份验证成功/);
  frame.events.load();
  assert.equal(panel.dataset.state, "ready");
  assert.equal(panel.attributes["aria-busy"], "false");
  assert.equal(elements["dingtalk-module-status-wrap"].hidden, true);
});

test("重新进入后忽略上一次迟到的SSO结果", async () => {
  const exchanges = [];
  const page = createEntryPage(async url => {
    if (url === "/api/settlement-ticket") return {ok: true, json: async () => ({ticket: "retry-ticket"})};
    return new Promise(resolve => exchanges.push(() => resolve({ok: true})));
  });
  await flush();
  const {elements, timers} = page;
  const frame = elements["dingtalk-settlement-frame"];
  [...timers.values()][0]();
  const retrying = elements["dingtalk-module-retry"].events.click();
  await flush();
  assert.equal(exchanges.length, 2);
  exchanges[0]();
  await flush();
  await flush();
  assert.equal(frame.src, "");
  assert.equal(frame.hidden, true);
  exchanges[1]();
  await retrying;
  assert.equal(frame.src, "/settlement/?embed=1");
  assert.equal(frame.hidden, false);
  frame.events.load();
  assert.equal(elements["dingtalk-module-panel"].dataset.state, "ready");
});

test("SSO失败时显示错误与重试入口并恢复可访问状态", async () => {
  const page = createEntryPage(async () => ({ok: false, json: async () => ({error: "请先登录AI商机管理平台"})}));
  await flush();
  await flush();
  const {elements, timers} = page;
  assert.equal(elements["dingtalk-module-panel"].dataset.state, "error");
  assert.equal(elements["dingtalk-module-panel"].attributes["aria-busy"], "false");
  assert.equal(elements["dingtalk-module-retry"].hidden, false);
  assert.equal(elements["dingtalk-settlement-frame"].hidden, true);
  assert.match(elements["dingtalk-module-status"].textContent, /请先登录/);
  assert.equal(timers.size, 0);
});
