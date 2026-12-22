"""Builds IIIF Presentation 4.0 manifests and IIIF Content State annotations
for the GLAMhack 2026 puppet theatre ("Marionette Theatre, back in 3D").

Inputs (from a checkout of github.com/GLAMhack26-theatre/puppetshow):
  assets/plays/*.json         plays: scenes with backdrop and props on floor coordinates
  assets/catalogue.json       labels, theatre scale and SKKG links of the props
  assets/stage_parts/*.glb    stage and backdrops (geometry is measured from the files)
  assets/digital.skkg.ch/...  props and their SKKG photos (thumbnails)
  export/marionette.glb       the rigged marionette

Output folder (to be published at BASE):
  plays/<play>.json             one Manifest per play, one Scene per play scene
  objects/<object>.json         one Manifest per stage object and the marionette
  content-states/<name>.json    one Content State Annotation per Scene
  thumbs/<name>.jpg             400 px thumbnails made from the SKKG photos (macOS sips)
  README.md                     overview with viewer links (content-state encoded)

The placement reproduces the app (src/stage/stage.ts, src/stage/backdrops.ts,
src/props/requisits.ts, src/main.ts, docs/lighting.md "Neutral").

usage: python3 build_manifests.py <puppetshow checkout> <output folder>
"""
import base64
import json
import math
import struct
import subprocess
import sys
import urllib.parse
from pathlib import Path

import numpy as np

BASE = "https://raw.githubusercontent.com/gautschr/3D-modelling/main/iiif-manifests/marionettentheater/"
ASSETS = "https://raw.githubusercontent.com/GLAMhack26-theatre/puppetshow/main/"
APP = "https://glamhack26-theatre.github.io/puppetshow/"
REPO = "https://github.com/GLAMhack26-theatre/puppetshow"
HACK = "https://hack.glam.opendata.ch/project/334"
CONTEXT = "http://iiif.io/api/presentation/4/context.json"
BACKGROUND = "#2B2B2B"
CC0 = "http://creativecommons.org/publicdomain/zero/1.0/"
# The stage model as the app shows it during a play: drapes (Curtain node) rolled up, paper parts lit (see lit_paper)
STAGE_OPEN = "models/stage_open.glb"
STAGE_INV = "30717.1"

# App constants
STAGE_WIDTH = 1.4  # m, src/stage/stage.ts
BACK_INSET = 0.005  # m, src/stage/backdrops.ts
MAX_SIZE = 0.5  # m, src/props/requisits.ts
MARGIN = 0.03  # m, src/props/requisits.ts
CAMERA_POS = (0.0, 0.5, 1.9)  # src/main.ts
CAMERA_LOOK = (0.0, 0.4, -0.1)
FOV = 50.0  # three.js default vertical field of view
SPOT_BAR = (-0.5, 1.2 - 0.1, 1.6)  # src/stage/spotlights.ts: first slot, BAR_Y - DROP, BAR_Z

# The marionette (SKKG 46154): the model by Kai Jauslin, export/marionette.glb
MARIONETTE = {
    "key": "marionette",
    "file": "export/marionette.glb",
    "label_de": "Marionettenpuppe",
    "label_en": "Marionette",
    "inv": "46154",
    "source": "https://digital.skkg.ch/de/intro/skkg%3Aobject%2F96da4bbf-e5b0-4a6f-a901-0736d225c13d",
    "photo": "assets/digital.skkg.ch/marionettenpuppe-46154-2048px.jpg",
    "maker": "Kai Jauslin",
    "method": "Rigged model with a 9-string control cross, built in Blender (blender/build_marionette.py) from the SKKG photo; see docs/marionette-model.md in the puppetshow repository.",
}

# Prop details not in catalogue.json: SKKG title (README), photo, inventory number, English label
PROPS = {
    "Becher_48468.21": ("Becher", "Cup", "48468.21", "Becher_48468.21.jpg"),
    "Bett_44012": ("Bett", "Bed", "44012", "Bett_44012.jpg"),
    "Hund_38872.24": ("Krippenfigur Hund", "Nativity figure: dog", "38872.24", "Hund_38872.24.jpg"),
    "Katze_29404.202": ("Katze «Villa Poupée»", "Cat «Villa Poupée»", "29404.202", "Katze_29404.202.jpg"),
    "Kugel_38896.3": ("Kanonenkugel", "Cannonball", "38896.3", "Kugel_38896.3.jpg"),
    "Stuhl_25210.6": ("Stuhl", "Chair", "25210.6", "Stuhl_25210.6.jpg"),
    "Truhe_46955": ("Truhe", "Chest", "46955", "Truhe_46955_1.jpg"),
    "Frosch_49790_v3": ("1 Paar Tierfiguren; Frosch", "Pair of animal figures: frog", "49790", "Frosch_49790_1.jpg"),
    "Brunnen": ("Brunnen", "Fountain", None, "Brunnen.png"),
    "Laterne_kuenstlich": ("Laterne", "Lantern", None, None),
    "Froschkoenig_v3": ("Froschkönig", "Frog King", None, None),
}

BACKDROPS = {  # catalogue key -> English label
    "Inside_Castle": "Inside the castle",
    "Outside_Castle": "In front of the castle",
    "Morschach": "Morschach",
    "Seelandschaft": "Lake landscape",
}
STAGE_SKKG = "https://digital.skkg.ch/de/intro/skkg%3Aobject%2F75eef8be-9ba0-4361-b986-6d2a445625e6"

PLAY_THUMBS = {"froschkoenig": "docs/images/play-froschkoenig.jpg"}


# ---------------------------------------------------------------- geometry


def glb_json(path):
    data = Path(path).read_bytes()
    assert data[:4] == b"glTF", path
    (clen,) = struct.unpack_from("<I", data, 12)
    return json.loads(data[20 : 20 + clen])


def _local(node):
    if "matrix" in node:
        return np.array(node["matrix"]).reshape(4, 4).T
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    r = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )
    m = np.eye(4)
    m[:3, :3] = r @ np.diag(node.get("scale", [1, 1, 1]))
    m[:3, 3] = node.get("translation", [0, 0, 0])
    return m


