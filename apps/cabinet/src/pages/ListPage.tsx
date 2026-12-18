import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api, ApiError } from '../api';
import { useAuthStore } from '../auth';
import { formatDate } from '../format';
import { useListFilterStore } from '../listFilter';
import { statusClass } from '../status';
import { EXT_STATUSES, MAIN_STATUSES, isEditable, isResendable } from '../types';
import type { RequestListItem } from '../types';
import ContainerForm from './ContainerForm';
import ThemeToggle from '../ThemeToggle';

const LIMIT_OPTIONS = [10, 20, 50, 100];

const SORT_FIELDS = [
  { key: 'created_at', label: 'Дата' },
  { key: 'reg_id', label: 'REG_ID' },
  { key: 'status', label: 'Статус' },
  { key: 'creditrequest_id', label: 'CREDITREQUEST_ID' },
] as const;

type SortField = (typeof SORT_FIELDS)[number]['key'];

export default function ListPage() {
  const logout = useAuthStore((s) => s.logout);
  const isAdmin = useAuthStore((s) => s.isAdmin);

  const statuses = useListFilterStore((s) => s.statuses);
  const setStatuses = useListFilterStore((s) => s.setStatuses);
  const dateFrom = useListFilterStore((s) => s.dateFrom);
  const setDateFrom = useListFilterStore((s) => s.setDateFrom);
  const dateTo = useListFilterStore((s) => s.dateTo);
  const setDateTo = useListFilterStore((s) => s.setDateTo);
  const sortBy = useListFilterStore((s) => s.sortBy) as SortField;
  const setSortBy = useListFilterStore((s) => s.setSortBy);
  const sortDir = useListFilterStore((s) => s.sortDir);
  const setSortDir = useListFilterStore((s) => s.setSortDir);
  const limit = useListFilterStore((s) => s.limit);
  const setLimit = useListFilterStore((s) => s.setLimit);

  const [statusOpen, setStatusOpen] = useState(false);
  const [page, setPage] = useState(0);
  const [refreshSec, setRefreshSec] = useState(30);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [resendingId, setResendingId] = useState<string | null>(null);
  const [resendError, setResendError] = useState<string | null>(null);

  const params = useMemo(
    () => ({
      statuses: statuses.length ? statuses : undefined,
      dateFrom: dateFrom || undefined,
      dateTo: dateTo || undefined,
      sort: sortDir,
      sortBy,
      limit,
      offset: page * limit,
    }),
    [statuses, dateFrom, dateTo, sortDir, sortBy, limit, page],
  );

  const query = useQuery({
    queryKey: ['requests', params],
    queryFn: () => api.listRequests(params),
    refetchInterval: refreshSec > 0 ? refreshSec * 1000 : false,
  });

  const total = query.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  function resetPage() {
    setPage(0);
  }

  function toggleStatus(s: string) {
    setStatuses(statuses.includes(s) ? statuses.filter((x) => x !== s) : [...statuses, s]);
    resetPage();
  }

  async function handleResend(id: string) {
    setResendingId(id);
    setResendError(null);
    try {
      await api.resend(id);
      await query.refetch();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setResendError('Конфликт: заявка уже обрабатывается или была изменена.');
        await query.refetch();
      } else {
        setResendError(err instanceof Error ? err.message : 'Не удалось отправить в спутник');
      }
    } finally {
      setResendingId(null);
    }
  }

  const data = query.data?.items ?? [];
  const isLoading = query.isLoading && !query.data;
  const isRefetching = query.isFetching && query.data !== undefined;
  const error = query.error;

  return (
    <div className="container">
      <div className="topbar">
        <div>
          <h1>Кабинет менеджера</h1>
          <div className="subtitle">Заявки</div>
        </div>
        <div className="topbar-actions">
          <button className="btn" onClick={() => query.refetch()} disabled={isRefetching}>
            {isRefetching ? 'Обновление…' : 'Обновить'}
          </button>
          {isAdmin && (
            <Link to="/users" className="btn">
              Пользователи
            </Link>
          )}
          <ThemeToggle />
          <button className="btn" onClick={logout}>
            Выйти
          </button>
        </div>
      </div>

      <div className="sortbar">
        <span className="label" style={{ marginBottom: 0 }}>Сортировка</span>
        {SORT_FIELDS.map((f) => {
          const active = sortBy === f.key;
          return (
            <button
              key={f.key}
              className={`btn${active ? ' btn-primary' : ''}`}
              onClick={() => {
                if (active) {
                  setSortDir(sortDir === 'desc' ? 'asc' : 'desc');
                } else {
                  setSortBy(f.key);
                  setSortDir('desc');
                }
                resetPage();
              }}
            >
              {f.label}
              {active ? (sortDir === 'desc' ? ' ↓' : ' ↑') : ''}
            </button>
          );
        })}
      </div>

      <div className="panel">
        <div className="filters">
          <div className="field">
            <span className="label">Статус</span>
            <button
              type="button"
              className="filter-toggle"
              onClick={() => setStatusOpen((v) => !v)}
            >
              <span className="filter-toggle-text">
                {statuses.length > 0 ? `Выбрано: ${statuses.length}` : 'Все'}
              </span>
              <span className="toggle-arrow">{statusOpen ? '▾' : '▸'}</span>
            </button>
            {statusOpen && (
              <div className="status-checks">
                <div className="status-checks-group">
                  <span className="status-checks-title">Основной путь</span>
                  {MAIN_STATUSES.map((s) => (
                    <label key={s} className="status-check">
                      <input
                        type="checkbox"
                        checked={statuses.includes(s)}
                        onChange={() => toggleStatus(s)}
                      />
                      <span className={`badge ${statusClass(s)}`}>{s}</span>
                    </label>
                  ))}
                </div>
                <div className="status-checks-group">
                  <span className="status-checks-title">Ext-воркер</span>
                  {EXT_STATUSES.map((s) => (
                    <label key={s} className="status-check">
                      <input
                        type="checkbox"
                        checked={statuses.includes(s)}
                        onChange={() => toggleStatus(s)}
                      />
                      <span className={`badge ${statusClass(s)}`}>{s}</span>
                    </label>
                  ))}
                </div>
                {statuses.length > 0 && (
                  <button className="btn" onClick={() => { setStatuses([]); resetPage(); }}>
                    Сбросить
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="field">
            <span className="label">Дата с</span>
            <input className="input" type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); resetPage(); }} />
          </div>

          <div className="field">
            <span className="label">Дата по</span>
            <input className="input" type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); resetPage(); }} />
          </div>

          <div className="field">
            <span className="label">На странице</span>
            <select className="select" value={limit} onChange={(e) => { setLimit(Number(e.target.value)); resetPage(); }}>
              {LIMIT_OPTIONS.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <span className="label">Автообновление, сек</span>
            <input
              className="input"
              type="number"
              min={0}
              step={1}
              style={{ width: 90 }}
              value={refreshSec}
              onChange={(e) => setRefreshSec(Math.max(0, Number(e.target.value) || 0))}
            />
          </div>
        </div>

        {error && (
          <div className="alert alert-error">
            {error instanceof ApiError ? error.message : 'Не удалось загрузить заявки'}
          </div>
        )}
        {resendError && <div className="alert alert-error">{resendError}</div>}

        {editingId && (
          <ContainerForm
            requestId={editingId}
            onClose={() => setEditingId(null)}
            onSaved={() => {
              setEditingId(null);
              query.refetch();
            }}
          />
        )}

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>reg_id</th>
                <th>Статус</th>
                <th>Создана</th>
                <th>creditrequest_id</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr>
                  <td colSpan={6} className="muted">
                    Загрузка…
                  </td>
                </tr>
              ) : data.length === 0 ? (
                <tr>
                  <td colSpan={6} className="muted">
                    Заявок не найдено
                  </td>
                </tr>
              ) : (
                data.map((item: RequestListItem) => (
                  <tr key={item._id}>
                    <td className="mono">
                      <Link to={`/requests/${item._id}`}>{item._id}</Link>
                    </td>
                    <td className="mono">{item.reg_id}</td>
                    <td>
                      <span className={`badge ${statusClass(item.status)}`}>{item.status}</span>
                    </td>
                    <td className="nowrap">{formatDate(item.created_at)}</td>
                    <td className="mono">{item.creditrequest_id ?? '—'}</td>
                    <td>
                      <div className="row-actions">
                        {isResendable(item.status) && (
                          <button
                            className="btn btn-primary"
                            disabled={resendingId === item._id}
                            onClick={() => handleResend(item._id)}
                          >
                            {resendingId === item._id ? 'Отправка…' : 'Отправить в спутник'}
                          </button>
                        )}
                        {isEditable(item.status) && (
                          <button className="btn" onClick={() => setEditingId(item._id)}>
                            Редактировать
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="pagination">
          <button className="btn" disabled={page === 0} onClick={() => setPage((p) => Math.max(0, p - 1))}>
            ← Назад
          </button>
          <span>
            Страница {page + 1} из {totalPages} · Всего: {total}
          </span>
          <button className="btn" disabled={page + 1 >= totalPages} onClick={() => setPage((p) => p + 1)}>
            Вперёд →
          </button>
        </div>
      </div>
    </div>
  );
}
