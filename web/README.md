# The live page

The page at https://vaibhavpanchal9.github.io/pune-aqi/ as a project of its own: React and TypeScript, built
with Vite. It asks the public service for its answers and draws them. It asks no other address for anything:
the typefaces are files in `src/fonts/`, with their licences in `public/licences/`.

Until the switch, the live page is still the old one (`../page/`, built into `../docs/index.html`).
Why the page moved here, what was given up and the rules it is built by: `../docs/decisions.md`, 2026-12-24.

```bash
npm ci              # the packages, exactly as package-lock.json names them; no package runs a script
npm run dev         # the page on this computer
npm run lint        # Biome: style and common mistakes
npm run typecheck   # TypeScript, strict
npm test            # Vitest
npm run build       # the files that are deployed, in dist/
npm run size        # is the build inside its size limits?
npm run check       # all of the above, as CI runs them
```

Node 26. Every version in `package.json` is exact.
