"""Offline catalog, conservative GGUF matching and per-model preferences."""
import hashlib
import json
import os
import re
from pathlib import Path
from typing import NamedTuple

from i18n import tr

ROOT = Path(__file__).resolve().parent / "Templates"
MAX_BYTES = 128 * 1024


class IncompatibleTemplate(ValueError):
    """A template mismatch, distinct from tokenization or context errors."""


class Selection(NamedTuple):
    key: str
    source: str
    choice: str
    entry: dict | None = None


def fallback_notice(key):
    return tr("Template {key} is incompatible or unavailable. Trying automatic selection.").format(key=key)


def current(model):
    selection = getattr(model, "_dragonic_template", None)
    return selection if isinstance(selection, Selection) else None


def architecture(model):
    arch = (getattr(model, "metadata", {}) or {}).get("general.architecture")
    if not isinstance(arch, str) or not arch or not arch.isprintable():
        arch = tr("not detected")
    return tr("Architecture: {arch}").format(arch=arch)


def model_key(path):
    """Distinguish equal filenames without reading weights or storing paths."""
    name = os.path.normcase(str(Path(path).resolve()))
    return hashlib.sha256(os.fsencode(name)).hexdigest()


def _safe(root, name):
    path = root / name
    if (":" in name or "\\" in name or Path(name).is_absolute() or ".." in Path(name).parts
            or path.resolve() != path.absolute()):
        raise ValueError(tr("Unsafe template path."))
    return path


def _read(root, name):
    path = _safe(root, name)
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError(tr("Missing or oversized template file: {name}").format(name=name))
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError(tr("Empty chat template: {name}").format(name=name))
    return text


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError(tr("Invalid template catalog."))
    return result


def catalog(root=ROOT):
    """Validate the manifest without opening the Jinja files."""
    data = json.loads(_read(root, "registry.json"), object_pairs_hook=_unique)
    invalid = tr("Invalid template catalog.")
    if not isinstance(data, dict) or not data:
        raise ValueError(invalid)
    for key, item in data.items():
        if not isinstance(item, dict) or not re.fullmatch(r"[a-z0-9.-]+", key) or key in ("text", "auto"):
            raise ValueError(invalid)
        name = item.get("name", key)
        if not isinstance(name, str) or not name.strip() or not name.isprintable():
            raise ValueError(invalid)
        path, sources = item.get("path"), item.get("sources")
        if (not isinstance(path, str) or not re.fullmatch(r"[\w.-][\w. /-]*/chat_template\.jinja", path)
                or any(p in ("", ".", "..") for p in path.split("/")) or path.lower().startswith("custom/")):
            raise ValueError(invalid)
        for field in ("architectures", "aliases", "stop"):
            values = item.get(field, [])
            if not isinstance(values, list) or any(not isinstance(v, str) or not v or not v.isprintable()
                                                   for v in values):
                raise ValueError(invalid)
        if (not item.get("architectures") or not isinstance(sources, dict) or not sources
                or item.get("license") not in ("MIT", "Apache-2.0")
                or item.get("file") not in ("tokenizer_config.json", "chat_template.jinja")
                or not re.fullmatch(r"[a-f0-9]{64}", str(item.get("sha256")))):
            raise ValueError(invalid)
        for repo, rev in sources.items():
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch(r"[a-f0-9]{40}", str(rev)):
                raise ValueError(invalid)
        _safe(root, path)
    return data


def builtin(root, item):
    text = _read(root, item["path"])
    if hashlib.sha256(text.encode()).hexdigest() != item["sha256"]:
        raise ValueError(tr("Template differs from the catalog."))
    return text


def custom(root):
    """Expose local IDs, never user-supplied filesystem paths."""
    files = {}
    for prefix, folder in (("custom:", "Custom"), ("local:", "")):
        for path in sorted(_safe(root, folder).glob("*.jinja")):
            if path.is_file() and not path.is_symlink() and path.stem.isprintable():
                files[prefix + path.stem] = path.relative_to(root).as_posix()
    return files


def _variants(item):
    return [repo.split("/")[1] for repo in item["sources"]] + item.get("aliases", [])


