#!/usr/bin/env python3
"""Restyle vidéo→vidéo via l'API Higgsfield (Genjutsu restyle v1.0).

Dépendances : aucune (bibliothèque standard uniquement).

Clé API : créer sur console.higgsfield.ai, puis
    export HF_API_KEY_ID="..."
    export HF_API_KEY_SECRET="..."

Usage :
    python3 higgsfield_restyle.py presets
    python3 higgsfield_restyle.py run --video-url https://.../in.mp4 \
        --preset-id <UUID> [--image-url URL ...] [--prompt "..."] \
        [--resolution 480p|720p|1080p] [--out resultat.mp4]

La vidéo source doit être à une URL publique (ou signée), 4 s min,
200 Mo max, tronquée à 30 s. Facturation ~0,318 / 0,681 / 1,632 $ par
seconde de source (480p / 720p / 1080p) : vérifier avant de lancer.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

API = "https://api.higgsfield.ai"
MODEL = "higgsfield/genjutsu/restyle/v1.0"
FAILED = {"failed", "error", "canceled", "cancelled", "nsfw", "rejected"}


def auth_headers():
    key_id = os.environ.get("HF_API_KEY_ID")
    secret = os.environ.get("HF_API_KEY_SECRET")
    if not key_id or not secret:
        sys.exit("Définis HF_API_KEY_ID et HF_API_KEY_SECRET.")
    return {
        "Authorization": f"Key {key_id}:{secret}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def call(method, url, body=None, extra=None):
    headers = auth_headers()
    headers.update(extra or {})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} sur {url}\n{e.read().decode(errors='replace')}")


def cmd_presets(_args):
    out = call("GET", f"{API}/models/{MODEL}/presets")
    print(json.dumps(out, indent=2, ensure_ascii=False))


def cmd_run(args):
    body = {
        "video_url": args.video_url,
        "preset_id": args.preset_id,
        "resolution": args.resolution,
    }
    if args.image_url:
        body["image_urls"] = args.image_url
    if args.prompt:
        body["prompt"] = args.prompt

    job = call("POST", f"{API}/{MODEL}", body,
               {"Idempotency-Key": str(uuid.uuid4())})
    request_id = job["request_id"]
    print(f"Requête envoyée : {request_id} ({job.get('status')})")

    status_url = job.get("status_url") or f"{API}/requests/{request_id}/status"
    deadline = time.time() + args.timeout
    last = None
    while time.time() < deadline:
        st = call("GET", status_url)
        status = str(st.get("status", "")).lower()
        if status != last:
            print(f"Statut : {status}")
            last = status
        if status == "completed":
            break
        if status in FAILED:
            sys.exit(f"Échec : {json.dumps(st, ensure_ascii=False)}")
        time.sleep(args.interval)
    else:
        sys.exit(f"Timeout. Reprendre plus tard : GET {status_url}")

    video_url = (st.get("video") or {}).get("url")
    if not video_url:
        sys.exit(f"Terminé mais pas de video.url : {json.dumps(st)}")
    print(f"Résultat : {video_url}")
    # URL de sortie conservée au moins 7 jours : on télécharge quand même.
    urllib.request.urlretrieve(video_url, args.out)
    print(f"Enregistré : {args.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("presets", help="lister les presets de style").set_defaults(fn=cmd_presets)

    r = sub.add_parser("run", help="lancer un restyle")
    r.add_argument("--video-url", required=True)
    r.add_argument("--preset-id", required=True)
    r.add_argument("--image-url", action="append",
                   help="image de personnage (max 5), répétable")
    r.add_argument("--prompt")
    r.add_argument("--resolution", default="720p", choices=["480p", "720p", "1080p"])
    r.add_argument("--out", default="restyle_output.mp4")
    r.add_argument("--interval", type=int, default=5, help="secondes entre deux sondages")
    r.add_argument("--timeout", type=int, default=1800, help="attente max en secondes")
    r.set_defaults(fn=cmd_run)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
