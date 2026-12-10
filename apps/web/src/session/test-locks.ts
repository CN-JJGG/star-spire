import { vi } from "vitest";

/** jsdom has no Web Locks. Mirror exclusive, non-queuing acquisition and release. */
export function mockWebLocks() {
  const held = new Set<string>();
  const request = vi.fn(async (name: string, options: LockOptions, callback: LockGrantedCallback<Promise<void>>) => {
    if (!options.ifAvailable) throw new Error("Expected a non-queuing request");
    if (held.has(name)) return callback(null);
    held.add(name);
    try {
      return await callback({ name, mode: "exclusive" });
    } finally {
      held.delete(name);
    }
  });
  vi.stubGlobal("navigator", Object.create(navigator, { locks: { value: { request } } }));
  return { held, request };
}
