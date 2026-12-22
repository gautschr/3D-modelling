"""Builds test manifests for the ways IIIF Presentation 4.0 offers to give one stage scene
several settings (lighting moods, viewpoints, backdrops) without IIIF Content State.

All variants show the same scene: «Der Froschkönig», scene 1 «Am Brunnen» (stage, backdrop
Seelandschaft, the golden ball, the marionette). They differ only in how the alternatives are
expressed, so a viewer test shows which mechanism works. Each variant is built so that a viewer
that ignores the feature shows something visibly wrong (see EXPECT / FAIL below).

Lighting moods: the four built-in scenes of the app (src/stage/lighting.ts, PRESETS), reduced to
the lights the play manifests already use (room, two front lights, top light, follow spot).

Output: <out>/variants/*.json and <out>/variants/README.md (option table, viewer links, and the
results matrix read from <out>/variants/results.csv, which is created once and then only read).

usage: python3 -I build_variants.py <puppetshow checkout> <output folder>
"""
import copy
import csv
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_manifests import (  # noqa: E402
    ASSETS,
    BACKDROPS,
    BACKGROUND,
    BASE,
    BACK_INSET,
    CAMERA_LOOK,
    CAMERA_POS,
    CONTEXT,
    FOV,
    MARIONETTE,
    SPOT_BAR,
    Builder,
    bounds,
    content_state_encode,
    kelvin_hex,
    lang,
    meta,
    model_anno,
    order,
    point,
    r,
    rotate_y,
    scale,
    slug,
    target,
    translate,
    write,
)
import math  # noqa: E402

import numpy as np  # noqa: E402

PLAY = "froschkoenig"
SCENE_NO = 1
VBASE = f"{BASE}variants/"

# src/stage/lighting.ts PRESETS (dimmers 0…1, Kelvin, colours), only the lights mapped to IIIF
MOODS = {
    "neutral": ("Neutral", "Neutral", dict(room=0.3, front=0.5, frontK=5600, top=0.4, topColor=0xFFF2E0, spot=0.27, spotK=5200, spotAngle=17)),
    "abend": ("Abendstimmung", "Evening", dict(room=0.15, front=0.3, frontK=3000, top=0.55, topColor=0x5A48E8, spot=0.22, spotK=3200, spotAngle=20)),
    "morgen": ("Morgenstimmung", "Morning", dict(room=0.5, front=0.8, frontK=5600, top=0.7, topColor=0xBFE0FF, spot=0.1, spotK=5000, spotAngle=36)),
    "dramatisch": ("Dramatisch", "Dramatic", dict(room=0.06, front=0.03, frontK=4500, top=0.85, topColor=0xFF2010, spot=0.4, spotK=5600, spotAngle=14)),
}
# Viewpoints: the audience view of the app, the closer scene camera of the play manifests, a view from the wings
CAMERAS = {
    "zuschauer": ("Zuschauerblick", "Audience view", CAMERA_POS, CAMERA_LOOK),
    "szene": ("Szenenkamera (näher am Bühnenbild)", "Scene camera (closer to the set)", (0.45, 0.42, 1.05), (0.0, 0.15, -0.05)),
    "seite": ("Blick aus der Gasse links", "View from the left wing", (-1.25, 0.45, 0.55), (0.1, 0.2, -0.1)),
}
VIEWERS = ["Aleph+UV", "Kompakkt", "Voyager", "X_ITE"]
# The builds the *code* results were read from (2026-12-22). Check before re-testing whether the deployed build changed.
VIEWER_BUILDS = {
    "Aleph+UV": "MorphoSource/universalviewer `morphosource` @ ba99c5c (deployed 2026-08-14), aleph-r3f v1.1.2, manifesto-3d @ df03115",
    "Kompakkt": "Kompakkt/Viewer `main` @ 6770799 (deployed 2026-12-17; IIIF code in `src/app/iiif/`)",
    "Voyager": "Smithsonian/dpo-voyager `dev-iiif` @ 54a7448 (2026-12-15; `source/client/io/IIIFManifestReader.ts`)",
    "X_ITE": "vincentmarchetti/iiif-x_ite-demo @ 9890215 (2026-12-15) with iiif-manifest-viewer @ 9385198 and manifesto-prezi4 @ b44bfe4; X_ITE 16.9.2",
}


def hexcol(v):
    return f"#{v:06X}"


def intensity(v):
    return {"type": "Quantity", "quantityValue": r(v, 3), "unit": "relative"}


def tl(t0, t1):
    return {"type": "FragmentSelector", "value": f"t={r(t0, 3)},{r(t1, 3)}"}


def anno(scene_id, anno_id, body, xyz=None, time=None, behavior=None):
    a = {"id": anno_id, "type": "Annotation", "motivation": ["painting"]}
    if behavior:
        a["behavior"] = behavior
    a["body"] = body
    if time is None:
        a["target"] = target(scene_id, anno_id, xyz)
    else:  # a time-limited painting: PointSelector refinedBy a FragmentSelector (spec example uc06_audio_with_3d)
        p = point(*(xyz or (0, 0, 0)))
        p["refinedBy"] = tl(*time)
        a["target"] = {"id": f"{anno_id}/target", "type": "SpecificResource", "source": {"id": scene_id, "type": "Scene"}, "selector": [p]}
    return a


