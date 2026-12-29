"""Check local documentation references against the checkout and a local Git snapshot."""

from __future__ import annotations

import posixpath
import re
import stat
import tokenize
import tomllib
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cache
from html.parser import HTMLParser
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token

from agent_flow.adapters.git import CheckoutInfo, SubprocessGitAdapter
from agent_flow.catalog import load_catalog
from agent_flow.models import ProjectPaths

MARKDOWN = MarkdownIt("commonmark").enable("table")
DOC_TYPES = {".md", ".markdown", ".rst"}
LITERAL = re.compile(r"(?:[\w./-]+/[\w./-]+\.[\w-]+|[\w.-]+\.(?:md|rst|markdown))(?:#[\w-]+)?", re.I)
COMMENT_DOC = re.compile(
    r"""(?<![^\s`"'(\[<])docs/(?:[\w.-]+/)*[\w.-]+\.(?i:markdown|md|rst)(?:#[\w-]+)?"""
    r"""(?=$|[\s`"'\])>,:;!?]|\.(?:\s|$))"""
)


@dataclass(frozen=True)
class Reference:
    line: int
    target: str
    kind: Literal["explicit", "canonical", "literal", "comment", "scan_error"] = "explicit"
    scope: str = "repository"


@dataclass
class Page:
    references: list[Reference] = field(default_factory=list)
    anchors: set[str] = field(default_factory=set)

    def heading(self, text: str) -> None:
        slug = re.sub(r"[^\w -]", "", text.strip().lower()).replace(" ", "-")
        candidate = slug
        suffix = 0
        while candidate in self.anchors:
            suffix += 1
            candidate = f"{slug}-{suffix}"
        self.anchors.add(candidate)


class _HtmlReferences(HTMLParser):
    def __init__(self, page: Page, line: int):
        super().__init__()
        self.page = page
        self.line = line

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if anchor := values.get("id") or (values.get("name") if tag == "a" else None):
            self.page.anchors.add(anchor)
        if tag in {"a", "img"} and (target := values.get("href" if tag == "a" else "src")):
            self.page.references.append(Reference(self.line + self.getpos()[0] - 1, target))


def _inline(page: Page, tokens: list[Token], line: int) -> str:
    label = []
    for token in tokens:
        if token.type in {"link_open", "image"}:
            target = token.attrGet("href" if token.type == "link_open" else "src")
            if isinstance(target, str):
                page.references.append(Reference(line, target))
        elif token.type == "code_inline" and LITERAL.fullmatch(token.content):
            page.references.append(Reference(line, token.content, kind="literal"))
        if token.type == "html_inline":
            _HtmlReferences(page, line).feed(token.content)
        elif token.type in {"text", "code_inline", "image"}:
            label.append(token.content)
        if token.type in {"softbreak", "hardbreak"}:
            line += 1
        else:
            line += token.content.count("\n")
    return "".join(label)


def _markdown(text: str) -> Page:
    page = Page()
    tokens = MARKDOWN.parse(text)
    for i, token in enumerate(tokens):
        if token.type == "html_block":
            _HtmlReferences(page, (token.map or [0])[0] + 1).feed(token.content)
        if token.type == "inline":
            label = _inline(page, token.children or [], (token.map or [0])[0] + 1)
            if i and tokens[i - 1].type == "heading_open":
                page.heading(label)
    return page


def _rst(text: str) -> Page:
    page = Page()
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if i and re.fullmatch(r"([=\-~^+*#])\1{2,}", line.strip()) and lines[i - 1].strip():
            page.heading(lines[i - 1])
        for match in re.finditer(r"``([^`]+)``|`[^`<>]*<([^<>]+)>`_+", line):
            literal, target = match.groups()
            if target or (literal and LITERAL.fullmatch(literal)):
                page.references.append(Reference(i + 1, target or literal, kind="explicit" if target else "literal"))
    return page


def _python_comments(data: bytes) -> Page:
    page = Page()
    if b"docs/" not in data:
        return page
    try:
        encoding, _ = tokenize.detect_encoding(BytesIO(data).readline)
        text = data.decode(encoding)
        for token in tokenize.generate_tokens(StringIO(text, newline=None).readline):
            if token.type == tokenize.COMMENT:
                page.references.extend(
                    Reference(token.start[0], match[0], kind="comment") for match in COMMENT_DOC.finditer(token.string)
                )
    except (UnicodeError, LookupError):
        page.references.append(Reference(1, "", kind="scan_error"))
    except (tokenize.TokenError, SyntaxError) as exc:
        line = exc.args[1][0] if isinstance(exc, tokenize.TokenError) else exc.lineno
        page.references.append(Reference(line or 1, "", kind="scan_error"))
    return page


