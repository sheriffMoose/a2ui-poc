/** Calls `report(error)` once per distinct surfaceId + code + message: a broken surface re-emits the same error on every render. */
export function onceReporter<E extends { surfaceId?: string; code?: string; message?: string }>(
  report: (error: E) => void,
) {
  const seen = new Set<string>();
  return (error: E) => {
    const key = JSON.stringify([error.surfaceId, error.code, error.message]);
    if (seen.has(key)) return;
    seen.add(key);
    report(error);
  };
}
