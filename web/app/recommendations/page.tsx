"use client";

import Image from "next/image";
import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useSearch } from "@/components/search-provider";
import { BUDGETS, budgetMaxCost, filterNotes, type Filters } from "@/lib/filters";
import { foodImage, money } from "@/lib/food";
import { locationLabel } from "@/lib/search";
import type { Card, RecommendResponse } from "@/lib/types";

type SortKey = "ai" | "rating" | "cost-asc" | "cost-desc";

let inflightKey = "";
let inflightRequest: Promise<RecommendResponse> | null = null;

function requestRecommendations(body: Record<string, unknown>): Promise<RecommendResponse> {
  const key = JSON.stringify(body);
  if (inflightRequest && inflightKey === key) {
    return inflightRequest;
  }
  inflightKey = key;
  inflightRequest = fetch("/backend/api/recommend", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: key,
  })
    .then(async (response) => {
      const payload = (await response.json().catch(() => null)) as RecommendResponse | null;
      if (payload && typeof payload === "object" && Array.isArray(payload.items)) {
        return payload;
      }
      throw new Error("The recommendation service returned an unreadable response.");
    })
    .finally(() => {
      if (inflightKey === key) {
        inflightRequest = null;
      }
    });
  return inflightRequest;
}

export default function RecommendationsPage() {
  const { ready, query, location, filters, searchStarted } = useSearch();
  if (!ready) {
    return null;
  }
  return (
    <RecommendationsView
      key={`${searchStarted}|${query}|${location}|${JSON.stringify(filters)}`}
    />
  );
}

