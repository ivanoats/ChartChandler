import catalog from "../../../../spec/atlas-catalog.json";
import PlanForm from "./PlanForm";

export default function Plan() {
  const sources = Object.entries(catalog.sources)
    .filter(([, source]) => source.group === "standard")
    .map(([slug, {title}]) => ({slug, title}));
  return <PlanForm sources={sources} maxScale={Math.max(...catalog.scales)} maxPages={catalog.frames.series.max_pages}/>;
}
