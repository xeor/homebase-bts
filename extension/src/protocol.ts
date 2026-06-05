// Wire protocol. Mirror of schema/native-messaging.schema.json and
// cli/src/browser_manager/protocol.py. Keep all three in sync.

export interface ProfileTab {
  id?: string;
  url: string;
  title?: string;
  pinned?: boolean;
}

export interface Profile {
  schema: 1;
  id: string;
  title?: string;
  group?: { title?: string; color?: string; collapsed?: boolean; focus?: string };
  tabs: ProfileTab[];
}

export interface EnsureProfile {
  type: "ensure_profile";
  request_id: string;
  profile: Profile;
}

export interface FocusProfile {
  type: "focus_profile";
  request_id: string;
  profile_id: string;
}

export interface SnapshotRequest {
  type: "snapshot_request";
  request_id: string;
  profile_id: string;
}

export interface StartWatch {
  type: "start_watch";
  request_id: string;
  profile_id: string;
  group_title: string;
}

export interface StopWatch {
  type: "stop_watch";
  profile_id: string;
}

export interface SnapshotTab {
  browser_tab_id: number;
  url: string;
  managed_url?: string;
  title?: string;
  pinned?: boolean;
  active?: boolean;
  index: number;
}

export interface SnapshotGroup {
  title?: string;
  color?: string;
  collapsed?: boolean;
}

export interface ProfileSnapshot {
  type: "profile_snapshot";
  request_id?: string;
  profile_id: string;
  browser: string;
  window_id?: number;
  group_id?: number;
  group?: SnapshotGroup;
  tabs: SnapshotTab[];
}

export interface EnsureResult {
  type: "ensure_result";
  request_id: string;
  ok: boolean;
  error?: string;
  created_tabs?: number;
  existing_tabs?: number;
  moved_tabs?: number;
  removed_tabs?: number;
  group_created?: boolean;
  focused?: boolean;
}

export type HostMessage = EnsureProfile | FocusProfile | SnapshotRequest | StartWatch | StopWatch;
export type ExtensionMessage = ProfileSnapshot | EnsureResult;
