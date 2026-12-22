"""Builds a short «Froschkönig» sequence with sound as IIIF Presentation 4.0, in two packagings.

The sequence:
  1. Scene 1 «Am Brunnen» with a follow spot on the marionette and the frog recording.
  2. Scene 2 «Im Schloss».
  3. The theatre with the red main curtain lowered and the app's curtain sound.

Packaging A: one Manifest with three Scenes; a Range lists them as the menu.
Packaging B: one Manifest per Scene; a Collection lists them as the menu.

Scenes 1 and 2 are taken from plays/froschkoenig.json (written by build_manifests.py), so that
script must run first. Audio is streamed from archive.org, as in the app (src/audio/ambient.ts,
assets/sounds/archive.json); nothing is copied or cut.

Output: <out>/story/*.json, <out>/story/README.md (with the results matrix read from
<out>/story/results.csv, created once and then only read), <out>/models/stage_closed.glb and
<out>/models/main_curtain.glb.

usage: python3 -I build_story.py <puppetshow checkout> <output folder>
"""
import copy
import csv
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_manifests import (  # noqa: E402
    BASE,
    CONTEXT,
    Builder,
    copy_glb,
    lang,
    lit_paper,
    meta,
    model_anno,
    order,
    point,
    r,
    rotate_y,
    scale,
    write,
)

SBASE = f"{BASE}story/"
PLAY_URL = f"{BASE}plays/froschkoenig.json"
VIEWERS = ["Aleph+UV", "Kompakkt", "Voyager", "X_ITE"]

# assets/sounds/archive.json: the play's playlist "frogs" and the curtain cue "opening"
FROGS = {
    "url": "https://archive.org/download/Bigfrogs/BigfrogsHiFi.mp3",
    "title": "Bigfrogs",
    "creator": "Asaguare",
    "rights": "http://creativecommons.org/licenses/by-nc-sa/3.0/",
    "licence": "CC BY-NC-SA 3.0",
    "page": "https://archive.org/details/Bigfrogs",
}
CURTAIN_SOUND = {
    "url": "https://archive.org/download/OdaKlonkEinHausDasKlingt/" + urllib.parse.quote("OdaKlonk_Ein Haus das klingt.mp3"),
    "title": "Ein Haus das klingt (excerpt «Eröffnung», 38–51 s)",
    "creator": "Oda Klonk",
    "rights": "http://creativecommons.org/licenses/by-nc-nd/3.0/",
    "licence": "CC BY-NC-ND 3.0",
    "page": "https://archive.org/details/OdaKlonkEinHausDasKlingt",
    "start": 38,
    "end": 51,
}

# Follow spot of scene 1: the brightest valid value (the schema caps `relative` at 1.0), a narrow cone,
# aimed at a point (variants B·spot*: viewers show a spot only when the other lights are dim)
SPOT_INTENSITY = 1.0
SPOT_ANGLE = 12.0
DIM = {"light-room": 0.1, "light-front-left": 0.15, "light-front-right": 0.15, "light-top": 0.15}

# The main curtain (assets/stage_parts/Main_Curtain.glb): a 1×1 quad (node scale 1.2695) facing −z, with the
# cloth from 376/1024 of the texture height down to the hem (src/stage/main-curtain.ts, CLOTH_TOP).
CURTAIN_QUAD = 1.26950455
CLOTH_FRACTION = 1 - 376 / 1024
CURTAIN_WIDTH = 1.14  # a little wider than the drapes of the stage front (x −0.554 … 0.555)
CURTAIN_CLOTH_TOP = 1.0  # behind the valance of the drapes (top at y 1.092)
CURTAIN_Z = 0.36  # just behind the drapes (z 0.37), at the front edge of the floor (z 0.372)


def quantity(v):
    return {"type": "Quantity", "quantityValue": r(v, 3), "unit": "relative"}


def audio_source(s, fragment_id=None):
    src = {"id": s["url"], "type": "Audio", "format": "audio/mpeg", "label": lang(none=f"{s['creator']}: {s['title']}"), "rights": s["rights"]}
    if not fragment_id:
        return src
    return {"id": fragment_id, "type": "SpecificResource", "source": src, "selector": [{"type": "FragmentSelector", "value": f"t={s['start']},{s['end']}"}]}


