# Component stylesheet

`shadcn.css` retains the Tailwind stylesheet from the `shadcn` 4.23.0 npm distribution. It
supplies the existing variants, keyframes, and utilities. Keep its
[MIT license](../../../public/licenses/shadcn.LICENSE) with the asset.

The application imports this stylesheet directly. It does not need the package's CLI or
registry code to build or run. The source distribution is
[shadcn 4.23.0](https://www.npmjs.com/package/shadcn/v/4.23.0), file `dist/tailwind.css`.

Original SHA-256: `4c371f7a1ff5d219ae2f7ff28bd256b4346fd546fe46fbae22092e57db2f0fae`. The local
file adds attribution and uses repository formatting.

Before updating the asset, compare the production CSS with its behavior baseline. Verify the
affected controls in the native frontend. Retain the source version, digest, and license in the
update.

The production build copies the license to `/licenses/shadcn.LICENSE`.
