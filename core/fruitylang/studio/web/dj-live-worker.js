// Live sound on its way to a deck. It has a thread of its own, so a busy page never makes it wait:
// samples go straight to the sound (dj-worklet.js), and only words to the page.
"use strict";
let ws = null, port = null;
onmessage = ({ data: m }) => {
  if (m.port) port = m.port; if (m.mute) port = null; if (m.close) { if (ws) ws.close(); close(); return; }
  if (!m.url) return; ws = new WebSocket(m.url); ws.binaryType = "arraybuffer"; ws.onclose = () => postMessage({ over: "" });
  ws.onmessage = (e) => { if (typeof e.data === "string") postMessage(JSON.parse(e.data)); else if (port) port.postMessage(e.data, [e.data]); };
};
