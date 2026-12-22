/** Give jsdom dialogs the modal methods of a browser for the dialog component tests. */

import { vi } from "vitest";

/**
 * Add `showModal` and `close` to every dialog, as a browser has them, and record each call.
 * `showModal` throws for an open dialog, as a browser does. `close` fires the `close` event of
 * an open dialog, as an Escape key or a form close does.
 * Call `restore` after each test.
 */
export function stubDialogMethods() {
  const showModal = vi.fn(function (this: HTMLDialogElement) {
    if (this.open) throw new DOMException("The dialog is already open.", "InvalidStateError");
    this.setAttribute("open", "");
  });
  const close = vi.fn(function (this: HTMLDialogElement) {
    if (!this.open) return;
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  });
  const prototype = HTMLDialogElement.prototype as unknown as Record<string, unknown>;
  Object.defineProperty(prototype, "showModal", { configurable: true, value: showModal });
  Object.defineProperty(prototype, "close", { configurable: true, value: close });
  return {
    close,
    showModal,
    restore() {
      delete prototype.showModal;
      delete prototype.close;
    },
  };
}
