# KSTS weather observation recovery

The one-day Weather.gov comparison found 14 KSTS observations missing from both ThingsBoard
copies. It found no values that differed from the source. The 02:15 scheduled sync failed while
uploading to ThingsBoard.

One guarded replay sent the missing observations to the existing KSTS reference device. The
separate readback matched all 28 fields across the 14 original timestamps in both database
copies. The hourly schedule kept its original configuration. The next scheduled run still needs
readback.

- [One-day source and database comparison](comparison.json)
- [Replay and independent readback](restored-proof.json)
