import { InfoPage } from "@/components/info-page";

export default function TermsPage() {
  return (
    <InfoPage title="Terms">
      <p>
        Zomato AI is a catalog demo. Restaurant facts come from the stored
        dataset and may be incomplete or out of date. Card photos are cuisine
        placeholders, not photographs of the listed restaurants.
      </p>
      <p>
        The app does not take bookings, process payments, or guarantee table
        availability. Informational preferences such as distance or dietary needs
        are not verified against the catalog.
      </p>
    </InfoPage>
  );
}