def available(root=ROOT):
    items = {key: row.get("name") or ", ".join(_variants(row)) for key, row in catalog(root).items()}
    return {**items, **custom(root)}


def _name(value):
    # Strip only familiar quantization markers. Keep version dots and fine-tunes.
    name = re.sub(r"(?i)[._ -](?:ud-)?(?:i?q\d[a-z0-9]*(?:_[kmlsx0-9]+)*|awq|bf16|f16|f32)(?=$|[-. ])", "", value)
    return re.sub(r"[-_ ]+", "", name.casefold())


def identify(metadata, path, entries):
    """Require a full official name, with no conflicting variant evidence."""
    fields = ("architecture", "name", "basename", "finetune")
    if any(not isinstance(metadata.get("general." + f, ""), str) for f in fields):
        return None
    arch = metadata.get("general.architecture", "").lower()
    tune = _name(metadata.get("general.finetune", ""))
    names = {_name(metadata.get("general." + field, "")) for field in ("name", "basename")} - {"", "hf"}
    filename = _name(Path(path).stem)
    # A renamed file may have no useful hints, but conflicting names must veto a match.
    hints = re.search(r"\d|base|distill|coder|thinking|instruct|chat|mini|tune", filename)
    exact = names & {_name(v) for item in entries.values() for v in _variants(item)}
    matches = set()
    for key, item in entries.items():
        if arch and arch not in item["architectures"]:
            continue
        for name in map(_name, _variants(item)):
            if (tune and tune not in name) or (exact and name not in exact):
                continue
            if any(not name.startswith(n) or name[len(n):].startswith(".") for n in names):
                continue
            if filename == name or (not hints and any(n == name or n + tune == name for n in names)):
                matches.add(key)
    return next(iter(matches)) if len(matches) == 1 else None


def embedded_template(model):
    metadata = getattr(model, "metadata", {}) or {}
    for key in ("tokenizer.chat_template", "tokenizer.chat_template.default"):
        value = metadata.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > MAX_BYTES or len(value.encode()) > MAX_BYTES:
            raise ValueError(tr("Invalid or oversized GGUF chat template."))
        if value.strip():
            return value
        print(tr("Empty chat template: {name}").format(name=key))
    return None


def select(model, path, choice="auto", root=ROOT, *, skip=(), warn=None):
    """Resolve one template without silently falling through a bad match."""
    plain = Selection("text", tr("Plain text"), choice), None
    if choice == "text":
        return plain
    if choice == "auto":
        stem = Path(path).stem
        sources = [("GGUF", None), ("custom:" + stem, f"Custom/{stem}.jinja"), ("local:" + stem, stem + ".jinja")]
        for key, name in sources:
            if key in skip:
                continue
            try:
                if name and not _safe(root, name).exists():
                    continue
                text = _read(root, name) if name else embedded_template(model)
                if text:
                    return Selection(key, tr("Custom") if name else tr("Embedded"), choice), text
            except (OSError, ValueError):
                if not warn:
                    raise
                warn(key)
    elif choice.startswith(("custom:", "local:")):
        name = custom(root).get(choice)
        if name:
            return Selection(choice, tr("Custom"), choice), _read(root, name)
    metadata = getattr(model, "metadata", {}) or {}
    # Older installations may only have a directory of personal templates.
    if choice == "auto" and not (root / "registry.json").exists():
        return plain
    entries = catalog(root)
    detected = identify(metadata, path, entries)
    key = detected if choice == "auto" else choice
    if key is None or key in skip:
        return plain
    if key not in entries:
        raise ValueError(tr("Unknown template. Use /templates."))
    item = entries[key]
    if choice != "auto":
        arch = metadata.get("general.architecture")
        # Several official variants share the same Jinja file.
        if ((isinstance(arch, str) and arch and arch.lower() not in item["architectures"])
                or (detected and entries[detected]["path"] != item["path"])):
            raise IncompatibleTemplate(tr("The template does not match this model."))
    return Selection(key, tr("Built-in"), choice, item), builtin(root, item)
