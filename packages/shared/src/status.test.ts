import { describe, it, expect } from 'vitest';
import {
  CLAIMABLE_STATUSES,
  isResendable,
  RESENDABLE_STATUSES,
  Status,
} from '@preander/shared';

describe('status model', () => {
  it('CLAIMABLE_STATUSES содержит «новая» и «повторная подготовка»', () => {
    expect(CLAIMABLE_STATUSES).toContain('новая');
    expect(CLAIMABLE_STATUSES).toContain('повторная подготовка');
  });

  it('isResendable корректно различает статусы', () => {
    expect(isResendable('ошибка подготовки')).toBe(true);
    expect(isResendable('новая')).toBe(false);
  });

  it('RESENDABLE_STATUSES содержит ровно 4 статуса ошибок', () => {
    expect(RESENDABLE_STATUSES).toHaveLength(4);
    expect(RESENDABLE_STATUSES).toContain(Status.PREPARE_ERROR);
    expect(RESENDABLE_STATUSES).toContain(Status.TRANSFORM_ERROR);
    expect(RESENDABLE_STATUSES).toContain(Status.SPUTNIK_VALIDATION_ERROR);
    expect(RESENDABLE_STATUSES).toContain(Status.SPUTNIK_TRANSFER_ERROR);
  });
});