class Variants:
    def __init__(self, ps, out):
        self.b = Builder(ps, out)
        self.ps, self.out = ps, out
        self.st = self.b.stage
        play = json.loads((ps / f"assets/plays/{PLAY}.json").read_text("utf-8"))
        self.play_name = play["name"]
        self.sc = play["scenes"][SCENE_NO - 1]
        src = json.loads((out / "plays" / f"{PLAY}.json").read_text("utf-8"))
        self.common = {k: src[k] for k in ("rights", "requiredStatement", "homepage")}
        self.rows = []  # (key, file, title, feature, expect, fail, scene index for Aleph cv)

    # ------------------------------------------------------------ building blocks
    def set_and_cast(self, sid):
        """Stage, backdrop, props and marionette of the test scene (no lights, no camera)."""
        annos = self.b.set_annos(sid, self.sc.get("backdrop"))
        for n, spot in enumerate(self.sc.get("props", []), 1):
            annos.append(self.b.prop_in_scene(sid, sid, self.b.prop_info(spot["id"]), spot, n))
        annos.append(model_anno(sid, f"{sid}/anno/marionette", ASSETS + MARIONETTE["file"], lang("Marionette (SKKG 46154)", "Marionette (SKKG 46154)"), [], (self.st.center_x, 0.0, 0.0)))
        return annos

    def aim(self):
        return (0.0, 0.15, (self.st.back_z + self.st.front_z) / 2)

    def light_bodies(self, sid, mood, spot_target=None):
        """The mood's lights as (slot, body, position): room, front left/right, top, follow spot."""
        de, en, v = MOODS[mood]
        aim = self.aim()
        d, c = 2.0, math.cos(math.radians(45))
        out = [("room", {"id": f"{sid}/light/{mood}/room", "type": "AmbientLight", "label": lang(f"Raumlicht ({de})", f"Room light ({en})"), "color": "#FFFFFF", "intensity": intensity(v["room"])}, None)]
        for side, sign in (("left", -1), ("right", 1)):
            pos = (aim[0] + sign * d * c * c, aim[1] + d * c, aim[2] + d * c * c)
            body = {
                "id": f"{sid}/light/{mood}/front-{side}",
                "type": "DirectionalLight",
                "label": lang(f"Vorderlicht {'links' if sign < 0 else 'rechts'} ({de})", f"Front light {side} ({en})"),
                "color": kelvin_hex(v["frontK"]),
                "intensity": intensity(v["front"]),
                "lookAt": point(*aim),
            }
            out.append((f"front-{side}", body, pos))
        out.append(("top", {"id": f"{sid}/light/{mood}/top", "type": "DirectionalLight", "label": lang(f"Oberlicht ({de})", f"Top light ({en})"), "color": hexcol(v["topColor"]), "intensity": intensity(v["top"])}, (0.0, 1.5, aim[2])))
        spot = {
            "id": f"{sid}/light/{mood}/followspot",
            "type": "SpotLight",
            "label": lang(f"Verfolger ({de})", f"Follow spot ({en})"),
            "color": kelvin_hex(v["spotK"]),
            "angle": r(v["spotAngle"] / 2, 2),
            "intensity": intensity(v["spot"]),
            "lookAt": {"id": spot_target, "type": "Annotation"} if spot_target else point(self.st.center_x, 0.2, 0.0),
        }
        out.append(("followspot", spot, SPOT_BAR))
        return out

    def lights(self, sid, mood, spot_target=None, behavior=None, time=None):
        return [anno(sid, f"{sid}/anno/light-{mood}-{slot}", body, pos, time, behavior) for slot, body, pos in self.light_bodies(sid, mood, spot_target)]

    def camera(self, sid, key, behavior=None):
        de, en, pos, look = CAMERAS[key]
        body = {"id": f"{sid}/camera/{key}", "type": "PerspectiveCamera", "label": lang(de, en), "lookAt": point(*look), "near": 0.01, "far": 100.0, "fieldOfView": FOV}
        return anno(sid, f"{sid}/anno/camera-{key}", body, pos, behavior=behavior)

    def scene(self, sid, label, annos, comments=None, **extra):
        s = {"id": sid, "type": "Scene", "label": label, "backgroundColor": BACKGROUND, "spatialScale": {"type": "Quantity", "quantityValue": 1.0, "unit": "m"}}
        s |= extra
        s["items"] = [{"id": f"{sid}/page/1", "type": "AnnotationPage", "items": annos}]
        if comments:
            s["annotations"] = [{"id": f"{sid}/comments", "type": "AnnotationPage", "items": comments}]
        return s

    def mood_scene(self, sid, mood, cam="zuschauer"):
        annos = self.set_and_cast(sid)
        annos.append(self.camera(sid, cam))
        annos += self.lights(sid, mood, f"{sid}/anno/marionette")
        de, en, _ = MOODS[mood]
        cde, cen, _, _ = CAMERAS[cam]
        return self.scene(sid, lang(f"Licht: {de} · {cde}", f"Lighting: {en} · {cen}"), annos)

    def comment(self, sid, n, text_de, text_en, xyz=(0.0, 0.45, None), instant=None):
        x, y, z = xyz
        z = self.st.back_z + 0.05 if z is None else z
        cid = f"{sid}/comment/{n}"
        p = point(x, y, z)
        if instant is not None:
            p["instant"] = r(instant, 3)
        return {
            "id": cid,
            "type": "Annotation",
            "motivation": ["commenting"],
            "body": {"type": "TextualBody", "value": f"{text_de}\n{text_en}", "language": ["de", "en"], "format": "text/plain"},
            "target": {"id": f"{cid}/target", "type": "SpecificResource", "source": {"id": sid, "type": "Scene"}, "selector": [p]},
        }

    def activating(self, aid, comment_id, actions):
        """An activating annotation triggered by a comment; actions: [(annotation id, [action, …]), …]."""
        # One activating annotation per acted-upon resource, all targeting the same comment: the spec's light-switch
        # example bundles them in a body of type "List", but the presentation-validator v4 schema rejects "List".
        out = []
        for i, (src, acts) in enumerate(actions, 1):
            a_id = aid if len(actions) == 1 else f"{aid}/{i}"
            body = {"id": f"{a_id}/body", "type": "SpecificResource", "source": {"id": src, "type": "Annotation"}, "action": acts}
            out.append({"id": a_id, "type": "Annotation", "motivation": ["activating"], "body": body, "target": {"id": comment_id, "type": "Annotation"}})
        return out

    def manifest(self, name, title_de, title_en, test_de, test_en, scenes, **extra):
        url = f"{VBASE}{name}.json"
        m = {
            "@context": CONTEXT,
            "id": url,
            "type": "Manifest",
            "label": lang(f"Test {title_de} – {self.play_name}, Szene {SCENE_NO}", f"Test {title_en} – {self.play_name}, scene {SCENE_NO}"),
            "summary": lang(test_de, test_en),
            "metadata": [
                meta("Szene", "Scene", f"{self.play_name} – Szene {SCENE_NO}: {self.sc['name']}"),
                meta("Zweck", "Purpose", "Viewer-Test: Varianten einer Szene ohne IIIF Content State (Presentation API 4.0)"),
                meta("Erzeugt mit", "Generated with", "build_variants.py", "none"),
            ],
            **copy.deepcopy(self.common),
            "items": scenes,
        }
        m |= extra
        write(self.out / "variants" / f"{name}.json", order(m))
        return url

    def row(self, key, name, title, feature, expect, fail, cv=None, iiif_content=None):
        self.rows.append((key, name, title, feature, expect, fail, cv, iiif_content))

    def sid(self, name, n=1):
        return f"{VBASE}{name}/scene/{n}"

    # ------------------------------------------------------------ the variants
    def v01_scenes(self):
        """Several Scenes in one Manifest, grouped by two Ranges."""
        name = "v01-scenes"
        scenes, n = [], 0
        for mood in MOODS:
            n += 1
            scenes.append(self.mood_scene(self.sid(name, n), mood))
        for cam in ("szene", "seite"):
            n += 1
            scenes.append(self.mood_scene(self.sid(name, n), "neutral", cam))
        ref = lambda i: {"id": scenes[i]["id"], "type": "Scene", "label": scenes[i]["label"]}  # noqa: E731
        structures = [
            {"id": f"{VBASE}{name}/range/licht", "type": "Range", "label": lang("Lichtstimmungen", "Lighting moods"), "items": [ref(i) for i in range(4)]},
            {"id": f"{VBASE}{name}/range/blick", "type": "Range", "label": lang("Blickwinkel", "Viewpoints"), "items": [ref(0), ref(4), ref(5)]},
        ]
        self.manifest(
            name, "A – mehrere Scenes", "A – several Scenes",
            "Sechs Scenes: vier Lichtstimmungen (Neutral, Abend, Morgen, Dramatisch) und zwei weitere Blickwinkel; zwei Ranges gruppieren sie als Inhaltsverzeichnis.",
            "Six Scenes: four lighting moods (Neutral, Evening, Morning, Dramatic) and two more viewpoints; two Ranges group them as a table of contents.",
            scenes, structures=structures,
        )
        self.row("A", name, "Several Scenes + Ranges", "`items` with 6 Scenes, `structures` with 2 Ranges",
                 "Neutral scene first; the viewer offers navigation to the other 5 Scenes (and ideally the two Ranges as a table of contents)",
                 "only the first Scene, no navigation; or all Scenes drawn on top of each other (6 marionettes, mixed light)", cv=0)

    def v02_manifest_per_setting(self):
        """One Manifest per setting, and a Collection over them."""
        urls = []
        settings = [(m, "zuschauer") for m in MOODS] + [("neutral", "szene"), ("neutral", "seite")]
        for mood, cam in settings:
            name = f"v02-{mood}-{cam}"
            sc = self.mood_scene(self.sid(name), mood, cam)
            urls.append((self.manifest(name, "B – ein Manifest pro Einstellung", "B – one Manifest per setting",
                                       "Ein Manifest mit genau einer Scene für eine Einstellung (Licht und Blickwinkel).",
                                       "A Manifest with exactly one Scene for one setting (lighting and viewpoint).", [sc]), sc["label"]))
        coll_url = f"{VBASE}v02-collection.json"
        coll = {
            "@context": CONTEXT, "id": coll_url, "type": "Collection",
            "label": lang(f"Test B – Einstellungen von {self.play_name}, Szene {SCENE_NO}", f"Test B – settings of {self.play_name}, scene {SCENE_NO}"),
            **copy.deepcopy(self.common),
            "items": [{"id": u, "type": "Manifest", "label": lab} for u, lab in urls],
        }
        write(self.out / "variants" / "v02-collection.json", order(coll))
        self.row("B", "v02-dramatisch-zuschauer", "One Manifest per setting", "6 one-Scene Manifests (`v02-<mood>-<camera>.json`) + a Collection",
                 "the Dramatic setting: dark stage, red top light, spot on the marionette (every viewer that renders lights should pass)",
                 "lights ignored (stage evenly lit like Neutral)", cv=0)
        self.row("B·C", "v02-collection", "Collection of the setting Manifests", "`Collection` with 6 Manifests",
                 "a list of 6 settings to choose from", "only the first Manifest opens, or nothing")

    def v03_start(self):
        """Several Scenes, `start` on the fourth (Dramatic)."""
        name = "v03-start"
        scenes = [self.mood_scene(self.sid(name, n), mood) for n, mood in enumerate(MOODS, 1)]
        self.manifest(name, "C – start", "C – start",
                      "Vier Scenes (Lichtstimmungen); `start` verweist auf die vierte (Dramatisch).",
                      "Four Scenes (lighting moods); `start` points to the fourth (Dramatic).",
                      scenes, start={"id": scenes[3]["id"], "type": "Scene"})
        self.row("C", name, "`start` on a Scene", "Manifest `start` → Scene 4 of 4",
                 "opens on the Dramatic Scene (dark, red)", "opens on Neutral (Scene 1), or stacks all four", cv=3)

    def v03b_start_morning(self):
        """Re-check of C: `start` on a Scene that is not red."""
        name = "v03b-start-morning"
        scenes = [self.mood_scene(self.sid(name, n), mood) for n, mood in enumerate(MOODS, 1)]
        self.manifest(name, "C2 – start (Morgen)", "C2 – start (Morning)",
                      "Wie C, aber `start` verweist auf die dritte Scene (Morgenstimmung, hell). Prüft, ob ein Viewer `start` liest oder nur die Lichter aller Scenes mischt (dann dominiert Rot).",
                      "Like C, but `start` points to the third Scene (Morning, bright). Checks whether a viewer reads `start` or only merges the lights of all Scenes (then red dominates).",
                      scenes, start={"id": scenes[2]["id"], "type": "Scene"})
        self.row("C2", name, "`start` on a non-red Scene", "like C, `start` → Scene 3 of 4 (Morning)",
                 "opens on the Morning Scene (bright, pale blue top light)",
                 "opens on Neutral (Scene 1); red tint = the lights of all Scenes are merged", cv=2)

    def v02b_spot(self):
        """Re-check of B: the Dramatic setting with a bright, wide follow spot, once aimed at the marionette annotation, once at a point."""
        for key, suffix, aim_de, aim_en in (
            ("B·spot", "anno", "auf die Annotation der Marionette (`lookAt` → Annotation, wie in B)", "at the marionette's annotation (`lookAt` → Annotation, as in B)"),
            ("B·spot·pt", "point", "auf einen Punkt bei der Marionette (`lookAt` → PointSelector)", "at a point at the marionette (`lookAt` → PointSelector)"),
        ):
            name = f"v02b-spot-{suffix}"
            sid = self.sid(name)
            sc = self.mood_scene(sid, "dramatisch")
            for a in sc["items"][0]["items"]:
                if a["id"].endswith("-followspot"):
                    a["body"]["intensity"] = intensity(1.0)
                    a["body"]["angle"] = 20.0
                    if suffix == "point":
                        a["body"]["lookAt"] = point(self.st.center_x, 0.2, 0.0)
            self.manifest(name, f"{key} – heller Verfolger", f"{key} – bright follow spot",
                          f"Wie B (Dramatisch), aber der Verfolger hat Intensität 1.0 und einen Kegel von 2 × 20°; er zielt {aim_de}.",
                          f"Like B (Dramatic), but the follow spot has intensity 1.0 and a 2 × 20° cone; it is aimed {aim_en}.", [sc])
            self.row(key, name, f"Bright spot, `lookAt` {'Annotation' if suffix == 'anno' else 'point'}",
                     f"B Dramatic with spot intensity 1.0, angle 20°, `lookAt` → {'marionette Annotation' if suffix == 'anno' else 'PointSelector'}",
                     "a clear white circle of light on the marionette and the stage floor around it",
                     "no visible spot (compare B·spot vs B·spot·pt: only the point works = `lookAt` → Annotation not read)", cv=0)

    def v02c_spot_solo(self):
        """Re-check of B·spot: the follow spot alone (no other lights), aimed at a point; at intensity 1.0 (the schema's maximum) and at 50 (invalid on purpose)."""
        for key, name, val in (("B·spot·solo", "v02c-spot-solo", 1.0), ("B·spot·50", "v02c-spot-50", 50.0)):
            sid = self.sid(name)
            annos = self.set_and_cast(sid)
            annos.append(self.camera(sid, "zuschauer"))
            spot = [a for a in self.lights(sid, "dramatisch") if a["id"].endswith("-followspot")][0]
            spot["body"]["intensity"] = intensity(val)
            spot["body"]["angle"] = 20.0
            spot["body"]["lookAt"] = point(self.st.center_x, 0.2, 0.0)
            annos.append(spot)
            v = f"{val:g}"
            invalid_de = " UNGÜLTIG mit Absicht: das Schema erlaubt höchstens 1.0." if val > 1 else ""
            invalid_en = " INVALID on purpose: the schema allows at most 1.0." if val > 1 else ""
            sc = self.scene(sid, lang(f"Nur Verfolger, Intensität {v}", f"Follow spot only, intensity {v}"), annos)
            self.manifest(name, f"{key} – nur Verfolger", f"{key} – spot only",
                          f"Nur der Verfolger, keine anderen Lichter; Intensität {v}, Kegel 2 × 20°, zielt auf einen Punkt bei der Marionette.{invalid_de}",
                          f"The follow spot only, no other lights; intensity {v}, a 2 × 20° cone, aimed at a point at the marionette.{invalid_en}", [sc])
            self.row(key, name, f"Spot only, intensity {v}" + (" (invalid)" if val > 1 else ""),
                     f"one SpotLight, no other lights, intensity {v}" + (" (schema max is 1.0)" if val > 1 else "") + ", angle 20°, `lookAt` → PointSelector",
                     "dark stage with a bright circle of light on the marionette",
                     "all dark = SpotLight not rendered (or too weak); evenly lit = manifest lights ignored, viewer uses its own light", cv=0)

    def v04_hidden_cameras(self):
        """One Scene, three cameras; the first two are hidden, so the audience view must be the default."""
        name = "v04-hidden-cameras"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        annos += [self.camera(sid, "seite", ["hidden"]), self.camera(sid, "szene", ["hidden"]), self.camera(sid, "zuschauer")]
        annos += self.lights(sid, "neutral", f"{sid}/anno/marionette")
        sc = self.scene(sid, lang("Drei Kameras, zwei verborgen", "Three cameras, two hidden"), annos)
        self.manifest(name, "D – verborgene Kameras", "D – hidden cameras",
                      "Drei Kameras: «Gasse links» und «Szenenkamera» haben behavior hidden, nur der Zuschauerblick nicht. Standard ist die erste nicht verborgene Kamera.",
                      "Three cameras: «left wing» and «scene camera» have behavior hidden, the audience view does not. The default is the first camera that is not hidden.", [sc])
        self.row("D", name, "`hidden` on cameras", "3 camera annotations, the first two `behavior: [\"hidden\"]`",
                 "starts in the audience view (front, whole stage)", "starts in the view from the left wing (= `hidden` ignored, first camera taken)", cv=0)

    def v05_hidden_lights(self):
        """One Scene with the lights of all four moods; only Neutral is not hidden."""
        name = "v05-hidden-lights"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        annos.append(self.camera(sid, "zuschauer"))
        for mood in MOODS:
            annos += self.lights(sid, mood, f"{sid}/anno/marionette", None if mood == "neutral" else ["hidden"])
        sc = self.scene(sid, lang("Alle Lichtstimmungen, drei verborgen", "All lighting moods, three hidden"), annos)
        self.manifest(name, "E – verborgene Lichter", "E – hidden lights",
                      "Die Lichter aller vier Stimmungen sind gemalt; die von Abend, Morgen und Dramatisch haben behavior hidden. Sichtbar sein soll nur Neutral.",
                      "The lights of all four moods are painted; those of Evening, Morning and Dramatic have behavior hidden. Only Neutral should be visible.", [sc])
        self.row("E", name, "`hidden` on lights", "lights of 4 moods, 3 of them `behavior: [\"hidden\"]`",
                 "looks exactly like Neutral (compare v02-neutral-zuschauer)", "overbright, with red/violet/blue tints (all 20 lights on)", cv=0)

    def v06_activating(self):
        """E + D, plus comments whose activating annotations switch the mood or the camera."""
        name = "v06-activating"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        cams = {k: self.camera(sid, k, None if k == "zuschauer" else ["hidden"]) for k in ("zuschauer", "szene", "seite")}
        annos += cams.values()
        light_ids = {}
        for mood in MOODS:
            ls = self.lights(sid, mood, f"{sid}/anno/marionette", None if mood == "neutral" else ["hidden"])
            light_ids[mood] = [a["id"] for a in ls]
            annos += ls
        comments, acts, n = [], [], 0
        for i, mood in enumerate(MOODS):
            n += 1
            de, en, _ = MOODS[mood]
            c = self.comment(sid, n, f"Licht: {de}", f"Lighting: {en}", (-0.5 + i * 0.33, 0.75, None))
            comments.append(c)
            actions = [(lid, ["hide"]) for other in MOODS if other != mood for lid in light_ids[other]] + [(lid, ["show"]) for lid in light_ids[mood]]
            acts.extend(self.activating(f"{sid}/activating/{mood}", c["id"], actions))
        for i, (key, cam) in enumerate(cams.items()):
            n += 1
            de, en, _, _ = CAMERAS[key]
            c = self.comment(sid, n, f"Blick: {de}", f"View: {en}", (-0.4 + i * 0.4, 0.05, self.st.front_z - 0.05))
            comments.append(c)
            acts.extend(self.activating(f"{sid}/activating/camera-{key}", c["id"], [(cam["id"], ["show", "enable", "select"])]))
        sc = self.scene(sid, lang("Licht und Blick per Klick", "Lighting and view by click"), annos, comments + acts)
        self.manifest(name, "F – activating", "F – activating",
                      "Wie E und D; dazu sieben Kommentare: ein Klick auf «Licht: …» blendet die Lichter der anderen Stimmungen aus und die der gewählten ein (activating, hide/show), ein Klick auf «Blick: …» wählt die Kamera (show, enable, select).",
                      "Like E and D, plus seven comments: clicking «Lighting: …» hides the lights of the other moods and shows those of the chosen one (activating, hide/show); clicking «View: …» selects the camera (show, enable, select).", [sc])
        self.row("F", name, "Activating annotations", "comments + `activating` annotations with `action` hide/show (lights) and show/enable/select (cameras); one activating annotation per acted-upon light",
                 "starts like Neutral in the audience view; clicking «Lighting: Dramatic» turns the stage dark red, «View: left wing» moves the camera",
                 "comments shown but clicking changes nothing; or start already wrong as in D/E", cv=0)

    def v07_choice_backdrop(self):
        """The backdrop as a Choice of the four painted backdrops; the right one (Seelandschaft) first."""
        name = "v07-choice-backdrop"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        bd_anno = next(a for a in annos if a["id"].endswith("/anno/backdrop"))
        first = self.sc.get("backdrop")
        keys = [first] + [k for k in BACKDROPS if k != first]
        items = []
        st = self.st
        for k in keys:
            rel = f"assets/stage_parts/Background_{k}.glb"
            bmin, bmax = bounds(self.ps / rel)
            bs = st.width / (bmax[0] - bmin[0])
            bc = (bmin + bmax) / 2
            y = -(bmin[1] - bc[1]) * bs
            tf = ([translate(-bc[0], -bc[1], -bc[2])] if np.abs(bc).max() > 1e-6 else []) + [rotate_y(180), scale(bs), translate(0, y, 0)]
            label_de = self.b.catalogue["backdrops"][k]["label"]
            items.append({
                "id": f"{sid}/anno/backdrop/choice/{slug(k)}",
                "type": "SpecificResource",
                "label": lang(label_de, BACKDROPS[k]),
                "source": {"id": f"{BASE}models/backdrop_{slug(k)}.glb", "type": "Model", "label": lang(f"Hintergrund: {label_de}", f"Backdrop: {BACKDROPS[k]}"), "format": "model/gltf-binary"},
                "transform": tf,
            })
        bd_anno["label"] = lang("Hintergrund (Auswahl)", "Backdrop (choice)")
        bd_anno["body"] = {"id": f"{sid}/anno/backdrop/choice", "type": "Choice", "label": lang("Hintergrund", "Backdrop"), "items": items}
        bd_anno["target"] = target(sid, bd_anno["id"], (st.center_x, 0.0, st.back_z + BACK_INSET))
        annos.append(self.camera(sid, "zuschauer"))
        annos += self.lights(sid, "neutral", f"{sid}/anno/marionette")
        sc = self.scene(sid, lang("Hintergrund als Choice", "Backdrop as a Choice"), annos)
        self.manifest(name, "G – Choice (Hintergrund)", "G – Choice (backdrop)",
                      "Der Hintergrund ist eine Choice aus den vier gemalten Hintergründen; der erste (Seelandschaft) ist der Standard.",
                      "The backdrop is a Choice of the four painted backdrops; the first (lake landscape) is the default.", [sc])
        self.row("G", name, "`Choice` of models", "backdrop annotation body = `Choice` of 4 backdrop models",
                 "lake landscape backdrop; ideally a menu to switch to the other three", "no backdrop at all, or all four on top of each other (castle wall in front of the lake)", cv=0)

    def v08_choice_lights(self):
        """Each light slot is a Choice of the four moods; Neutral first."""
        name = "v08-choice-lights"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        annos.append(self.camera(sid, "zuschauer"))
        per_mood = {m: self.light_bodies(sid, m, f"{sid}/anno/marionette") for m in MOODS}
        for i, (slot, _, pos) in enumerate(per_mood["neutral"]):
            items = [per_mood[m][i][1] for m in MOODS]
            body = {"id": f"{sid}/light/{slot}/choice", "type": "Choice", "label": lang(f"Lichtstimmung ({slot})", f"Lighting mood ({slot})"), "items": items}
            annos.append(anno(sid, f"{sid}/anno/light-{slot}", body, pos))
        sc = self.scene(sid, lang("Lichter als Choice", "Lights as Choices"), annos)
        self.manifest(name, "H – Choice (Licht)", "H – Choice (lights)",
                      "Jedes der fünf Lichter ist eine Choice aus den vier Stimmungen; Neutral steht jeweils zuerst.",
                      "Each of the five lights is a Choice of the four moods; Neutral comes first each time.", [sc])
        self.row("H", name, "`Choice` of lights", "each of 5 light annotations has a `Choice` body (Neutral, Evening, Morning, Dramatic)",
                 "looks like Neutral; ideally a way to choose another mood", "no lights (viewer default lighting) or all moods at once (overbright, tinted)", cv=0)

    def v09_nested(self):
        """Scene in Scene: the set as its own Scene, painted into a mood Scene with exclude lights."""
        # a) inline: one Scene that paints the embedded set Scene (with Neutral lights) and excludes its lights
        name = "v09-nested-inline"
        sid = self.sid(name)
        inner_id = f"{VBASE}{name}/set"
        inner_annos = self.set_and_cast(inner_id)
        inner_annos += self.lights(inner_id, "neutral", f"{inner_id}/anno/marionette")
        inner_annos.append(self.camera(inner_id, "zuschauer"))
        inner = self.scene(inner_id, lang("Bühnenbild mit Licht Neutral", "Set with Neutral lighting"), inner_annos)
        nest = {"id": f"{sid}/anno/set", "type": "Annotation", "motivation": ["painting"], "exclude": ["lights"], "body": inner, "target": {"id": sid, "type": "Scene"}}
        annos = [nest] + self.lights(sid, "dramatisch")
        sc = self.scene(sid, lang("Bühnenbild (eingebettet), Licht Dramatisch", "Set (embedded), Dramatic lighting"), annos)
        self.manifest(name, "I – Scene in Scene (eingebettet)", "I – Scene in Scene (embedded)",
                      "Eine Scene malt die eingebettete Scene «Bühnenbild» (mit Licht Neutral und Kamera) und schliesst deren Lichter aus (exclude: lights); eigenes Licht: Dramatisch.",
                      "A Scene paints the embedded Scene «set» (with Neutral lights and a camera) and excludes its lights (exclude: lights); its own lighting: Dramatic.", [sc])
        self.row("I", name, "Scene in Scene, embedded + `exclude`", "painting annotation whose body is a whole Scene, `exclude: [\"lights\"]`",
                 "the full set in Dramatic light (dark, red), audience view taken from the nested Scene", "empty stage / nothing (nesting unsupported); bright Neutral + red (exclude ignored)", cv=0)

        # b) by reference, as in the spec example uc06_scene_in_scene: set Scene in items, mood Scenes paint it
        name = "v09-nested-ref"
        set_id = self.sid(name, 1)
        set_annos = self.set_and_cast(set_id) + self.lights(set_id, "neutral", f"{set_id}/anno/marionette") + [self.camera(set_id, "zuschauer")]
        scenes = [self.scene(set_id, lang("Bühnenbild mit Licht Neutral", "Set with Neutral lighting"), set_annos)]
        for n, mood in enumerate(MOODS, 2):
            msid = self.sid(name, n)
            de, en, _ = MOODS[mood]
            nest = {"id": f"{msid}/anno/set", "type": "Annotation", "motivation": ["painting"], "exclude": ["lights"], "body": {"id": set_id, "type": "Scene"}, "target": {"id": msid, "type": "Scene"}}
            scenes.append(self.scene(msid, lang(f"Licht: {de}", f"Lighting: {en}"), [nest] + self.lights(msid, mood)))
        rng = {"id": f"{VBASE}{name}/range/1", "type": "Range", "label": lang("Lichtstimmungen", "Lighting moods"), "behavior": ["sequence"],
               "items": [{"id": s["id"], "type": "Scene", "label": s["label"]} for s in scenes[1:]]}
        self.manifest(name, "I – Scene in Scene (Verweis)", "I – Scene in Scene (reference)",
                      "Wie das Beispiel uc06_scene_in_scene der Spezifikation: Scene 1 ist das Bühnenbild (mit Licht Neutral); Scenes 2–5 malen es per Verweis, schliessen dessen Lichter aus und haben je eine eigene Lichtstimmung. Eine Range mit behavior sequence lässt Scene 1 aus; start zeigt auf Scene 2.",
                      "As in the spec example uc06_scene_in_scene: Scene 1 is the set (with Neutral lights); Scenes 2–5 paint it by reference, exclude its lights and each have their own lighting mood. A Range with behavior sequence leaves Scene 1 out; start points to Scene 2.",
                      scenes, start={"id": scenes[1]["id"], "type": "Scene"}, structures=[rng])
        self.row("I·ref", name, "Scene in Scene by reference + Range `sequence`", "Scenes 2–5 paint Scene 1 by id, `exclude: [\"lights\"]`; Range with `sequence`, `start` → Scene 2",
                 "opens on the set in Neutral light (Scene 2), navigation through 4 moods only", "Scene 1 shown, empty Scenes 2–5, or all stacked", cv=1)

    def v10_timed_scenes(self):
        """Four Scenes of 8 s each, Manifest behavior auto-advance: a lighting cue list."""
        name = "v10-auto-advance"
        scenes = [self.mood_scene(self.sid(name, n), mood) | {"duration": 8.0} for n, mood in enumerate(MOODS, 1)]
        scenes = [{k: s[k] for k in ("id", "type", "label", "duration", "backgroundColor", "spatialScale", "items")} for s in scenes]
        self.manifest(name, "J – Lichtwechsel per auto-advance", "J – light cues by auto-advance",
                      "Vier Scenes von je 8 Sekunden (duration) mit je einer Lichtstimmung; behavior auto-advance soll nach jeder zur nächsten wechseln.",
                      "Four Scenes of 8 seconds each (duration), one lighting mood each; behavior auto-advance should move on to the next after each.",
                      scenes, behavior=["auto-advance"])
        self.row("J", name, "`duration` + `auto-advance`", "4 Scenes with `duration: 8`, Manifest `behavior: [\"auto-advance\"]`",
                 "a timeline/play control; the light changes every 8 s Neutral → Evening → Morning → Dramatic", "only Neutral, no time control (or all stacked)", cv=0)

    def v11_timed_lights(self):
        """One Scene of 32 s; each mood's lights are painted for 8 s only (PointSelector refinedBy FragmentSelector t=)."""
        name = "v11-timed-lights"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        annos.append(self.camera(sid, "zuschauer"))
        comments = []
        for i, mood in enumerate(MOODS):
            annos += self.lights(sid, mood, f"{sid}/anno/marionette", time=(8 * i, 8 * (i + 1)))
            de, en, _ = MOODS[mood]
            comments.append(self.comment(sid, i + 1, f"{8 * i} s: Licht {de}", f"{8 * i} s: lighting {en}", instant=8 * i))
        sc = self.scene(sid, lang("Lichtwechsel in einer Scene (32 s)", "Light cues within one Scene (32 s)"), annos, comments, duration=32.0)
        self.manifest(name, "K – zeitgesteuerte Lichter", "K – timed lights",
                      "Eine Scene von 32 Sekunden; die Lichter jeder Stimmung sind nur 8 Sekunden lang gemalt (PointSelector mit refinedBy FragmentSelector t=…). Vier Kommentare markieren die Lichtwechsel (instant).",
                      "One Scene of 32 seconds; the lights of each mood are painted for 8 seconds only (PointSelector refinedBy FragmentSelector t=…). Four comments mark the cues (instant).", [sc])
        self.row("K", name, "Timed lights in one Scene", "Scene `duration: 32`; light targets `PointSelector` + `refinedBy` `FragmentSelector t=a,b`; comments with `instant`",
                 "a play control; light changes every 8 s", "all 20 lights at once (overbright, tinted), no time control", cv=0)

    def v12_choice_camera(self):
        """The camera as a Choice of the three viewpoints; the audience view first."""
        name = "v12-choice-camera"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        cams = [self.camera(sid, k) for k in ("zuschauer", "szene", "seite")]
        body = {"id": f"{sid}/camera/choice", "type": "Choice", "label": lang("Blickwinkel", "Viewpoint"), "items": [c["body"] for c in cams]}
        annos.append(anno(sid, f"{sid}/anno/camera", body, CAMERA_POS))
        annos += self.lights(sid, "neutral", f"{sid}/anno/marionette")
        sc = self.scene(sid, lang("Kamera als Choice", "Camera as a Choice"), annos)
        self.manifest(name, "L – Choice (Kamera)", "L – Choice (camera)",
                      "Die Kamera ist eine Choice aus drei Blickwinkeln (Zuschauer, Szenenkamera, Gasse links); der Zuschauerblick steht zuerst. Die Choice-Annotation hat die Position des Zuschauerblicks; die anderen Kameras liegen dort, wo die Choice sie hinstellt.",
                      "The camera is a Choice of three viewpoints (audience, scene camera, left wing); the audience view comes first. The Choice annotation has the audience position, so the other cameras are placed there too.", [sc])
        self.row("L", name, "`Choice` of cameras", "camera annotation body = `Choice` of 3 PerspectiveCameras",
                 "audience view; ideally a menu of the 3 viewpoints", "viewer's own default view (Choice not read)", cv=0)

    def v13_activating_backdrop(self):
        """Four backdrops as hidden/visible models, switched by comments (activating show/hide on models)."""
        name = "v13-activating-backdrop"
        sid = self.sid(name)
        annos = self.set_and_cast(sid)
        st = self.st
        first = self.sc.get("backdrop")
        bd_ids = {}
        for k in [first] + [k for k in BACKDROPS if k != first]:
            a = self.b.set_annos(sid, k)[1]
            a["id"] = f"{sid}/anno/backdrop-{slug(k)}"
            a["body"]["id"] = f"{a['id']}/body"
            a["target"]["id"] = f"{a['id']}/target"
            if k != first:
                a["behavior"] = ["hidden"]
                a = {key: a[key] for key in ("id", "type", "motivation", "behavior", "label", "body", "target")}
            bd_ids[k] = a["id"]
            annos.append(a)
        annos = [a for a in annos if not a["id"].endswith("/anno/backdrop")]
        annos.append(self.camera(sid, "zuschauer"))
        annos += self.lights(sid, "neutral", f"{sid}/anno/marionette")
        comments, acts = [], []
        for i, k in enumerate(bd_ids, 1):
            label_de = self.b.catalogue["backdrops"][k]["label"]
            c = self.comment(sid, i, f"Hintergrund: {label_de}", f"Backdrop: {BACKDROPS[k]}", (-0.5 + (i - 1) * 0.33, 0.75, None))
            comments.append(c)
            acts.extend(self.activating(f"{sid}/activating/{slug(k)}", c["id"], [(o, ["hide"]) for kk, o in bd_ids.items() if kk != k] + [(bd_ids[k], ["show"])]))
        sc = self.scene(sid, lang("Hintergrund per Klick", "Backdrop by click"), annos, comments + acts)
        self.manifest(name, "M – activating (Hintergrund)", "M – activating (backdrop)",
                      "Die vier Hintergründe sind als Modelle gemalt, drei davon mit behavior hidden. Ein Klick auf einen der vier Kommentare «Hintergrund: …» blendet die anderen aus und den gewählten ein (activating, hide/show auf Modellen).",
                      "The four backdrops are painted as models, three of them with behavior hidden. Clicking one of the four comments «Backdrop: …» hides the others and shows the chosen one (activating, hide/show on models).", [sc])
        self.row("M", name, "Activating show/hide on models", "4 backdrop models, 3 `hidden`; comments with `activating` hide/show",
                 "lake landscape at the start; clicking «Backdrop: Inside the castle» swaps the backdrop", "all four backdrops at once (`hidden` on models ignored), or clicking changes nothing", cv=0)

    def v14_content_state(self):
        """A Content State that points to the Dramatic Scene (Scene 4) of v01-scenes, as a file URL and encoded."""
        manifest_url = f"{VBASE}v01-scenes.json"
        scene_id = self.sid("v01-scenes", 4)
        name = "cs-dramatisch"
        url = f"{VBASE}{name}.json"
        cs = {
            "@context": CONTEXT,
            "id": url,
            "type": "Annotation",
            "motivation": ["contentState"],
            "label": lang(f"{self.play_name}, Szene {SCENE_NO}: Licht Dramatisch", f"{self.play_name}, scene {SCENE_NO}: Dramatic lighting"),
            "target": {"id": scene_id, "type": "Scene", "partOf": [{"id": manifest_url, "type": "Manifest"}]},
        }
        write(self.out / "variants" / f"{name}.json", cs)
        expect = "the Dramatic Scene (Scene 4 of v01-scenes: dark, red) opens"
        fail = "error, empty viewer, or Scene 1 (Neutral)"
        self.row("CS·url", name, "Content State as a URL", "`iiif-content` = URL of a Content State annotation (target: Scene 4 with `partOf` Manifest)", expect, fail, iiif_content=url)
        self.row("CS·enc", name, "Content State encoded", "`iiif-content` = the same annotation, base64url-encoded (Content State 1.0, section 6)", expect, fail, iiif_content=content_state_encode(cs))

    # ------------------------------------------------------------ README
    def readme(self):
        res_path = self.out / "variants" / "results.csv"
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
        missing = [(key, v) for key, *_ in self.rows for v in VIEWERS if (key, v) not in results]
        if missing:
            with res_path.open("a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                for key, v in missing:
                    w.writerow([key, v, "?", "", "", ""])
                    results[(key, v)] = {"status": "?"}
        icon = {"yes": "✅", "partly": "⚠️", "no": "❌", "?": "❓", "": "❓"}

        def enc(u):
            return urllib.parse.quote(u, safe="")

        L = [
            "# Settings of one scene without Content State – viewer test",
            "",
            f"Test manifests (IIIF Presentation API 4.0) for «{self.play_name}», scene {SCENE_NO} «{self.sc['name']}».",
            "Every manifest shows the same set; only the mechanism that offers the alternatives (lighting moods, viewpoints, backdrop) differs.",
            "Each test is built so that a viewer that ignores the feature shows something visibly wrong (column *If it fails*).",
            "Generated with `build_variants.py`; the matrix below is read from `results.csv` (edit that file, then rerun the script).",
            "",
            "Lighting moods are the app's four built-in light scenes (`src/stage/lighting.ts`): Neutral, Abendstimmung (Evening), Morgenstimmung (Morning), Dramatisch (Dramatic).",
            "",
            "## Results",
            "",
            "✅ works · ⚠️ partly · ❌ does not work · ❓ not yet tested. *code* = read from the viewer's source code, *test* = seen in the browser.",
            "",
            "| Option | " + " | ".join(VIEWERS) + " |",
            "|---|" + "---|" * len(VIEWERS),
        ]
        for key, name, title, *_ in self.rows:
            cells = []
            for v in VIEWERS:
                rr = results.get((key, v), {})
                c = icon.get(rr.get("status", "?"), rr.get("status", "?"))
                if rr.get("basis"):
                    c += f" {rr['basis']}"
                if rr.get("note"):
                    c += f" – {rr['note']}"
                cells.append(c)
            L.append(f"| **{key}** {title} | " + " | ".join(cells) + " |")
        L += ["", "Builds read for the *code* results:", ""] + [f"- **{v}**: {b}" for v, b in VIEWER_BUILDS.items()]
        L += ["", "## The test manifests", "", "| Option | Manifest | Spec feature | Pass: you should see | If it fails | Open |", "|---|---|---|---|---|---|"]
        for key, name, title, feature, expect, fail, cv, cs in self.rows:
            url = f"{VBASE}{name}.json"
            if cs:  # straight to each viewer: Manifestival passes iiif-content on as a manifest URL
                v = enc(cs)
                links = [f"[Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?iiif-content={v})",
                         f"[Kompakkt](https://kompakkt.github.io/Viewer/?locale=en&standalone=true&iiif-content={v})",
                         f"[Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content={v})",
                         f"[X_ITE](https://www.kshell.com/pages/iiif3d/x_ite/view/index.html?iiif-content={v})"]
                L.append(f"| **{key}** {title} | [{name}.json]({name}.json) | {feature} | {expect} | {fail} | {' · '.join(links)} |")
                continue
            links = [f"[Manifestival](https://morphosource.github.io/manifestival/?iiif-content={enc(url)})",
                     f"[Voyager](https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content={enc(url)})"]
            if cv is not None:
                links.append(f"[Aleph+UV](https://morphosource.github.io/universalviewer/uv.html#?manifest={enc(url)}&cv={cv})")
            L.append(f"| **{key}** {title} | [{name}.json]({name}.json) | {feature} | {expect} | {fail} | {' · '.join(links)} |")
        L += [
            "",
            "Reference for B: `v02-neutral-zuschauer.json` (Neutral, audience view) is what D, E, F, G and H should look like at the start.",
            "",
            "The Content State tests (CS) link straight to each viewer: Manifestival takes an `iiif-content` value as a manifest URL (or a `data:` manifest) and passes it on as a manifest, so a Content State never reaches the viewer as one.",
            "",
            "## Not covered",
            "",
            "- **AnimationSelector** (`action: start`): the marionette GLB has no named animations; the app moves the rig in code, so there is nothing a manifest could start.",
            "- **Area lights** (top/side/strip in the app are RectAreaLights): IIIF has no area light; they are approximated by a directional top light, side and strip lights are left out.",
            "- **Fades between moods** (the app fades 1.5 s): no IIIF equivalent.",
            "",
            "## Spec and validator notes",
            "",
            "- The spec's light-switch example bundles several actions in an activating body of type `List`; the presentation-validator v4 schema rejects `List`.",
            "  F and M therefore use one activating annotation per acted-upon resource, all targeting the same comment (also allowed by the spec).",
            "- The spec does not say whether a `Choice` may hold Lights or Cameras (H, L); the schema accepts it.",
            "- Light `intensity` with unit `relative` is capped at 1.0 by the schema; `v02c-spot-50.json` (B·spot·50) breaks this on purpose to test whether viewers scale it as a physical value. It is the only file in this folder that does not validate.",
        ]
        (self.out / "variants" / "README.md").write_text("\n".join(L) + "\n", "utf-8")

    def run(self):
        for f in (self.v01_scenes, self.v02_manifest_per_setting, self.v03_start, self.v03b_start_morning, self.v02b_spot, self.v02c_spot_solo, self.v04_hidden_cameras, self.v05_hidden_lights, self.v06_activating,
                  self.v07_choice_backdrop, self.v08_choice_lights, self.v09_nested, self.v10_timed_scenes, self.v11_timed_lights, self.v12_choice_camera, self.v13_activating_backdrop, self.v14_content_state):
            f()
        self.readme()


if __name__ == "__main__":
    Variants(Path(sys.argv[1]), Path(sys.argv[2])).run()
    print("written:", sorted(p.name for p in (Path(sys.argv[2]) / "variants").glob("*.json")))
