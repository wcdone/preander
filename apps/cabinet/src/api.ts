import { useAuthStore } from './auth';
import type {
  AuditResponse,
  Container,
  DadataCleanResponse,
  DadataSuggestResponse,
  ListParams,
  LoginResponse,
  LogsResponse,
  RequestDoc,
  RequestsListResponse,
  ResendResponse,
  ResetResponse,
  UpdateContainerResponse,
  UpdateUserResponse,
  UsersResponse,
} from './types';

const BASE_URL = '/api/cabinet';

/** Ошибка API с HTTP-статусом (например, 401, 409). */
export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = useAuthStore.getState().token;

  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (options.body) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(`${BASE_URL}${path}`, { ...options, headers });
  } catch (err) {
    throw new ApiError(0, 'Сетевая ошибка: сервер недоступен');
  }

  // 401 → сброс токена и перенаправление на логин.
  if (res.status === 401) {
    useAuthStore.getState().logout();
    throw new ApiError(401, 'Сессия истекла, выполните вход заново');
  }

  if (!res.ok) {
    let message = res.statusText || `Ошибка ${res.status}`;
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* не JSON */
    }
    if (body && typeof body === 'object' && 'error' in body && typeof (body as { error: unknown }).error === 'string') {
      message = (body as { error: string }).error;
    }
    throw new ApiError(res.status, message);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

/** GET запрос, возвращающий бинарный Blob (для предпросмотра фото). */
async function requestBlob(path: string): Promise<Blob> {
  const token = useAuthStore.getState().token;

  const headers: Record<string, string> = {};
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(`${BASE_URL}${path}`, { headers });
  } catch (err) {
    throw new ApiError(0, 'Сетевая ошибка: сервер недоступен');
  }

  if (res.status === 401) {
    useAuthStore.getState().logout();
    throw new ApiError(401, 'Сессия истекла, выполните вход заново');
  }

  if (!res.ok) {
    let message = res.statusText || `Ошибка ${res.status}`;
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* не JSON */
    }
    if (body && typeof body === 'object' && 'error' in body && typeof (body as { error: unknown }).error === 'string') {
      message = (body as { error: string }).error;
    }
    throw new ApiError(res.status, message);
  }

  return res.blob();
}

export const api = {
  login(login: string, password: string): Promise<LoginResponse> {
    return request<LoginResponse>('/login', {
      method: 'POST',
      body: JSON.stringify({ login, password }),
    });
  },

  listRequests(params: ListParams): Promise<RequestsListResponse> {
    const q = new URLSearchParams();
    if (params.statuses && params.statuses.length) {
      params.statuses.forEach((s) => q.append('status', s));
    }
    if (params.dateFrom) q.set('dateFrom', params.dateFrom);
    if (params.dateTo) q.set('dateTo', params.dateTo);
    if (params.limit !== undefined) q.set('limit', String(params.limit));
    if (params.offset !== undefined) q.set('offset', String(params.offset));
    if (params.sort) q.set('sort', params.sort);
    if (params.sortBy) q.set('sortBy', params.sortBy);
    const qs = q.toString();
    return request<RequestsListResponse>(`/requests${qs ? `?${qs}` : ''}`);
  },

  getRequest(id: string): Promise<RequestDoc> {
    return request<RequestDoc>(`/requests/${encodeURIComponent(id)}`);
  },

  getLogs(id: string): Promise<LogsResponse> {
    return request<LogsResponse>(`/requests/${encodeURIComponent(id)}/logs`);
  },

  getAudit(id: string): Promise<AuditResponse> {
    return request<AuditResponse>(`/requests/${encodeURIComponent(id)}/audit`);
  },

  updateRequest(id: string, body: { version: number; container: Container }): Promise<UpdateContainerResponse> {
    return request<UpdateContainerResponse>(`/requests/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify(body),
    });
  },

  resend(id: string): Promise<ResendResponse> {
    return request<ResendResponse>(`/requests/${encodeURIComponent(id)}/resend`, {
      method: 'POST',
    });
  },

  reset(id: string): Promise<ResetResponse> {
    return request<ResetResponse>(`/requests/${encodeURIComponent(id)}/reset`, {
      method: 'POST',
    });
  },

  previewScan(url: string): Promise<Blob> {
    return requestBlob(`/scans/preview?url=${encodeURIComponent(url)}`);
  },

  dadataSuggest(query: string): Promise<DadataSuggestResponse> {
    return request<DadataSuggestResponse>(`/dadata/suggest?query=${encodeURIComponent(query)}`);
  },

  dadataClean(query: string, addressType: number): Promise<DadataCleanResponse> {
    return request<DadataCleanResponse>('/dadata/clean', {
      method: 'POST',
      body: JSON.stringify({ query, address_type: addressType }),
    });
  },

  listUsers(): Promise<UsersResponse> {
    return request<UsersResponse>('/users');
  },

  createUser(body: { login: string; password: string; roles: string[] }): Promise<UpdateUserResponse> {
    return request<UpdateUserResponse>('/users', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  updateUser(login: string, body: { roles?: string[]; password?: string }): Promise<UpdateUserResponse> {
    return request<UpdateUserResponse>(`/users/${encodeURIComponent(login)}`, {
      method: 'PUT',
      body: JSON.stringify(body),
    });
  },

  disableUser(login: string): Promise<UpdateUserResponse> {
    return request<UpdateUserResponse>(`/users/${encodeURIComponent(login)}/disable`, {
      method: 'POST',
    });
  },

  enableUser(login: string): Promise<UpdateUserResponse> {
    return request<UpdateUserResponse>(`/users/${encodeURIComponent(login)}/enable`, {
      method: 'POST',
    });
  },
};
