"""Policy for artwork whose original alignment takes priority over house styling."""
from urllib.parse import urlsplit


PUBLISHERS = {
    "apple": "Apple", "apple inc": "Apple",
    "google": "Google", "google llc": "Google", "google inc": "Google",
    "microsoft": "Microsoft", "microsoft corporation": "Microsoft",
}
PROTECTED = frozenset(PUBLISHERS.values())


def transparent_variant(row):
    return ("transparent" in str(row.get("style", "")).casefold()
            or row.get("variant") == "透明" or "· 透明" in str(row.get("name", "")))


def reference_owner(row):
    for field in ("catalog_section", "brand_family"):
        v = row.get(field)
        if v in PROTECTED:
            return v
    owner = str((row.get("store_reference") or {}).get("developer", "")).casefold().rstrip(". ")
    return PUBLISHERS.get(owner)


def apple_original_geometry(row):
    # Historical reference renderer is intentionally restricted to Apple.
    return reference_owner(row) == "Apple" and not transparent_variant(row)


def original_geometry(row):
    if not reference_owner(row) or transparent_variant(row):
        return False
    # For a historical primary explicitly documented as unframed, the exact
    # reviewed fixed image is the proof. This does not exempt a new variant.
    bare = row.get("unframed_reference_image")
    url = row.get("url")
    if bare and bare == url and not (row.get("corner_box") or row.get("parallel_frame_reference")):
        p = urlsplit(bare)
        parts = p.path.split("/")
        if (p.scheme == "https" and p.netloc == "raw.githubusercontent.com"
                and len(parts) >= 5 and parts[1:3] == ["CGC0526", "CGC-Icons"]
                and len(parts[3]) == 40 and all(c in "0123456789abcdef" for c in parts[3])):
            return False
    return True


def require_reference_geometry(rows):
    for row in rows:
        if original_geometry(row) and row.get("motif_fit"):
            raise ValueError(f'{row["name"]}: {reference_owner(row)} motif must keep its reference scale and position')
        if row.get("parallel_frame_reference") and (row.get("motif_fit") or row.get("corner_box")):
            raise ValueError(f'{row["name"]}: perimeter and inset frame must keep their original geometry together')
