/** Check that sensorType groups catalog sensors by type across their locations. */

import { describe, expect, it } from "vitest";

import { sensorType } from "@/mapSensorPresentation";
import type { MapFeature } from "@/types";

/** Build a sensor feature that holds only the given properties. */
function feature(properties: MapFeature["properties"]): MapFeature {
  return { type: "Feature", geometry: null, properties };
}

describe("sensorType", () => {
  it("ignores locations and keeps different measurement types apart", () => {
    expect(sensorType(feature({ label: "CO₂ Sensor - B North" }))).toBe("CO₂ Sensor");
    expect(sensorType(feature({ label: "CO₂ Sensor - Office (Inside)" }))).toBe("CO₂ Sensor");
    expect(sensorType(feature({ label: "Soil Sensor (Quad) - Ca Sensor 1" }))).toBe(
      "Soil Sensor (Quad)",
    );
    expect(sensorType(feature({ label: "Soil Matric Sensor - F" }))).not.toBe(
      sensorType(feature({ label: "Weather Station - I" })),
    );
    expect(sensorType(feature({ sensor_type: "Weather station", label: "Local label" }))).toBe(
      "Weather station",
    );
    expect(sensorType(feature({ description: "Pulse counter" }))).toBe("Pulse counter");
    expect(sensorType(feature({}))).toBe("Unknown type");
  });
});
