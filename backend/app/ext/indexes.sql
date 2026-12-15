-- Срочные индексы для ИСТОЧНИКА (внешняя MySQL: aperkon3_mday).
-- Нужны ext-воркеру. Без них каждая выборка связанных данных — полный скан таблицы.
-- Выполнить на проде/источнике (к источнику доступ read-only — только DBA).
--
-- Приоритет:
--   КРИТИЧНО — №2 и №3: связанные таблицы и http_logs. Без них это полные сканы
--   на каждый батч (при 100 заявок/сек это недопустимо).
--   ЖЕЛАТЕЛЬНО — №1: id уже PK (range-scan по id работает), но composite
--   (current_step, id) убирает лишнюю фильтрацию на больших диапазонах.

-- 1. Пагинация registrations: current_step + id (bulk range-fetch).
CREATE INDEX idx_registrations_step_id ON registrations (current_step, id);

-- 2. Lookup связанных таблиц по registration_id (bulk IN (...)).
CREATE INDEX idx_visitors_registration_id ON visitors (registration_id);
CREATE INDEX idx_registration_params_registration_id ON registration_params (registration_id);
CREATE INDEX idx_registration_agreements_registration_id ON registration_agreements (registration_id);
CREATE INDEX idx_registration_files_registration_id ON registration_files (registration_id);

-- 3. http_logs: выборка обмена create/dbrain по model_id (+ url для фильтра).
CREATE INDEX idx_http_logs_model_id_url ON http_logs (model_id, url);
