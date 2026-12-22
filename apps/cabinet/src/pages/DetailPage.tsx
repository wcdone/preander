import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError } from '../api';
import { formatDate, prettyJson } from '../format';
import { statusClass } from '../status';
import { isEditable, isErrorStatus, isResendable, isResettable } from '../types';
import type { Container, LogItem } from '../types';
import type { AuditItem } from '../types';
import ContainerForm from './ContainerForm';
import ThemeToggle from '../ThemeToggle';

export default function DetailPage() {
  const { id = '' } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const reqQuery = useQuery({
    queryKey: ['request', id],
    queryFn: () => api.getRequest(id),
    enabled: !!id,
  });

  const logsQuery = useQuery({
    queryKey: ['logs', id],
    queryFn: () => api.getLogs(id),
    enabled: !!id,
  });

  const auditQuery = useQuery({
    queryKey: ['audit', id],
    queryFn: () => api.getAudit(id),
    enabled: !!id,
  });

  const [containerText, setContainerText] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveOk, setSaveOk] = useState<string | null>(null);

  const [resending, setResending] = useState(false);
  const [resendError, setResendError] = useState<string | null>(null);
  const [resendOk, setResendOk] = useState<string | null>(null);

  const [resetting, setResetting] = useState(false);
  const [resetError, setResetError] = useState<string | null>(null);
  const [resetOk, setResetOk] = useState<string | null>(null);

  const [editingContainer, setEditingContainer] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [logsOpen, setLogsOpen] = useState(false);
  const [auditOpen, setAuditOpen] = useState(false);

  const request = reqQuery.data;

  useEffect(() => {
    if (request) {
      setContainerText(JSON.stringify(request.container ?? {}, null, 2));
      setSaveError(null);
      setSaveOk(null);
    }
  }, [request]);

  async function handleSave() {
    if (!request) return;
    setSaveError(null);
    setSaveOk(null);

    let parsed: Container;
    try {
      parsed = JSON.parse(containerText) as Container;
    } catch {
      setSaveError('Некорректный JSON — проверьте синтаксис контейнера');
      return;
    }

    setSaving(true);
    try {
      await api.updateRequest(id, { version: request.version, container: parsed });
      setSaveOk('Контейнер сохранён');
      await queryClient.invalidateQueries({ queryKey: ['request', id] });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setSaveError('Конфликт версий: документ был изменён другим пользователем. Данные перезагружены.');
        await queryClient.invalidateQueries({ queryKey: ['request', id] });
      } else {
        setSaveError(err instanceof Error ? err.message : 'Не удалось сохранить');
      }
    } finally {
      setSaving(false);
    }
  }

  async function handleResend() {
    setResendError(null);
    setResendOk(null);
    setResending(true);
    try {
      const res = await api.resend(id);
      setResendOk(`Заявка отправлена в спутник. Статус: ${res.status}`);
      await queryClient.invalidateQueries({ queryKey: ['request', id] });
      await queryClient.invalidateQueries({ queryKey: ['logs', id] });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setResendError('Конфликт: заявка уже обрабатывается или была изменена.');
        await queryClient.invalidateQueries({ queryKey: ['request', id] });
      } else {
        setResendError(err instanceof Error ? err.message : 'Не удалось отправить в спутник');
      }
    } finally {
      setResending(false);
    }
  }

  async function handleReset() {
    setResetError(null);
    setResetOk(null);
    setResetting(true);
    try {
      const res = await api.reset(id);
      setResetOk(`Заявка сброшена. Статус: ${res.status}`);
      await queryClient.invalidateQueries({ queryKey: ['request', id] });
      await queryClient.invalidateQueries({ queryKey: ['logs', id] });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setResetError('Конфликт: заявка уже не в этом статусе.');
        await queryClient.invalidateQueries({ queryKey: ['request', id] });
      } else {
        setResetError(err instanceof Error ? err.message : 'Не удалось сбросить заявку');
      }
    } finally {
      setResetting(false);
    }
  }

  async function handleRefresh() {
    setRefreshing(true);
    try {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['request', id] }),
        queryClient.invalidateQueries({ queryKey: ['logs', id] }),
      ]);
    } finally {
      setRefreshing(false);
    }
  }

  if (reqQuery.isLoading) {
    return (
      <div className="container">
        <p className="muted">Загрузка…</p>
      </div>
    );
  }

  if (reqQuery.error || !request) {
    return (
      <div className="container">
        <div className="alert alert-error">
          {reqQuery.error instanceof ApiError
            ? reqQuery.error.message
            : 'Заявка не найдена или произошла ошибка'}
        </div>
        <Link to="/" className="btn">
          ← Назад к списку
        </Link>
      </div>
    );
  }

  const editable = isEditable(request.status);
  const resendable = isResendable(request.status);
  const resettable = isResettable(request.status);
  const logs = logsQuery.data?.items ?? [];
  const audit = auditQuery.data?.items ?? [];
  const transformation = request.transformation ?? [];
  const stepErrors = extractStepErrors(logs);

  return (
    <div className="container">
      <div className="topbar">
        <div>
          <h1>Заявка {request.reg_id}</h1>
          <div className="subtitle mono">{request._id}</div>
        </div>
        <div className="topbar-actions">
          <button className="btn" onClick={handleRefresh} disabled={refreshing}>
            {refreshing ? 'Обновление…' : 'Обновить'}
          </button>
          {resettable && (
            <button className="btn" onClick={handleReset} disabled={resetting}>
              {resetting ? 'Сброс…' : 'Сбросить'}
            </button>
          )}
          <ThemeToggle />
          <button className="btn" onClick={() => navigate(-1)}>
            ← Назад
          </button>
        </div>
      </div>

      {resendError && <div className="alert alert-error">{resendError}</div>}
      {resendOk && <div className="alert alert-success">{resendOk}</div>}
      {resetError && <div className="alert alert-error">{resetError}</div>}
      {resetOk && <div className="alert alert-success">{resetOk}</div>}

      {editingContainer && (
        <ContainerForm
          requestId={id}
          onClose={() => setEditingContainer(false)}
          onSaved={() => setEditingContainer(false)}
        />
      )}

      <div className="panel">
        <h2>Основные поля</h2>
        <div className="kv">
          <span className="k">ID</span>
          <span className="v mono">{request._id}</span>

          <span className="k">reg_id</span>
          <span className="v mono">{request.reg_id}</span>

          <span className="k">Статус</span>
          <span className="v">
            <span className={`badge ${statusClass(request.status)}`}>{request.status}</span>
          </span>

          <span className="k">schema_version</span>
          <span className="v mono">{request.schema_version ?? '—'}</span>

          <span className="k">creditrequest_id</span>
          <span className="v mono">{request.creditrequest_id ?? '—'}</span>

          <span className="k">peopleMainId</span>
          <span className="v mono">{request.peopleMainId ?? '—'}</span>

          <span className="k">locked_by</span>
          <span className="v mono">{request.locked_by ?? '—'}</span>

          <span className="k">locked_at</span>
          <span className="v">{formatDate(request.locked_at)}</span>

          <span className="k">attempt</span>
          <span className="v mono">{request.attempt}</span>

          <span className="k">version</span>
          <span className="v mono">{request.version}</span>

          <span className="k">created_at</span>
          <span className="v">{formatDate(request.created_at)}</span>

          <span className="k">updated_at</span>
          <span className="v">{formatDate(request.updated_at)}</span>
        </div>
      </div>

      {isErrorStatus(request.status) && (
        <div className="panel">
          <h2>Ошибка</h2>
          <div className="kv" style={{ marginBottom: 12 }}>
            <span className="k">Статус</span>
            <span className="v">
              <span className={`badge ${statusClass(request.status)}`}>{request.status}</span>
            </span>
          </div>

          {request.last_error && (
            <div className="muted" style={{ marginBottom: 12 }}>
              {request.last_error}
            </div>
          )}

          {stepErrors.length === 0 ? (
            <p className="muted">Нет данных о неудачных запросах</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {stepErrors.map((e) => (
                <div key={e.step} className="error-step">
                  <div className="mono" style={{ fontWeight: 600, marginBottom: 4 }}>
                    {e.step}
                  </div>
                  <div style={{ marginBottom: 4 }}>
                    Code <span className="mono">{e.http_code ?? '—'}</span>
                  </div>
                  <div className="muted" style={{ fontSize: 12, marginBottom: 4 }}>Response</div>
                  <div className="log-body">{prettyJson(e.body)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="panel">
        <h2>Контейнер</h2>
        <textarea
          className="textarea"
          value={containerText}
          spellCheck={false}
          readOnly={!editable}
          onChange={(e) => setContainerText(e.target.value)}
        />
        {editable && (
          <div className="toolbar" style={{ marginTop: 12, marginBottom: 0 }}>
            <button className="btn" onClick={() => setEditingContainer(true)}>
              Редактировать контейнер
            </button>
            {resendable && (
              <button className="btn btn-primary" onClick={handleResend} disabled={resending}>
                {resending ? 'Отправка…' : 'Отправить в спутник'}
              </button>
            )}
            <button className="btn btn-primary" onClick={handleSave} disabled={saving}>
              {saving ? 'Сохранение…' : 'Сохранить'}
            </button>
            <span className="muted" style={{ fontSize: 12 }}>
              Текущая версия: {request.version}
            </span>
          </div>
        )}
        {saveError && <div className="alert alert-error" style={{ marginTop: 12, marginBottom: 0 }}>{saveError}</div>}
        {saveOk && <div className="alert alert-success" style={{ marginTop: 12, marginBottom: 0 }}>{saveOk}</div>}
      </div>

      <div className="panel">
        <h2>Трансформация</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Шаг</th>
                <th>Статус</th>
                <th>Ошибка</th>
                <th>Дата</th>
                <th>Попытка</th>
                <th>Длительность, мс</th>
              </tr>
            </thead>
            <tbody>
              {transformation.length === 0 ? (
                <tr>
                  <td colSpan={6} className="muted">
                    Нет шагов
                  </td>
                </tr>
              ) : (
                transformation.map((step, i) => (
                  <tr key={`${step.name}-${i}`}>
                    <td className="mono">{step.name}</td>
                    <td>
                      <span className={`badge ${step.status === 'ok' ? 'status-ok' : 'status-error'}`}>
                        {step.status}
                      </span>
                    </td>
                    <td className="muted">{step.error ?? '—'}</td>
                    <td className="nowrap">{formatDate(step.executed_at)}</td>
                    <td className="mono">{step.attempt}</td>
                    <td className="mono">{step.duration_ms ?? '—'}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel">
        <button
          type="button"
          className="panel-toggle"
          onClick={() => setLogsOpen((v) => !v)}
        >
          <span className="toggle-arrow">{logsOpen ? '▾' : '▸'}</span>
          <h2>Лог обмена</h2>
        </button>
        {logsOpen &&
          (logsQuery.isLoading ? (
            <p className="muted">Загрузка…</p>
          ) : logs.length === 0 ? (
            <p className="muted">Записей нет</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Дата</th>
                    <th>Система</th>
                    <th>Шаг</th>
                    <th>Направление</th>
                    <th>Метод</th>
                    <th>URL</th>
                    <th>HTTP</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((log) => (
                    <LogRow key={log._id} log={log} />
                  ))}
                </tbody>
              </table>
            </div>
          ))}
      </div>

      <div className="panel">
        <button
          type="button"
          className="panel-toggle"
          onClick={() => setAuditOpen((v) => !v)}
        >
          <span className="toggle-arrow">{auditOpen ? '▾' : '▸'}</span>
          <h2>Журнал действий</h2>
        </button>
        {auditOpen &&
          (auditQuery.isLoading ? (
            <p className="muted">Загрузка…</p>
          ) : audit.length === 0 ? (
            <p className="muted">Действий нет</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Время</th>
                    <th>Кто</th>
                    <th>Действие</th>
                    <th>Переход</th>
                    <th>Версия</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.map((a: AuditItem) => (
                    <tr key={a._id}>
                      <td className="nowrap">{formatDate(a.created_at)}</td>
                      <td className="mono">{a.actor}</td>
                      <td>{actionLabel(a.action)}</td>
                      <td className="mono">
                        {a.from_status && a.to_status
                          ? `${a.from_status} → ${a.to_status}`
                          : '—'}
                      </td>
                      <td className="mono">{a.version ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
      </div>
    </div>
  );
}

interface StepError {
  step: string;
  http_code: number | null;
  body: unknown;
}

/**
 * Извлекает из логов последний неудачный ответ по каждому шагу (create/dbrain).
 * «Неудачный» = не-2xx HTTP-код, либо body.status === 0 (ошибка валидации Спутника).
 * Логи приходят отсортированными по created_at, поэтому перезапись даёт последний.
 */
function extractStepErrors(logs: LogItem[]): StepError[] {
  const byStep = new Map<string, { http_code: number | null; body: unknown }>();
  for (const log of logs) {
    if (log.system !== 'sputnik' || log.direction !== 'response') continue;
    const code = log.http_code;
    const is2xx = code != null && code >= 200 && code < 300;
    const body = log.body as { status?: unknown } | null;
    const bodyStatusZero =
      body != null && typeof body === 'object' && !Array.isArray(body) && body.status === 0;
    if (!is2xx || bodyStatusZero) {
      byStep.set(log.step, { http_code: code, body: log.body });
    }
  }
  return Array.from(byStep.entries()).map(([step, v]) => ({ step, ...v }));
}

function actionLabel(action: string): string {
  switch (action) {
    case 'created':
      return 'Создание';
    case 'status_changed':
      return 'Смена статуса';
    case 'container_updated':
      return 'Изменение контейнера';
    default:
      return action;
  }
}

function LogRow({ log }: { log: LogItem }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr>
        <td className="nowrap">{formatDate(log.created_at)}</td>
        <td className="mono">{log.system}</td>
        <td className="mono">{log.step}</td>
        <td className="mono">{log.direction}</td>
        <td className="mono">{log.method}</td>
        <td className="mono" style={{ maxWidth: 320, wordBreak: 'break-all' }}>
          {log.url}
        </td>
        <td className="mono">{log.http_code ?? '—'}</td>
        <td>
          <button className="btn" style={{ padding: '4px 8px', fontSize: 12 }} onClick={() => setOpen((o) => !o)}>
            {open ? 'Скрыть' : 'Детали'}
          </button>
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={8}>
            <div className="log-body">
              <div>Заголовки:</div>
              {prettyJson(log.headers)}
              <div style={{ marginTop: 8 }}>Тело:</div>
              {prettyJson(log.body)}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