def ambient_audio(sid, key, label, source, volume, loop=False):
    a = {"id": f"{sid}/anno/audio-{key}", "type": "Annotation", "motivation": ["painting"], "label": label}
    if loop:
        a["timeMode"] = "loop"
    a["body"] = {"id": f"{sid}/audio/{key}", "type": "AmbientAudio", "label": label, "source": source, "volume": quantity(volume)}
    a["target"] = {"id": sid, "type": "Scene"}
    return a


def rebase(obj, old, new):
    """The play's Scene with every id moved from the old Scene id to the new one."""
    return json.loads(json.dumps(obj).replace(old, new))


class Story:
    def __init__(self, ps, out):
        self.ps, self.out = ps, out
        self.b = Builder(ps, out)
        self.st = self.b.stage
        self.play = json.loads((out / "plays/froschkoenig.json").read_text("utf-8"))
        self.common = {k: self.play[k] for k in ("rights", "requiredStatement", "homepage")}
        self.rows = []

    # ------------------------------------------------------------ models
    def models(self):
        copy_glb(self.ps / "assets/stage_parts/Stage_Parent.glb", self.out / "models/stage_closed.glb", lit_paper)
        copy_glb(self.ps / "assets/stage_parts/Main_Curtain.glb", self.out / "models/main_curtain.glb", lit_paper)

    # ------------------------------------------------------------ the three Scenes
    def play_scene(self, n, sid):
        sc = self.play["items"][n - 1]
        return rebase(copy.deepcopy(sc), sc["id"], sid)

    def scene_brunnen(self, sid):
        sc = self.play_scene(1, sid)
        annos = sc["items"][0]["items"]
        mar = next(a for a in annos if a["id"].endswith("/anno/marionette"))
        mx, _, mz = (mar["target"]["selector"][0][k] for k in ("x", "y", "z"))
        for a in annos:
            key = a["id"].rsplit("/", 1)[-1]
            if key in DIM:
                a["body"]["intensity"] = quantity(DIM[key])
            if key == "light-followspot":
                a["body"]["intensity"] = quantity(SPOT_INTENSITY)
                a["body"]["angle"] = SPOT_ANGLE
                a["body"]["lookAt"] = point(mx, 0.2, mz)
        label = lang("Froschquaken (Bigfrogs)", "Frogs croaking (Bigfrogs)")
        annos.append(ambient_audio(sid, "frogs", label, audio_source(FROGS), 0.5, loop=True))
        sc["label"] = lang("1 · Am Brunnen – Verfolger auf der Marionette, Froschquaken", "1 · Am Brunnen – follow spot on the marionette, frogs croaking")
        return sc

    def scene_schloss(self, sid):
        sc = self.play_scene(2, sid)
        sc["label"] = lang("2 · Im Schloss", "2 · Im Schloss (in the castle)")
        return sc

    def scene_vorhang(self, sid):
        """The stage with its drapes and the red main curtain lowered; neutral light, audience camera, curtain sound."""
        st = self.st
        stage = model_anno(sid, f"{sid}/anno/stage", BASE + "models/stage_closed.glb",
                           lang("Theaterbühne mit Draperie (SKKG 30717.1)", "Paper theatre stage with drapes (SKKG 30717.1)"),
                           [rotate_y(180)] + ([scale(st.scale)] if abs(st.scale - 1) > 1e-6 else []), tuple(st.offset))
        sx = CURTAIN_WIDTH / CURTAIN_QUAD
        height = CURTAIN_CLOTH_TOP / CLOTH_FRACTION  # whole quad, so that its cloth band reaches from the floor to CURTAIN_CLOTH_TOP
        sy = height / CURTAIN_QUAD
        curtain = model_anno(sid, f"{sid}/anno/curtain", BASE + "models/main_curtain.glb",
                             lang("Hauptvorhang (geschlossen)", "Main curtain (lowered)"),
                             [rotate_y(180), {"type": "ScaleTransform", "x": r(sx, 5), "y": r(sy, 5), "z": 1.0}],
                             (0.0, height / 2, CURTAIN_Z))
        brunnen = self.play["items"][0]
        old = brunnen["id"]
        keep = [a for a in brunnen["items"][0]["items"] if a["id"].rsplit("/", 1)[-1] in ("camera", "light-room", "light-front-left", "light-front-right", "light-top")]
        label = lang("Vorhangmusik der App (Oda Klonk, «Eröffnung»)", "The app's curtain music (Oda Klonk, «Eröffnung»)")
        annos = [stage, curtain] + rebase(copy.deepcopy(keep), old, sid) + [ambient_audio(sid, "curtain", label, audio_source(CURTAIN_SOUND, f"{sid}/audio/curtain/source"), 0.6)]
        sc = {k: v for k, v in brunnen.items() if k not in ("id", "label", "items", "annotations")}
        return {"id": sid, "type": "Scene", "label": lang("3 · Vorhang", "3 · Curtain")} | sc | {"items": [{"id": f"{sid}/page/1", "type": "AnnotationPage", "items": annos}]}

    SCENES = (("brunnen", "scene_brunnen"), ("schloss", "scene_schloss"), ("vorhang", "scene_vorhang"))

    # ------------------------------------------------------------ manifests
    def metadata(self):
        return [
            meta("Stück", "Play", "Der Froschkönig"),
            meta("Ablauf", "Sequence", "1. Am Brunnen (Verfolger, Froschquaken) · 2. Im Schloss · 3. Vorhang (Vorhangmusik)"),
            meta("Ton 1", "Sound 1", f"{FROGS['creator']}, «{FROGS['title']}», {FROGS['licence']}, {FROGS['page']}", "none"),
            meta("Ton 2", "Sound 2", f"{CURTAIN_SOUND['creator']}, «{CURTAIN_SOUND['title']}», {CURTAIN_SOUND['licence']}, {CURTAIN_SOUND['page']}", "none"),
            meta("Erzeugt mit", "Generated with", "build_story.py", "none"),
        ]

    def manifest(self, name, label, summary, scenes, **extra):
        url = f"{SBASE}{name}.json"
        m = {"@context": CONTEXT, "id": url, "type": "Manifest", "label": label, "summary": summary, "metadata": self.metadata(),
             **copy.deepcopy(self.common), "seeAlso": [{"id": PLAY_URL, "type": "Manifest", "label": lang("Das ganze Stück", "The whole play")}],
             "items": scenes}
        m |= extra
        write(self.out / "story" / f"{name}.json", order(m))
        return url

    def packaging_a(self):
        name = "froschkoenig-story"
        scenes = [getattr(self, fn)(f"{SBASE}{name}/scene/{n}") for n, (_, fn) in enumerate(self.SCENES, 1)]
        ref = lambda s: {"id": s["id"], "type": "Scene", "label": s["label"]}  # noqa: E731
        rng = {"id": f"{SBASE}{name}/range/ablauf", "type": "Range", "label": lang("Ablauf", "Sequence"), "items": [ref(s) for s in scenes]}
        self.manifest(name, lang("Der Froschkönig – drei Bilder mit Ton", "Der Froschkönig – three scenes with sound"),
                      lang("Drei Scenes in einem Manifest: Am Brunnen (Verfolger, Froschquaken), Im Schloss, Vorhang (Vorhangmusik). Ein Range listet sie als Menü.",
                           "Three Scenes in one Manifest: Am Brunnen (follow spot, frogs), Im Schloss, Curtain (curtain music). A Range lists them as the menu."),
                      scenes, structures=[rng])
        self.rows.append(("A", f"{name}.json", "One Manifest, 3 Scenes + Range", "a menu (Range or Scene list) to go to Scene 2 and 3 and back", 0))

    def packaging_b(self):
        coll_url = f"{SBASE}froschkoenig-story-collection.json"
        items = []
        for n, (key, fn) in enumerate(self.SCENES, 1):
            name = f"froschkoenig-story-{n}-{key}"
            sc = getattr(self, fn)(f"{SBASE}{name}/scene/1")
            url = self.manifest(name, sc["label"], lang(f"Bild {n} von 3 der Folge «Der Froschkönig – drei Bilder mit Ton».", f"Scene {n} of 3 of the sequence «Der Froschkönig – three scenes with sound»."),
                                [sc], partOf=[{"id": coll_url, "type": "Collection"}])
            items.append({"id": url, "type": "Manifest", "label": sc["label"]})
            self.rows.append((f"B{n}", f"{name}.json", sc["label"]["en"][0], {1: "spot on the marionette, frogs croaking (after a click on the page)", 2: "castle backdrop, five props, marionette", 3: "closed red curtain inside the drapes, curtain music (13 s)"}[n], 0))
        coll = {"@context": CONTEXT, "id": coll_url, "type": "Collection",
                "label": lang("Der Froschkönig – drei Bilder mit Ton", "Der Froschkönig – three scenes with sound"),
                "summary": lang("Ein Manifest pro Bild; die Collection ist das Menü.", "One Manifest per scene; the Collection is the menu."),
                **copy.deepcopy(self.common), "items": items}
        write(self.out / "story" / "froschkoenig-story-collection.json", order(coll))
        self.rows.append(("B·C", "froschkoenig-story-collection.json", "Collection of the 3 Manifests", "a menu of the 3 scenes, back and forth", None))

    # ------------------------------------------------------------ README
    def readme(self):
        res_path = self.out / "story" / "results.csv"
        if not res_path.exists():
            with res_path.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["option", "viewer", "status", "basis", "date", "note"])
                for key, *_ in self.rows:
                    for v in VIEWERS:
                        w.writerow([key, v, "?", "", "", ""])
        results = {}
        with res_path.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                results[(row["option"], row["viewer"])] = row
        icon = {"yes": "✅", "partly": "⚠️", "no": "❌", "?": "❓", "": "❓"}
        enc = lambda u: urllib.parse.quote(u, safe="")  # noqa: E731
        L = [
            "# «Der Froschkönig» – three scenes with sound",
            "",
            "1. **Am Brunnen** (scene 1 of the play) with a follow spot on the marionette and the frog recording «Bigfrogs» (Asaguare, CC BY-NC-SA 3.0).",
            "2. **Im Schloss** (scene 2 of the play).",
            "3. **Curtain**: the stage with its drapes and the red main curtain lowered, with the app's curtain music (Oda Klonk, «Ein Haus das klingt», 38–51 s, CC BY-NC-ND 3.0).",
            "",
            "Two packagings of the same three Scenes, each with a menu to go forward and back:",
            "",
            "- **A** – one Manifest with three Scenes; a Range «Ablauf» lists them (`froschkoenig-story.json`).",
            "- **B** – one Manifest per Scene, with `partOf` pointing to a Collection that lists them (`froschkoenig-story-collection.json`).",
            "",
            "Audio is an `AmbientAudio` painting annotation on the Scene; the frogs loop (`timeMode: loop`), the curtain music is a",
            "`SpecificResource` with a `FragmentSelector` `t=38,51` on the archive.org recording (the ND licence allows no cut copy).",
            "Browsers play sound only after a click on the page. The follow spot uses intensity 1.0, the schema's maximum, with the other",
            "lights dimmed, because the viewer tests (variants B·spot) showed the spot only faintly or not at all next to brighter lights.",
            "Generated with `build_story.py`; the matrix is read from `results.csv` (edit that file, then rerun the script).",
            "",
            "## Results",
            "",
            "✅ works · ⚠️ partly · ❌ does not work · ❓ not yet tested. *test* = seen in the browser.",
            "",
            "| Test | " + " | ".join(VIEWERS) + " |",
            "|---|" + "---|" * len(VIEWERS),
        ]
        for key, file, title, *_ in self.rows:
            cells = []
            for v in VIEWERS:
                rr = results.get((key, v), {})
                c = icon.get(rr.get("status", "?"), "❓")
                if rr.get("basis"):
                    c += f" {rr['basis']}"
                if rr.get("note"):
                    c += f" – {rr['note']}"
                cells.append(c)
            L.append(f"| **{key}** {title} | " + " | ".join(cells) + " |")
        L += ["", "## Files and viewer links", "", "| Test | File | Expect | Open in |", "|---|---|---|---|"]
        for key, file, title, expect, cv in self.rows:
            u = SBASE + file
            links = [f"[Manifestival](https://morphosource.github.io/manifestival/?iiif-content={enc(u)})",
                     f"[Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content={enc(u)})",
                     f"[Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?manifest={enc(u)}" + (f"&cv={cv}" if cv is not None else "") + ")"]
            L.append(f"| **{key}** | [{file}]({file}) | {expect} | {' · '.join(links)} |")
        (self.out / "story" / "README.md").write_text("\n".join(L) + "\n", "utf-8")

    def run(self):
        self.models()
        self.packaging_a()
        self.packaging_b()
        self.readme()


if __name__ == "__main__":
    Story(Path(sys.argv[1]), Path(sys.argv[2])).run()
    print("written:", sorted(p.name for p in (Path(sys.argv[2]) / "story").glob("*.json")))
