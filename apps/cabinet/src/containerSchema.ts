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
  preview?: boolean;
}

export interface ObjectGroupDef {
  key: string;
  label: string;
  fields: FieldDef[];
  collapsible?: boolean;
}

export interface CollectionDef {
  key: string;
  label: string;
  fields: FieldDef[];
  collapsible?: boolean;
  /** Специальный рендеринг (addresses — карточки + модалка с Дадатой). */
  custom?: 'address';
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

const SCAN_TYPE_OPTIONS: FieldOption[] = [
  { value: '1', label: '1 — Скан разворота паспорта' },
  { value: '34', label: '34 — Селфи' },
  { value: '36', label: '36 — Страница с пропиской' },
  { value: '9', label: '9 — Скан банковской карты' },
];

export const ADDRESS_TYPE_OPTIONS: FieldOption[] = [
  { value: '0', label: '0 — Адрес регистрации' },
  { value: '1', label: '1 — Адрес проживания' },
  { value: '2', label: '2 — Адрес места работы' },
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
  { key: 'salary', label: 'Доход', type: 'number' },
  { key: 'extsalary', label: 'Доп. доход', type: 'number' },
  { key: 'expenses', label: 'Расходы', type: 'number' },
  { key: 'consent_thirdparty', label: 'Согласие на взаимодействие с третьими лицами', type: 'boolean' },
  { key: 'consent_recurrent', label: 'Согласие на рекуррентные платежи', type: 'boolean' },
  { key: 'consent_smsinfo', label: 'Согласие на смс-информирование', type: 'boolean' },
  { key: 'consent_pko_agree', label: 'Согласие на запрос БКИ', type: 'boolean' },
];

/** Вложенные объекты main. */
export const OBJECT_GROUPS: ObjectGroupDef[] = [
  {
    key: 'lids',
    label: 'Данные лидогенераторов',
    collapsible: true,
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
    key: 'card',
    label: 'Привязка карты',
    collapsible: true,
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
    collapsible: true,
    fields: [
      { key: 'user_agent', label: 'User-Agent', type: 'text' },
      { key: 'ip_address', label: 'IP-адрес', type: 'text' },
      { key: 'resolution_w', label: 'Разрешение (ширина)', type: 'number' },
      { key: 'resolution_h', label: 'Разрешение (высота)', type: 'number' },
    ],
  },
];

/** Поля одного адреса (addresses[]). Редактируются через модалку с Дадатой. */
export const ADDRESS_FIELDS: FieldDef[] = [
  { key: 'index', label: 'Индекс', type: 'text' },
  { key: 'address_type', label: 'Тип адреса', type: 'select', options: ADDRESS_TYPE_OPTIONS },
  { key: 'region_short', label: 'Регион (код)', type: 'text' },
  { key: 'region_name', label: 'Регион', type: 'text' },
  { key: 'region', label: 'Регион (ФИАС)', type: 'text' },
  { key: 'area_name', label: 'Район', type: 'text' },
  { key: 'area', label: 'Район (ФИАС)', type: 'text' },
  { key: 'area_ext', label: 'Район (тип)', type: 'text' },
  { key: 'city_name', label: 'Город', type: 'text' },
  { key: 'city', label: 'Город (ФИАС)', type: 'text' },
  { key: 'city_ext', label: 'Город (тип)', type: 'text' },
  { key: 'place_name', label: 'Нас. пункт', type: 'text' },
  { key: 'place', label: 'Нас. пункт (ФИАС)', type: 'text' },
  { key: 'place_ext', label: 'Нас. пункт (тип)', type: 'text' },
  { key: 'street_name', label: 'Улица', type: 'text' },
  { key: 'street', label: 'Улица (ФИАС)', type: 'text' },
  { key: 'street_ext', label: 'Улица (тип)', type: 'text' },
  { key: 'house', label: 'Дом', type: 'text' },
  { key: 'house_guid', label: 'Дом (ФИАС)', type: 'text' },
  { key: 'corpus', label: 'Корпус', type: 'text' },
  { key: 'building', label: 'Строение', type: 'text' },
  { key: 'flat', label: 'Квартира', type: 'text' },
];

/** Коллекции main. */
export const COLLECTIONS: CollectionDef[] = [
  {
    key: 'services',
    label: 'Услуги (FAST_APPROVE / INSURANCE / TELEMED)',
    collapsible: true,
    fields: [{ key: 'code', label: 'Код услуги', type: 'text' }],
  },
  {
    key: 'scans',
    label: 'Сканы документов',
    collapsible: true,
    fields: [
      { key: 'type', label: 'Тип фото', type: 'select', options: SCAN_TYPE_OPTIONS },
      { key: 'path', label: 'Путь к фото', type: 'text', preview: true },
    ],
  },
  {
    key: 'addresses',
    label: 'Адреса',
    collapsible: true,
    fields: ADDRESS_FIELDS,
    custom: 'address',
  },
];
