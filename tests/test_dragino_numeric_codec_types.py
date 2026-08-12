"""Test Dragino numeric decoder type normalization."""

from dashboard.chirpstack.dragino_numeric_codec_types import (
    normalize_dragino_numeric_types,
)


def test_se01_fixed_point_measurements_become_numbers() -> None:
    """Wrap fixed-point sensor outputs without changing integer flag outputs."""

    script = """decode.temp_DS18B20=(value/10).toFixed(2);// temperature
decode.temp_SOIL=(value/100).toFixed(2);// soil
decode.water_SOIL=((bytes[4]<<8 | bytes[5])/100).toFixed(2);// water
decode.Soil_dielectric_constant=((bytes[4]<<8 | bytes[5])/10).toFixed(1);
decode.s_flag = (bytes[10]>>4)&0x01;
"""

    normalized, changed = normalize_dragino_numeric_types("SE01-LS", script)

    assert changed == 4
    assert "decode.temp_SOIL=Number((value/100).toFixed(2));" in normalized
    assert "decode.s_flag = (bytes[10]>>4)&0x01;" in normalized


def test_se0x_fixed_point_measurements_and_bitmask_become_numbers() -> None:
    """Normalize both fixed-point measurements and the assembled sensor bitmask."""

    script = """data.s_flag='';
    data.temp_DS18B20=(value/10).toFixed(2);
       data[channel[k]]=(value/100).toFixed(2);
       data[channel[k]]=((value-0xFFFF)/100).toFixed(2);
       data[channel[k+1]]=((bytes[5+j]<<8 | bytes[6+j])/100).toFixed(2);
       data[raw[k]]=((bytes[5+j]<<8 | bytes[6+j])/10).toFixed(1);
\t}
\tvar value=bytes[2]<<8 | bytes[3];
"""

    normalized, changed = normalize_dragino_numeric_types("SE0X-LS", script)

    assert changed == 6
    assert "data[channel[k]]=Number((value/100).toFixed(2));" in normalized
    assert "data.s_flag=Number(data.s_flag);" in normalized
