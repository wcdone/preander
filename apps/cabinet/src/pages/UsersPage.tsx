import { useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api, ApiError } from '../api';
import { formatDate } from '../format';
import type { User } from '../types';

type Msg = { type: 'success' | 'error'; text: string } | null;

export default function UsersPage() {
  const queryClient = useQueryClient();

  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [roles, setRoles] = useState<string[]>([]);
  const [msg, setMsg] = useState<Msg>(null);

  const usersQuery = useQuery({
    queryKey: ['users'],
    queryFn: () => api.listUsers(),
  });

  const createMutation = useMutation({
    mutationFn: (body: { login: string; password: string; roles: string[] }) => api.createUser(body),
    onSuccess: () => {
      setMsg({ type: 'success', text: 'Пользователь создан' });
      setLogin('');
      setPassword('');
      setRoles([]);
      queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (err) => {
      if (err instanceof ApiError && err.status === 409) {
        setMsg({ type: 'error', text: 'Логин уже занят' });
      } else if (err instanceof ApiError && err.status === 400) {
        setMsg({ type: 'error', text: err.message });
      } else {
        setMsg({ type: 'error', text: err instanceof Error ? err.message : 'Не удалось создать пользователя' });
      }
    },
  });

  function toggleRole(role: string) {
    setRoles((prev) => (prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role]));
  }

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    setMsg(null);
    if (!login.trim() || !password) {
      setMsg({ type: 'error', text: 'Укажите логин и пароль' });
      return;
    }
    createMutation.mutate({ login: login.trim(), password, roles });
  }

  const users = usersQuery.data?.items ?? [];

  return (
    <div className="container">
      <div className="topbar">
        <div>
          <h1>Пользователи</h1>
          <div className="subtitle">Управление доступом к кабинету</div>
        </div>
        <div className="topbar-actions">
          <Link to="/" className="btn">
            ← Назад
          </Link>
        </div>
      </div>

      <div className="panel">
        <h2>Создать пользователя</h2>
        <form className="users-form" onSubmit={handleCreate}>
          <div className="field">
            <label className="label" htmlFor="new-login">
              Логин
            </label>
            <input
              id="new-login"
              className="input"
              type="text"
              value={login}
              autoComplete="off"
              onChange={(e) => setLogin(e.target.value)}
            />
          </div>
          <div className="field">
            <label className="label" htmlFor="new-password">
              Пароль
            </label>
            <input
              id="new-password"
              className="input"
              type="password"
              value={password}
              autoComplete="new-password"
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <div className="field">
            <span className="label">Роли</span>
            <div className="role-checks">
              <label>
                <input type="checkbox" checked={roles.includes('admin')} onChange={() => toggleRole('admin')} />
                admin
              </label>
              <label>
                <input type="checkbox" checked={roles.includes('manager')} onChange={() => toggleRole('manager')} />
                manager
              </label>
            </div>
          </div>
          <button className="btn btn-primary" type="submit" disabled={createMutation.isPending}>
            {createMutation.isPending ? 'Создание…' : 'Создать'}
          </button>
        </form>
        {msg && (
          <div className={`alert ${msg.type === 'success' ? 'alert-success' : 'alert-error'}`} style={{ marginBottom: 0, marginTop: 12 }}>
            {msg.text}
          </div>
        )}
      </div>

      <div className="panel">
        <h2>Список пользователей</h2>
        {usersQuery.error && (
          <div className="alert alert-error">
            {usersQuery.error instanceof ApiError ? usersQuery.error.message : 'Не удалось загрузить пользователей'}
          </div>
        )}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Логин</th>
                <th>Роли</th>
                <th>Отключён</th>
                <th>Создан</th>
                <th>Действия</th>
              </tr>
            </thead>
            <tbody>
              {usersQuery.isLoading ? (
                <tr>
                  <td colSpan={5} className="muted">
                    Загрузка…
                  </td>
                </tr>
              ) : users.length === 0 ? (
                <tr>
                  <td colSpan={5} className="muted">
                    Пользователей нет
                  </td>
                </tr>
              ) : (
                users.map((user) => <UserRow key={user.login} user={user} />)
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function UserRow({ user }: { user: User }) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [roles, setRoles] = useState<string[]>(user.roles ?? []);
  const [password, setPassword] = useState('');
  const [msg, setMsg] = useState<Msg>(null);

  const updateMutation = useMutation({
    mutationFn: (body: { roles?: string[]; password?: string }) => api.updateUser(user.login, body),
    onSuccess: () => {
      setMsg({ type: 'success', text: 'Изменения сохранены' });
      setEditing(false);
      setPassword('');
      queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (err) => {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : 'Не удалось сохранить' });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: () => (user.disabled ? api.enableUser(user.login) : api.disableUser(user.login)),
    onSuccess: () => {
      setMsg({ type: 'success', text: user.disabled ? 'Пользователь включён' : 'Пользователь отключён' });
      queryClient.invalidateQueries({ queryKey: ['users'] });
    },
    onError: (err) => {
      setMsg({ type: 'error', text: err instanceof Error ? err.message : 'Не удалось выполнить действие' });
    },
  });

  function toggleRole(role: string) {
    setRoles((prev) => (prev.includes(role) ? prev.filter((r) => r !== role) : [...prev, role]));
  }

  function handleSave() {
    setMsg(null);
    const body: { roles?: string[]; password?: string } = {};
    body.roles = roles;
    if (password) body.password = password;
    updateMutation.mutate(body);
  }

  return (
    <>
      <tr>
        <td className="mono">{user.login}</td>
        <td>
          <div className="role-badges">
            {(user.roles ?? []).length === 0 ? (
              <span className="muted">—</span>
            ) : (
              (user.roles ?? []).map((r) => (
                <span key={r} className="role-badge">
                  {r}
                </span>
              ))
            )}
          </div>
        </td>
        <td>
          {user.disabled ? (
            <span>
              <span className="badge status-error">да</span>{' '}
              <span className="muted">{user.disabled_at ? formatDate(user.disabled_at) : ''}</span>
            </span>
          ) : (
            <span className="badge status-ok">нет</span>
          )}
        </td>
        <td className="nowrap">{formatDate(user.created_at)}</td>
        <td>
          <div className="row-actions">
            <button
              className="btn"
              onClick={() => {
                setEditing((v) => !v);
                setMsg(null);
              }}
            >
              {editing ? 'Отмена' : 'Изменить'}
            </button>
            <button
              className="btn"
              onClick={() => {
                setMsg(null);
                toggleMutation.mutate();
              }}
              disabled={toggleMutation.isPending}
            >
              {toggleMutation.isPending ? 'Выполнение…' : user.disabled ? 'Включить' : 'Отключить'}
            </button>
          </div>
        </td>
      </tr>
      {editing && (
        <tr>
          <td colSpan={5}>
            <div className="users-form users-form-edit">
              <div className="field">
                <span className="label">Роли</span>
                <div className="role-checks">
                  <label>
                    <input type="checkbox" checked={roles.includes('admin')} onChange={() => toggleRole('admin')} />
                    admin
                  </label>
                  <label>
                    <input type="checkbox" checked={roles.includes('manager')} onChange={() => toggleRole('manager')} />
                    manager
                  </label>
                </div>
              </div>
              <div className="field">
                <span className="label">Новый пароль (необязательно)</span>
                <input
                  className="input"
                  type="password"
                  value={password}
                  autoComplete="new-password"
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              <button className="btn btn-primary" onClick={handleSave} disabled={updateMutation.isPending}>
                {updateMutation.isPending ? 'Сохранение…' : 'Сохранить'}
              </button>
            </div>
          </td>
        </tr>
      )}
      {msg && (
        <tr>
          <td colSpan={5}>
            <div className={`alert ${msg.type === 'success' ? 'alert-success' : 'alert-error'}`} style={{ marginBottom: 0 }}>
              {msg.text}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
