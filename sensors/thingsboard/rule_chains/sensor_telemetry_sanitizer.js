/*
 * Suppress documented device-error sentinels before the root rule chain writes
 * telemetry. The original raw payload is retained by the upstream decoder when
 * it exists; this transform prevents known invalid scalars from becoming charts.
 *
 * Sources:
 * - Dragino SE01-LB/LS User Manual, sections 2.3.5 and 2.3.11
 * - METER TEROS 22 Integrator Guide, Sensor Error Codes
 * - Milesight EM500-CO2 and EM500-PP User Guides, Uplink Data notes
 */

var SOIL_DEVICE_PATTERN = /^SE0[1X]-LS-\d+$/;
var TEROS_DEVICE_NAMES = {
  "SDI-12-LS-US915-1": true,
  "SDI-12-LS-US915-2": true,
  "SDI-12-LS-US915-4": true,
};
var TEROS_ERROR_CODES = [-9999, -9992];

function finiteNumber(value) {
  var number = Number(value);
  return isFinite(number) ? number : null;
}

function equals(value, expected) {
  var number = finiteNumber(value);
  return number !== null && Math.abs(number - expected) < 0.000001;
}

function contains(values, candidate) {
  for (var index = 0; index < values.length; index += 1) {
    if (equals(candidate, values[index])) {
      return true;
    }
  }
  return false;
}

function deleteKeys(message, keys) {
  for (var index = 0; index < keys.length; index += 1) {
    delete message[keys[index]];
  }
}

function soilMeasurementKeys() {
  return [
    "data_water_SOIL",
    "data_temp_SOIL",
    "data_conduct_SOIL",
    "data_water_SOIL1",
    "data_temp_SOIL1",
    "data_conduct_SOIL1",
    "data_water_SOIL2",
    "data_temp_SOIL2",
    "data_conduct_SOIL2",
    "data_water_SOIL3",
    "data_temp_SOIL3",
    "data_conduct_SOIL3",
    "data_water_SOIL4",
    "data_temp_SOIL4",
    "data_conduct_SOIL4",
  ];
}

function hasAnyKey(message, keys) {
  return keys.some(function (key) {
    return Object.prototype.hasOwnProperty.call(message, key);
  });
}

function sanitizeDraginoSoil(message, deviceName) {
  if (!SOIL_DEVICE_PATTERN.test(deviceName)) {
    return;
  }

  var decoderAvailability = message.data_externalTemperatureSensorAvailable;
  delete message.data_externalTemperatureSensorAvailable;

  // The Dragino decoder reports 0x0CCC / 10 as 327.6 C when the optional
  // external DS18B20 is not connected. It is not a physical temperature.
  if (equals(message.data_temp_DS18B20, 327.6)) {
    delete message.data_temp_DS18B20;
    message.externalTemperatureSensorAvailable = false;
  } else if (finiteNumber(message.data_temp_DS18B20) !== null) {
    message.externalTemperatureSensorAvailable = true;
  } else if (decoderAvailability === true || decoderAvailability === false) {
    message.externalTemperatureSensorAvailable = decoderAvailability;
  }

  // A zero sensor flag means the soil probe was not recognized, so any
  // accompanying zero-like measurements must not be treated as observations.
  var soilKeys = soilMeasurementKeys();
  if (equals(message.data_s_flag, 0)) {
    deleteKeys(message, soilKeys);
    message.soilProbeAvailable = false;
  } else if (hasAnyKey(message, soilKeys)) {
    message.soilProbeAvailable = true;
  }
}

function sanitizeTeros22(message, deviceName) {
  if (!TEROS_DEVICE_NAMES[deviceName]) {
    return;
  }

  var hasError =
    contains(TEROS_ERROR_CODES, message.matric_potential) ||
    contains(TEROS_ERROR_CODES, message.temp);
  if (hasError) {
    delete message.matric_potential;
    delete message.temp;
    message.teros22MeasurementAvailable = false;
  } else if (
    finiteNumber(message.matric_potential) !== null ||
    finiteNumber(message.temp) !== null
  ) {
    message.teros22MeasurementAvailable = true;
  }
}

function sanitizeEm500Co2(message, deviceName) {
  if (deviceName.indexOf("EM500-CO2") !== 0) {
    return;
  }

  // A failed collection is all 0xFF: CO2=65535 ppm, pressure=6553.5 hPa,
  // and humidity=127.5 %RH after the vendor's normal scaling.
  var hasError =
    equals(message.data_co2, 65535) ||
    equals(message.data_pressure, 6553.5) ||
    equals(message.data_humidity, 127.5);
  if (hasError) {
    deleteKeys(message, ["data_co2", "data_pressure", "data_temperature", "data_humidity"]);
    message.em500Co2MeasurementAvailable = false;
  } else if (
    hasAnyKey(message, ["data_co2", "data_pressure", "data_temperature", "data_humidity"])
  ) {
    message.em500Co2MeasurementAvailable = true;
  }
}

function sanitizeEm500Pressure(message, deviceName) {
  if (deviceName.indexOf("EM500-PP") !== 0) {
    return;
  }

  // EM500-PP uses 0xFFFF for collection failure and 0xFFFD for an
  // out-of-range reading. The field is an unsigned integer in kPa.
  if (equals(message.data_pressure, 65535) || equals(message.data_pressure, 65533)) {
    delete message.data_pressure;
    message.em500PressureMeasurementAvailable = false;
  } else if (finiteNumber(message.data_pressure) !== null) {
    message.em500PressureMeasurementAvailable = true;
  }
}

function sanitizeSensorTelemetry(msg, metadata, msgType) {
  var deviceName = typeof metadata.deviceName === "string" ? metadata.deviceName : "";
  sanitizeDraginoSoil(msg, deviceName);
  sanitizeTeros22(msg, deviceName);
  sanitizeEm500Co2(msg, deviceName);
  sanitizeEm500Pressure(msg, deviceName);
  return { msg: msg, metadata: metadata, msgType: msgType };
}

return sanitizeSensorTelemetry(msg, metadata, msgType);
