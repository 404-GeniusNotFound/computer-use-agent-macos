// The way for Mac Agent into tabs of its own. Only the program on this Mac that is registered under HOST can talk to it, and it
// refuses everything about a tab that Mac Agent did not open itself, or that was not opened by one of its pages.
const HOST = 'io.github.geniusnotfound.mac_agent';
const mine = new Set();       // tabs of Mac Agent
const openers = new Map();    // the tab that opened each of them
const attached = new Set();   // those it is connected to now
let port = null, retry = 1000;

const remember = () => chrome.storage.session.set({mine: [...mine], openers: [...openers]});
const ready = chrome.storage.session.get(['mine', 'openers']).then(kept => {
  for (const id of kept.mine || []) mine.add(id);
  for (const [id, by] of kept.openers || []) openers.set(id, by);
});
const tell = message => port?.postMessage(message);
const sessionOf = tabId => 'tab' + tabId;

async function targets() {
  const found = (await chrome.debugger.getTargets()).filter(one => one.type === 'page' && mine.has(one.tabId));
  return found.map(one => ({tabId: one.tabId, targetId: one.id, type: 'page', title: one.title, url: one.url,
    openerId: found.find(other => other.tabId === openers.get(one.tabId))?.id}));
}

async function attach(targetId) {
  const target = (await targets()).find(one => one.targetId === targetId);
  if (!target) throw new Error('No target with that id');
  const sessionId = sessionOf(target.tabId);
  if (!attached.has(target.tabId)) {
    try {
      await chrome.debugger.attach({tabId: target.tabId}, '1.3');
    } catch (error) {  // still connected from before this program was started again
      if (!/already attached/i.test(error.message)) throw error;
    }
    attached.add(target.tabId);
  }
  tell({method: 'Target.attachedToTarget', params: {sessionId, targetInfo: target, waitingForDebugger: false}});
  return {sessionId};
}

async function create({url, background}) {
  const windows = await chrome.windows.getAll({windowTypes: ['normal']});
  const tab = windows.length ? await chrome.tabs.create({url, active: !background})
    : (await chrome.windows.create({url, focused: !background})).tabs[0];
  mine.add(tab.id);
  remember();
  for (let n = 0; n < 40; n++) {
    const target = (await targets()).find(one => one.tabId === tab.id);
    if (target) return {targetId: target.targetId};
    await new Promise(done => setTimeout(done, 50));
  }
  throw new Error('The new tab did not open');
}

async function carryOut({method, params, sessionId}) {
  await ready;
  if (sessionId) {
    const [, tab, child] = /^tab(\d+)(?:\/(.+))?$/.exec(sessionId) || [];
    if (!attached.has(Number(tab))) throw new Error('Session with given id not found');
    const answer = await chrome.debugger.sendCommand({tabId: Number(tab), ...(child ? {sessionId: child} : {})}, method, params);
    if (method === 'Page.bringToFront') {
      const {windowId} = await chrome.tabs.update(Number(tab), {active: true});
      await chrome.windows.update(windowId, {focused: true});
    }
    return answer || {};
  }
  if (method === 'Target.createTarget') return create(params);
  if (method === 'Target.attachToTarget') return attach(params.targetId);
  if (method === 'Target.getTargets') return {targetInfos: await targets()};
  throw new Error(`Not allowed: ${method}`);
}

async function hear(message) {
  retry = 1000;
  if (message.method === 'rest') {  // Mac Agent has gone: let its tabs go, and with them Chrome's notice
    for (const tabId of attached) chrome.debugger.detach({tabId}).catch(() => {});
    attached.clear();
    return;
  }
  const from = port;
  let answer;
  try {
    answer = {id: message.id, result: await carryOut(message)};
  } catch (error) {
    let text = error.message;  // Chrome gives its own errors as JSON
    try { text = JSON.parse(text).message; } catch { /* it was plain text */ }
    answer = {id: message.id, error: {message: text}};
  }
  from.postMessage(answer);
}

chrome.debugger.onEvent.addListener((source, method, params) => {
  if (!attached.has(source.tabId)) return;
  const tab = sessionOf(source.tabId);
  if (method.startsWith('Target.') && params?.sessionId) params = {...params, sessionId: `${tab}/${params.sessionId}`};
  tell({method, params, sessionId: source.sessionId ? `${tab}/${source.sessionId}` : tab});
});
chrome.debugger.onDetach.addListener(({tabId}, reason) => {
  if (attached.delete(tabId)) tell({method: 'Target.detachedFromTarget', params: {sessionId: sessionOf(tabId), reason}});
});
chrome.tabs.onCreated.addListener(async tab => {
  await ready;
  if (mine.has(tab.openerTabId) && attached.has(tab.openerTabId) && !mine.has(tab.id)) {
    openers.set(tab.id, tab.openerTabId);
    mine.add(tab.id);
    remember();
  }
});
chrome.tabs.onRemoved.addListener(async tabId => {
  await ready;
  attached.delete(tabId);
  openers.delete(tabId);
  if (mine.delete(tabId)) remember();
});

function connect() {
  if (port) return;
  port = chrome.runtime.connectNative(HOST);
  port.onMessage.addListener(hear);
  port.onDisconnect.addListener(() => {
    void chrome.runtime.lastError;
    port = null;
    for (const tabId of attached) chrome.debugger.detach({tabId}).catch(() => {});
    attached.clear();
    setTimeout(connect, retry = Math.min(retry * 2, 60000));
  });
}
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
chrome.alarms.create('look', {periodInMinutes: 1});  // Chrome may let this program sleep while Mac Agent isn't installed
chrome.alarms.onAlarm.addListener(connect);
connect();
