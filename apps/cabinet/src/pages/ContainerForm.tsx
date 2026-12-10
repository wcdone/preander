import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError } from '../api';
import {
  COLLECTIONS,
  MAIN_FIELDS,
  OBJECT_GROUPS,
  type FieldDef,
} from '../containerSchema';
import AddressEditor from './AddressEditor';

interface Props {
  requestId: string;
  onClose: () => void;
  onSaved: () => void;
}

type FieldValue = string | boolean;

interface FormState {
  flat: Record<string, FieldValue>;
  objects: Record<string, Record<string, FieldValue>>;
  collections: Record<string, Record<string, FieldValue>[]>;
}

/** Значение из контейнера → значение для input. */
function toInputValue(field: FieldDef, v: unknown): FieldValue {
  if (field.type === 'boolean') return !!v;
  if (field.type === 'date') return String(v ?? '').slice(0, 10);
  return v == null ? '' : String(v);
}

/** Значение из input → значение для контейнера (undefined = пропустить поле). */
function fromInputValue(field: FieldDef, v: FieldValue): unknown {
  if (field.type === 'boolean') return !!v;
  if (v === '') return undefined;
  if (field.type === 'number') return Number(v);
  // select (gender, typework) — числовые перечисления, сохраняем как int.
  if (field.type === 'select') {
    const n = Number(v);
    return Number.isInteger(n) ? n : v;
  }
  return v;
}

function buildInitialState(main: Record<string, unknown> | undefined): FormState {
  const src = main ?? {};

  const flat: Record<string, FieldValue> = {};
  for (const f of MAIN_FIELDS) flat[f.key] = toInputValue(f, src[f.key]);

  const objects: Record<string, Record<string, FieldValue>> = {};
  for (const g of OBJECT_GROUPS) {
    const obj = (src[g.key] ?? {}) as Record<string, unknown>;
    const fields: Record<string, FieldValue> = {};
    for (const f of g.fields) fields[f.key] = toInputValue(f, obj[f.key]);
    objects[g.key] = fields;
  }

  const collections: Record<string, Record<string, FieldValue>[]> = {};
  for (const c of COLLECTIONS) {
    const arr = Array.isArray(src[c.key]) ? (src[c.key] as Record<string, unknown>[]) : [];
    collections[c.key] = arr.map((item) => {
      const fields: Record<string, FieldValue> = {};
      for (const f of c.fields) fields[f.key] = toInputValue(f, item[f.key]);
      return fields;
    });
  }

  return { flat, objects, collections };
}

