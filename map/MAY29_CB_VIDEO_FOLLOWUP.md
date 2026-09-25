# May 29 Cb video follow-up

Reviewed September 25, 2026. Source:
`IHV/SORTED/BLOCKS/Cb/2026-05-29/m3m/DJI_202605291411_006/`. This folder is separate from the
earlier May 29 `DJI_202605291338_005` Cb and H4 video survey.

## Decision

Keep the Cb link and its earlier 14.32% track estimate. The same-day Cb group estimate is
97.973%. Native still photos supply most of that estimate. This folder has three D/F video
pairs and six SRT files. It has no native survey photos. Use it as context video. Keep its
frame-extraction hold. The track and frames do not measure optical area or approve ODM input.

Do not add an H4 coverage link. We sampled 1,026 D camera positions, one per second. None lay
inside H4 or within 20 m. The closest was 28 m away. Later wide views may show ground beyond
the camera position. These samples cannot rule out H4 in every frame. The earlier `1338_005`
source still has a distinct H4 pass. Keep that link open.

## Source and optical evidence

The current S3 prefix lists 12 files. The three D MP4s and SRT files on the Studio match the
current S3 MD5 hashes and sizes. `ffprobe` reads the D videos at 421.154, 420.921, and 186.820
seconds. The track samples use the D SRT files. Each paired F file records the same flight.
Count each flight path once.

| D video | One-second samples | Cb-position intervals | Closest H4 distance | Sampled views                                                           |
| ------- | -----------------: | --------------------- | ------------------: | ----------------------------------------------------------------------- |
| `0001`  |                420 | 1–420 s               |               468 m | Vineyard rows at 30–390 s; views change from wide to close and oblique. |
| `0002`  |                420 | 1–8 s                 |                41 m | Wide vineyard at 60 and 390 s; near-ground grass at 210 s.              |
| `0003`  |                186 | 10–22 and 64–70 s     |                28 m | Wide vineyard at 60 s; grass and nearby vegetation at 150 s.            |

The D SRT files have 12,622, 12,615, and 5,580 GPS and pose rows. All sampled positions in the
first video are inside Cb. Its gimbal pitch ranges from about −90° to +3°. Yaw also changes.
The later videos change view direction too. Camera positions do not measure ground area. The
14.32% track estimate is not optical coverage.

The archive holds the read-only scripts, three D SRT files, source hash record, Cb and H4
boundaries, 12 sampled D frames, and contact sheet. It is at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/may29-1411-optical-review-20260925/evidence.tgz`.
The archive SHA-256 is `82327ac2700e9b6ff31769d6a153eb5f81a7b4cd41388dacf23559138bab61de`. S3
readback matched it. The local review directory is `tmp/may29-1411-review-20260925/`. No source
file or hold changed in this review.
