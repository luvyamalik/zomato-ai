import { EMPTY_FILTERS, type Filters } from "@/lib/filters";

export const SEARCH_STORAGE_KEY = "zomato-ai-search-v1";

export type StoredSearch = {
  query: string;
  location: string;
  manualFilters: Filters | null;
  filtersOpened: boolean;
  searchStarted: boolean;
  useManualOnRecommend: boolean;
};

export const EMPTY_SEARCH: StoredSearch = {
  query: "",
  location: "",
  manualFilters: null,
  filtersOpened: false,
  searchStarted: false,
  useManualOnRecommend: false,
};

export function loadSearch(): StoredSearch | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.sessionStorage.getItem(SEARCH_STORAGE_KEY);
    if (!raw) {
      return null;
    }
    return normalizeSearch(JSON.parse(raw) as Partial<StoredSearch>);
  } catch {
    return null;
  }
}

export function saveSearch(value: StoredSearch): void {
  if (typeof window === "undefined") {
    return;
  }
  window.sessionStorage.setItem(SEARCH_STORAGE_KEY, JSON.stringify(value));
}

function normalizeSearch(value: Partial<StoredSearch>): StoredSearch {
  return {
    query: typeof value.query === "string" ? value.query : "",
    location: typeof value.location === "string" ? value.location : "",
    manualFilters: normalizeFilters(value.manualFilters),
    filtersOpened: Boolean(value.filtersOpened),
    searchStarted: Boolean(value.searchStarted),
    useManualOnRecommend: Boolean(value.useManualOnRecommend),
  };
}

function normalizeFilters(value: Filters | null | undefined): Filters | null {
  if (!value || typeof value !== "object") {
    return null;
  }
  return {
    budget: typeof value.budget === "string" ? value.budget : EMPTY_FILTERS.budget,
    cuisines: stringList(value.cuisines),
    minRating: typeof value.minRating === "string" ? value.minRating : "",
    distance: typeof value.distance === "string" ? value.distance : "",
    ambience: stringList(value.ambience),
    dietary: stringList(value.dietary),
    service: stringList(value.service),
  };
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];
}
