// Only on a Mac, before everything else: Cmd is what Ctrl is on a PC, for keys, clicks and the
// wheel. And a Mac's own trackpad pinch goes on zooming, since it says it is Ctrl with the wheel.
"use strict";

for (const kind of [KeyboardEvent, MouseEvent]) {
  const own = Object.getOwnPropertyDescriptor(kind.prototype, "ctrlKey").get;
  Object.defineProperty(kind.prototype, "ctrlKey", { configurable: true, get() { return own.call(this) || this.metaKey; } });
}
document.documentElement.classList.add("mac");
