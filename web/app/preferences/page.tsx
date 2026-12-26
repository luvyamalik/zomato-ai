"use client";

import { useEffect, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { useSearch } from "@/components/search-provider";
import {
  AMBIENCES,
  BUDGETS,
  CUISINES,
  DIETARY,
  DISTANCES,
  RATINGS,
  SERVICES,
  toggleValue,
  type Filters,
} from "@/lib/filters";

export default function PreferencesPage() {
  const router = useRouter();
  const {
    ready,
    query,
    filters,
    filtersOpened,
    setManualFilters,
    resetFilters,
    startRecommendations,
  } = useSearch();

  useEffect(() => {
    if (ready && !filtersOpened) {
      router.replace("/");
    }
  }, [ready, filtersOpened, router]);

  if (!ready || !filtersOpened) {
    return null;
  }

  function update(patch: Partial<Filters>) {
    setManualFilters({ ...filters, ...patch });
  }

  function showRecommendations() {
    startRecommendations(true);
    router.push("/recommendations");
  }

  return (
    <main className="prefs-page">
      <section className="prefs-wrap">
        <div className="query-bar">
          <p>
            <SearchIcon />
            <span>{query ? `"${query}"` : "No search text yet"}</span>
          </p>
          <button type="button" className="text-link" onClick={() => router.push("/")}>
            Edit search
          </button>
        </div>

        <p className="prefs-banner">
          <SparkIcon />
          Preferences prepopulated from your search. Location, budget, cuisine, and
          rating filter the catalog. Distance, ambience, dietary, and service stay
          informational because the catalog has no columns for them.
        </p>

        <div className="filter-grid">
          <FilterCard title="Budget for two" mode="Filters catalog">
            {BUDGETS.map((item) => (
              <Chip
                key={item.id}
                label={item.label}
                selected={filters.budget === item.id}
                onClick={() => update({ budget: filters.budget === item.id ? "" : item.id })}
              />
            ))}
          </FilterCard>

          <FilterCard title="Cuisine" mode="Filters catalog">
            {CUISINES.map((name) => (
              <Chip
                key={name}
                label={name}
                selected={filters.cuisines.includes(name)}
                onClick={() => update({ cuisines: toggleValue(filters.cuisines, name) })}
              />
            ))}
          </FilterCard>

          <FilterCard title="Minimum rating" mode="Filters catalog">
            {RATINGS.map((value) => (
              <Chip
                key={value}
                label={`${value}+`}
                selected={filters.minRating === value}
                onClick={() => update({ minRating: filters.minRating === value ? "" : value })}
              />
            ))}
          </FilterCard>

          <FilterCard title="Distance" mode="Used in explanations" informational>
            {DISTANCES.map((value) => (
              <Chip
                key={value}
                label={value}
                selected={filters.distance === value}
                onClick={() => update({ distance: filters.distance === value ? "" : value })}
              />
            ))}
          </FilterCard>

          <FilterCard title="Ambience" mode="Used in explanations" informational>
            {AMBIENCES.map((value) => (
              <Chip
                key={value}
                label={value}
                selected={filters.ambience.includes(value)}
                onClick={() => update({ ambience: toggleValue(filters.ambience, value) })}
              />
            ))}
          </FilterCard>

          <FilterCard title="Dietary preferences" mode="Used in explanations" informational>
            {DIETARY.map((value) => (
              <Chip
                key={value}
                label={value}
                selected={filters.dietary.includes(value)}
                onClick={() => update({ dietary: toggleValue(filters.dietary, value) })}
              />
            ))}
          </FilterCard>
        </div>

        <FilterCard title="Service preferences" mode="Used in explanations" informational wide>
          {SERVICES.map((value) => (
            <Chip
              key={value}
              label={value}
              selected={filters.service.includes(value)}
              onClick={() => update({ service: toggleValue(filters.service, value) })}
            />
          ))}
        </FilterCard>

        <div className="prefs-actions">
          <div className="prefs-actions-left">
            <button type="button" className="text-muted" onClick={() => router.push("/")}>
              Back
            </button>
            <button type="button" className="text-muted" onClick={resetFilters}>
              Clear all
            </button>
          </div>
          <button type="button" className="find-button" onClick={showRecommendations}>
            Show recommendations
            <ArrowIcon />
          </button>
        </div>
      </section>
    </main>
  );
}

function FilterCard({
  title,
  mode,
  wide,
  informational,
  children,
}: {
  title: string;
  mode: string;
  wide?: boolean;
  informational?: boolean;
  children: ReactNode;
}) {
  const className = [
    "filter-card",
    wide ? "wide" : "",
    informational ? "informational" : "",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <section className={className}>
      <div className="filter-card-head">
        <h2>{title}</h2>
        <span>{mode}</span>
      </div>
      {informational ? (
        <p className="filter-note">
          The catalog cannot exclude restaurants on this preference. It is sent as a
          note for ranking and explanations.
        </p>
      ) : null}
      <div className="filter-chips">{children}</div>
    </section>
  );
}

function Chip({
  label,
  selected,
  onClick,
}: {
  label: string;
  selected: boolean;
  onClick: () => void;
}) {
  return (
    <button type="button" className={selected ? "filter-chip on" : "filter-chip"} onClick={onClick}>
      {label}
    </button>
  );
}

function SearchIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <circle cx="7" cy="7" r="4.2" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10.2 10.2 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

function SparkIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <path
        d="M6 0.6 6.9 4.1 10.4 5 6.9 5.9 6 9.4 5.1 5.9 1.6 5 5.1 4.1 6 0.6Z"
        fill="currentColor"
      />
    </svg>
  );
}

function ArrowIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M3 8h10M9 4l4 4-4 4"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