export default function ContainerForm({ requestId, onClose, onSaved }: Props) {
  const queryClient = useQueryClient();

  const reqQuery = useQuery({
    queryKey: ['request', requestId],
    queryFn: () => api.getRequest(requestId),
    enabled: !!requestId,
  });

  const [state, setState] = useState<FormState | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (reqQuery.data) {
      setState(buildInitialState(reqQuery.data.container.main));
      setError(null);
    }
  }, [reqQuery.data]);

  if (reqQuery.isLoading || !state || !reqQuery.data) {
    return (
      <div className="modal-overlay" onClick={onClose}>
        <div className="modal" onClick={(e) => e.stopPropagation()}>
          <div className="modal-header">
            <h2>Редактирование контейнера</h2>
            <button className="btn" onClick={onClose}>✕</button>
          </div>
          <div className="modal-body">
            <p className="muted">Загрузка…</p>
          </div>
        </div>
      </div>
    );
  }

  const request = reqQuery.data;

  function setFlat(key: string, v: FieldValue) {
    setState((s) => (s ? { ...s, flat: { ...s.flat, [key]: v } } : s));
  }

  function setObject(groupKey: string, fieldKey: string, v: FieldValue) {
    setState((s) =>
      s
        ? {
            ...s,
            objects: {
              ...s.objects,
              [groupKey]: { ...s.objects[groupKey], [fieldKey]: v },
            },
          }
        : s,
    );
  }

  function setCollectionItem(collKey: string, idx: number, fieldKey: string, v: FieldValue) {
    setState((s) => {
      if (!s) return s;
      const items = s.collections[collKey].map((item, i) =>
        i === idx ? { ...item, [fieldKey]: v } : item,
      );
      return { ...s, collections: { ...s.collections, [collKey]: items } };
    });
  }

  function addCollectionItem(collKey: string, fields: FieldDef[]) {
    setState((s) => {
      if (!s) return s;
      const item: Record<string, FieldValue> = {};
      for (const f of fields) item[f.key] = f.type === 'boolean' ? false : '';
      return {
        ...s,
        collections: { ...s.collections, [collKey]: [...s.collections[collKey], item] },
      };
    });
  }

  function removeCollectionItem(collKey: string, idx: number) {
    setState((s) => {
      if (!s) return s;
      return {
        ...s,
        collections: {
          ...s.collections,
          [collKey]: s.collections[collKey].filter((_, i) => i !== idx),
        },
      };
    });
  }

  function setCollection(collKey: string, items: Record<string, FieldValue>[]) {
    setState((s) => (s ? { ...s, collections: { ...s.collections, [collKey]: items } } : s));
  }

  async function handleSave() {
    if (!state) return;
    setError(null);
    setSaving(true);
    try {
      const main: Record<string, unknown> = { ...(request.container.main ?? {}) };

      for (const f of MAIN_FIELDS) {
        const v = fromInputValue(f, state.flat[f.key]);
        if (v === undefined) delete main[f.key];
        else main[f.key] = v;
      }

      for (const g of OBJECT_GROUPS) {
        const out: Record<string, unknown> = {};
        for (const f of g.fields) {
          const v = fromInputValue(f, state.objects[g.key][f.key]);
          if (v !== undefined) out[f.key] = v;
        }
        if (Object.keys(out).length > 0) main[g.key] = out;
        else delete main[g.key];
      }

      for (const c of COLLECTIONS) {
        const items = state.collections[c.key]
          .map((item) => {
            const out: Record<string, unknown> = {};
            for (const f of c.fields) {
              const v = fromInputValue(f, item[f.key]);
              if (v !== undefined) out[f.key] = v;
            }
            return out;
          })
          .filter((it) => Object.keys(it).length > 0);
        if (items.length > 0) main[c.key] = items;
        else delete main[c.key];
      }

      // reg_id, schema_version, dbrain, addresses и прочие неизвестные поля —
      // не трогаем, они сохраняются из исходного контейнера.
      const container = { ...request.container, main };
      await api.updateRequest(requestId, { version: request.version, container });

      await queryClient.invalidateQueries({ queryKey: ['request', requestId] });
      onSaved();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setError('Конфликт версий: документ изменён другим пользователем. Закройте и обновите данные.');
        await queryClient.invalidateQueries({ queryKey: ['request', requestId] });
      } else {
        setError(err instanceof Error ? err.message : 'Не удалось сохранить');
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Редактирование контейнера</h2>
          <button className="btn" onClick={onClose}>✕</button>
        </div>

        <div className="modal-body">
          {error && <div className="alert alert-error">{error}</div>}

          <div className="form-section">
            <h3>Основные данные</h3>
            <div className="form-grid">
              {MAIN_FIELDS.map((f) => (
                <FieldInput
                  key={f.key}
                  field={f}
                  value={state.flat[f.key]}
                  onChange={(v) => setFlat(f.key, v)}
                />
              ))}
            </div>
          </div>

          {OBJECT_GROUPS.map((g) => {
            const isCollapsible = !!g.collapsible;
            const isOpen = !isCollapsible || !!expanded[g.key];
            return (
              <div className="form-section" key={g.key}>
                {isCollapsible ? (
                  <button
                    type="button"
                    className="form-section-toggle"
                    onClick={() => setExpanded((e) => ({ ...e, [g.key]: !e[g.key] }))}
                  >
                    <span className="toggle-arrow">{isOpen ? '▾' : '▸'}</span>
                    <span>{g.label}</span>
                  </button>
                ) : (
                  <h3>{g.label}</h3>
                )}
                {isOpen && (
                  <div className="form-grid">
                    {g.fields.map((f) => (
                      <FieldInput
                        key={f.key}
                        field={f}
                        value={state.objects[g.key][f.key]}
                        onChange={(v) => setObject(g.key, f.key, v)}
                      />
                    ))}
                  </div>
                )}
              </div>
            );
          })}

          {COLLECTIONS.map((c) => {
            const isCollapsible = !!c.collapsible;
            const isOpen = !isCollapsible || !!expanded[c.key];
            return (
              <div className="form-section" key={c.key}>
                {isCollapsible ? (
                  <button
                    type="button"
                    className="form-section-toggle"
                    onClick={() => setExpanded((e) => ({ ...e, [c.key]: !e[c.key] }))}
                  >
                    <span className="toggle-arrow">{isOpen ? '▾' : '▸'}</span>
                    <span>{c.label}</span>
                  </button>
                ) : (
                  <h3>{c.label}</h3>
                )}
                {isOpen &&
                  (c.custom === 'address' ? (
                    <AddressEditor
                      items={state.collections[c.key]}
                      onChange={(items) => setCollection(c.key, items)}
                    />
                  ) : (
                    <>
                      {state.collections[c.key].map((item, idx) => (
                        <div className="collection-item" key={idx}>
                          <div className="form-grid">
                            {c.fields.map((f) => (
                              <FieldInput
                                key={f.key}
                                field={f}
                                value={item[f.key]}
                                onChange={(v) => setCollectionItem(c.key, idx, f.key, v)}
                              />
                            ))}
                          </div>
                          <button
                            className="btn btn-danger"
                            onClick={() => removeCollectionItem(c.key, idx)}
                          >
                            Удалить
                          </button>
                        </div>
                      ))}
                      <button className="btn" onClick={() => addCollectionItem(c.key, c.fields)}>
                        + Добавить
                      </button>
                    </>
                  ))}
              </div>
            );
          })}
        </div>

        <div className="modal-footer">
          <button className="btn" onClick={onClose}>Отмена</button>
          <button className="btn btn-primary" onClick={handleSave} disabled={saving}>
            {saving ? 'Сохранение…' : 'Сохранить'}
          </button>
        </div>
      </div>
    </div>
  );
}

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: FieldDef;
  value: FieldValue;
  onChange: (v: FieldValue) => void;
}) {
  const requiredClass = field.required ? ' field-required' : '';
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  async function handlePreview() {
    const url = String(value ?? '').trim();
    if (!url || previewing) return;
    setPreviewing(true);
    setPreviewError(null);
    // Открываем вкладку синхронно (в контексте клика), чтобы не сработал popup-блокер.
    const win = window.open('', '_blank');
    if (!win) {
      setPreviewError('Браузер заблокировал всплывающее окно');
      setPreviewing(false);
      return;
    }
    try {
      const blob = await api.previewScan(url);
      win.location.href = URL.createObjectURL(blob);
    } catch (err) {
      win.close();
      setPreviewError(err instanceof Error ? err.message : 'Не удалось загрузить фото');
    } finally {
      setPreviewing(false);
    }
  }

  if (field.type === 'boolean') {
    return (
      <div className={`form-field form-field-checkbox${requiredClass}`}>
        <input
          type="checkbox"
          checked={!!value}
          onChange={(e) => onChange(e.target.checked)}
        />
        <span className="label">{field.label}</span>
      </div>
    );
  }

  if (field.type === 'select') {
    return (
      <div className={`form-field${requiredClass}`}>
        <span className="label">{field.label}</span>
        <select
          className="select"
          value={String(value)}
          onChange={(e) => onChange(e.target.value)}
        >
          <option value="">—</option>
          {field.options?.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      </div>
    );
  }

  if (field.preview) {
    return (
      <div className={`form-field${requiredClass}`}>
        <span className="label">{field.label}</span>
        <div className="field-row">
          <input
            className="input"
            type="text"
            value={String(value)}
            onChange={(e) => onChange(e.target.value)}
          />
          <button
            type="button"
            className="btn"
            onClick={handlePreview}
            disabled={previewing || !String(value).trim()}
          >
            {previewing ? 'Загрузка…' : 'Предпросмотр'}
          </button>
        </div>
        {previewError && <span className="field-error">{previewError}</span>}
      </div>
    );
  }

  const type = field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text';
  return (
    <div className={`form-field${requiredClass}`}>
      <span className="label">{field.label}</span>
      <input
        className="input"
        type={type}
        value={String(value)}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
