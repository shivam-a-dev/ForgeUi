# services/blueprint_evolver.py
"""
Blueprint Evolution Engine for ForgeUI.

Pure, deterministic business logic to mutate an existing ProjectBlueprint
with newly requested capabilities while strictly preserving brand invariants
(app name, bespoke logo URL, core identity).
"""

from schemas import DeltaPlan


def evolve_blueprint(existing_bp: dict, delta: DeltaPlan) -> dict:
    """
    Mutates an existing ProjectBlueprint with new capabilities while strictly preserving brand invariants.
    """
    updated = dict(existing_bp)

    # Invariants: app_name, logo_concept, and logo_url are STRICTLY LOCKED unless explicitly redesigned
    if existing_bp.get("logo_url") and not delta.should_create_logo:
        updated["logo_url"] = existing_bp["logo_url"]

    # Theme Reasoning: if user requested a theme change or replacement, update palette_theme
    if delta.new_palette_theme:
        updated["palette_theme"] = delta.new_palette_theme
    elif delta.theme_decision == "replace_with_light":
        updated["palette_theme"] = "Crisp Modern Light"
    elif delta.theme_decision == "replace_with_dark":
        updated["palette_theme"] = "Deep Modern Dark"

    # Append new features, pages, and technical notes:
    existing_features = list(updated.get("core_features") or [])
    for f in delta.new_features:
        if f not in existing_features:
            existing_features.append(f)
    if delta.feature_summary and delta.feature_summary not in existing_features:
        existing_features.append(delta.feature_summary)
    updated["core_features"] = existing_features

    existing_pages = list(updated.get("pages") or [])
    for p in delta.new_pages:
        if p not in existing_pages:
            existing_pages.append(p)
    updated["pages"] = existing_pages

    existing_notes = list(updated.get("technical_notes") or [])
    for n in delta.architectural_notes:
        if n not in existing_notes:
            existing_notes.append(n)
    if delta.theme_reasoning:
        existing_notes.append(f"Theme Decision ({delta.theme_decision}): {delta.theme_reasoning}")
    updated["technical_notes"] = existing_notes

    return updated
