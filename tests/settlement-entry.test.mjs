import {readFile} from "node:fs/promises";
import vm from "node:vm";
import {test} from "node:test";
import assert from "node:assert/strict";

const source = await readFile(new URL("../static/settlement-entry.js", import.meta.url), "utf8");
const documentStub = {addEventListener() {}};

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
