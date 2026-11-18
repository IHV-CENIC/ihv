# Solar radiation and EM500 temperature

ATMOS solar radiation is useful for checking possible sun exposure in the EM500-CO2 air
readings. The IHV data supports a solar-linked difference between these sensors and ATMOS. It
does not qualify a correction to true local air temperature. Keep source readings unchanged. A
field comparison with a colocated, aspirated reference is the next qualification step.

## Measurement limits

METER already corrects the ATMOS air-temperature channel with solar radiation and wind. Its
published model uses constants specific to that sensor. Do not apply it again to the reported
ATMOS air temperature or transfer its coefficients to an EM500. The separate humidity-sensor
temperature is not the corrected air channel. See the
[ATMOS product FAQ](https://metergroup.com/products/atmos-41-/) and
[original ATMOS manual, section 3.10.2](https://library.metergroup.com/Manuals/20635_ATMOS41_Manual_Web.pdf).

The EM500-CO2 specification describes an environmental MEMS temperature sensor. Its stated
accuracy is ±0.3 °C at 0–70 °C. That specification does not provide a correction for a
sun-exposed housing. This assessment concerns the eight EM500-CO2 air channels. It does not
apply an air correction to soil or contact probes. See the
[EM500-CO2 datasheet](https://resource.milesight.com/milesight/iot/document/em500-co2-datasheet-en.pdf)
and [EM500-SMTC installation](https://www.milesight.com/iot/product/lorawan-sensor/em500-smtc).

The checked-in [device map](data/device_block_map.json) places ATMOS in block I. The eight
EM500 sensors belong to other vineyard blocks. These records do not supply a colocated air
reference. Real block, slope, shade and airflow differences can follow the daily solar cycle. A
fit to ATMOS can remove real vineyard variation along with sensor heating. This is an
interpretation limit, not proof of the cause of each difference. NWS
[siting guidance](https://www.weather.gov/abq/coop_siting) explains the importance of exposure
and airflow for air-temperature measurements.

## Bounded IHV comparison

The read-only query covers October 21 through November 3, 2026, in Pacific local time. The UTC
window is `2026-10-21T07:00:00Z` to `2026-11-04T08:00:00Z`, with the end excluded. It includes
the November 1 daylight-saving transition. There are 674 possible half-hour bins.

The query returns 5,351 nonempty EM500 half-hour temperature means and 2,022 ATMOS records. For
ATMOS, it selects the last raw response in each ten-minute interval. The existing decoder
extracts air temperature, solar radiation and wind. The retained evidence contains only those
scalars, times and sensor labels. No raw response or credential is retained.

The analysis averages ATMOS scalars within each half-hour bin and requires at least two
reference samples. It joins only identical bins and fills no gaps. All 674 reference bins pass.
The sanity screen rejects no record. Individual EM500 means can contain different numbers of
raw readings. The ten-minute ATMOS selection also omits extra readings within an interval. This
is a comparison of the selected interval summaries, not every original sample.

The first ten local dates form the training set. October 31 through November 3 are held out
before fitting. The split is `2026-10-31T07:00:00Z`. Each sensor has 465–480 training bins and
187–194 test bins. The extra hour appears only in the test period. The fit uses each sensor's
own training data. It does not test transfer to an unseen sensor.

The response is EM500 temperature minus ATMOS air temperature. A constant-offset model is the
baseline. The solar model adds station irradiance as one linear term. All coefficients use only
training data. The reported RMSE measures the remaining temperature difference from ATMOS on
the four later dates. It is not an absolute thermometer-accuracy result.

| EM500-CO2 unit | Paired bins | Night median difference, °C | Sun median difference, °C | Constant test RMSE, °C | Solar test RMSE, °C | RMSE reduction |
| -------------- | ----------- | --------------------------- | ------------------------- | ---------------------- | ------------------- | -------------- |
| 1              | 674         | -0.87                       | +5.07                     | 2.28                   | 1.13                | 50.5%          |
| 2              | 674         | -0.13                       | +3.35                     | 1.83                   | 1.02                | 44.6%          |
| 3              | 674         | -1.77                       | +5.07                     | 2.56                   | 1.48                | 42.3%          |
| 4              | 674         | -1.65                       | +2.78                     | 2.07                   | 1.41                | 31.6%          |
| 5              | 652         | -2.62                       | +3.59                     | 2.59                   | 1.79                | 30.9%          |
| 6              | 658         | -0.89                       | +4.38                     | 2.42                   | 1.20                | 50.3%          |
| 7              | 673         | -2.00                       | +1.90                     | 1.70                   | 1.43                | 15.6%          |
| 8              | 672         | -1.60                       | +3.73                     | 2.20                   | 1.43                | 35.1%          |

Night means station irradiance at or below 10 W/m². Sun means at or above 200 W/m². The median
differences use the full fixed window. The RMSE columns use only held-out dates. Lower RMSE
means closer agreement with ATMOS at another location.

Solar-linked fits reduce held-out RMSE by 15.6–50.5% against the constant-offset baseline. The
solar model improves all four test dates for six sensors. Units 5 and 7 improve only three of
four dates. Test RMSE remains 1.02–1.79 °C. These are observed associations over one autumn
window. They do not identify a sensor error or qualify summer, shade or seasonal performance.

An exploratory model also adds `solar / (station wind + 1)` alongside solar. It lowers the
aggregate test RMSE further, to 0.91–1.79 °C. The `+1` is a numerical modeling choice, not a
manufacturer law. Station wind does not measure airflow at each EM500. No operational model is
selected from these comparisons.

The
[diagnostic figure](../tmp/tasks/sensors/solar-temperature-2026-11-04/evidence/solar-differences.png)
shows training and held-out bins separately. The
[analysis record](../tmp/tasks/sensors/solar-temperature-2026-11-04/evidence/analysis.json)
retains coefficients, daily results, exclusions, source hashes and exact model definitions.
These local evidence links are unavailable in a fresh checkout.

## Qualification before derived readings

A solar-based correction is plausible as a sensor-specific experiment. It needs independent
reference data before use in dashboards, growing-degree calculations or canonical exports. This
conclusion combines the IHV associations with the manufacturer measurement limits above.
METER's
[aspirated-reference experiment](https://repag.metergroup.com/_media/atmos_41_comparison_testing.pdf)
and Apogee's
[shield comparison](https://www.apogeeinstruments.com/accuracy-differences-in-naturally-vs-fan-aspirated-shields/)
support checking radiation and ventilation together.

1. Confirm the sensor channel, timestamp meaning, mounting height, shield and local exposure.
2. Collect simultaneous readings beside a checked air reference in an aspirated shield.
3. Record local sun, shade and wind through sunny, cloudy and low-wind periods.
4. Set the error tolerance before fitting. Reserve whole dates for testing and separate sensors
   for any transfer claim.
5. Compare raw, offset-only and radiation-plus-wind results. Keep any derived series labeled
   and preserve the original readings.

The current investigation is complete. Field calibration and operational correction remain
unqualified. The [sensor tracker](TODO.md#analysis-and-dashboards) owns that separate work.
