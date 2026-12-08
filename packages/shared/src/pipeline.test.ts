import { describe, it, expect } from 'vitest';
import { buildCreateBody, buildDbrainBody } from '@preander/shared';

describe('buildCreateBody', () => {
  it('убирает registration_id и schema_version, оставляет прочие поля', () => {
    const body = buildCreateBody({
      registration_id: 'x',
      schema_version: '1',
      name: 'Иван',
    });

    expect(body).not.toHaveProperty('registration_id');
    expect(body).not.toHaveProperty('schema_version');
    expect(body).toHaveProperty('name', 'Иван');
  });
});

describe('buildDbrainBody', () => {
  it('маппит поля контейнера и ответа create', () => {
    const body = buildDbrainBody(
      { registration_id: 'reg-1' },
      { status: 1, id: 42, peopleMainId: 77 },
    );

    expect(body).toEqual({
      reg_id: 'reg-1',
      creditrequest_id: 42,
      peoplemain_id: 77,
      service_answer: {},
    });
  });
});
