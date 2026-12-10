import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { ADDRESS_FIELDS, ADDRESS_TYPE_OPTIONS } from '../containerSchema';
import type { DadataSuggestion } from '../types';

type FieldValue = string | boolean;
type Item = Record<string, FieldValue>;

const ADDRESS_TYPE_LABELS: Record<string, string> = {
  '0': 'Регистрация',
  '1': 'Проживание',
  '2': 'Место работы',
};

function formatAddress(item: Item): string {
  const parts = [
    item.region_name,
    item.city_name || item.place_name,
    item.street_name,
    item.house ? `д. ${item.house}` : '',
    item.flat ? `кв. ${item.flat}` : '',
  ];
  return parts.filter(Boolean).join(', ') || '—';
}

interface Props {
  items: Item[];
  onChange: (items: Item[]) => void;
}

export default function AddressEditor({ items, onChange }: Props) {
  // null — закрыто; -1 — добавить; >=0 — индекс редактирования.
  const [editing, setEditing] = useState<number | null>(null);
  const [query, setQuery] = useState('');
  const [addressType, setAddressType] = useState('0');
  const [suggestions, setSuggestions] = useState<DadataSuggestion[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const debounceRef = useRef<number | null>(null);

  useEffect(() => () => {
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
  }, []);

  function openEditor(idx: number) {
    setEditing(idx);
    setError(null);
    setSuggestions([]);
    setShowSuggestions(false);
    if (idx === -1) {
      setQuery('');
      setAddressType('0');
    } else {
      const item = items[idx];
      setQuery(formatAddress(item));
      setAddressType(String(item.address_type ?? '0'));
    }
  }

  function onQueryChange(v: string) {
    setQuery(v);
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
    if (v.trim().length < 3) {
      setSuggestions([]);
      setShowSuggestions(false);
      return;
    }
    debounceRef.current = window.setTimeout(async () => {
      try {
        const res = await api.dadataSuggest(v);
        setSuggestions(res.suggestions);
        setShowSuggestions(true);
      } catch {
        /* игнорируем сетевые ошибки подсказок */
      }
    }, 300);
  }

  async function handleSave() {
    setError(null);
    if (!query.trim()) {
      setError('Введите адрес');
      return;
    }
    setSaving(true);
    try {
      const res = await api.dadataClean(query, Number(addressType));
      if (res.errors.length > 0) {
        setError(`Адрес не прошёл валидацию — не заполнено: ${res.errors.join(', ')}`);
        return;
      }
      const item: Item = {};
      for (const f of ADDRESS_FIELDS) {
        const v = res.address[f.key];
        item[f.key] = v == null ? '' : String(v);
      }
      const next =
        editing === -1
          ? [...items, item]
          : items.map((it, i) => (i === editing ? item : it));
      onChange(next);
      setEditing(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось проверить адрес');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      {items.length === 0 ? (
        <p className="muted">Адресов нет</p>
      ) : (
        items.map((item, idx) => (
          <div className="address-card" key={idx}>
            <div className="address-card-main">
              <span className="badge">{ADDRESS_TYPE_LABELS[String(item.address_type)] ?? '—'}</span>
              <span className="address-card-text">{formatAddress(item)}</span>
            </div>
            <div className="address-card-actions">
              <button className="btn" onClick={() => openEditor(idx)}>
                Редактировать
              </button>
              <button
                className="btn btn-danger"
                onClick={() => onChange(items.filter((_, i) => i !== idx))}
              >
                Удалить
              </button>
            </div>
          </div>
        ))
      )}

      <button className="btn" onClick={() => openEditor(-1)}>
        + Добавить адрес
      </button>

      {editing !== null && (
        <div className="modal-overlay" onClick={() => setEditing(null)}>
          <div className="modal modal-sm" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>{editing === -1 ? 'Добавление адреса' : 'Редактирование адреса'}</h2>
              <button className="btn" onClick={() => setEditing(null)}>✕</button>
            </div>
            <div className="modal-body">
              {error && <div className="alert alert-error">{error}</div>}

              <div className="form-field">
                <span className="label">Адрес</span>
                <div className="suggest-wrap">
                  <input
                    className="input"
                    type="text"
                    value={query}
                    autoFocus
                    placeholder="Начните вводить адрес…"
                    onChange={(e) => onQueryChange(e.target.value)}
                  />
                  {showSuggestions && suggestions.length > 0 && (
                    <ul className="suggest-list">
                      {suggestions.map((s) => (
                        <li key={s.value}>
                          <button
                            type="button"
                            className="suggest-item"
                            onMouseDown={(e) => e.preventDefault()}
                            onClick={() => {
                              setQuery(s.value);
                              setShowSuggestions(false);
                            }}
                          >
                            {s.value}
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <div className="form-field" style={{ marginTop: 12 }}>
                <span className="label">Тип адреса</span>
                <select
                  className="select"
                  value={addressType}
                  onChange={(e) => setAddressType(e.target.value)}
                >
                  {ADDRESS_TYPE_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="modal-footer">
              <button className="btn" onClick={() => setEditing(null)}>Отмена</button>
              <button className="btn btn-primary" onClick={handleSave} disabled={saving}>
                {saving ? 'Проверка…' : 'Сохранить'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