def _map_key_line(text: str, component: str | None, path: str) -> int:
    """Disambiguate repeated paths using the parsed scope, including inline and dotted tables."""
    matches = list(re.finditer(re.escape(path), text))
    for match in matches:
        if len(matches) > 1:
            # Only renaming the actual key removes it from this scope. Never write the probe.
            probe = text[: match.start()] + "_probe_" + text[match.start() :]
            try:
                data = tomllib.loads(probe)
            except tomllib.TOMLDecodeError:
                continue
            section = data if component is None else data.get("components", {}).get(component, {})
            if path in section.get("documentation", {}):
                continue
        return text.count("\n", 0, match.start()) + 1
    return 1


def _config_page(text: str) -> Page:
    data = tomllib.loads(text)
    page = Page()
    for component, section in [(None, data), *data.get("components", {}).items()]:
        scope = "repository" if component is None else f"component:{component}"
        for name, rule in section.get("documentation", {}).items():
            if not rule.get("exclude") and not any(c in name for c in "*?["):
                line = _map_key_line(text, component, name)
                page.references.append(Reference(line, "/" + name, kind="canonical", scope=scope))
        for document in section.get("canonical_docs", {}).values():
            for path in document.get("paths", []):
                line = next(
                    (i for i, value in enumerate(text.splitlines(), 1) if f'"{path}"' in value or f"'{path}'" in value),
                    1,
                )
                page.references.append(Reference(line, "/" + path, kind="canonical", scope=scope))
    return page


class Snapshot:
    def __init__(self, names: Iterable[str], read: Callable[[str], str | bytes], config_name: str):
        self.files = set(names)
        self.directories = {str(parent) for name in self.files for parent in Path(name).parents}
        self.page = cache(lambda name: Snapshot._parse(name, read(name), config_name))

    @staticmethod
    def _parse(name: str, data: str | bytes, config_name: str) -> Page:
        if isinstance(data, bytes):
            return _python_comments(data)
        if name == config_name:
            return _config_page(data)
        return _rst(data) if name.lower().endswith(".rst") else _markdown(data)

    def issue(self, source: str, ref: Reference) -> str | None:
        if ref.kind == "scan_error":
            return "incomplete Python comment scan"
        url = urlsplit(ref.target)
        if url.scheme or url.netloc:
            return None
        raw = unquote(url.path)
        folder = posixpath.dirname(source)
        if (
            ref.kind == "comment"
            or raw.startswith("/")
            or (ref.kind == "literal" and not raw.startswith(".") and (raw in self.files or raw.startswith("docs/")))
        ):
            target = posixpath.normpath(raw.lstrip("/"))
        else:
            target = posixpath.normpath(posixpath.join(folder, raw)) if raw else source
        if target not in self.files and (ref.kind == "canonical" or target not in self.directories):
            return "missing path"
        if url.fragment and Path(target).suffix.lower() in DOC_TYPES and target in self.files:
            if unquote(url.fragment) not in self.page(target).anchors:
                return "missing heading"
        return None


def _base_commit(
    git: SubprocessGitAdapter, checkout: CheckoutInfo | None, requested: str | None, *, policy_lookup: bool = False
) -> tuple[str | None, str | None]:
    ref = requested
    if checkout and not ref:
        catalog = load_catalog(policy_lookup=policy_lookup)
        repo = catalog.match(git, checkout) if catalog else None
        if repo:
            ref = f"origin/{repo.trunk}"
        else:
            for candidate in ("origin/HEAD", "HEAD"):
                if commit := git.ref(candidate + "^{commit}"):
                    return candidate, commit
    if ref:
        commit = git.ref(ref + "^{commit}") if checkout else None
        if not commit:
            raise ValueError(f"documentation comparison base is unavailable locally: {ref}")
        return ref, commit
    return None, None


def _checkout_files(
    root: Path, git: SubprocessGitAdapter, checkout: CheckoutInfo | None, errors: list[OSError] | None = None
) -> set[str]:
    if checkout:
        names = git.workspace_files()
    else:
        files: list[str] = []
        for directory, subdirs, entries in root.walk(on_error=errors.append if errors is not None else None):
            subdirs[:] = [
                name
                for name in subdirs
                if name not in {".git", ".hg", ".svn", ".venv", ".mypy_cache", ".ruff_cache", ".pytest_cache"}
            ]
            files.extend(str((directory / name).relative_to(root)) for name in entries)
        names = tuple(files)
    result = set()
    for name in names:
        path = root / name
        try:
            if stat.S_ISREG(path.stat().st_mode) and path.resolve().is_relative_to(root):
                result.add(name)
        except (FileNotFoundError, NotADirectoryError):
            continue  # Tracked paths may have been deleted in the working tree.
        except OSError as error:
            if errors is not None:
                errors.append(error)
    return result


def _read_checkout_file(path: Path, python_source: bool, effective: str | None) -> str | bytes:
    if effective is not None:
        return effective
    return path.read_bytes() if python_source else path.read_text(encoding="utf-8")


def _effective_text(paths: ProjectPaths) -> str | None:
    effective = None
    if paths.layered:
        import tomlkit

        from agent_flow.overlays import Layers, expand

        effective = tomlkit.dumps(expand(Layers(paths).resolve()[0]))
    return effective


