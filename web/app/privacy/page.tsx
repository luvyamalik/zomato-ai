import { InfoPage } from "@/components/info-page";

export default function PrivacyPage() {
  return (
    <InfoPage title="Privacy">
      <p>
        This demo does not create accounts and does not ask for a name, email, or
        phone number. Your current search text, location, and selected filters
        stay in this browser tab so a refresh can restore the same screen.
      </p>
      <p>
        When you ask for recommendations, the app sends the chosen location and
        optional catalog filters to the local backend. If ranking is available,
        Groq receives that preference and the matching catalog rows. The Groq API
        key stays on the server.
      </p>
    </InfoPage>
  );
}
