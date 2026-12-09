/**
 * 🌐 Antigravity-OS Web Companion: Background Service Worker
 * Establishes persistent WebSocket connection to Antigravity bridge_daemon (ws://127.0.0.1:8765)
 * and relays inspection/actuation requests to the active tab's content script.
 */

const BRIDGE_URL = 'ws://127.0.0.1:8765';
let socket = null;
let reconnectTimer = null;
let reconnectDelay = 1000;

function connectBridge() {
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
    return;
  }

  try {
    socket = new WebSocket(BRIDGE_URL);

    socket.onopen = () => {
      console.log('✅ Connected to Antigravity-OS Bridge on ' + BRIDGE_URL);
      reconnectDelay = 1000;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
    };

    socket.onmessage = async (event) => {
      try {
        const msg = JSON.parse(event.data);
        const reqId = msg.id;
        const action = msg.action;

        // Query active Chrome tab
        const [activeTab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
        if (!activeTab || !activeTab.id) {
          socket.send(JSON.stringify({
            id: reqId,
            status: 'error',
            error: 'No active browser tab detected'
          }));
          return;
        }

        // Forward action to active tab
        const forwardToTab = () => {
          chrome.tabs.sendMessage(activeTab.id, msg, (response) => {
            if (chrome.runtime.lastError) {
              // Inject content script and retry once
              chrome.scripting.executeScript({
                target: { tabId: activeTab.id },
                files: ['content.js']
              }).then(() => {
                chrome.tabs.sendMessage(activeTab.id, msg, (retryResponse) => {
                  socket.send(JSON.stringify({
                    id: reqId,
                    ...(retryResponse || { status: 'error', error: 'Content script did not respond' })
                  }));
                });
              }).catch((injectErr) => {
                socket.send(JSON.stringify({
                  id: reqId,
                  status: 'error',
                  error: injectErr.message
                }));
              });
            } else {
              socket.send(JSON.stringify({
                id: reqId,
                ...(response || { status: 'ok' })
              }));
            }
          });
        };

        forwardToTab();

      } catch (err) {
        if (socket && socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ status: 'error', error: err.message }));
        }
      }
    };

    socket.onclose = () => {
      scheduleReconnect();
    };

    socket.onerror = () => {
      if (socket) {
        socket.close();
      }
    };

  } catch (err) {
    scheduleReconnect();
  }
}

function scheduleReconnect() {
  if (reconnectTimer) return;
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    reconnectDelay = Math.min(reconnectDelay * 1.5, 10000);
    connectBridge();
  }, reconnectDelay);
}

// Initial connection
connectBridge();

// Heartbeat to keep service worker alive
if (typeof chrome !== 'undefined' && chrome.alarms && chrome.alarms.create) {
  chrome.alarms.create('bridge_heartbeat', { periodInMinutes: 0.5 });
  chrome.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === 'bridge_heartbeat') {
      connectBridge();
    }
  });
}
