import { VERSION } from "../version";

export default function AboutPage() {
  return (
    <div className="page page-narrow">
      <h1>About</h1>
      <p className="lead">
        HealthGPS helps people and policy makers understand the geography of health risks.
      </p>
      <p>
        This is an early MVP (minimum viable product) that demonstrates the core functionality of HealthGPS.
      </p>
      <p className="note">Version: {VERSION}</p>
    </div>
  );
}
