# Deploying the PoolMath live demo

The demo site is the static site in [`site/`](site/) — plain HTML/CSS,
no build step, no server, no external assets at runtime. Its report
section is a snapshot from a real run of the engine (the generation
time is stamped on the page); regenerate it any time by re-running
the engine and rebuilding the page.

## GitHub Pages (publishes the `site/` folder from `main`)

This repo ships `.github/workflows/pages.yml`, which uploads the
`site/` folder as the Pages artifact on every push to `main`.

1. Push this repo to `https://github.com/dhifanka441/poolmath`.
2. On GitHub: **Settings → Pages → Build and deployment → Source:
   GitHub Actions**.
3. Push to `main` (or run the "Deploy demo site to GitHub Pages"
   workflow from the Actions tab).
4. The site goes live at:

   **https://dhifanka441.github.io/poolmath/**

## Local check

```bash
python3 -m http.server 8000 --directory site
# open http://localhost:8000/
```