def bounds(path, node_name=None):
    """World-space bounding box of a GLB (or of one named node's subtree), from accessor min/max."""
    g = glb_json(path)
    nodes = g["nodes"]
    pts = []

    def walk(i, parent, inside):
        n = nodes[i]
        w = parent @ _local(n)
        inside = inside or node_name is None or n.get("name") == node_name
        if inside and "mesh" in n:
            for prim in g["meshes"][n["mesh"]]["primitives"]:
                a = g["accessors"][prim["attributes"]["POSITION"]]
                mn, mx = a["min"], a["max"]
                c = np.array([[x, y, z, 1] for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])])
                pts.append((w @ c.T).T[:, :3])
        for ch in n.get("children", []):
            walk(ch, w, inside)

    for i in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(i, np.eye(4), False)
    p = np.vstack(pts)
    return p.min(0), p.max(0)


def lit_paper(g):
    """Replaces KHR_materials_unlit with a plain, non-metallic paper material.

    Voyager turns unlit glTF materials into standard ones and drops their alpha mask
    (source/client/io/ModelReader.ts), so the cut-out paper parts would show as solid
    rectangles with the photo pixels hidden under the mask. A lit material keeps the mask.
    """
    for m in g.get("materials", []):
        ext = m.get("extensions", {})
        if "KHR_materials_unlit" in ext:
            del ext["KHR_materials_unlit"]
            if not ext:
                m.pop("extensions")
            pbr = m.setdefault("pbrMetallicRoughness", {})
            pbr["metallicFactor"] = 0.0
            pbr["roughnessFactor"] = 1.0
    for key in ("extensionsUsed", "extensionsRequired"):
        if key in g:
            g[key] = [e for e in g[key] if e != "KHR_materials_unlit"]
            if not g[key]:
                del g[key]


def copy_glb(src, dst, edit):
    """Copies a GLB with its JSON chunk changed by edit(gltf) (binary chunk unchanged)."""
    data = Path(src).read_bytes()
    (clen,) = struct.unpack_from("<I", data, 12)
    g = json.loads(data[20 : 20 + clen])
    edit(g)
    js = json.dumps(g, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    rest = data[20 + clen :]
    out = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(js) + len(rest)) + struct.pack("<I4s", len(js), b"JSON") + js + rest
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    Path(dst).write_bytes(out)


def open_stage(src, dst):
    """The stage as in the app during a play: without the drapes (the app rolls them up) and with lit paper materials."""

    def edit(g):
        curtain = [n for n in g["nodes"] if n.get("name") == "Curtain"]
        assert len(curtain) == 1, "no Curtain node in the stage model"
        del curtain[0]["mesh"]
        lit_paper(g)

    copy_glb(src, dst, edit)


def rot_y180(v):
    return np.array([-v[0], v[1], -v[2]])


class Stage:
    """The stage as the app places it: turned 180° about y, scaled to 1.4 m, floor top at y=0, floor centred."""

    def __init__(self, ps):
        f = ps / "assets/stage_parts/Stage_Parent.glb"
        fmin, fmax = bounds(f, "Stage_Front")
        self.scale = STAGE_WIDTH / (fmax[0] - fmin[0])
        gmin, gmax = bounds(f, "Ground_Box")
        corners = [rot_y180(np.array([x, y, z])) * self.scale for x in (gmin[0], gmax[0]) for y in (gmin[1], gmax[1]) for z in (gmin[2], gmax[2])]
        c = np.array(corners)
        lo, hi = c.min(0), c.max(0)
        center = (lo + hi) / 2
        self.offset = np.array([-center[0], -hi[1], -center[2]])  # root position
        self.width = hi[0] - lo[0]
        self.center_x = 0.0
        self.back_z = lo[2] + self.offset[2]
        self.front_z = hi[2] + self.offset[2]

    def floor_clamp(self, x, z, radius):
        inset = radius + MARGIN
        half = self.width / 2
        min_z = self.back_z + inset + MARGIN
        max_z = max(min_z, self.front_z - inset)
        bx = max(0, half - inset)
        return min(bx, max(-bx, x)), min(max_z, max(min_z, z))

    def from_floor(self, fx, fz, radius):
        x = self.center_x - self.width / 2 + fx * self.width
        z = self.back_z + fz * (self.front_z - self.back_z)
        return self.floor_clamp(x, z, radius)


# ---------------------------------------------------------------- IIIF helpers


def r(v, n=4):
    v = round(float(v), n)
    return 0.0 if v == 0 else v


def lang(de=None, en=None, none=None):
    m = {}
    if de:
        m["de"] = [de]
    if en:
        m["en"] = [en]
    if none:
        m["none"] = [none]
    return m


def meta(label_de, label_en, value, value_lang="de"):
    return {"label": lang(label_de, label_en), "value": {value_lang: [value]}}


def point(x, y, z):
    return {"type": "PointSelector", "x": r(x), "y": r(y), "z": r(z)}


def target(scene_id, anno_id, xyz=None):
    if xyz is None:
        return {"id": scene_id, "type": "Scene"}
    return {
        "id": f"{anno_id}/target",
        "type": "SpecificResource",
        "source": {"id": scene_id, "type": "Scene"},
        "selector": [point(*xyz)],
    }


def model_anno(scene_id, anno_id, url, label, transforms, xyz):
    body = {
        "id": f"{anno_id}/body",
        "type": "SpecificResource",
        "source": {"id": url, "type": "Model", "label": label, "format": "model/gltf-binary"},
    }
    if transforms:
        body["transform"] = transforms
    return {
        "id": anno_id,
        "type": "Annotation",
        "motivation": ["painting"],
        "label": label,
        "body": body,
        "target": target(scene_id, anno_id, xyz),
    }


def translate(x, y, z):
    return {"type": "TranslateTransform", "x": r(x, 5), "y": r(y, 5), "z": r(z, 5)}


def scale(s):
    return {"type": "ScaleTransform", "x": r(s, 5), "y": r(s, 5), "z": r(s, 5)}


def rotate_y(deg):
    return {"type": "RotateTransform", "x": 0.0, "y": r(deg, 2), "z": 0.0}


