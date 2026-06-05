import type { ProfileSnapshot } from "./protocol";

// Two-way sync (MVP 3): watch a managed group's tab/group events, debounce,
// then emit a snapshot for the host to merge into the file.

const DEBOUNCE_MS = 1000;

export function watchGroup(
  _groupId: number,
  _profileId: string,
  _emit: (snapshot: ProfileSnapshot) => void,
): () => void {
  // Returns an unsubscribe function.
  throw new Error(`MVP 3: group observer not implemented (debounce ${DEBOUNCE_MS}ms)`);
}
