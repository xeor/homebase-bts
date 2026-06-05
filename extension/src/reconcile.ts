import { loadBinding, saveBinding, type Binding } from "./binding";
import type { EnsureProfile, EnsureResult, FocusProfile } from "./protocol";
import { sameUrl } from "./urlnorm";

// Execute host requests against the browser. The host owns file IO and policy;
// here we make the managed tab group match the desired profile, idempotently,
// without touching other tabs/windows/groups.

export async function ensure(req: EnsureProfile): Promise<EnsureResult> {
  const { profile } = req;
  const groupTitle = profile.group?.title ?? profile.title ?? profile.id;

  const win = await chrome.windows.getCurrent();
  const windowId = win.id!;

  let group = (await chrome.tabGroups.query({ title: groupTitle, windowId }))[0];
  let groupCreated = false;
  let created = 0;
  let existing = 0;

  const groupTabs = group ? await chrome.tabs.query({ groupId: group.id }) : [];
  const binding = await loadBinding(profile.id);
  const claimed = new Set<number>();
  const nextBinding: Binding = {};
  const newTabIds: number[] = [];

  // A tab matches a desired URL if its current URL matches, OR if it was opened
  // for that desired URL earlier (recorded binding) — surviving redirects.
  const matches = (t: chrome.tabs.Tab, desiredUrl: string): boolean => {
    if (t.id == null) return false;
    const recorded = binding[t.id];
    if (recorded !== undefined && sameUrl(recorded, desiredUrl)) return true;
    return t.url != null && t.url !== "" && sameUrl(t.url, desiredUrl);
  };

  for (const desired of profile.tabs) {
    const match = groupTabs.find((t) => t.id != null && !claimed.has(t.id) && matches(t, desired.url));
    if (match?.id != null) {
      claimed.add(match.id);
      nextBinding[match.id] = desired.url;
      existing++;
      continue;
    }
    const tab = await chrome.tabs.create({ url: desired.url, active: false, windowId });
    if (tab.id != null) {
      newTabIds.push(tab.id);
      claimed.add(tab.id);
      nextBinding[tab.id] = desired.url;
    }
    created++;
  }

  await saveBinding(profile.id, nextBinding);

  if (newTabIds.length > 0) {
    if (group) {
      await chrome.tabs.group({ tabIds: newTabIds, groupId: group.id });
    } else {
      const groupId = await chrome.tabs.group({ tabIds: newTabIds, createProperties: { windowId } });
      group = await chrome.tabGroups.get(groupId);
      groupCreated = true;
    }
  }

  if (group) {
    await chrome.tabGroups.update(group.id, {
      title: groupTitle,
      ...(profile.group?.color ? { color: profile.group.color as chrome.tabGroups.ColorEnum } : {}),
      ...(profile.group?.collapsed != null ? { collapsed: profile.group.collapsed } : {}),
    });
  }

  const focused = group ? await focusGroup(group.id, profile.group?.focus) : false;

  return {
    type: "ensure_result",
    request_id: req.request_id,
    ok: true,
    created_tabs: created,
    existing_tabs: existing,
    moved_tabs: 0,
    removed_tabs: 0,
    group_created: groupCreated,
    focused,
  };
}

async function focusGroup(groupId: number, focus?: string): Promise<boolean> {
  const tabs = await chrome.tabs.query({ groupId });
  // focus: "first" (default) — last-active / specific id handled in a later MVP.
  const target = tabs[0];
  if (target?.id == null) return false;
  await chrome.tabGroups.update(groupId, { collapsed: false });
  await chrome.tabs.update(target.id, { active: true });
  if (target.windowId != null) await chrome.windows.update(target.windowId, { focused: true });
  return true;
}

export async function focus(req: FocusProfile): Promise<EnsureResult> {
  return {
    type: "ensure_result",
    request_id: req.request_id,
    ok: false,
    error: "focus_profile not implemented yet",
  };
}
