# Libraries the pages use (`web/vendor`, task 0.12)

The pages load nothing from other sites. These files were copied once, on 29 Dec 2026,
and each one was checked against the fingerprint its publisher gives. The web server's
browser rule (`frontend/Caddyfile`, Content-Security-Policy) allows scripts, fonts and
data only from foca.ge itself. `tests/test_step0.py` checks that the files below are
unchanged.

| File | What | From | Checked against |
|---|---|---|---|
| `xlsx-0.20.3.full.min.js` | SheetJS 0.20.3 (Excel files) | cdn.sheetjs.com (official; SheetJS no longer publishes on npm/cdnjs) | the version inside the file; no published fingerprint |
| `react-18.2.0.production.min.js` | React 18.2.0 (PriceCheck) | cdnjs | cdnjs sha512 |
| `react-dom-18.2.0.production.min.js` | ReactDOM 18.2.0 (PriceCheck) | cdnjs | cdnjs sha512 |
| `pdfjs-3.11.174/pdf.min.js`, `pdf.worker.min.js` | pdf.js 3.11.174 (reading app invoices) | cdnjs | cdnjs sha512, and the sha384 already in `web/dashboard/app.js` |
| `fonts/noto-sans-georgian.css` + 7 `.woff2` | Noto Sans Georgian (variable, 400–800) | Google Fonts | the CSS points only at the local files |
| `fonts/montserrat.css` + 5 `.woff2` | Montserrat (variable, 400–800; Latin letters and figures in the 2026 look, copied 30 Dec 2026) | Google Fonts | the CSS points only at the local files |

The Dashboard and the Storage page now use the same SheetJS (0.20.3; the Dashboard had 0.18.5).

To update a library: download the new version, check its fingerprint, put it here under a new
name with the version in it, change the page that loads it and the list in `tests/test_step0.py`.
