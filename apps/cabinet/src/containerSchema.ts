/**
 * Схема контейнера (main) для формы визуального редактирования.
 * Источник — формат запроса Спутника (api/rest/request/create).
 *
 * Адреса (addresses) сознательно НЕ включены — вынесены в бэклог (todo.md).
 * dbrain не редактируется (блок результатов распознавания).
 */

export type FieldType = 'text' | 'number' | 'date' | 'boolean' | 'select';

export interface FieldOption {
  value: string;
  label: string;
}

export interface FieldDef {
  key: string;
  label: string;
  type: FieldType;
  required?: boolean;
  options?: FieldOption[];
}

export interface ObjectGroupDef {
  key: string;
  label: string;
  fields: FieldDef[];
}

export interface CollectionDef {
  key: string;
  label: string;
  fields: FieldDef[];
}

const TYPEWORK_OPTIONS: FieldOption[] = [
  { value: '0', label: '0 — постоянная, полный день' },
  { value: '1', label: '1 — постоянная, неполный день' },
  { value: '2', label: '2 — пенсионер' },
  { value: '3', label: '3 — работающий пенсионер' },
  { value: '4', label: '4 — учащийся' },
  { value: '5', label: '5 — ИП' },
  { value: '6', label: '6 — льготный пенсионер' },
  { value: '7', label: '7 — неработающий' },
  { value: '8', label: '8 — самозанятый' },
  { value: '9', label: '9 — другое' },
];

const GENDER_OPTIONS: FieldOption[] = [
  { value: '1', label: '1 — Мужской' },
  { value: '2', label: '2 — Женский' },
];

/** Плоские поля main (в порядке документа). required = красная рамка. */
export const MAIN_FIELDS: FieldDef[] = [
  { key: 'product', label: 'Идентификатор продукта', type: 'text', required: true },
  { key: 'creditsum', label: 'Запрашиваемая сумма', type: 'number', required: true },
  { key: 'creditterm', label: 'Срок кредита', type: 'number', required: true },
  { key: 'creditstake', label: 'Ставка', type: 'number' },
  { key: 'promocode', label: 'Промокод', type: 'text' },
  { key: 'smscode', label: 'Код подписания заявления', type: 'text' },
  { key: 'withoutsms', label: 'Без смс (значение 1)', type: 'number' },
  { key: 'withfunction', label: 'Служебное поле', type: 'number' },
  { key: 'inn', label: 'ИНН', type: 'text' },
  { key: 'snils', label: 'СНИЛС', type: 'text' },
  { key: 'surname', label: 'Фамилия', type: 'text', required: true },
  { key: 'name', label: 'Имя', type: 'text', required: true },
  { key: 'midname', label: 'Отчество', type: 'text' },
  { key: 'birthdate', label: 'Дата рождения', type: 'date', required: true },
  { key: 'birthplace', label: 'Место рождения', type: 'text', required: true },
  { key: 'gender', label: 'Пол', type: 'select', required: true, options: GENDER_OPTIONS },
  { key: 'phone', label: 'Телефон', type: 'text', required: true },
  { key: 'email', label: 'Email', type: 'text' },
  { key: 'series', label: 'Серия паспорта', type: 'text', required: true },
  { key: 'number', label: 'Номер паспорта', type: 'text', required: true },
  { key: 'docdate', label: 'Дата выдачи паспорта', type: 'date', required: true },
  { key: 'docorgcode', label: 'Код подразделения', type: 'text', required: true },
  { key: 'docorg', label: 'Название подразделения', type: 'text', required: true },
  { key: 'typework', label: 'Вид деятельности', type: 'select', required: true, options: TYPEWORK_OPTIONS },
  { key: 'placework', label: 'Место работы', type: 'text' },
  { key: 'occupation', label: 'Должность', type: 'text' },
  { key: 'salary', label: 'Доход', type: 'number', required: true },
  { key: 'extsalary', label: 'Доп. доход', type: 'number' },
  { key: 'expenses', label: 'Расходы', type: 'number' },
  { key: 'phonework', label: 'Телефон рабочий', type: 'text' },
  { key: 'phonework_add', label: 'Телефон добавочный', type: 'text' },
  { key: 'thirdparty_fio', label: 'ФИО третьего лица', type: 'text' },
  { key: 'thirdparty_phone', label: 'Телефон третьего лица', type: 'text' },
  { key: 'consent_thirdparty', label: 'Согласие на взаимодействие с третьими лицами', type: 'boolean', required: true },
  { key: 'consent_recurrent', label: 'Согласие на рекуррентные платежи', type: 'boolean', required: true },
  { key: 'consent_smsinfo', label: 'Согласие на смс-информирование', type: 'boolean' },
  { key: 'consent_pko_agree', label: 'Согласие на запрос БКИ', type: 'boolean', required: true },
];

