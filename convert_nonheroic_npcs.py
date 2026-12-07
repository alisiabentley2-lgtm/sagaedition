import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "non heroic npcs.xml"
OUTPUT = ROOT / "data" / "non-heroic-npcs.json"
STATISTICS_HEADING = re.compile(r"(?im)^\s*==+.*?Statistics\s*\(CL\s*([^)]+)\).*?==+\s*$")
SIZE_NAMES = (
    "Fine",
    "Diminutive",
    "Tiny",
    "Small",
    "Medium",
    "Large",
    "Huge",
    "Gargantuan",
    "Colossal",
)
ABILITY_NAMES = {
    "Strength": "STR",
    "Dexterity": "DEX",
    "Constitution": "CON",
    "Intelligence": "INT",
    "Wisdom": "WIS",
    "Charisma": "CHA",
}


def visible_text(value: str) -> str:
    value = html.unescape(value)
    value = re.sub(r"<!--.*?-->", "", value, flags=re.S)
    value = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]", "", value, flags=re.I)
    value = re.sub(r"\[\[([^]|]+)\|([^]]+)\]\]", r"\2", value)
    value = re.sub(r"\[\[([^]]+)\]\]", r"\1", value)
    value = re.sub(r"<ref\b[^>]*>.*?</ref\s*>", "", value, flags=re.I | re.S)
    value = re.sub(r"<ref\b[^>]*/\s*>", "", value, flags=re.I)
    value = re.sub(r"<[^>]+>", "", value)
    value = value.replace("'''", "").replace("''", "")
    value = re.sub(r"\[\[Category:[^]]+\]\]", "", value, flags=re.I)
    value = re.sub(r"\{\{[^{}]*\}\}", "", value)
    value = re.sub(r"(?m)^={2,}\s*|\s*={2,}$", "", value)
    value = re.sub(r"[ \t\u00a0]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def category_links(wikitext: str, prefix: str) -> list[str]:
    pattern = re.compile(r"\[\[" + re.escape(prefix) + r":([^]|]+)(?:\|[^]]*)?\]\]", re.I)
    return list(dict.fromkeys(match.strip() for match in pattern.findall(wikitext)))


def metadata_value(wikitext: str, label: str) -> str:
    match = re.search(r"(?im)^.*?\b" + re.escape(label) + r"\s*:\s*(.*?)\s*$", wikitext)
    return visible_text(match.group(1)) if match else ""


def challenge_level(raw: str):
    value = unicodedata.normalize("NFKC", raw).strip().replace(",", ".")
    fraction = re.fullmatch(r"(\d+)\s*/\s*(\d+)", value)
    if fraction and int(fraction.group(2)):
        return int(fraction.group(1)) / int(fraction.group(2))
    try:
        number = float(value)
        return int(number) if number.is_integer() else number
    except ValueError:
        return value


def statistic_fields(statblock: str) -> dict[str, str | list[str]]:
    fields: dict[str, str | list[str]] = {}

    def store(label: str, value: str) -> None:
        label = visible_text(label).strip().rstrip(":")
        value = visible_text(value).strip(" ;\t")
        if not label or not value:
            return
        previous = fields.get(label)
        if previous is None:
            fields[label] = value
        elif isinstance(previous, list):
            previous.append(value)
        else:
            fields[label] = [previous, value]

    for line in statblock.splitlines():
        markers = list(re.finditer(r"'''([^']+)'''", line))
        for index, marker in enumerate(markers):
            label = marker.group(1).strip()
            after = line[marker.end():]
            if label.endswith(":"):
                label = label[:-1]
            elif after.lstrip().startswith(":"):
                after = after.lstrip()[1:]
            else:
                continue
            end = markers[index + 1].start() if index + 1 < len(markers) else len(line)
            store(label, after[:end - marker.end() if end > marker.end() else len(after)])

        for match in re.finditer(
            r"\[\[([^]|]+)(?:\|[^]]+)?\]\]\s*:\s*(.*?)(?=,\s*\[\[[^]]+\]\]\s*:|$)",
            line,
        ):
            store(match.group(1), match.group(2))
        for match in re.finditer(
            r"(?:^|[,;]\s*)(Hit Points|Damage Threshold|Flat-footed Defense|Flat-Footed)\s*:\s*([^,;]+)",
            line,
            re.I,
        ):
            store(match.group(1), match.group(2))
    return fields


def linked_options(value: str) -> list[str]:
    links = [visible_text(item).strip() for item in re.findall(r"\[\[([^]|]+)(?:\|[^]]+)?\]\]", value)]
    if links:
        return list(dict.fromkeys(item for item in links if item))
    return [item.strip(" .") for item in re.split(r"[,;\n]+", visible_text(value)) if item.strip(" .")]


def parse_skills(value: str) -> list[dict[str, str | int]]:
    skills = []
    for match in re.finditer(r"\[\[([^]|]+)(?:\|[^]]+)?\]\]\s*([+-]\d+)", value):
        skills.append({"name": visible_text(match.group(1)), "bonus": int(match.group(2))})
    if not skills:
        for item in value.split(","):
            match = re.match(r"\s*(.+?)\s*([+-]\d+)\s*$", visible_text(item))
            if match:
                skills.append({"name": match.group(1).strip(), "bonus": int(match.group(2))})
    return skills


def parse_abilities(value: str) -> dict[str, str]:
    scores = {}
    for name, abbreviation in ABILITY_NAMES.items():
        match = re.search(r"\[\[" + name + r"(?:\|[^]]+)?\]\]\s*([0-9-]+)", value, re.I)
        if match:
            scores[abbreviation] = match.group(1)
    return scores


def ability_descriptions(wikitext: str, stat_end: int) -> list[dict[str, str]]:
    lines = wikitext[stat_end:].splitlines()
    in_abilities = False
    entries = []
    for line in lines:
        heading = re.match(r"^={2,}\s*(.*?)\s*={2,}\s*$", unicodedata.normalize("NFKC", line))
        if heading:
            in_abilities = bool(re.search(r"abilities|traits|special qualities|weaknesses", heading.group(1), re.I))
            continue
        if not in_abilities:
            continue
        match = re.match(r"\s*'''([^']+?)'''\s*(?::\s*)?(.*)", line)
        if match:
            entries.append({"name": visible_text(match.group(1)).rstrip(":"), "description": visible_text(match.group(2))})
    return entries


def parse_page(page: ET.Element) -> dict:
    title = page.findtext("title", default="").strip()
    page_id = page.findtext("id", default="").strip()
    revision = page.find("revision")
    wikitext = revision.findtext("text", default="") if revision is not None else ""
    normalized = unicodedata.normalize("NFKC", wikitext)
    heading = STATISTICS_HEADING.search(normalized)
    if not heading:
        raise ValueError(f"Missing statistics block for {title}")
    start = heading.start()
    end_match = re.search(r"(?m)^==[^=].*?==\s*$", normalized[heading.end():])
    end = heading.end() + end_match.start() if end_match else len(normalized)
    raw_statblock = normalized[start:end].strip()
    lines = raw_statblock.splitlines()
    descriptor = next((visible_text(line) for line in lines[1:] if line.strip() and not line.lstrip().startswith("=")), "")
    size_pattern = "|".join(SIZE_NAMES)
    descriptor_match = re.match(r"^\s*(" + size_pattern + r")\s+(.+?)\s+(\d+)\s*$", descriptor, re.I)
    size = descriptor_match.group(1).title() if descriptor_match else ""
    creature_type = descriptor_match.group(2).strip() if descriptor_match else ""
    level = int(descriptor_match.group(3)) if descriptor_match else None
    fields = statistic_fields(raw_statblock)
    def field(name: str) -> str:
        value = fields.get(name, "")
        return "; ".join(value) if isinstance(value, list) else value

    ability_match = next((value for key, value in fields.items() if key.lower() == "abilities"), "")
    skills_match = next((value for key, value in fields.items() if key.lower() == "skills"), "")
    feats_match = next((value for key, value in fields.items() if key.lower() == "feats"), "")
    talents_match = next((value for key, value in fields.items() if key.lower() == "talents"), "")
    if isinstance(skills_match, list):
        skills_match = ", ".join(skills_match)
    if isinstance(feats_match, list):
        feats_match = ", ".join(feats_match)
    if isinstance(talents_match, list):
        talents_match = ", ".join(talents_match)

    description = visible_text(normalized[:start])
    creator_match = re.search(
        r"(?im)^\s*[^\n]*?\bdata\s+created\s+by\s+(.+?)\s*[.;]?\s*$",
        description,
    )
    creator = creator_match.group(1).strip() if creator_match else ""
    affiliations = category_links(wikitext, "Affiliation")
    if not affiliations:
        affiliations = [item.strip() for item in re.split(r"[,;]+", metadata_value(wikitext, "Affiliations")) if item.strip()]
    source_book = metadata_value(wikitext, "Reference Book")
    challenge = challenge_level(heading.group(1))
    statblock = {
        "challengeLevel": challenge,
        "classification": descriptor,
        "size": size,
        "type": creature_type,
        "level": level,
        "fields": fields,
        "abilityScores": parse_abilities(ability_match if isinstance(ability_match, str) else " ".join(ability_match)),
        "skills": parse_skills(skills_match if isinstance(skills_match, str) else ""),
        "feats": linked_options(feats_match if isinstance(feats_match, str) else ""),
        "talents": linked_options(talents_match if isinstance(talents_match, str) else ""),
        "abilities": ability_descriptions(normalized, heading.end()),
        "raw": raw_statblock,
    }
    return {
        "id": f"nonheroic-{page_id}",
        "name": title,
        "type": creature_type or descriptor,
        "affiliations": affiliations,
        "challengeLevel": challenge,
        "sourceBook": source_book,
        "description": description,
        "creator": creator,
        "statblock": statblock,
        "sourceWikitext": wikitext,
        "categories": category_links(wikitext, "Category"),
    }


def main() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    root = ET.fromstring("<mediawiki><page>" + source)
    entries = []
    for page in root.findall("page"):
        wikitext = page.findtext("revision/text", default="")
        if "[[Category:Nonheroic Units]]" not in wikitext:
            continue
        entries.append(parse_page(page))
    entries.sort(key=lambda item: item["name"].casefold())
    payload = {
        "format": "saga-nonheroic-npcs",
        "version": 1,
        "sourceFile": SOURCE.name,
        "count": len(entries),
        "entries": entries,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(entries)} NPC templates to {OUTPUT}")


if __name__ == "__main__":
    main()