def validate_topic_index(paths: ProjectPaths, index_path: str) -> list[str]:
    root = paths.root
    index = root / index_path
    if not index.is_file() or not index.read_text().strip():
        return [f"Missing or empty {index_path}"]
    pages = {str(p.relative_to(root)) for p in index.parent.rglob("*.md") if p != index}
    snapshot = Snapshot(pages | {index_path}, lambda name: (root / name).read_text(), "")
    links = {
        posixpath.normpath(str(Path(index_path).parent / ref.target.split("#")[0])).lstrip("/")
        for ref in snapshot.page(index_path).references
        if ref.kind == "explicit"
    }
    issues = [f"Link {page} from {index_path}" for page in sorted(pages) if page not in links]
    for item in validate_docs(paths)["findings"]:
        if item["blocking"] and (item["introduced"] or item["source"] in pages | {index_path}):
            issues.append(f"{item['source']}:{item['line']} {item['reason']} {item['target']}")
    return issues


def registered_document_paths(paths: ProjectPaths) -> list[str]:
    """Expose the same literal entry points protected by reference validation."""
    text = _effective_text(paths)
    if text is None:
        if not paths.config.is_file():
            return []
        text = paths.config.read_text(encoding="utf-8")
    return sorted({ref.target.lstrip("/") for ref in _config_page(text).references})


def validate_docs(
    paths: ProjectPaths, base: str | None = None, *, workflow_path: Callable[[str], bool] | None = None
) -> dict[str, Any]:
    # Stealth member checkouts retain workspace identity for execution overlays.
    if paths.mode == "workspace":
        raise ValueError("documentation validation is repository-scoped; select a member checkout")
    root = paths.root
    git = SubprocessGitAdapter(root)
    checkout = git.checkout_info()
    if checkout and checkout.root != root:
        raise ValueError("documentation validation requires the repository root")
    ref, commit = _base_commit(git, checkout, base)
    tree = git.tree_files(commit) if commit else {}
    errors: list[OSError] = []
    current_files = _checkout_files(root, git, checkout, errors)
    config_name = str(paths.config.relative_to(root)) if paths.config.is_relative_to(root) else str(paths.config)
    external = paths.config if paths.external else None
    effective = _effective_text(paths)
    if external and external.is_file():
        current_files.add(config_name)
        tree[config_name] = ""

    def python_source(name: str) -> bool:
        return name != config_name and name.lower().endswith(".py")

    def read_old(name: str) -> str | bytes:
        if external and name == config_name:
            return effective if effective is not None else external.read_text(encoding="utf-8")
        if python_source(name):
            return git.blob_bytes(tree[name]) if tree[name] else b""
        return git.blob_text(tree[name]) if tree[name] else ""

    def read_current(name: str) -> str | bytes:
        return _read_checkout_file(root / name, python_source(name), effective if name == config_name else None)

    old = Snapshot(tree, read_old, config_name)
    new = Snapshot(current_files, read_current, config_name)
    findings = _findings(old, new, config_name, workflow_path)
    for error in errors:
        findings.append(
            {
                "source": str(Path(error.filename or root).relative_to(root)),
                "line": 1,
                "target": "",
                "reason": f"Checkout scan failed: {error.strerror}",
                "kind": "scan_error",
                "introduced": True,
                "blocking": True,
            }
        )
    return {"ok": not any(f["blocking"] for f in findings), "base": ref, "commit": commit, "findings": findings}


def _findings(
    old: Snapshot, new: Snapshot, config_name: str, workflow_path: Callable[[str], bool] | None = None
) -> list[dict[str, Any]]:
    findings = []
    for source in sorted(new.files):
        if workflow_path and workflow_path(source):
            continue
        if source != config_name and Path(source).suffix.lower() not in DOC_TYPES | {".py"}:
            continue
        broken = [
            (r, issue)
            for r in new.page(source).references
            if not (workflow_path and r.kind == "canonical" and workflow_path(r.target.lstrip("/")))
            and (issue := new.issue(source, r))
        ]
        if not broken:
            continue
        baseline = (
            Counter((r.kind, r.scope, r.target, old.issue(source, r)) for r in old.page(source).references)
            if source in old.files
            else Counter()
        )
        for reference, reason in broken:
            key = reference.kind, reference.scope, reference.target, reason
            introduced = baseline[key] <= 0
            baseline[key] -= 1
            kind = reference.kind
            removed_literal = kind == "literal" and reason == "missing path" and old.issue(source, reference) != reason
            findings.append(
                {
                    "source": source,
                    **({"scope": reference.scope} if source == config_name else {}),
                    "line": reference.line,
                    "target": reference.target.lstrip("/") if source == config_name else reference.target,
                    "reason": reason,
                    "kind": "removed_literal" if removed_literal else kind,
                    "introduced": introduced,
                    "blocking": kind != "literal" or removed_literal,
                }
            )
    return findings
