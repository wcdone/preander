import { describe, it, expect } from 'vitest';
import { buildCreateBody, buildDbrainBody } from '@preander/shared';
import type { Container } from '@preander/shared';

const container: Container = {
  reg_id: 1283863,
  main: {
    product: 'R001',
    surname: 'Тихонов',
    name: 'Валерий',
    scans: [{ type: 1, path: 'https://api.moneyday.su/...' }],
  },
  dbrain: {
    service_answer: {
      dbrain: {
        photos: [{ type: 1, data: { task_id: 'x' } }],
      },
    },
  },
};

describe('buildCreateBody', () => {
  it('create = container.main (анкета целиком)', () => {
    const body = buildCreateBody(container);
    expect(body).toEqual(container.main);
    expect(body).toHaveProperty('product', 'R001');
    expect(body).toHaveProperty('surname', 'Тихонов');
    expect(body).not.toHaveProperty('reg_id');
    expect(body).not.toHaveProperty('dbrain');
  });
});

describe('buildDbrainBody', () => {
  it('маппит reg_id, id → creditrequest_id, peopleMainId → peoplemain_id, service_answer из контейнера', () => {
    const body = buildDbrainBody(container, { status: 1, id: 1219075, peopleMainId: 10352019 });

    expect(body).toEqual({
      reg_id: 1283863,
      creditrequest_id: 1219075,
      peoplemain_id: 10352019,
      service_answer: container.dbrain?.service_answer,
    });
  });

  it('service_answer = {} если dbrain отсутствует в контейнере', () => {
    const body = buildDbrainBody(
      { reg_id: 1, main: {} },
      { status: 1, id: 2, peopleMainId: 3 },
    );
    expect(body.service_answer).toEqual({});
  });
});
