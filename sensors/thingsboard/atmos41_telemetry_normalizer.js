/*
 * Decode the ATMOS 41 Gen 2 aR0! SDI-12 response carried by a Dragino
 * SDI-12-LS uplink.  The raw response arrives as data_data_sum after the
 * converter's generic ChirpStack decoder.
 *
 * Source: 18036 ATMOS 41 Gen2 Integrator Guide, Table 5 and Table 18.
 * The SDI-12 response includes the address plus 17 signed values.  Value 14
 * is the Gen1 compatibility nullValue and is deliberately not emitted. The
 * Gen2 sensor-error codes are also deliberately not emitted as measurements.
 */

var ATMOS41_ERROR_CODES = [-9999, -9992, -9991, -9990];

function isAtmos41ErrorCode(value) {
  return ATMOS41_ERROR_CODES.some(function (errorCode) {
    return value === errorCode;
  });
}

function addAtmos41Measurement(measurements, errors, key, value) {
  if (isAtmos41ErrorCode(value)) {
    errors.push(value);
    return;
  }
  measurements[key] = value;
}

function atmos41R0Measurements(rawResponse) {
  var tokens = String(rawResponse).match(/[+-](?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/g);

  if (!tokens || tokens.length < 17) {
    return null;
  }

  var values = tokens.map(Number);
  if (
    values.some(function (value) {
      return !isFinite(value);
    })
  ) {
    return null;
  }

  var measurements = {};
  var errors = [];
  addAtmos41Measurement(measurements, errors, "Solar", values[0]);
  addAtmos41Measurement(measurements, errors, "Precipitation", values[1]);
  // Keep a normalizer-owned rainfall key as the dashboard's canonical interval
  // source. `Precipitation` has historical values from the legacy calculated
  // field, including delayed duplicates that must not affect cumulative charts.
  addAtmos41Measurement(measurements, errors, "atmos41Precipitation", values[1]);
  addAtmos41Measurement(measurements, errors, "Strikes", values[2]);
  addAtmos41Measurement(measurements, errors, "StrikeDistance", values[3]);
  addAtmos41Measurement(measurements, errors, "windSpeed", values[4]);
  addAtmos41Measurement(measurements, errors, "windDirection", values[5]);
  addAtmos41Measurement(measurements, errors, "gustWindSpeed", values[6]);
  addAtmos41Measurement(measurements, errors, "airTemperature", values[7]);
  addAtmos41Measurement(measurements, errors, "vaporPressure", values[8]);
  addAtmos41Measurement(measurements, errors, "atmosphericPressure", values[9]);

  // The source reports relative humidity as a 0-1 RH fraction. Keep that
  // source value and publish a percent form for dashboard presentation.
  if (isAtmos41ErrorCode(values[10])) {
    errors.push(values[10]);
  } else {
    measurements.relativeHumidityFraction = values[10];
    measurements.relativeHumidity = Math.round(values[10] * 10000) / 100;
  }

  addAtmos41Measurement(measurements, errors, "humiditySensorTemperature", values[11]);
  addAtmos41Measurement(measurements, errors, "xOrientation", values[12]);
  addAtmos41Measurement(measurements, errors, "yOrientation", values[13]);
  addAtmos41Measurement(measurements, errors, "northWindSpeed", values[15]);
  addAtmos41Measurement(measurements, errors, "eastWindSpeed", values[16]);
  if (errors.length > 0) {
    measurements.atmos41MeasurementErrorCodes = errors
      .filter(function (value, index, all) {
        return all.indexOf(value) === index;
      })
      .join(",");
  }
  return measurements;
}

function normalizeAtmos41Telemetry(msg, metadata, msgType) {
  if (metadata.deviceName !== "SDI-12-LS-US915-3" || typeof msg.data_data_sum !== "string") {
    return { msg: msg, metadata: metadata, msgType: msgType };
  }

  var measurements = atmos41R0Measurements(msg.data_data_sum);
  if (measurements === null) {
    return { msg: msg, metadata: metadata, msgType: msgType };
  }

  for (var key in measurements) {
    if (measurements.hasOwnProperty(key)) {
      msg[key] = measurements[key];
    }
  }
  return { msg: msg, metadata: metadata, msgType: msgType };
}

return normalizeAtmos41Telemetry(msg, metadata, msgType);