/** Вложенные объекты main. */
export const OBJECT_GROUPS: ObjectGroupDef[] = [
  {
    key: 'lids',
    label: 'Данные лидогенераторов',
    fields: [
      { key: 'lid_status', label: 'Статус лида', type: 'text' },
      { key: 'utm_source', label: 'Партнёр (utm_source)', type: 'text' },
      { key: 'webmaster_id', label: 'Id вебмастера', type: 'text' },
      { key: 'affiliate_id', label: 'affiliate_id', type: 'text' },
      { key: 'click_id', label: 'Id клика', type: 'text' },
      { key: 'lead_id', label: 'Id лида', type: 'text' },
      { key: 'yandex_metrika_client_id', label: 'Ya.Metrika client_id', type: 'text' },
      { key: 'refer_from', label: 'Источник перехода', type: 'text' },
      { key: 'utm_medium', label: 'Канал кампании', type: 'text' },
      { key: 'utm_term', label: 'Ключевое слово', type: 'text' },
      { key: 'utm_campaign', label: 'Название кампании', type: 'text' },
      { key: 'pixel_sess_id', label: 'Id сессии пикселя', type: 'text' },
      { key: 'pixel_user_dt', label: 'Дата-время пикселя', type: 'text' },
      { key: 'pixel_user_fp', label: 'Отпечаток устройства', type: 'text' },
    ],
  },
  {
    key: 'pledge_auto',
    label: 'Залог авто',
    fields: [
      { key: 'vin', label: 'VIN', type: 'text' },
      { key: 'reg_number', label: 'Регистрационный номер', type: 'text' },
      { key: 'car_brand', label: 'Название авто', type: 'text' },
      { key: 'car_year', label: 'Год выпуска', type: 'number' },
      { key: 'approximate_cost', label: 'Примерная стоимость', type: 'number' },
    ],
  },
  {
    key: 'card',
    label: 'Привязка карты',
    fields: [
      { key: 'card_number_masked', label: 'Маскированный номер карты', type: 'text' },
      { key: 'bank', label: 'Название банка', type: 'text' },
      { key: 'card_ref_id', label: 'Токен карты (эквайер)', type: 'text' },
      { key: 'card_holder', label: 'Держатель карты', type: 'text' },
      { key: 'card_year_end', label: 'Срок действия, год', type: 'number' },
      { key: 'card_month_end', label: 'Срок действия, месяц', type: 'number' },
    ],
  },
  {
    key: 'device_info',
    label: 'Данные устройства',
    fields: [
      { key: 'user_agent', label: 'User-Agent', type: 'text' },
      { key: 'ip_address', label: 'IP-адрес', type: 'text' },
      { key: 'resolution_w', label: 'Разрешение (ширина)', type: 'number' },
      { key: 'resolution_h', label: 'Разрешение (высота)', type: 'number' },
    ],
  },
];

/** Коллекции main. */
export const COLLECTIONS: CollectionDef[] = [
  {
    key: 'services',
    label: 'Услуги (FAST_APPROVE / INSURANCE / TELEMED)',
    fields: [{ key: 'code', label: 'Код услуги', type: 'text' }],
  },
  {
    key: 'scans',
    label: 'Сканы документов',
    fields: [
      { key: 'type', label: 'Тип фото', type: 'number' },
      { key: 'path', label: 'Путь к фото', type: 'text' },
    ],
  },
];
