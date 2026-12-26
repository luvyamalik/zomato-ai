export const SUGGESTED_PROMPTS = [
  "Cozy North Indian date night under ₹1,500",
  "Quiet rooftop cafe with vegan options",
  "Authentic South Indian breakfast nearby",
  "Family-friendly Italian dinner with valet",
] as const;

export function locationLabel(location: string): string {
  if (!location) {
    return "Choose a location";
  }
  if (/bengaluru|bangalore/i.test(location)) {
    return location;
  }
  return `${location}, Bengaluru`;
}
