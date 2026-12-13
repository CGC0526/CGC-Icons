"""Policy for artwork whose original alignment takes priority over house styling."""


def apple_owner(row):
    owner = str((row.get("store_reference") or {}).get("developer", "")).casefold().rstrip(". ")
    return (row.get("catalog_section") == "Apple" or row.get("brand_family") == "Apple"
            or owner in {"apple", "apple inc", "apple inc."})


def transparent_variant(row):
    return ("transparent" in str(row.get("style","")).casefold()
            or row.get("variant") == "透明" or "· 透明" in str(row.get("name","")))


def apple_original_geometry(row):
    return apple_owner(row) and not transparent_variant(row)


def require_reference_geometry(rows):
    for row in rows:
        if apple_original_geometry(row) and row.get("motif_fit"):
            raise ValueError(f'{row["name"]}: Apple motif must keep its reference scale and position')
        if row.get("parallel_frame_reference") and (row.get("motif_fit") or row.get("corner_box")):
            raise ValueError(f'{row["name"]}: perimeter and inset frame must keep their original geometry together')
