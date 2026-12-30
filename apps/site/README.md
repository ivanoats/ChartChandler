# ChartChandler website

[Production](https://chartchandler.netlify.app/) is a static Next.js export. It has no connection to the local Studio, job registry, renderer or private data. The services link opens a draft in the visitor’s mail app. The website does not collect project briefs.

## Develop and verify

From the repository root, use the pinned versions in the [workspace setup](../../README.md#set-up-the-workspace). Start the site with `pnpm --filter @chart-chandler/site dev --port 3048`.

```sh
pnpm --filter @chart-chandler/site typecheck
pnpm --filter @chart-chandler/site build
uv run --project services/factory --frozen python apps/site/scripts/footprints.py --check
pnpm exec playwright install chromium
python3 -m http.server 4108 --bind 127.0.0.1 --directory apps/site/out
```

From a second terminal run `node tests/renderers/web/site.mjs`. The same test accepts a production origin as its first argument. It checks the example viewer, keyboard and touch controls, page budget, copy actions and email draft at four screen sizes. It never sends email.

## Map sources

The Larch Lake, Kestrel Sound and Bridgewater maps are original, fictional illustrations for the site. Their terrain, coastal depths and street patterns come from [landscapes.py](scripts/landscapes.py). The SVG labels and routes live in [plates.tsx](app/plates.tsx). These illustrations are separate from the factory’s acceptance outputs. They are unsuitable for navigation.

The base layers are checked in so building the website needs only Node.js and pnpm. To redraw them, run `python3 apps/site/scripts/landscapes.py` with NumPy, SciPy and Pillow installed. Review the resulting WebP layers, depth figures, labels and routes together before publication.

The Juniper Wash diagrams come directly from the factory's proposal renderer using [the workshop brief](../../examples/intake/workshop.json) with one and two sheets. To regenerate them, run the footprints command above without `--check`. Review any change in scale against the quickstart. Only the sheet geometry and trail appear in the diagrams.

## Deployment

Netlify watches [ivanoats/ChartChandler](https://github.com/ivanoats/ChartChandler) through the Netlify GitHub App. Each pull request targeting `main` gets a Deploy Preview. Open the Netlify check on the PR to review it. New commits update the same preview URL. Netlify may ask a maintainer to review a deploy from an untrusted contributor.

A push to `main` starts a production build. The last successful production deploy stays live if the build fails. GitHub Actions checks the code independently. It needs no Netlify credentials.

The [Netlify project](https://app.netlify.com/projects/chartchandler) uses the repository root as its base and `apps/site` as the package directory. [netlify.toml](netlify.toml) builds only the site workspace and publishes `apps/site/out`. Keep Netlify state, credentials, local proofs and acceptance artifacts out of the deploy.

Run the browser checks against a preview by replacing `123` with the pull request number.

```sh
node tests/renderers/web/site.mjs https://deploy-preview-123--chartchandler.netlify.app
```
