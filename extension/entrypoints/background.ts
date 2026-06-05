import type { HostMessage } from "../src/protocol";
import { ensureConnected, setHandler } from "../src/native";
import { ensure, focus } from "../src/reconcile";

const KEEPALIVE_ALARM = "browser-manager-keepalive";

export default defineBackground(() => {
  setHandler(async (msg: HostMessage, reply) => {
    switch (msg.type) {
      case "ensure_profile":
        reply(await ensure(msg));
        break;
      case "focus_profile":
        reply(await focus(msg));
        break;
      case "snapshot_request":
        reply({
          type: "ensure_result",
          request_id: msg.request_id,
          ok: false,
          error: "snapshot_request not implemented yet",
        });
        break;
    }
  });

  // Connect now (worker is running) and on every path that wakes the worker.
  ensureConnected();
  chrome.runtime.onStartup.addListener(ensureConnected);
  chrome.runtime.onInstalled.addListener(ensureConnected);

  // Backstop: re-establish the port if it ever drops while the worker sleeps.
  chrome.alarms.create(KEEPALIVE_ALARM, { periodInMinutes: 1 });
  chrome.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === KEEPALIVE_ALARM) ensureConnected();
  });
});