function RecommendationsView() {
  const router = useRouter();
  const {
    ready,
    query,
    location,
    filters,
    searchStarted,
    filtersOpened,
    openAdvancedFilters,
  } = useSearch();
  const [result, setResult] = useState<RecommendResponse | null>(null);
  const [busy, setBusy] = useState(true);
  const [sort, setSort] = useState<SortKey>("ai");
  const [saved, setSaved] = useState<string[]>([]);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (ready && !searchStarted) {
      router.replace("/");
    }
  }, [ready, searchStarted, router]);

  useEffect(() => {
    if (!ready || !searchStarted || !location) {
      return;
    }
    let cancelled = false;
    requestRecommendations({
      location,
      budget: budgetMaxCost(filters.budget),
      cuisine: filters.cuisines.join(", "),
      min_rating: filters.minRating || 0,
      notes: filterNotes(query, filters),
    })
      .then((payload) => {
        if (!cancelled) {
          setResult(payload);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setResult({
            status: "failed",
            message: "The recommendation service is not reachable.",
            items: [],
          });
        }
      })
      .finally(() => {
        if (!cancelled) {
          setBusy(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [ready, searchStarted, location, query, filters, attempt]);

  const items = useMemo(() => sortItems(result?.items ?? [], sort), [result, sort]);
  const chips = activeChips(location, filters);
  const unranked = result?.status === "unranked";
  const showCards = result?.status === "ranked" || unranked;

  if (!ready || !searchStarted) {
    return null;
  }

  function goBack() {
    router.push(filtersOpened ? "/preferences" : "/");
  }

  function refine() {
    openAdvancedFilters(query);
    router.push("/preferences");
  }

  function toggleSaved(id: string) {
    setSaved((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  }

  function retry() {
    setBusy(true);
    setResult(null);
    setAttempt((current) => current + 1);
  }

  return (
    <main className="results-page">
      <section className="results-wrap">
        <div className="results-head">
          <div>
            <div className="results-title-row">
              <h1>{unranked ? "The model did not rank this list" : "Top AI Picks for You"}</h1>
              {!busy && showCards ? (
                <span className="match-count">
                  {items.length} {unranked ? "catalog matches" : "curated matches"}
                </span>
              ) : null}
            </div>
            <div className="result-filters">
              {chips.filters.map((chip) => (
                <span key={chip} className="result-filter-chip">
                  {chip}
                </span>
              ))}
              {chips.preferences.map((chip) => (
                <span key={chip} className="result-filter-chip preference">
                  {chip}
                </span>
              ))}
            </div>
          </div>
          <div className="results-tools">
            <button type="button" className="text-muted" onClick={goBack}>
              Back
            </button>
            <button type="button" className="refine-button" onClick={refine}>
              <FilterIcon />
              Refine recommendations
            </button>
            <label className="sort-control">
              <span>Sort:</span>
              <select value={sort} onChange={(event) => setSort(event.target.value as SortKey)}>
                <option value="ai">AI Match</option>
                <option value="rating">Rating</option>
                <option value="cost-asc">Cost: low to high</option>
                <option value="cost-desc">Cost: high to low</option>
              </select>
            </label>
          </div>
        </div>

        {busy ? <p className="status-card">Finding restaurants…</p> : null}
        {!busy && result?.status === "failed" ? (
          <div className="status-card">
            <p>{result.message}</p>
            <button type="button" className="text-link" onClick={retry}>
              Try again
            </button>
            <button type="button" className="text-link" onClick={refine}>
              Refine recommendations
            </button>
          </div>
        ) : null}
        {!busy && result?.status === "errors" ? (
          <div className="status-card">
            <p>{Object.values(result.errors ?? {}).join(" ") || "The search could not be validated."}</p>
            <button type="button" className="text-link" onClick={goBack}>
              Back
            </button>
          </div>
        ) : null}
        {!busy && result?.status === "empty" ? (
          <div className="status-card">
            <p>No restaurants matched this search. Refine the filters or edit the request.</p>
            <button type="button" className="text-link" onClick={refine}>
              Refine recommendations
            </button>
          </div>
        ) : null}
        {!busy && unranked ? (
          <p className="status-card">
            These restaurants match the catalog filters and are ordered by rating. Each card
            includes a catalog note because the model did not rank the list.
          </p>
        ) : null}
        {!busy && showCards ? (
          <div className="result-grid">
            {items.map((item) => (
              <RestaurantCard
                key={item.id}
                item={item}
                saved={saved.includes(item.id)}
                tags={cardTags(item, filters)}
                ranked={!unranked}
                onSave={() => toggleSaved(item.id)}
              />
            ))}
          </div>
        ) : null}
      </section>
    </main>
  );
}

function RestaurantCard({
  item,
  saved,
  tags,
  ranked,
  onSave,
}: {
  item: Card;
  saved: boolean;
  tags: string[];
  ranked: boolean;
  onSave: () => void;
}) {
  return (
    <article className="result-card">
      <div className="result-photo">
        <Image src={foodImage(item.cuisine)} alt="" fill sizes="(max-width: 980px) 100vw, 520px" />
        <button
          type="button"
          className={saved ? "save-button on" : "save-button"}
          aria-pressed={saved}
          aria-label={saved ? `Remove ${item.name} from saved` : `Save ${item.name}`}
          onClick={onSave}
        >
          <BookmarkIcon filled={saved} />
        </button>
      </div>
      <div className="result-body">
        <div className="result-title-row">
          <h2>{item.name}</h2>
          <span className="result-rating">{item.rating.toFixed(1)} ★</span>
        </div>
        <div className="result-meta-row">
          <p>{item.cuisine.join(", ")}</p>
          <p className="result-cost">{money(item.cost)} for two</p>
        </div>
        <p className="result-location">
          <PinIcon />
          {item.location}
          {item.rest_type ? ` · ${item.rest_type}` : ""}
        </p>
        {tags.length ? (
          <div className="result-tags">
            {tags.map((tag) => (
              <span key={tag}>{tag}</span>
            ))}
          </div>
        ) : null}
        {item.explanation ? (
          <div className="result-note">
            <p className="ai-match">
              <SparkIcon />
              {ranked ? "AI Match" : "Catalog match"}
            </p>
            <p>{item.explanation}</p>
          </div>
        ) : null}
      </div>
    </article>
  );
}

function activeChips(
  location: string,
  filters: Filters,
): { filters: string[]; preferences: string[] } {
  const catalogFilters = [locationLabel(location).replace(", Bengaluru", "")];
  const budget = BUDGETS.find((item) => item.id === filters.budget);
  if (budget) {
    catalogFilters.push(budget.label);
  }
  catalogFilters.push(...filters.cuisines);
  if (filters.minRating) {
    catalogFilters.push(`${filters.minRating}+`);
  }
  const preferences = [
    ...filters.ambience,
    ...filters.dietary,
    ...filters.service,
    filters.distance,
  ].filter(Boolean);
  return { filters: catalogFilters, preferences };
}

function cardTags(item: Card, filters: Filters): string[] {
  const tags = [
    ...filters.ambience.slice(0, 1),
    item.rating >= 4.5 ? "Top Rated" : "",
    ...item.cuisine.slice(0, 1),
    item.rest_type.split(",")[0]?.trim() || "",
  ].filter(Boolean);
  return [...new Set(tags)].slice(0, 3);
}

function sortItems(items: Card[], sort: SortKey): Card[] {
  const copy = [...items];
  if (sort === "rating") {
    copy.sort((left, right) => right.rating - left.rating || left.name.localeCompare(right.name));
  } else if (sort === "cost-asc") {
    copy.sort((left, right) => left.cost - right.cost || left.name.localeCompare(right.name));
  } else if (sort === "cost-desc") {
    copy.sort((left, right) => right.cost - left.cost || left.name.localeCompare(right.name));
  }
  return copy;
}

function FilterIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M2 4h12M4.5 8h7M6.5 12h3"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

function BookmarkIcon({ filled }: { filled: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M4 2.5h8v11l-4-2.4-4 2.4v-11Z"
        fill={filled ? "currentColor" : "none"}
        stroke="currentColor"
        strokeWidth="1.4"
      />
    </svg>
  );
}

function PinIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M8 1.5a4.2 4.2 0 0 0-4.2 4.2c0 3.15 4.2 8.3 4.2 8.3s4.2-5.15 4.2-8.3A4.2 4.2 0 0 0 8 1.5Zm0 5.7A1.5 1.5 0 1 1 8 4.2a1.5 1.5 0 0 1 0 3Z"
        fill="currentColor"
      />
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
