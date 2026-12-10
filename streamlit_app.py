import base64
import json
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components


ROOT = Path(__file__).resolve().parent
CATALOG_FILES = (
    "feats.json",
    "talents.json",
    "armor.json",
    "weapons.json",
    "city-weapons.json",
    "city-ammunition.json",
    "equipment.json",
    "upgrades.json",
    "species.json",
    "droid-systems.json",
    "vehicles.json",
    "vehicle-weapons.json",
    "mounts.json",
    "animal-companions.json",
    "space-ships.json",
    "prestige-classes.json",
    "class-progression.json",
    "force-powers.json",
    "starship-maneuvers.json",
    "force-traditions.json",
    "force-talents.json",
    "non-heroic-npcs.json",
    "mandalorian-training.json",
    "hacking-devices.json",
    "hacking-programs.json",
)


def build_app_html() -> str:
    catalogs = {
        filename: json.loads((ROOT / "data" / filename).read_text(encoding="utf-8"))
        for filename in CATALOG_FILES
    }
    catalog_json = json.dumps(catalogs, ensure_ascii=False)
    city_logo = base64.b64encode((ROOT / "1796733710837.png").read_bytes()).decode("ascii")
    for character, replacement in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026")):
        catalog_json = catalog_json.replace(character, replacement)

    catalog_bootstrap = f"""<script>
      (() => {{
        window.__SAGA_CATALOGS__ = {catalog_json};
                window.__SAGA_CITY_LOGO__ = "data:image/png;base64,{city_logo}";
      }})();
    </script>"""

    html = (ROOT / "index.html").read_text(encoding="utf-8")
    background = base64.b64encode((ROOT / "hyo.jpg").read_bytes()).decode("ascii")
    html = html.replace(
        'url("hyo.jpg")',
        f'url("data:image/jpeg;base64,{background}")',
        1,
    )
    script_tag = "  <script>\n"
    if script_tag not in html:
        raise RuntimeError("Could not find the app script insertion point in index.html")
    return html.replace(script_tag, f"{catalog_bootstrap}\\n{script_tag}", 1)


def main() -> None:
    st.set_page_config(
        page_title="Outer Rim Character Ledger",
        page_icon="✦",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(
        """
        <style>
          .block-container { max-width: 100%; padding: 1rem 1rem 0; }
          header[data-testid="stHeader"], footer { display: none; }
          iframe[title="streamlit.components.v1.html"] { width: 100%; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    components.html(build_app_html(), height=1050, scrolling=True)


if __name__ == "__main__":
    main()
