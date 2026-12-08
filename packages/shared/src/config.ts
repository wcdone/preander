import 'dotenv/config';

function int(name: string, def: number): number {
  const raw = process.env[name];
  if (raw == null || raw === '') return def;
  const n = Number(raw);
  return Number.isFinite(n) ? n : def;
}

function str(name: string, def = ''): string {
  return process.env[name] ?? def;
}

function strList(name: string): string[] {
  return str(name)
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

export const config = {
  env: str('NODE_ENV', 'development'),
  logLevel: str('LOG_LEVEL', 'info'),

  mongo: {
    uri: str('MONGO_URI', 'mongodb://localhost:27017'),
    db: str('MONGO_DB', 'preander'),
  },

  api: {
    port: int('API_PORT', 3000),
    ingestToken: str('INGEST_TOKEN', ''),
    ingestIpWhitelist: strList('INGEST_IP_WHITELIST'),
    ingestMaxBodyBytes: int('INGEST_MAX_BODY_BYTES', 1048576),
    ingestRateLimitMax: int('INGEST_RATE_LIMIT_MAX', 60),
    ingestRateLimitWindowMs: int('INGEST_RATE_LIMIT_WINDOW_MS', 60000),
  },

  sputnik: {
    baseUrl: str('SPUTNIK_BASE_URL', 'https://md.sptnk.co'),
    user: str('SPUTNIK_USER', ''),
    pass: str('SPUTNIK_PASS', ''),
  },

  worker: {
    workerId: str('WORKER_ID', 'worker-1'),
    pollIntervalMs: int('WORKER_POLL_INTERVAL_MS', 1000),
    leaseTimeoutMs: int('LEASE_TIMEOUT_MS', 60000),
    transformMaxAttempts: int('TRANSFORM_MAX_ATTEMPTS', 3),
    sendMaxAttempts: int('SEND_MAX_ATTEMPTS', 3),
    httpTimeoutMs: int('HTTP_TIMEOUT_MS', 30000),
    retryDelayMs: int('RETRY_DELAY_MS', 5000),
  },

  cabinet: {
    port: int('CABINET_PORT', 3001),
    // В dev секрет может быть пуст — используем fallback, чтобы логин не падал 500.
    jwtSecret: str('CABINET_JWT_SECRET', 'dev-insecure-secret-change-me'),
    ipWhitelist: strList('CABINET_IP_WHITELIST'),
  },

  retentionDays: int('RETENTION_DAYS', 0),
} as const;

export type Config = typeof config;
