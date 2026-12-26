export type Preference = {
  location: string;
  budget: number;
  cuisine: string;
  min_rating: number;
  notes: string | null;
};

export type Card = {
  id: string;
  name: string;
  cuisine: string[];
  rating: number;
  cost: number;
  explanation: string;
  location: string;
  address: string;
  rest_type: string;
};

export type RecommendResponse = {
  status: "ranked" | "unranked" | "empty" | "errors" | "failed";
  errors?: Record<string, string>;
  message?: string | null;
  preference?: Preference;
  summary?: string | null;
  ranked_by_model?: boolean;
  applied_min_rating?: number | null;
  rating_relaxed?: boolean;
  items: Card[];
};

export type FormValues = {
  location: string;
  budget: string;
  cuisine: string;
  min_rating: string;
  notes: string;
};
