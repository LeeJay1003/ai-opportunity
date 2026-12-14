import fs from 'node:fs/promises';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {test} from 'node:test';

// The host page owns the scroll bar. The embedded module must publish its real
// content height instead of scrolling inside a fixed-height frame.

const html = await fs.readFile(new URL('../public/index.html', import.meta.url), 'utf8');
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const seed = JSON.parse(await fs.readFile(new URL('../demo-seed.json', import.meta.url), 'utf8'));
const ORIGIN = 'http://127.0.0.1:3010';

function createEmbeddedPage() {
  const nodes = new Map();
  const navs = [];
  const posted = [];
  const handlers = {};
  const timers = [];
  let authenticated = false;
  const state = {...seed.settings, settingsRevision: 1, records: seed.records.map((r, i) => ({...r, id: 'DEMO-' + i, revision: 1}))};

  class Element {
    constructor(id = '') {
      this._id = id;
      this.value = '';
      this.hidden = false;
      this.disabled = false;
      this.style = {};
      this.dataset = {};
      this.events = {};
      this.classList = {toggle: (name, value) => {this.active = value;}};
      this._html = '';
      if (id) nodes.set(id, this);
    }
    set id(value) {this._id = value;nodes.set(value, this);}
    get id() {return this._id;}
    set innerHTML(value) {
      this._html = value;
      for (const match of value.matchAll(/<[^>]+\bid="([^"]+)"[^>]*>/g)) {
        const element = new Element(match[1]);
        element.value = match[0].match(/\bvalue="([^"]*)"/)?.[1] || '';
        element.disabled = /\sdisabled(?:\s|>)/.test(match[0]);
      }
    }
    get innerHTML() {return this._html;}
    addEventListener(name, handler) {this.events[name] = handler;}
    focus() {}
    append(child) {nodes.set(child.id, child);}
    querySelectorAll() {return [];}
    getBoundingClientRect() {return {top: 0, height: 1234};}
    get scrollHeight() {return 1234;}
  }

  const app = new Element('app');
  const body = new Element('body');
  const documentElement = new Element('documentRoot');
  documentElement.style.setProperty = (name, value) => {documentElement.style[name] = value;};
  for (const name of ['overview', 'exceptions', 'statistics', 'grids']) {
    const nav = new Element('nav-' + name);
    nav.dataset.nav = name;
    navs.push(nav);
  }
  for (const id of ['main', 'modal', 'modalTitle', 'modalBody', 'modalFooter', 'closeModal', 'toast', 'fileInput', 'accountButton', 'modeLabel', 'todayLabel', 'breadcrumb', 'navCount']) new Element(id);
  nodes.get('modal').hidden = true;
  nodes.get('toast').hidden = true;
  const dialog = new Element('dialog');

  const document = {
    documentElement,
    body,
    activeElement: body,
    readyState: 'complete',
    createElement: () => new Element(),
    addEventListener: (name, handler) => {handlers[name] = handler;},
    querySelector: selector => selector === '.app' ? app : selector === '#modal .dialog' ? dialog : selector.startsWith('#') ? nodes.get(selector.slice(1)) || null : null,
    querySelectorAll: selector => selector === '[data-nav]' ? navs : []
  };

  const fetch = async url => {
    const path = new URL(url).pathname.split('/api/')[1];
    let result, status = 200;
    if (path === 'session') {
      if (authenticated) result = {user: {id: 'qa', name: '演示管理员', role: 'admin', csrf: 'test-csrf'}, demo: true};
      else {status = 401; result = {error: '未登录'};}
    } else if (path === 'health') result = {ok: true, demo: true};
    else if (path === 'demo-session') {authenticated = true;result = {ok: true};}
    else if (path === 'state') result = state;
    else throw Error('Unexpected route ' + path);
    return {ok: status === 200, status, json: async () => JSON.parse(JSON.stringify(result))};
  };

  class FormData {
    constructor() {this.entries = [];}
    [Symbol.iterator]() {return this.entries[Symbol.iterator]();}
  }

  const windowObject = {
    location: {href: ORIGIN + '/?embed=1', origin: ORIGIN},
    parent: {postMessage: message => posted.push(message)},
    addEventListener: (name, handler) => {handlers['window:' + name] = handler;}
  };
  windowObject.self = windowObject;

  const context = vm.createContext({
    document,
    window: windowObject,
    fetch,
    FormData,
    URL,
    crypto: {randomUUID: () => '11111111-2222-3333-4444-555555555555'},
    Intl, Date, Blob, TextEncoder, TextDecoder, Uint8Array, DataView, Response, DecompressionStream,
    setInterval: () => 0,
    setTimeout: (fn, delay) => {timers.push({fn, delay});return timers.length;},
    clearTimeout: () => {},
    console
  });
  vm.runInContext(source, context);
  return {nodes, navs, posted, handlers, timers, documentElement};
}

async function enterDemo(page) {
  await new Promise(resolve => setTimeout(resolve, 20));
  page.nodes.get('demoRole').value = 'admin';
  await page.nodes.get('enterDemo').events.click();
  return page;
}

const heightReports = page => page.posted.filter(message => message.source === 'settlement-module' && message.type === 'height');

test('嵌入模式向主站上报真实内容高度', async () => {
  const page = await enterDemo(createEmbeddedPage());
  page.timers.filter(timer => timer.fn).forEach(timer => timer.fn());
  const reports = heightReports(page);
  assert.ok(reports.length > 0, 'should report content height to the host');
  assert.equal(reports.at(-1).height, 1234);
});

test('切换栏目后重新上报高度，主站可跟随内容增高', async () => {
  const page = await enterDemo(createEmbeddedPage());
  page.timers.length = 0;
  page.navs.find(nav => nav.dataset.nav === 'statistics').onclick();
  page.timers.filter(timer => timer.fn).forEach(timer => timer.fn());
  assert.ok(heightReports(page).length > 0, 'page switch must republish height');
});

test('主站视口消息换算成浮层定位变量', async () => {
  const page = await enterDemo(createEmbeddedPage());
  const onMessage = page.handlers['window:message'];
  assert.equal(typeof onMessage, 'function', 'module should listen for host messages');
  onMessage({origin: ORIGIN, data: {source: 'settlement-host', type: 'viewport', top: 320, height: 700}});
  assert.equal(page.documentElement.style['--host-viewport-top'], '320px');
  assert.equal(page.documentElement.style['--host-viewport-height'], '700px');
});

test('忽略非同源或来源不符的视口消息', async () => {
  const page = await enterDemo(createEmbeddedPage());
  const onMessage = page.handlers['window:message'];
  onMessage({origin: 'https://evil.example', data: {source: 'settlement-host', type: 'viewport', top: 999, height: 100}});
  onMessage({origin: ORIGIN, data: {source: 'other', type: 'viewport', top: 999, height: 100}});
  assert.equal(page.documentElement.style['--host-viewport-top'], undefined);
});

test('内容不被包进内部滚动容器，交由主站整页滚动', async () => {
  const page = await enterDemo(createEmbeddedPage());
  const markup = html;
  assert.ok(!/\.is-embedded \.app\{min-height:100vh/.test(markup), 'embedded root must not claim a full viewport height');
  assert.ok(/html\.is-embedded \.app\{min-height:0\}/.test(markup), 'embedded root height follows content');
});
