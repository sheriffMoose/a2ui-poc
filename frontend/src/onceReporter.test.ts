import { expect, test, vi } from 'vitest';
import { onceReporter } from './onceReporter';

test('an identical error is reported once, a different one again', () => {
  const report = vi.fn();
  const on = onceReporter(report);
  const e = { surfaceId: 's', code: 'EXPRESSION_ERROR', message: 'Required' };
  for (let i = 0; i < 20; i++) on({ ...e });
  on({ ...e, message: 'other' });
  expect(report).toHaveBeenCalledTimes(2);
});
