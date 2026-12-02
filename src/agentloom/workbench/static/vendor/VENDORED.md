# Vendored front-end libraries

The workbench works offline, so these are shipped in the package rather than loaded
from a CDN. Each file is byte-identical to the file in the npm release tarball, whose
sha512 integrity was checked against the npm registry when it was added.

| File | Package | Version | From the tarball | License | sha256 |
|---|---|---|---|---|---|
| `cytoscape.min.js` | cytoscape | 3.35.0 | `package/dist/cytoscape.min.js` | MIT (`LICENSE-cytoscape.txt`) | `71fa9ebec21a7ca2c40cff6aacc30d1f6464e363662ad4b2c197e1adc770cd94` |
| `marked.umd.js` | marked | 18.4.0 | `package/lib/marked.umd.js` | MIT (`LICENSE-marked.txt`) | `ab94b9fb8f0be18b3f0e3e25982653014149e36edde6a16367e327f10e273bdc` |
| `purify.min.js` | dompurify | 3.5.0 | `package/dist/purify.min.js` | Apache-2.0, chosen from MPL-2.0 OR Apache-2.0 (`LICENSE-dompurify.txt`) | `f69a46022ab1f53e969c8ebbca98172c8995785a9b3be72ea4a12d25b1a1bf67` |

To update one: download `https://registry.npmjs.org/<package>/-/<package>-<version>.tgz`,
check it against `dist.integrity` from `https://registry.npmjs.org/<package>/<version>`,
copy the file above and its license, and update this table.
