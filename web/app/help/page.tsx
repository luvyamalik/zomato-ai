import { InfoPage } from "@/components/info-page";

export default function HelpPage() {
  return (
    <InfoPage title="Help">
      <p>
        Choose a catalog location and describe the meal you want. Find
        restaurants goes straight to recommendations. Advanced filters opens the
        optional filter screen first.
      </p>
      <p>
        Location is required. Cuisine, budget, and rating are optional catalog
        filters. Distance, ambience, dietary, and service choices are kept as
        notes for ranking and explanations. They do not remove restaurants from
        the shortlist.
      </p>
      <p>
        If model ranking is unavailable, the same catalog matches still appear in
        rating order, with a catalog note on each card.
      </p>
    </InfoPage>
  );
}
