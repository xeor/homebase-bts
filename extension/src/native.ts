import type { ExtensionMessage, HostMessage } from "./protocol";

declare const __NATIVE_HOST__: string;

export type Reply = (msg: ExtensionMessage) => void;
export type HostHandler = (msg: HostMessage, reply: Reply) => void;

// Singleton, self-healing connection to the Python native host. Chrome keeps the
// service worker alive while a native-messaging port is open, so the goal is to
// (re)establish the port whenever the worker wakes.

let port: chrome.runtime.Port | null = null;
let handler: HostHandler | null = null;

export function setHandler(onMessage: HostHandler): void {
  handler = onMessage;
}

export function ensureConnected(): void {
  if (port) return;
  try {
    port = chrome.runtime.connectNative(__NATIVE_HOST__);
  } catch (err) {
    console.warn("[browser-manager] connectNative threw:", err);
    port = null;
    return;
  }
  console.info("[browser-manager] connected to native host", __NATIVE_HOST__);

  port.onMessage.addListener((raw) => {
    const current = port;
    handler?.(raw as HostMessage, (msg) => current?.postMessage(msg));
  });

  port.onDisconnect.addListener(() => {
    console.warn("[browser-manager] native host disconnected:", chrome.runtime.lastError?.message);
    port = null;
  });
}
