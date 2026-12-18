import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';

/**
 * Состояние фильтра списка заявок. Персистится в sessionStorage, чтобы
 * при переходе на карточку заявки и обратно отбор статусов/дат/сортировка
 * не слетали. Новая вкладка браузера — чистый фильтр.
 */
interface ListFilterState {
  statuses: string[];
  dateFrom: string;
  dateTo: string;
  sortBy: string;
  sortDir: 'asc' | 'desc';
  limit: number;
  setStatuses: (statuses: string[]) => void;
  setDateFrom: (v: string) => void;
  setDateTo: (v: string) => void;
  setSortBy: (v: string) => void;
  setSortDir: (d: 'asc' | 'desc') => void;
  setLimit: (n: number) => void;
}

export const useListFilterStore = create<ListFilterState>()(
  persist(
    (set) => ({
      statuses: [],
      dateFrom: '',
      dateTo: '',
      sortBy: 'created_at',
      sortDir: 'desc',
      limit: 20,
      setStatuses: (statuses) => set({ statuses }),
      setDateFrom: (dateFrom) => set({ dateFrom }),
      setDateTo: (dateTo) => set({ dateTo }),
      setSortBy: (sortBy) => set({ sortBy }),
      setSortDir: (sortDir) => set({ sortDir }),
      setLimit: (limit) => set({ limit }),
    }),
    {
      name: 'cabinet_list_filter',
      storage: createJSONStorage(() => sessionStorage),
    },
  ),
);
