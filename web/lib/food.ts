const RULES: Array<{ keys: string[]; src: string }> = [
  { keys: ["ice cream", "dessert", "bakery", "sweet"], src: "/food/dessert.jpg" },
  { keys: ["south indian", "dosa", "idli"], src: "/food/south-indian.jpg" },
  { keys: ["chinese", "asian", "thai", "momos", "sushi"], src: "/food/chinese.jpg" },
  { keys: ["italian", "pizza", "pasta", "continental"], src: "/food/italian.jpg" },
  { keys: ["cafe", "coffee", "beverage"], src: "/food/cafe.jpg" },
  { keys: ["north indian", "mughlai", "biryani", "kebab", "indian"], src: "/food/indian.jpg" },
];

export function foodImage(cuisine: string[]): string {
  const tokens = cuisine.map((item) => item.toLowerCase());
  for (const token of tokens) {
    for (const rule of RULES) {
      if (rule.keys.some((key) => token.includes(key))) {
        return rule.src;
      }
    }
  }
  return "/food/default.jpg";
}

export function money(cost: number): string {
  return Number.isInteger(cost) ? `₹${cost}` : `₹${cost}`;
}
