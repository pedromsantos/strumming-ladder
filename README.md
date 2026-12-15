# The Strumming Ladder

Guitar rhythm patterns, ordered so that most of them add, move or remove a stroke or a note or two from a pattern you already know. One web page with three tabs:

- **Strumming:** 117 strumming patterns in 10 levels, each with songs it is heard in.
- **Fingerpicking:** 83 fingerpicking patterns in 11 levels, from a steady thumb to Travis picking, percussion, tremolo and polyrhythms.
- **Bossa nova:** 30 bossa nova patterns in 4 levels, from the thumb and the chord together to two-bar phrases, played with jazz chord grips.

Every pattern has a diagram, a line of rhythm notation and a play button. You can hear it as a click track or on a synthesised guitar, over a chord progression you choose or type in, at any tempo. You can tick the patterns you can play, and share a link to one pattern. Ticks and choices are kept in your own browser only. Once opened, the page works with no network, and it can be installed as an app (Add to Home Screen on a phone).

- Web page: <https://pedromsantos.dev/strumming-ladder/>

The song pairings come from guitar lessons, tabs and studies of recordings, and were not checked against the recordings. Found a wrong pattern? Please use the feedback form linked on the page, or open an issue.

The author is a guitar student, not a teacher, and made these materials for their own practice.

`index.html`, `og.png`, `manifest.webmanifest`, `sw.js` (the service worker that keeps a copy of the page for when there is no network) and the icons (`icon-192.png`, `icon-512.png`, `icon-maskable.png`, `apple-touch-icon.png`) are generated files; edits made here by hand will be overwritten.

## Checks

The page is checked by the scripts in `.github/`. The tool versions are pinned, so a check gives the same answer every time.

- **Every push and pull request** (`workflows/checks.yml`): `scripts/check_page.py` confirms that nothing unpublished is in the page, that its address, link-preview tags and picture are right, that every in-page link has a target, that it loads no script from another site but the visit counter, that it stays under a size ceiling, and that the files that make it an app are there and right: the manifest and what it says, each icon's size, and the service worker. Then the W3C Nu validator (offline) and html-validate check the HTML.
- **After every GitHub Pages deploy, and every Monday** (`workflows/live.yml`): `scripts/check_live.py` confirms that the page, its picture and its app files served are this commit's, the page compressed and small enough, that the old github.io address redirects here, and that links to other sites still answer. Then Lighthouse CI (`lighthouserc.json`) holds the live page to accessibility, best practices and SEO at 100, performance at 95 or more with at most 150 ms of blocking time (the median of its three runs, as a first run on a cold machine can be much slower), layout shift under 0.05, at most 200 KB transferred and 21,000 elements. The visit counter is blocked in Lighthouse's browser, so its runs are not counted as visits; the reports are kept with each run.
- **Before a push**, in a checkout with `git config core.hooksPath .github/hooks`: `hooks/pre-push` runs `check_page.py` on each commit being pushed.

The generator runs `check_page.py`, an HTML lint and browser tests of the players before a new page is committed here.

## Licence

© 2026 Pedro Santos. Text and diagrams are licensed under [Creative Commons Attribution-ShareAlike 4.0 International](https://creativecommons.org/licenses/by-sa/4.0/).
