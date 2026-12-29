# raidor.dev

Raiyan Kabir's portfolio: nine scenes, each with a small 3D toy taken from a real project.

```sh
npm install
npm run dev
npm run build   # static site in dist/
```

- `index.html` holds all the words and links. The page works without any 3D.
- `src/main.js` runs the page, `src/world.js` draws it: one canvas, one toy per section, only what is on screen.
- `src/toys/` has one file per toy. `src/toy.js` is the shared plastic, shadow and spring. `src/sound.js` makes every sound; there are no audio files.
- `src/data/` is made from the projects themselves by `tools/build-data.mjs` (The Indie Room's venue model, EchoRepos' catalogue, the letters). To run it again, first `npm i --no-save @gltf-transform/core @gltf-transform/functions @gltf-transform/extensions meshoptimizer subset-font opentype.js @fontsource/dela-gothic-one`, then `npm run data -- <folder with clones of TheIndieRoom and EchoRepos>`.
- Add `#stats` to the address and look at `__world.stats` in the console for draw calls and frame times.

Fonts: Dela Gothic One and Hanken Grotesk, both under the SIL Open Font License.