def intensity(v):
    return {"type": "Quantity", "quantityValue": r(v, 3), "unit": "relative"}


def kelvin_hex(k):
    """Colour temperature to RGB (Tanner Helland's approximation)."""
    t = k / 100
    red = 255 if t <= 66 else 329.698727446 * (t - 60) ** -0.1332047592
    green = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * (t - 60) ** -0.0755148492
    blue = 255 if t >= 66 else (0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    c = [max(0, min(255, round(v))) for v in (red, green, blue)]
    return "#{:02X}{:02X}{:02X}".format(*c)


def light_anno(scene_id, anno_id, body, xyz=None):
    return {"id": anno_id, "type": "Annotation", "motivation": ["painting"], "body": body, "target": target(scene_id, anno_id, xyz)}


def camera_anno(scene_id, sid, label, pos, look):
    anno_id = f"{sid}/anno/camera"
    body = {
        "id": f"{sid}/camera/1",
        "type": "PerspectiveCamera",
        "label": label,
        "lookAt": point(*look),
        "near": 0.01,
        "far": 100.0,
        "fieldOfView": FOV,
    }
    return light_anno(scene_id, anno_id, body, pos)


def content_state_encode(obj):
    """IIIF Content State 1.0, section 6: encodeURIComponent, then base64url without padding."""
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    uri = urllib.parse.quote(s, safe="-_.!~*'()")
    return base64.urlsafe_b64encode(uri.encode("utf-8")).decode("ascii").rstrip("=")


# ---------------------------------------------------------------- builders


class Builder:
    def __init__(self, ps, out):
        self.ps = ps
        self.out = out
        self.stage = Stage(ps)
        self.catalogue = json.loads((ps / "assets/catalogue.json").read_text("utf-8"))
        self.content_states = []  # (group, title, manifest url, scene id, cs url, cs target)
        self.prop_cache = {}
        self.singles = {}  # scene id -> URL of the manifest that holds only this scene

    # -- thumbnails
    def thumb(self, src_rel, name):
        src = self.ps / src_rel
        if not src.exists():
            return None
        dst = self.out / "thumbs" / f"{name}.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "80", "-Z", "400", str(src), "--out", str(dst)], check=True, capture_output=True)
        dims = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(dst)], check=True, capture_output=True, text=True).stdout.split()
        w, h = int(dims[dims.index("pixelWidth:") + 1]), int(dims[dims.index("pixelHeight:") + 1])
        return [{"id": f"{BASE}thumbs/{name}.jpg", "type": "Image", "format": "image/jpeg", "width": w, "height": h}]

    # -- props
    def prop_info(self, key):
        if key in self.prop_cache:
            return self.prop_cache[key]
        rel = f"assets/digital.skkg.ch/requisits/{key}.glb"
        mn, mx = bounds(self.ps / rel)
        entry = self.catalogue["requisits"][key]
        s = float(entry.get("scale", 1))
        size = (mx - mn) * s
        if size.max() > MAX_SIZE:
            s *= MAX_SIZE / size.max()
            size = (mx - mn) * s
        title_de, label_en, inv, photo = PROPS[key]
        info = {
            "key": key,
            "rel": rel,
            "url": ASSETS + rel,
            "min": mn,
            "max": mx,
            "theatre_scale": s,
            "theatre_size": size,
            "label_de": entry.get("label", title_de),
            "title_de": title_de,
            "label_en": label_en,
            "inv": inv,
            "photo": f"assets/digital.skkg.ch/{photo}" if photo else None,
            "source": entry.get("source", ""),
            "ai": entry.get("source") == "ai",
            "ball": entry.get("shape") == "ball",
        }
        self.prop_cache[key] = info
        return info

    def prop_in_scene(self, scene_id, sid, info, spot, n):
        s = info["theatre_scale"]
        size = info["theatre_size"]
        if info["ball"]:
            radius = size.sum() / 6
        else:
            radius = math.hypot(size[0], size[2]) / 2
        x, z = self.stage.from_floor(spot["x"], spot["z"], radius)
        mn, mx = info["min"], info["max"]
        cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
        transforms = [translate(-cx, -mn[1], -cz)]  # base centre of the model to its origin
        if abs(s - 1) > 1e-9:
            transforms.append(scale(s))
        if spot.get("yaw"):
            transforms.append(rotate_y(spot["yaw"]))
        label = lang(info["label_de"], info["label_en"])
        return model_anno(scene_id, f"{sid}/anno/{n:02d}-{slug(info['key'])}", info["url"], label, transforms, (x, 0, z))

    # -- the open stage and a backdrop, as the app places them
    def set_annos(self, sid, backdrop):
        st = self.stage
        annos = [
            model_anno(
                sid,
                f"{sid}/anno/stage",
                BASE + STAGE_OPEN,
                lang(f"Theaterbühne (SKKG {STAGE_INV})", f"Paper theatre stage (SKKG {STAGE_INV})"),
                [rotate_y(180)] + ([scale(st.scale)] if abs(st.scale - 1) > 1e-6 else []),
                tuple(st.offset),
            )
        ]
        if backdrop:
            rel = f"assets/stage_parts/Background_{backdrop}.glb"
            bmin, bmax = bounds(self.ps / rel)
            bs = st.width / (bmax[0] - bmin[0])
            bc = (bmin + bmax) / 2
            y = -(bmin[1] - bc[1]) * bs  # bottom edge on the floor
            label_de = self.catalogue["backdrops"][backdrop]["label"]
            transforms = ([translate(-bc[0], -bc[1], -bc[2])] if np.abs(bc).max() > 1e-6 else []) + [rotate_y(180), scale(bs)]
            lit = f"models/backdrop_{slug(backdrop)}.glb"
            if not (self.out / lit).exists():
                copy_glb(self.ps / rel, self.out / lit, lit_paper)
            annos.append(
                model_anno(
                    sid,
                    f"{sid}/anno/backdrop",
                    BASE + lit,
                    lang(f"Hintergrund: {label_de}", f"Backdrop: {BACKDROPS[backdrop]}"),
                    transforms,
                    (st.center_x, y, st.back_z + BACK_INSET),
                )
            )
        return annos

    def scene_comment(self, sid, text_de, text_en):
        """A description of the scene; clicking it selects the closer scene camera (scope, Presentation 4.0)."""
        st = self.stage
        cam_id = f"{sid}/anno/camera-scene"
        cam = camera_anno(sid, sid, lang("Szenenkamera (näher am Bühnenbild)", "Scene camera (closer to the set)"), (0.45, 0.42, 1.05), (0.0, 0.15, -0.05))
        cam["id"] = cam_id
        cam["body"]["id"] = f"{sid}/camera/2"
        cam["target"]["id"] = f"{cam_id}/target"
        comment = {
            "id": f"{sid}/comment/1",
            "type": "Annotation",
            "motivation": ["commenting"],
            # One TextualBody with German, a line break, English: the schema allows a single body object,
            # Kompakkt reads only a plain TextualBody (not a Choice), Aleph shows the first body,
            # Voyager takes the first line as title and the rest as text
            "body": {"type": "TextualBody", "value": f"{text_de}\n{text_en}", "language": ["de", "en"], "format": "text/plain"},
            "scope": [{"id": cam_id, "type": "Annotation"}],
            "target": target(sid, f"{sid}/comment/1", (0.0, 0.45, st.back_z + 0.05)),
        }
        page = {"id": f"{sid}/comments", "type": "AnnotationPage", "items": [comment]}
        return cam, page

    # -- lights: the "Neutral" lighting scene of docs/lighting.md
    def neutral_lights(self, scene_id, sid, spot_target=None):
        st = self.stage
        aim = (0.0, 0.15, (st.back_z + st.front_z) / 2)
        annos = [
            light_anno(
                scene_id,
                f"{sid}/anno/light-room",
                {"id": f"{sid}/light/room", "type": "AmbientLight", "label": lang("Raumlicht", "Room light"), "color": "#FFFFFF", "intensity": intensity(0.3)},
            )
        ]
        d = 2.0
        for side, sign in (("left", -1), ("right", 1)):
            pos = (aim[0] + sign * d * math.cos(math.radians(45)) * math.sin(math.radians(45)), aim[1] + d * math.sin(math.radians(45)), aim[2] + d * math.cos(math.radians(45)) * math.cos(math.radians(45)))
            annos.append(
                light_anno(
                    scene_id,
                    f"{sid}/anno/light-front-{side}",
                    {
                        "id": f"{sid}/light/front-{side}",
                        "type": "DirectionalLight",
                        "label": lang(f"Vorderlicht {'links' if sign < 0 else 'rechts'} (45°)", f"Front light {side} (45°)"),
                        "color": kelvin_hex(5600),
                        "intensity": intensity(0.5),
                        "lookAt": point(*aim),
                    },
                    pos,
                )
            )
        annos.append(
            light_anno(
                scene_id,
                f"{sid}/anno/light-top",
                {"id": f"{sid}/light/top", "type": "DirectionalLight", "label": lang("Oberlicht", "Top light"), "color": kelvin_hex(3200), "intensity": intensity(0.4)},
                (0.0, 1.5, aim[2]),
            )
        )
        if spot_target is None:
            return annos
        annos.append(
            light_anno(
                scene_id,
                f"{sid}/anno/light-followspot",
                {
                    "id": f"{sid}/light/followspot",
                    "type": "SpotLight",
                    "label": lang("Profilscheinwerfer (Verfolger)", "Follow spot"),
                    "color": kelvin_hex(5200),
                    "angle": 8.5,
                    "intensity": intensity(0.27),
                    "lookAt": {"id": spot_target, "type": "Annotation"},
                },
                SPOT_BAR,
            )
        )
        return annos

    def add_content_state(self, group, title, manifest_url, scene_id, name):
        cs_url = f"{BASE}content-states/{name}.json"
        tgt = {"id": scene_id, "type": "Scene", "partOf": [{"id": manifest_url, "type": "Manifest"}]}
        anno = {
            "@context": CONTEXT,
            "id": cs_url,
            "type": "Annotation",
            "motivation": ["contentState"],
            "label": title,
            "target": tgt,
        }
        write(self.out / "content-states" / f"{name}.json", anno)
        self.content_states.append((group, title, manifest_url, scene_id, cs_url, tgt))

    # -- one manifest per scene: current viewers show only the first Scene of a manifest
    # (Aleph, Kompakkt, X_ITE) or merge all Scenes into one (Voyager)
    def split_scenes(self, manifest, folder, stem, whole_de, whole_en, scene_keys):
        url = manifest["id"]
        if len(manifest["items"]) == 1:
            self.singles[manifest["items"][0]["id"]] = url
            return
        for scene, key in zip(manifest["items"], scene_keys):
            new_url = f"{BASE}{folder}/{stem}-{key}.json"
            new_sid = f"{new_url[:-len('.json')]}/scene/1"
            text = json.dumps({k: v for k, v in manifest.items() if k not in ("items", "start")} | {"items": [scene]}, ensure_ascii=False)
            text = text.replace(scene["id"] + "/", new_sid + "/").replace(scene["id"] + '"', new_sid + '"')
            single = json.loads(text)
            single["id"] = new_url
            scene_label = scene["label"]
            single["label"] = lang(f"{whole_de} – {scene_label['de'][0]}", f"{whole_en} – {scene_label['en'][0]}")
            single["metadata"] = single["metadata"] + [meta("Teil von", "Part of", url, "none")]
            single = order(single)
            write(self.out / folder / f"{stem}-{key}.json", single)
            self.singles[scene["id"]] = new_url

    # -- plays
    def play(self, play_file):
        play = json.loads(play_file.read_text("utf-8"))
        key = play_file.stem
        url = f"{BASE}plays/{key}.json"
        base_id = url[: -len(".json")]
        st = self.stage
        scenes = []
        used_props = []
        for i, sc in enumerate(play["scenes"], 1):
            sid = f"{base_id}/scene/{i}"
            backdrop = sc.get("backdrop")
            annos = self.set_annos(sid, backdrop)
            for n, spot in enumerate(sc.get("props", []), 1):
                info = self.prop_info(spot["id"])
                used_props.append(info["label_de"])
                annos.append(self.prop_in_scene(sid, sid, info, spot, n))
            puppet_id = f"{sid}/anno/marionette"
            annos.append(
                model_anno(
                    sid,
                    puppet_id,
                    ASSETS + MARIONETTE["file"],
                    lang("Marionette (SKKG 46154)", "Marionette (SKKG 46154)"),
                    [],
                    (st.center_x, 0.0, 0.0),
                )
            )
            annos.append(camera_anno(sid, sid, lang("Zuschauerblick", "Audience view"), CAMERA_POS, CAMERA_LOOK))
            annos += self.neutral_lights(sid, sid, puppet_id)
            infos = [self.prop_info(p["id"]) for p in sc.get("props", [])]
            props_de = ", ".join(p["label_de"] for p in infos) or "keine"
            props_en = ", ".join(p["label_en"] for p in infos) or "none"
            bd_de = self.catalogue["backdrops"][backdrop]["label"] if backdrop else "kein Hintergrund"
            bd_en = BACKDROPS[backdrop] if backdrop else "no backdrop"
            cam, comments = self.scene_comment(
                sid,
                f"Szene {i}: {sc['name']}. Hintergrund: {bd_de}. Requisiten: {props_de}. Die Marionette steht in der Bühnenmitte.",
                f"Scene {i}: {sc['name']}. Backdrop: {bd_en}. Stage objects: {props_en}. The marionette stands at centre stage.",
            )
            annos.append(cam)
            scene = {
                "id": sid,
                "type": "Scene",
                "label": lang(f"Szene {i}: {sc['name']}", f"Scene {i}: {sc['name']}"),
                "summary": lang(f"Hintergrund: {bd_de}. Requisiten: {props_de}. Licht: Neutral.", f"Backdrop: {bd_en}. Stage objects: {props_en}. Lighting: Neutral."),
                "backgroundColor": BACKGROUND,
                "spatialScale": {"type": "Quantity", "quantityValue": 1.0, "unit": "m"},
                "items": [{"id": f"{sid}/page/1", "type": "AnnotationPage", "items": annos}],
                "annotations": [comments],
            }
            scenes.append(scene)
            self.add_content_state(
                play["name"],
                lang(f"{play['name']} – Szene {i}: {sc['name']}", f"{play['name']} – scene {i}: {sc['name']}"),
                url,
                sid,
                f"{key}-scene-{i}",
            )
        manifest = {
            "@context": CONTEXT,
            "id": url,
            "type": "Manifest",
            "label": lang(f"{play['name']} – Marionettentheater", f"{play['name']} – puppet theatre"),
            "summary": lang(
                f"Das Stück «{play['name']}» aus dem GLAMhack-2026-Projekt «Marionette Theatre, back in 3D»: jede Szene des Stücks ist eine IIIF-Scene mit der SKKG-Papiertheaterbühne, dem gemalten Hintergrund, den Requisiten an ihren Plätzen (im Bühnenmassstab), der Marionette in der Bühnenmitte, dem Zuschauerblick und dem Lichtstimmung «Neutral» der App.",
                f"The play «{play['name']}» from the GLAMhack 2026 project «Marionette Theatre, back in 3D»: each scene of the play is a IIIF Scene with the SKKG paper theatre stage, the painted backdrop, the stage objects at their places (at stage scale), the marionette at centre stage, the audience view and the app's «Neutral» lighting.",
            ),
            "metadata": [
                meta("Stück", "Play", play["name"]),
                meta("Szenen", "Scenes", " · ".join(f"{i}. {s['name']}" for i, s in enumerate(play["scenes"], 1))),
                meta("Requisiten", "Stage objects", ", ".join(dict.fromkeys(used_props)) or "keine"),
                meta("Quelle der Szenen", "Scene source", f"{REPO}/blob/main/assets/plays/{play_file.name}", "none"),
                meta("Masseinheit", "Units", "1 Einheit = 1 m; Bühne 1,4 m breit, Marionette 0,35 m hoch"),
                meta("Projekt", "Project", "GLAMhack 2026, «Marionette Theatre, back in 3D»"),
            ],
            "requiredStatement": {
                "label": lang("Namensnennung", "Attribution"),
                "value": lang(
                    "Vorlagen: SKKG, digitale Sammlung (Fotos CC0). 3D-Modelle (CC0) – Bühne und Hintergründe: Katja Rempel; Marionette: Kai Jauslin; Requisiten: Rita Gautschy; GLAMhack 2026.",
                    "Originals: SKKG digital collection (photos CC0). 3D models (CC0) – stage and backdrops: Katja Rempel; marionette: Kai Jauslin; stage objects: Rita Gautschy; GLAMhack 2026.",
                ),
            },
            "homepage": [{"id": APP, "type": "Text", "label": lang("Marionettentheater im Browser", "Puppet theatre in the browser"), "format": "text/html"}],
            "seeAlso": [{"id": f"{ASSETS}assets/plays/{play_file.name}", "type": "Dataset", "label": lang("Szenen des Stücks (App-Format)", "Scenes of the play (app format)"), "format": "application/json"}],
            "start": {"id": scenes[0]["id"], "type": "Scene"},
            "items": scenes,
        }
        manifest["rights"] = CC0
        thumbs = self.thumb(PLAY_THUMBS[key], f"play-{key}") if key in PLAY_THUMBS else None
        if thumbs:
            manifest["thumbnail"] = thumbs
        manifest = order(manifest)
        write(self.out / "plays" / f"{key}.json", manifest)
        self.split_scenes(manifest, "plays", key, play["name"], play["name"], [f"scene-{i}" for i in range(1, len(scenes) + 1)])
        return url, play["name"]

    # -- single objects
    def object_manifest(self, key, info):
        name = slug(key)
        url = f"{BASE}objects/{name}.json"
        sid = f"{url[:-len('.json')]}/scene/1"
        mn, mx = info["min"], info["max"]
        size = mx - mn
        cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
        model_id = f"{sid}/anno/model"
        label = lang(info["label_de"], info["label_en"])
        annos = [model_anno(sid, model_id, info["url"], label, [translate(-cx, -mn[1], -cz)], (0, 0, 0))]
        # Camera like the app's prop preview (src/props/requisits.ts): from front right above, framing the bounding sphere
        radius = float(np.linalg.norm(size)) / 2
        centre = np.array([0.0, size[1] / 2, 0.0])
        dist = radius / math.sin(math.radians(FOV) / 2)
        direction = np.array([0.45, 0.4, 1.0])
        cam = centre + direction / np.linalg.norm(direction) * dist
        annos.append(camera_anno(sid, sid, lang("Ansicht von vorne rechts", "Three-quarter view from the front right"), cam, centre))
        annos.append(light_anno(sid, f"{sid}/anno/light-ambient", {"id": f"{sid}/light/ambient", "type": "AmbientLight", "label": lang("Weiches Raumlicht", "Soft ambient light"), "color": "#FFFFFF", "intensity": intensity(0.4)}))
        annos.append(
            light_anno(
                sid,
                f"{sid}/anno/light-key",
                {"id": f"{sid}/light/key", "type": "DirectionalLight", "label": lang("Warmes Führungslicht von rechts oben", "Warm key light from upper right"), "color": "#FFF4E0", "intensity": intensity(1.0), "lookAt": {"id": model_id, "type": "Annotation"}},
                tuple(centre + np.array([1.0, 1.5, 1.2]) * radius * 3),
            )
        )
        inv = info.get("inv")
        title = f"{info['label_de']} (SKKG {inv})" if inv else f"{info['label_de']} (KI-Erfindung)"
        title_en = f"{info['label_en']} (SKKG {inv})" if inv else f"{info['label_en']} (AI invention)"
        dims = " × ".join(f"{v * 100:.1f}".replace(".", ",") for v in (size[0], size[1], size[2]))
        metadata = []
        if inv:
            metadata += [
                meta("Objekt", "Object", info["title_de"]),
                meta("Inventarnummer", "Inventory number", inv, "none"),
                meta("Sammlung", "Collection", "Stiftung für Kunst, Kultur und Geschichte (SKKG), Winterthur"),
            ]
        else:
            metadata += [meta("Objekt", "Object", f"{info['title_de']} – mit KI ausgedacht, ohne Vorlage in der SKKG-Sammlung")]
        metadata += [
            meta("Modellgrösse (B × H × T)", "Model size (w × h × d)", f"{dims} cm (Einheiten der GLB-Datei als Meter gelesen)"),
            meta(
                "Herstellung des 3D-Modells",
                "Making of the 3D model",
                info.get("method")
                or (
                    "Aus ein bis zwei Fotos der SKKG-Sammlung mit Blender-Skripten und Bildverarbeitung (Python, OpenCV) als texturiertes 3D-Modell nachgebaut. Seiten, die auf keinem Foto zu sehen sind, sind plausibel ergänzt, nicht dokumentiert; feines Relief ist meist Textur, nicht Geometrie."
                    if inv
                    else "Ohne Vorlage mit KI-Unterstützung entworfen und in Blender modelliert."
                ),
            ),
        ]
        if "theatre_scale" in info and info["theatre_scale"] != 1:
            metadata.append(meta("Massstab im Theater", "Scale on the stage", f"1 : {1 / info['theatre_scale']:.3g}".replace(".", ",")))
        metadata.append(meta("Projekt", "Project", "GLAMhack 2026, «Marionette Theatre, back in 3D»"))
        maker = info.get("maker", "Rita Gautschy")
        manifest = {
            "@context": CONTEXT,
            "id": url,
            "type": "Manifest",
            "label": lang(title, title_en),
            "summary": lang(
                f"3D-Modell «{info['label_de']}» aus dem GLAMhack-2026-Projekt «Marionette Theatre, back in 3D», einem Papiertheater im Browser nach der SKKG-Sammlung. Die Scene stellt das Modell auf den Ursprung, mit Kamera und Licht.",
                f"3D model «{info['label_en']}» from the GLAMhack 2026 project «Marionette Theatre, back in 3D», a paper theatre in the browser built from the SKKG collection. The Scene stands the model on the origin, with a camera and lights.",
            ),
            "metadata": metadata,
            "requiredStatement": {
                "label": lang("Namensnennung", "Attribution"),
                "value": lang(
                    (f"Vorlage: SKKG, digitale Sammlung, Inv. {inv} (Foto CC0). " if inv else "") + f"3D-Modell: {maker}, GLAMhack 2026 (CC0).",
                    (f"Original: SKKG digital collection, inv. {inv} (photo CC0). " if inv else "") + f"3D model: {maker}, GLAMhack 2026 (CC0).",
                ),
            },
            "homepage": [
                {"id": info["source"], "type": "Text", "label": lang("Objekt in der SKKG-Sammlung", "Object in the SKKG collection"), "format": "text/html"}
                if inv
                else {"id": HACK, "type": "Text", "label": lang("GLAMhack-2026-Projektseite", "GLAMhack 2026 project page"), "format": "text/html"}
            ],
            "items": [
                {
                    "id": sid,
                    "type": "Scene",
                    "label": lang(f"{info['label_de']} mit Kamera und Licht", f"{info['label_en']} with camera and lights"),
                    "backgroundColor": BACKGROUND,
                    "items": [{"id": f"{sid}/page/1", "type": "AnnotationPage", "items": annos}],
                }
            ],
        }
        manifest["rights"] = CC0
        if info.get("photo"):
            t = self.thumb(info["photo"], name)
            if t:
                manifest["thumbnail"] = t
        manifest = order(manifest)
        write(self.out / "objects" / f"{name}.json", manifest)
        self.add_content_state("Objekte", lang(title, title_en), url, sid, f"object-{name}")
        return url, title

    # -- the paper theatre stage (SKKG 30717.1) with each of its backdrops
    def stage_manifest(self):
        name = f"theaterbuehne-{slug(STAGE_INV)}"
        url = f"{BASE}objects/{name}.json"
        base_id = url[: -len(".json")]
        scenes = []
        for i, (key, entry) in enumerate(self.catalogue["backdrops"].items(), 1):
            sid = f"{base_id}/scene/{i}"
            annos = self.set_annos(sid, key)
            annos.append(camera_anno(sid, sid, lang("Zuschauerblick", "Audience view"), CAMERA_POS, CAMERA_LOOK))
            annos += self.neutral_lights(sid, sid)
            scenes.append(
                {
                    "id": sid,
                    "type": "Scene",
                    "label": lang(f"Bühne mit Hintergrund «{entry['label']}»", f"Stage with backdrop «{BACKDROPS[key]}»"),
                    "backgroundColor": BACKGROUND,
                    "spatialScale": {"type": "Quantity", "quantityValue": 1.0, "unit": "m"},
                    "items": [{"id": f"{sid}/page/1", "type": "AnnotationPage", "items": annos}],
                }
            )
            self.add_content_state(
                "Theaterbühne",
                lang(f"Theaterbühne – Hintergrund «{entry['label']}»", f"Paper theatre stage – backdrop «{BACKDROPS[key]}»"),
                url,
                sid,
                f"stage-{slug(key)}",
            )
        manifest = {
            "@context": CONTEXT,
            "id": url,
            "type": "Manifest",
            "label": lang(f"Theaterbühne (SKKG {STAGE_INV})", f"Paper theatre stage (SKKG {STAGE_INV})"),
            "summary": lang(
                "Die Papiertheaterbühne der SKKG als 3D-Modell, wie in der App während des Spiels (ohne Draperie); jede Scene zeigt sie mit einem der vier gemalten Hintergründe, mit dem Zuschauerblick und dem Lichtstimmung «Neutral» der App.",
                "The SKKG paper theatre stage as a 3D model, as the app shows it during a play (without the drapes); each Scene shows it with one of its four painted backdrops, with the audience view and the app's «Neutral» lighting.",
            ),
            "metadata": [
                meta("Objekt", "Object", "Theaterbühne"),
                meta("Inventarnummer", "Inventory number", STAGE_INV, "none"),
                meta("Sammlung", "Collection", "Stiftung für Kunst, Kultur und Geschichte (SKKG), Winterthur"),
                meta("Hintergründe", "Backdrops", " · ".join(e["label"] for e in self.catalogue["backdrops"].values())),
                meta(
                    "Herstellung des 3D-Modells",
                    "Making of the 3D model",
                    "Bühne, Vorhang und Hintergründe aus den Fotos der gefalteten Papierbögen nachgebaut (Katja Rempel). In diesen Manifesten ist die Draperie aus dem Modell genommen, wie in der App während des Spiels; die Papierteile haben beleuchtete statt unbeleuchtete Materialien, damit auch Voyager ihre ausgeschnittenen Ränder zeigt (models/).",
                ),
                meta("Masseinheit", "Units", "1 Einheit = 1 m; Bühne 1,4 m breit"),
                meta("Projekt", "Project", "GLAMhack 2026, «Marionette Theatre, back in 3D»"),
            ],
            "rights": CC0,
            "requiredStatement": {
                "label": lang("Namensnennung", "Attribution"),
                "value": lang(
                    f"Vorlage: SKKG, digitale Sammlung, Inv. {STAGE_INV} (Fotos CC0). 3D-Modelle: Katja Rempel, GLAMhack 2026 (CC0).",
                    f"Original: SKKG digital collection, inv. {STAGE_INV} (photos CC0). 3D models: Katja Rempel, GLAMhack 2026 (CC0).",
                ),
            },
            "homepage": [{"id": STAGE_SKKG, "type": "Text", "label": lang("Objekt in der SKKG-Sammlung", "Object in the SKKG collection"), "format": "text/html"}],
            "start": {"id": scenes[0]["id"], "type": "Scene"},
            "items": scenes,
        }
        t = self.thumb("docs/images/skkg-paper-theatre.jpg", name)
        if t:
            manifest["thumbnail"] = t
        manifest = order(manifest)
        write(self.out / "objects" / f"{name}.json", manifest)
        self.split_scenes(manifest, "objects", name, "Theaterbühne", "Paper theatre stage", [slug(k) for k in self.catalogue["backdrops"]])
        return url, manifest["label"]["de"][0]

    # -- one Collection with every manifest
    def collection(self, groups):
        url = f"{BASE}collection.json"
        items = []
        for url_m, _ in [m for g in groups for m in g]:
            m = json.loads((self.out / url_m.replace(BASE, "")).read_text("utf-8"))
            ref = {"id": m["id"], "type": "Manifest", "label": m["label"]}
            if "thumbnail" in m:
                ref["thumbnail"] = m["thumbnail"]
            items.append(ref)
        coll = {
            "@context": CONTEXT,
            "id": url,
            "type": "Collection",
            "label": lang("Marionettentheater – GLAMhack 2026", "Puppet theatre – GLAMhack 2026"),
            "summary": lang(
                "Alle IIIF-3D-Manifeste des Projekts «Marionette Theatre, back in 3D»: die Stücke, die Theaterbühne mit ihren Hintergründen, die Requisiten und die Marionette.",
                "All IIIF 3D manifests of the project «Marionette Theatre, back in 3D»: the plays, the paper theatre stage with its backdrops, the stage objects and the marionette.",
            ),
            "requiredStatement": {
                "label": lang("Namensnennung", "Attribution"),
                "value": lang(
                    "Vorlagen: SKKG, digitale Sammlung (Fotos CC0). 3D-Modelle: Katja Rempel, Kai Jauslin, Rita Gautschy; GLAMhack 2026.",
                    "Originals: SKKG digital collection (photos CC0). 3D models: Katja Rempel, Kai Jauslin, Rita Gautschy; GLAMhack 2026.",
                ),
            },
            "homepage": [{"id": APP, "type": "Text", "label": lang("Marionettentheater im Browser", "Puppet theatre in the browser"), "format": "text/html"}],
            "items": items,
        }
        write(self.out / "collection.json", coll)
        return url

    def run(self):
        open_stage(self.ps / "assets/stage_parts/Stage_Parent.glb", self.out / STAGE_OPEN)
        plays = [self.play(p) for p in sorted((self.ps / "assets/plays").glob("*.json"))]
        stage = [self.stage_manifest()]
        objects = []
        for key in self.catalogue["requisits"]:
            objects.append(self.object_manifest(key, self.prop_info(key)))
        mmin, mmax = bounds(self.ps / MARIONETTE["file"])
        objects.append(
            self.object_manifest(
                "marionette",
                {**MARIONETTE, "url": ASSETS + MARIONETTE["file"], "min": mmin, "max": mmax, "title_de": "Marionettenpuppe", "label_de": "Marionettenpuppe", "label_en": "Marionette"},
            )
        )
        self.collection([plays, stage, objects])
        self.readme(plays, objects)
        return plays + stage, objects

    def readme(self, plays, objects):
        lines = [
            "# IIIF 3D – Marionettentheater (GLAMhack 2026)",
            "",
            "IIIF Presentation API 4.0 manifests and IIIF Content State 1.0 annotations for the puppet theatre",
            f"[«Marionette Theatre, back in 3D»]({APP}) ([repository]({REPO})).",
            "",
            "- `plays/`: one Manifest per play; each scene of the play is a Scene with stage, backdrop, stage objects, marionette, audience camera and the «Neutral» lighting of the app.",
            "  Each Scene carries a description (a commenting annotation); clicking it selects a closer scene camera (`scope`).",
            "  `plays/<play>-scene-<n>.json` holds one scene each (see *Viewer support*).",
            "- `objects/`: the paper theatre stage (SKKG 30717.1) with one Scene per backdrop, and one manifest per backdrop (`theaterbuehne-30717-1-<backdrop>.json`);",
            "  one Manifest per stage object and the marionette (the app's IIIF card can load them as props).",
            "- `collection.json`: a Collection with the plays, the stage, the stage objects and the marionette.",
            "- `content-states/`: one Content State Annotation per Scene (motivation `contentState`, target Scene with `partOf` Manifest).",
            "- `models/`: copies of the app's stage (`stage_open.glb`, without the drapes, which the app rolls up during a play) and backdrops (`backdrop_*.glb`).",
            "  Their paper materials are lit instead of unlit: Voyager drops the alpha mask of unlit materials and would show the cut-out paper parts as solid rectangles.",
            "- `thumbs/`: 400 px thumbnails made from the SKKG photos (CC0).",
            "",
            "**Licences:** all 3D models are CC0, both those made from SKKG photos and those invented with AI (Brunnen, Laterne, Froschkönig); every Manifest carries `rights` CC0.",
            "",
            "The other 3D models are loaded from the puppetshow repository (`main` branch).",
            "Units are metres. Generated with `build_manifests.py`.",
            "",
            "## Viewer support (December 2026, from the viewers' source code)",
            "",
            "- **Several Scenes in one manifest:** Aleph+UV, Kompakkt and X_ITE show only the first Scene; Voyager draws all Scenes on top of each other.",
            "  The viewer links below therefore open the one-scene manifests. Aleph+UV can open another Scene of the whole manifest with `cv=<index>` (first Scene = 0).",
            "- **Content state and Collection:** no viewer reached from Manifestival, and not Voyager, reads a content-state annotation or an encoded `iiif-content` value;",
            "  only Aleph+UV opens the Collection, and then shows its first manifest. The files are valid IIIF and kept for viewers that support them.",
            "- **Lights:** Aleph+UV ignores them and uses its own lighting; Kompakkt, Voyager and X_ITE use them.",
            "- **Scene descriptions:** Voyager shows them per language and switches to the scene camera; Aleph+UV and Kompakkt show the German text; X_ITE does not show them.",
            "",
            "**Links:** *Manifestival* opens the manifest in Manifestival, where you can pick the viewer (Aleph+UV, Kompakkt, Voyager, X_ITE);",
            "*Voyager* opens it in the Smithsonian Voyager IIIF demo; *Aleph+UV (cv)* opens the Scene inside the whole manifest.",
            "",
        ]
        manifestival = "https://morphosource.github.io/manifestival/?iiif-content="
        voyager = "https://smithsonian.github.io/voyager-dev/iiif/iiif_demo.html?iiif-content="
        aleph = "https://morphosource.github.io/universalviewer/uv.html#?manifest="
        groups = {}
        for g, title, murl, sid, csurl, tgt in self.content_states:
            groups.setdefault(g, []).append((title, murl, sid, csurl, tgt))
        for g, rows in groups.items():
            lines += [f"## {g}", "", "| Scene | Manifest | Viewers | Content state |", "|---|---|---|---|"]
            for title, murl, sid, csurl, tgt in rows:
                single = self.singles.get(sid, murl)
                s_enc = urllib.parse.quote(single, safe="")
                t = title.get("de", title.get("en"))[0]
                links = f"[Manifestival]({manifestival}{s_enc}) · [Voyager]({voyager}{s_enc})"
                if single != murl:
                    index = int(sid.rsplit("/", 1)[1]) - 1
                    links += f" · [Aleph+UV (cv)]({aleph}{urllib.parse.quote(murl, safe='')}&cv={index})"
                lines.append(f"| {t} | [{single.split('/')[-1]}]({single.replace(BASE, '')}) | {links} | [{csurl.split('/')[-1]}]({csurl.replace(BASE, '')}) |")
            lines.append("")
        (self.out / "README.md").write_text("\n".join(lines), "utf-8")


# ---------------------------------------------------------------- utils

ORDER = ["@context", "id", "type", "label", "summary", "thumbnail", "metadata", "rights", "requiredStatement", "homepage", "seeAlso", "start", "items"]


def order(d):
    return {k: d[k] for k in ORDER if k in d} | {k: v for k, v in d.items() if k not in ORDER}


def slug(key):
    s = key.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    for suffix in ("_v3", "_kuenstlich"):
        s = s.replace(suffix, "")
    return s.replace(".", "-").replace("_", "-")


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    ps, out = Path(sys.argv[1]), Path(sys.argv[2])
    plays, objects = Builder(ps, out).run()
    for url, name in plays + objects:
        print(name, "->", url.replace(BASE, ""))
