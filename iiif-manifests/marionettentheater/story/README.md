# «Der Froschkönig» – three scenes with sound

1. **Am Brunnen** (scene 1 of the play) with a follow spot on the marionette and the frog recording «Bigfrogs» (Asaguare, CC BY-NC-SA 3.0).
2. **Im Schloss** (scene 2 of the play).
3. **Curtain**: the stage with its drapes and the red main curtain lowered, with applause (Amada44, «Sound Effects – Applause after a concert», Wikimedia Commons, CC0).

Two packagings of the same three Scenes, each with a menu to go forward and back:

- **A** – one Manifest with three Scenes; a Range «Ablauf» lists them (`froschkoenig-story.json`).
- **B** – one Manifest per Scene, with `partOf` pointing to a Collection that lists them (`froschkoenig-story-collection.json`).

Audio is an `AmbientAudio` painting annotation on the Scene; the frogs loop (`timeMode: loop`), the applause plays once.
Browsers play sound only after a click on the page. The follow spot uses intensity 1.0, the schema's maximum, with the other
lights dimmed, because the viewer tests (variants B·spot) showed the spot only faintly or not at all next to brighter lights.
Generated with `build_story.py`; the matrix is read from `results.csv` (edit that file, then rerun the script).

## Results

✅ works · ⚠️ partly · ❌ does not work · ❓ not yet tested. *test* = seen in the browser.

| Test | Aleph+UV | Kompakkt | Voyager | X_ITE |
|---|---|---|---|---|
| **A** One Manifest, 3 Scenes + Range | ❌ test – blank screen | ⚠️ test – scene 1 with frog sound, no menu to switch to next scene | ❌ test – blank screen | ❌ test – blank screen |
| **B1** 1 · Am Brunnen – follow spot on the marionette, frogs croaking | ❌ test – blank screen | ⚠️ test – scene 1 with frog sound, spot too faint | ❌ test – blank screen | ❌ test – blank screen |
| **B2** 2 · Im Schloss (in the castle) | ✅ test – scene 2 with annotation and menu | ✅ test – scene 2 with annotation | ✅ test – scene 2 without annotation | ✅ test – scene 2 without annotation |
| **B3** 3 · Curtain | ❌ test – blank screen | ✅ test – red curtain with clapping sound | ❌ test – blank screen | ❌ test – blank screen |
| **B·C** Collection of the 3 Manifests | ❌ test – blank screen and no menu | ❌ test – blank screend and error message not a IIIF manifest | ❌ test – blank screen and no menu and failed to load document error message | ❌ test – blank screen and no menu |

## Files and viewer links

| Test | File | Expect | Open in |
|---|---|---|---|
| **A** | [froschkoenig-story.json](froschkoenig-story.json) | a menu (Range or Scene list) to go to Scene 2 and 3 and back | [Manifestival](https://morphosource.github.io/manifestival/?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story.json) · [Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story.json) · [Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?manifest=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story.json&cv=0) |
| **B1** | [froschkoenig-story-1-brunnen.json](froschkoenig-story-1-brunnen.json) | spot on the marionette, frogs croaking (after a click on the page) | [Manifestival](https://morphosource.github.io/manifestival/?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-1-brunnen.json) · [Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-1-brunnen.json) · [Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?manifest=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-1-brunnen.json&cv=0) |
| **B2** | [froschkoenig-story-2-schloss.json](froschkoenig-story-2-schloss.json) | castle backdrop, five props, marionette | [Manifestival](https://morphosource.github.io/manifestival/?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-2-schloss.json) · [Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-2-schloss.json) · [Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?manifest=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-2-schloss.json&cv=0) |
| **B3** | [froschkoenig-story-3-vorhang.json](froschkoenig-story-3-vorhang.json) | closed red curtain inside the drapes, applause (59 s) | [Manifestival](https://morphosource.github.io/manifestival/?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-3-vorhang.json) · [Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-3-vorhang.json) · [Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?manifest=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-3-vorhang.json&cv=0) |
| **B·C** | [froschkoenig-story-collection.json](froschkoenig-story-collection.json) | a menu of the 3 scenes, back and forth | [Manifestival](https://morphosource.github.io/manifestival/?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-collection.json) · [Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-collection.json) · [Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?manifest=https%3A%2F%2Fraw.githubusercontent.com%2Fgautschr%2F3D-modelling%2Fmain%2Fiiif-manifests%2Fmarionettentheater%2Fstory%2Ffroschkoenig-story-collection.json) |
