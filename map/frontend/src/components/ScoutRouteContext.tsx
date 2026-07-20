/** Draw a compact private route-context layer for a selected scout observation. */

import type { ScoutRecord, ScoutTrackPoint } from "../fieldCaptureApi";

type ScoutRouteContextProps = { event: ScoutRecord; points: ScoutTrackPoint[] };

function projectRoute(points: ScoutTrackPoint[]) {
  const longitudes = points.map((point) => point.longitude);
  const latitudes = points.map((point) => point.latitude);
  const minLongitude = Math.min(...longitudes);
  const maxLongitude = Math.max(...longitudes);
  const minLatitude = Math.min(...latitudes);
  const maxLatitude = Math.max(...latitudes);
  const longitudeSpan = maxLongitude - minLongitude || 1;
  const latitudeSpan = maxLatitude - minLatitude || 1;
  return (longitude: number, latitude: number) => ({
    x: 6 + ((longitude - minLongitude) / longitudeSpan) * 88,
    y: 94 - ((latitude - minLatitude) / latitudeSpan) * 88,
  });
}

/** Present coordinate context without loading private events or tracks into the public map. */
export function ScoutRouteContext({ event, points }: ScoutRouteContextProps) {
  if (!points.length) {
    return <p className="workspace-status">No saved GPS points near this observation.</p>;
  }
  const project = projectRoute(points);
  const route = points.map((point) => {
    const projected = project(point.longitude, point.latitude);
    return `${projected.x},${projected.y}`;
  });
  const selected = project(event.longitude, event.latitude);

  return (
    <figure className="scout-route-context">
      <svg aria-label="Route context" role="img" viewBox="0 0 100 100">
        <polyline fill="none" points={route.join(" ")} stroke="currentColor" strokeWidth="2" />
        <circle cx={selected.x} cy={selected.y} fill="currentColor" r="4" />
      </svg>
      <figcaption>
        {points.length} private GPS points within 15 minutes of this observation.
      </figcaption>
    </figure>
  );
}
