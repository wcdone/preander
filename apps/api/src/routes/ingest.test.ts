import { describe, it, expect } from 'vitest';
import { validateContainer } from './ingest.js';

describe('validateContainer', () => {
  it('null → ok:false, code:400', () => {
    expect(validateContainer(null)).toMatchObject({ ok: false, code: 400 });
  });

  it('{} (без registration_id) → ok:false, code:422', () => {
    expect(validateContainer({})).toMatchObject({ ok: false, code: 422 });
  });

  it('{registration_id:"a"} → ok:true', () => {
    expect(validateContainer({ registration_id: 'a' })).toMatchObject({ ok: true });
  });

  it('{registration_id:"a", schema_version:123} → ok:false, code:422', () => {
    expect(validateContainer({ registration_id: 'a', schema_version: 123 })).toMatchObject({
      ok: false,
      code: 422,
    });
  });
});
