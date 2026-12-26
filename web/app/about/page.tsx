import { InfoPage } from "@/components/info-page";

export default function AboutPage() {
  return (
    <InfoPage title="About Zomato AI">
      <p>
        Zomato AI recommends restaurants from a local catalog built from the
        Zomato Restaurant Recommendation dataset. You choose a catalog location,
        optionally add cuisine, budget, and rating filters, and the app returns
        matching restaurants.
      </p>
      <p>
        Groq may rank and explain that shortlist. Name, cuisine, rating, cost,
        and location always come from the catalog. Distance, ambience, dietary,
        and service choices are informational preferences. The dataset has no
        coordinates or those columns, so they do not exclude restaurants.
      </p>
    </InfoPage>
  );
}
