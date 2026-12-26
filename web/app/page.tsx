"use client";

import { FormEvent, useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useSearch } from "@/components/search-provider";
import { SUGGESTED_PROMPTS, locationLabel } from "@/lib/search";

export default function AiSearchPage() {
  const router = useRouter();
  const {
    ready,
    query,
    location,
    locations,
    locationsError,
    setQuery,
    setLocation,
    openAdvancedFilters,
    startRecommendations,
  } = useSearch();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const menuId = useId();
  const pickerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function onPointerDown(event: MouseEvent) {
      if (!pickerRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  function continueSearch(destination: "preferences" | "recommendations") {
    const trimmed = query.trim();
    if (!location) {
      setError("Choose a catalog location before continuing.");
      return;
    }
    if (destination === "recommendations" && !trimmed) {
      setError("Describe what you are craving or where you would like to go.");
      return;
    }
    setQuery(trimmed);
    setError("");
    if (destination === "preferences") {
      openAdvancedFilters(trimmed);
      router.push("/preferences");
      return;
    }
    startRecommendations(false);
    router.push("/recommendations");
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    continueSearch("recommendations");
  }

  if (!ready) {
    return null;
  }

  return (
    <main className="search-page">
      <section className="search-hero">
        <h1>Discover your next meal with AI</h1>
        <p className="search-lead">
          Describe your mood, dietary needs, budget, or occasion in plain language.
        </p>

        <form className="search-card" onSubmit={onSubmit}>
          <div className="search-card-top">
            <div className="location-picker" ref={pickerRef}>
              <button
                type="button"
                className="location-trigger"
                aria-haspopup="listbox"
                aria-expanded={open}
                aria-controls={menuId}
                onClick={() => setOpen((current) => !current)}
              >
                <PinIcon />
                <span>{locationLabel(location)}</span>
                <ChevronIcon />
              </button>
              {open ? (
                <ul className="location-menu" id={menuId} role="listbox" aria-label="Catalog locations">
                  {locations.map((name) => (
                    <li key={name}>
                      <button
                        type="button"
                        role="option"
                        aria-selected={name === location}
                        className={name === location ? "location-option selected" : "location-option"}
                        onClick={() => {
                          setLocation(name);
                          setOpen(false);
                          setError("");
                        }}
                      >
                        {locationLabel(name)}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
            <p className="powered-by">Powered by Zomato AI</p>
          </div>

          <label className="sr-only" htmlFor="search-query">
            Restaurant request
          </label>
          <textarea
            id="search-query"
            className="search-input"
            rows={3}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              if (error) {
                setError("");
              }
            }}
            placeholder="Tell us what you're craving or where you'd like to go..."
          />

          {locationsError ? <p className="search-error">{locationsError}</p> : null}
          {error ? <p className="search-error">{error}</p> : null}

          <div className="search-card-bottom">
            <button
              type="button"
              className="advanced-filters"
              onClick={() => continueSearch("preferences")}
            >
              <FilterIcon />
              Advanced filters
            </button>
            <button type="submit" className="find-button">
              Find restaurants
              <ArrowIcon />
            </button>
          </div>
        </form>

        <div className="suggestions">
          <p>Try asking for</p>
          <div className="suggestion-grid">
            {SUGGESTED_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="suggestion-chip"
                onClick={() => {
                  setQuery(prompt);
                  setError("");
                }}
              >
                {prompt}
              </button>
            ))}
          </div>
        </div>
      </section>
    </main>
  );
}

function PinIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d="M8 1.5a4.2 4.2 0 0 0-4.2 4.2c0 3.15 4.2 8.3 4.2 8.3s4.2-5.15 4.2-8.3A4.2 4.2 0 0 0 8 1.5Zm0 5.7A1.5 1.5 0 1 1 8 4.2a1.5 1.5 0 0 1 0 3Z"
        fill="currentColor"
      />
    </svg>
  );
}

function ChevronIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <path d="M2.2 4.2 6 8l3.8-3.8" fill="none" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

function FilterIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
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
