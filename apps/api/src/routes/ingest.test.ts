import { describe, it, expect } from 'vitest';
import { validateContainer } from './ingest.js';

describe('validateContainer', () => {
  it('null → ok:false, code:400', () => {
    expect(validateContainer(null)).toMatchObject({ ok: false, code: 400 });
  });

  it('{} (без reg_id и main) → ok:false, code:422', () => {
    expect(validateContainer({})).toMatchObject({ ok: false, code: 422 });
  });

  it('{reg_id:"str"} (reg_id не число) → ok:false, code:422', () => {
    expect(validateContainer({ reg_id: 'a', main: {} })).toMatchObject({ ok: false, code: 422 });
  });

  it('{reg_id:1} (без main) → ok:false, code:422', () => {
    expect(validateContainer({ reg_id: 1 })).toMatchObject({ ok: false, code: 422 });
  });

  it('{reg_id:1, main:{}} → ok:true', () => {
    expect(validateContainer({ reg_id: 1, main: {} })).toMatchObject({ ok: true });
  });

  it('полный контейнер с dbrain → ok:true', () => {
    expect(
      validateContainer({
        reg_id: 1283863,
        main: { product: 'R001' },
        dbrain: { service_answer: { dbrain: { photos: [] } } },
      }),
    ).toMatchObject({ ok: true });
  });

  it('{reg_id:1, main:{}, schema_version:123} → ok:false, code:422', () => {
    expect(validateContainer({ reg_id: 1, main: {}, schema_version: 123 })).toMatchObject({
      ok: false,
      code: 422,
    });
  });
});
