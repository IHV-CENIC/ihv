/** Read the state updates that a component sends to a React state setter mock. */

import type { SetStateAction } from "react";
import { expect } from "vitest";

/** Return the one update function that a setter received. */
export function onlyUpdate<T>(setter: {
  mock: { calls: [SetStateAction<T>][] };
}): (current: T) => T {
  expect(setter.mock.calls).toHaveLength(1);
  const update = setter.mock.calls[0][0];
  if (typeof update !== "function") throw new Error("expected an update function");
  return update as (current: T) => T;
}

/** Apply an update to a state, and check that the update left its input unchanged. */
export function applyUpdate<T>(update: (current: T) => T, current: T): T {
  const before = JSON.stringify(current);
  const next = update(current);
  expect(JSON.stringify(current)).toBe(before);
  return next;
}
