"""Define Dragino fields that require numeric ThingsBoard storage.

Source selection, numeric history planning, and fleet serialization share this
contract. These sensor fields render as floats in canonical Influx measurements.
"""

NUMERIC_KEYS = frozenset(
    {
        "data_Soil_dielectric_constant",
        "data_Soil_dielectric_constant1",
        "data_Soil_dielectric_constant2",
        "data_Soil_dielectric_constant3",
        "data_Soil_dielectric_constant4",
        "data_s_flag",
        "data_temp_DS18B20",
        "data_temp_SOIL",
        "data_temp_SOIL1",
        "data_temp_SOIL2",
        "data_temp_SOIL3",
        "data_temp_SOIL4",
        "data_water_SOIL",
        "data_water_SOIL1",
        "data_water_SOIL2",
        "data_water_SOIL3",
        "data_water_SOIL4",
    }
)


__all__ = ["NUMERIC_KEYS"]
