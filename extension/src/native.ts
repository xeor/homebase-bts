import { browser, type Browser } from "wxt/browser";
import type { ExtensionMessage, HostMessage } from "./protocol";

declare const __NATIVE_HOST__: string;

export type Reply = (msg: ExtensionMessage) => void;
export type HostHandler = (msg: HostMessage, reply: Reply) => void;

// Singleton, self-healing connection to the Python native host. Chrome keeps the
// service worker alive while a native-messaging port is open, so the goal is to
// (re)establish the port whenever the worker wakes.

let port: Browser.runtime.Port | null = null;
let handler: HostHandler | null = null;

export function setHandler(onMessage: HostHandler): void {
  handler = onMessage;
}

export function ensureConnected(): void {
  if (port) return;
  try {
    port = browser.runtime.connectNative(__NATIVE_HOST__);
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
    console.warn("[browser-manager] native host disconnected:", browser.runtime.lastError?.message);
    port = null;
  });
}

// Send an unsolicited message (e.g. a snapshot) to the host. Returns false if
// there's no live connection.
export function postToHost(msg: ExtensionMessage): boolean {
  if (!port) return false;
  try {
    port.postMessage(msg);
    return true;
  } catch (err) {
    console.warn("[browser-manager] postToHost failed:", err);
    return false;
  }
}
