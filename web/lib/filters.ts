export const BUDGETS = [
  { id: "under-800", label: "Under ₹800", maxCost: 800 },
  { id: "800-1500", label: "₹800 – ₹1,500", maxCost: 1500 },
  { id: "1500-2500", label: "₹1,500 – ₹2,500", maxCost: 2500 },
  { id: "2500-plus", label: "₹2,500+", maxCost: 100000 },
] as const;

export const CUISINES = [
  "North Indian",
  "Mughlai",
  "Continental",
  "Asian",
  "Italian",
  "South Indian",
  "Cafe",
] as const;

export const RATINGS = ["4.0", "4.3", "4.5"] as const;
export const DISTANCES = ["1 km", "3 km", "5 km", "10 km"] as const;
export const AMBIENCES = ["Date Night", "Quiet", "Rooftop", "Family", "Casual"] as const;
export const DIETARY = ["Vegetarian", "Vegan", "Gluten-Free", "Jain"] as const;
export const SERVICES = ["Dine-in", "Table Reservation", "Valet Parking", "Outdoor Seating"] as const;

export type BudgetId = (typeof BUDGETS)[number]["id"] | "";

export type Filters = {
  budget: BudgetId;
  cuisines: string[];
  minRating: string;
  distance: string;
  ambience: string[];
  dietary: string[];
  service: string[];
};

export const EMPTY_FILTERS: Filters = {
  budget: "",
  cuisines: [],
  minRating: "",
  distance: "",
  ambience: [],
  dietary: [],
  service: [],
};

export function parseFiltersFromQuery(query: string): Filters {
  const text = query.toLowerCase();
  const filters: Filters = { ...EMPTY_FILTERS, cuisines: [], ambience: [], dietary: [], service: [] };

  filters.cuisines = CUISINES.filter((name) => text.includes(name.toLowerCase()));
  if (/\bcafe\b/.test(text) && !filters.cuisines.includes("Cafe")) {
    filters.cuisines.push("Cafe");
  }

  const amount = parseAmount(text);
  if (amount != null) {
    filters.budget = budgetFromAmount(amount);
  }

  const rating = text.match(/\b([0-5](?:\.\d)?)\s*\+|\brated\s*([0-5](?:\.\d)?)/);
  if (rating) {
    const value = rating[1] || rating[2];
    if (RATINGS.includes(value as (typeof RATINGS)[number])) {
      filters.minRating = value;
    } else if (Number(value) >= 4.5) {
      filters.minRating = "4.5";
    } else if (Number(value) >= 4.3) {
      filters.minRating = "4.3";
    } else if (Number(value) >= 4) {
      filters.minRating = "4.0";
    }
  }

  const distance = text.match(/\b(1|3|5|10)\s*k(?:m|ms)?\b/);
  if (distance) {
    filters.distance = `${distance[1]} km`;
  }

  if (/date night|date-night|\bdate\b/.test(text)) {
    filters.ambience.push("Date Night");
  }
  if (/\bquiet\b/.test(text)) {
    filters.ambience.push("Quiet");
  }
  if (/\brooftop\b/.test(text)) {
    filters.ambience.push("Rooftop");
  }
  if (/\bfamily\b/.test(text)) {
    filters.ambience.push("Family");
  }
  if (/\bcasual\b|\bcozy\b/.test(text)) {
    filters.ambience.push("Casual");
  }

  if (/\bvegan\b/.test(text)) {
    filters.dietary.push("Vegan");
  } else if (/\bvegetarian\b|\bveg\b/.test(text)) {
    filters.dietary.push("Vegetarian");
  }
  if (/gluten[-\s]?free/.test(text)) {
    filters.dietary.push("Gluten-Free");
  }
  if (/\bjain\b/.test(text)) {
    filters.dietary.push("Jain");
  }

  if (/dine[-\s]?in/.test(text)) {
    filters.service.push("Dine-in");
  }
  if (/table reservation|book a table|reserve/.test(text)) {
    filters.service.push("Table Reservation");
  }
  if (/\bvalet\b/.test(text)) {
    filters.service.push("Valet Parking");
  }
  if (/outdoor seating|outdoor/.test(text)) {
    filters.service.push("Outdoor Seating");
  }

  return filters;
}

export function budgetMaxCost(budget: BudgetId): number {
  return BUDGETS.find((item) => item.id === budget)?.maxCost ?? 100000;
}

export function filterNotes(query: string, filters: Filters): string {
  const extras = [
    filters.distance ? `within ${filters.distance}` : "",
    ...filters.ambience,
    ...filters.dietary,
    ...filters.service,
  ].filter(Boolean);
  return [query.trim(), extras.join(", ")].filter(Boolean).join(". ");
}

export function toggleValue(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
}

function parseAmount(text: string): number | null {
  const match = text.replace(/,/g, "").match(/(?:under|below|upto|up to|max(?:imum)?|₹|rs\.?|inr)\s*₹?\s*(\d{3,6})|₹\s*(\d{3,6})/);
  if (!match) {
    return null;
  }
  return Number(match[1] || match[2]);
}

function budgetFromAmount(amount: number): BudgetId {
  if (amount <= 800) {
    return "under-800";
  }
  if (amount <= 1500) {
    return "800-1500";
  }
  if (amount <= 2500) {
    return "1500-2500";
  }
  return "2500-plus";
}
