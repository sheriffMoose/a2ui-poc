// jsdom lacks these browser APIs; HeroUI (Tabs) and ProseMirror (paste) use them.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
globalThis.ClipboardEvent ??= class extends Event {
  clipboardData = null;
} as unknown as typeof ClipboardEvent;
Element.prototype.getAnimations ??= () => [];
