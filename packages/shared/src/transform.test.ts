import { describe, it, expect } from 'vitest';
import { runTransforms, transforms } from '@preander/shared';
import type { Container } from '@preander/shared';

describe('runTransforms', () => {
  it('возвращает ok:true и по шагу на каждый зарегистрированный transform со status:ok', async () => {
    const container: Container = { reg_id: 1283863, main: { name: 'Иван' } };
    const res = await runTransforms(container, 1);

    expect(res.ok).toBe(true);
    expect(res.steps).toHaveLength(transforms.length);
    for (const step of res.steps) {
      expect(step.status).toBe('ok');
      expect(step.attempt).toBe(1);
    }
  });
});
