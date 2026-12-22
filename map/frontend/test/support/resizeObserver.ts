/** Replace the ResizeObserver that jsdom lacks, so a test can report an element size. */

import { act } from "@testing-library/react";
import { vi } from "vitest";

/** Record the last observer, so a test can report a width as the browser would. */
export class FakeResizeObserver {
  static last: FakeResizeObserver | null = null;
  observe = vi.fn();
  disconnect = vi.fn();
  constructor(private readonly callback: ResizeObserverCallback) {
    FakeResizeObserver.last = this;
  }
  /** Report one new content width to the observer callback. */
  resize(width: number) {
    act(() =>
      this.callback(
        [{ contentRect: { width } } as ResizeObserverEntry],
        this as unknown as ResizeObserver,
      ),
    );
  }
}

/** Install the fake observer. Call `vi.unstubAllGlobals` after each test. */
export function stubResizeObserver() {
  FakeResizeObserver.last = null;
  vi.stubGlobal("ResizeObserver", FakeResizeObserver);
}
