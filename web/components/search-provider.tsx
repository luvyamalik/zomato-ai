"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import {
  EMPTY_FILTERS,
  parseFiltersFromQuery,
  type Filters,
} from "@/lib/filters";
import {
  EMPTY_SEARCH,
  loadSearch,
  saveSearch,
  type StoredSearch,
} from "@/lib/search-storage";

type SearchSnapshot = StoredSearch & { ready: boolean };

type SearchContextValue = {
  ready: boolean;
  query: string;
  location: string;
  locations: string[];
  locationsError: string;
  inferredFilters: Filters;
  manualFilters: Filters | null;
  filters: Filters;
  filtersOpened: boolean;
  searchStarted: boolean;
  setQuery: (query: string) => void;
  setLocation: (location: string) => void;
  setManualFilters: (filters: Filters) => void;
  resetFilters: () => void;
  openAdvancedFilters: (nextQuery?: string) => void;
  startRecommendations: (useManualFilters: boolean) => void;
};

const SearchContext = createContext<SearchContextValue | null>(null);

const SERVER_SNAPSHOT: SearchSnapshot = { ...EMPTY_SEARCH, ready: false };

let clientSnapshot: SearchSnapshot | null = null;
const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function getServerSnapshot(): SearchSnapshot {
  return SERVER_SNAPSHOT;
}

function getSnapshot(): SearchSnapshot {
  if (clientSnapshot === null) {
    clientSnapshot = { ...(loadSearch() ?? EMPTY_SEARCH), ready: true };
  }
  return clientSnapshot;
}

function updateSearch(patch: Partial<StoredSearch> | ((current: StoredSearch) => StoredSearch)) {
  const current = getSnapshot();
  const nextStored =
    typeof patch === "function"
      ? patch(current)
      : { ...current, ...patch };
  const stored: StoredSearch = {
    query: nextStored.query,
    location: nextStored.location,
    manualFilters: nextStored.manualFilters,
    filtersOpened: nextStored.filtersOpened,
    searchStarted: nextStored.searchStarted,
    useManualOnRecommend: nextStored.useManualOnRecommend,
  };
  clientSnapshot = { ...stored, ready: true };
  saveSearch(stored);
  emit();
}

export function SearchProvider({ children }: { children: ReactNode }) {
  const search = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
  const [locations, setLocations] = useState<string[]>([]);
  const [locationsError, setLocationsError] = useState("");

  const inferredFilters = useMemo(() => parseFiltersFromQuery(search.query), [search.query]);

  useEffect(() => {
    fetch("/backend/api/locations")
      .then(async (response) => {
        if (!response.ok) {
          throw new Error("Could not load catalog locations.");
        }
        return response.json() as Promise<{ locations?: string[] }>;
      })
      .then((payload) => {
        const names = payload.locations ?? [];
        setLocations(names);
        const current = getSnapshot().location;
        if (current && names.includes(current)) {
          return;
        }
        updateSearch({
          location: names.find((name) => name === "Indiranagar") || names[0] || "",
        });
      })
      .catch((error: Error) => setLocationsError(error.message));
  }, []);

  const setQuery = useCallback((value: string) => {
    updateSearch((current) => ({
      ...current,
      query: value,
      manualFilters: value !== current.query ? null : current.manualFilters,
    }));
  }, []);

  const setLocation = useCallback((value: string) => {
    updateSearch({ location: value });
  }, []);

  const setManualFilters = useCallback((value: Filters) => {
    updateSearch({
      manualFilters: value,
      useManualOnRecommend: true,
    });
  }, []);

  const resetFilters = useCallback(() => {
    updateSearch({
      manualFilters: { ...EMPTY_FILTERS },
      useManualOnRecommend: true,
    });
  }, []);

  const openAdvancedFilters = useCallback((nextQuery?: string) => {
    updateSearch((current) => {
      const source = nextQuery ?? current.query;
      return {
        ...current,
        query: source,
        filtersOpened: true,
        manualFilters: current.manualFilters ?? parseFiltersFromQuery(source),
        useManualOnRecommend: true,
      };
    });
  }, []);

  const startRecommendations = useCallback((useManualFilters: boolean) => {
    updateSearch((current) => ({
      ...current,
      searchStarted: true,
      useManualOnRecommend: useManualFilters,
      filtersOpened: useManualFilters ? current.filtersOpened : false,
    }));
  }, []);

  const value = useMemo(
    () => ({
      ready: search.ready,
      query: search.query,
      location: search.location,
      locations,
      locationsError,
      inferredFilters,
      manualFilters: search.manualFilters,
      filters:
        search.manualFilters && search.useManualOnRecommend
          ? search.manualFilters
          : inferredFilters,
      filtersOpened: search.filtersOpened,
      searchStarted: search.searchStarted,
      setQuery,
      setLocation,
      setManualFilters,
      resetFilters,
      openAdvancedFilters,
      startRecommendations,
    }),
    [
      search,
      locations,
      locationsError,
      inferredFilters,
      setQuery,
      setLocation,
      setManualFilters,
      resetFilters,
      openAdvancedFilters,
      startRecommendations,
    ],
  );

  return <SearchContext.Provider value={value}>{children}</SearchContext.Provider>;
}

export function useSearch() {
  const value = useContext(SearchContext);
  if (!value) {
    throw new Error("useSearch must be used within SearchProvider");
  }
  return value;
}
