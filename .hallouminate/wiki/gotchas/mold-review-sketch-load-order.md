# Gotcha: wait for the saved sketch before opening the Mold review editor

Mount the Excalidraw sketch editor only after the working copy of the review has loaded, and mount it again for each loaded revision. Excalidraw reads its initial scene one time, on mount. An editor that mounts before the load shows a blank sketch, and the next autosave writes that sketch over the saved one. Pull request #957 fixed this in `frontend/mold-review/src/main.jsx`.

## What went wrong

- The editor mounted before `/api/review` returned. On a slow load it opened a blank sketch.
- The next edit then overwrote the saved sketch. Each save returned HTTP 200, so no error showed the loss.[^957]
- Before the fix, the switch button stayed enabled during a switch. A test that clicked it two times sent two requests, and the duplicate erased a saved edit.[^957]

## The rules in the code at `7f50609e`

- `hydrate` copies the working copy into the page state and then increases `hydrationVersion` (`frontend/mold-review/src/main.jsx:39-51`).
- The editor renders only when `hydrationVersion > 0`, and `hydrationVersion` is its React `key`. So each load mounts a new editor with the loaded scene (`frontend/mold-review/src/main.jsx:466-469`).
- A failed first load never calls `hydrate`, so the editor stays closed (`frontend/mold-review/src/main.jsx:53-61`).
- `switchRevision` sets `switching` while its request runs, and the switch button is disabled while `switching` is true. A failed switch clears `switching`, so the user can try again (`frontend/mold-review/src/main.jsx:385-403,427`).

## How the tests hold the order

The load-order tests hold the real request or response, because a fast local server answers before the race can happen (`frontend/mold-review/tests/review.spec.js:63`).[^930]

- `reload restores editable Excalidraw scene after autosave` holds the `/api/review` response of the reloaded page. It checks that the status is `Loading` and that no editor exists, then releases the response. It draws one rectangle and checks both rectangle ids in the POST and in a new server read (`frontend/mold-review/tests/review.spec.js:241-283`).
- `switching revisions after reload edits the destination sketch` double-clicks the switch button and expects the button to be disabled. It makes that switch fail and expects a second try to work. Then it checks that the first save holds both rectangles of revision 2 and that revision 1 is unchanged (`frontend/mold-review/tests/review.spec.js:285-326`).
- `a failed review load does not open or autosave a blank sketch` expects no editor and no autosave request (`frontend/mold-review/tests/review.spec.js:327-342`).
- Pull request #930 fixed the same kind of race in a test. `AC-6 stale tab keeps dirty work when a new revision arrives` holds the autosave request of tab A until tab B has switched (`frontend/mold-review/tests/review.spec.js:47-90`). Before that fix, the stale-write probe could arrive before the save of tab A. Then the probe was the first valid write and correctly returned 200.[^930]

[^957]: Pull request #957, sections "What changed", "Why", and "How to verify". Merged 2026-12-20.
[^930]: Pull request #930, sections "What changed" and "Why". Merged 2026-12-19.

_Source: pull requests #930 and #957, `frontend/mold-review/src/main.jsx`, `frontend/mold-review/tests/review.spec.js` · Updated: 2026-12-21 · Supersedes: nothing_
