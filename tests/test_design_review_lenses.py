"""Two-lens design review: taste and design-system alignment, through the installed CLI in disposable projects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from support_component_design_review import WEB, monorepo
from support_design_review import CONFIG, DOCS, VARIANTS, DesignWorld, design_report, finding, images

from agent_flow.config import ConfigError, config_from_data
from agent_flow.design_review import Inventory, Lens, document_links, validate_report
from agent_flow.review_schema import ReportViolations

FIGMA = "https://www.figma.com/design/test-library/Dashboard?node-id=1-2"
GUIDE = "https://example.com/taste-guide"
TASTE_DOCS = [*DOCS, "docs/TASTE.md"]
ALIGNMENT_DOCS = [*DOCS, "docs/SYSTEM.md"]
LENSES = """
[design_review.taste]
docs = ["docs/TASTE.md"]

[design_review.alignment]
docs = ["docs/SYSTEM.md"]
"""
SYSTEM = f"# Design system\n\nThe [Dashboard Library]({FIGMA}) covers light mode.\n\n## Buttons\n\nUse the library.\n"
TASTE = f"# Taste\n\nSee <{GUIDE}>.\n\n## Actions\n\nPrimary first.\n"


def family(name: str = "buttons", verdict: str = "aligned", **fields: Any) -> dict[str, Any]:
    return {
        "family": name,
        "verdict": verdict,
        "screenshots": ["wide-light/home.png"],
        "sources": ["docs/SYSTEM.md#Buttons"],
        "notes": "Primary and secondary buttons compared with the library.",
        **fields,
    }


def opened(url: str = FIGMA) -> dict[str, Any]:
    return {"url": url, "status": "opened", "notes": "Button component set with its variants."}


def inaccessible(url: str = FIGMA) -> dict[str, Any]:
    return {"url": url, "status": "inaccessible", "notes": "The Figma tool returned 403 Forbidden."}


def taste_report(**fields: Any) -> dict[str, Any]:
    return design_report(docs=TASTE_DOCS, **fields)


def alignment_report(**fields: Any) -> dict[str, Any]:
    fields.setdefault("families", [family()])
    return design_report(docs=ALIGNMENT_DOCS, **fields)


def drift() -> tuple[dict[str, Any], dict[str, Any]]:
    return (
        family(verdict="drift", sources=[FIGMA]),
        finding(id="A1", authority=FIGMA, screenshots=["wide-light/home.png"], variants=["wide-light"]),
    )


def lens_world(tmp_path: Path, config: str = CONFIG + LENSES, mode: str = "embedded") -> DesignWorld:
    design = DesignWorld(tmp_path, mode=mode, config=config)
    (design.source / "docs" / "TASTE.md").write_text(TASTE)
    (design.source / "docs" / "SYSTEM.md").write_text(SYSTEM)
    design.provider.complete_lens("taste", taste_report())
    design.provider.complete_lens("alignment", alignment_report())
    return design


@pytest.fixture
def lenses(tmp_path: Path) -> DesignWorld:
    return lens_world(tmp_path)


def screenshots_directory(design: DesignWorld) -> Path:
    return Path(design.paths["current"]) / "design-review" / "screenshots"


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_both_lenses_run_concurrently_on_one_capture_with_their_own_documents_and_rubric(
    tmp_path: Path, mode: str
) -> None:
    design = lens_world(tmp_path, mode=mode)
    design.provider.await_lenses("taste", "alignment")

    report = json.loads(design.run("agent", "design-review").stdout)

    assert len(design.captures()) == 1
    assert (design.provider.lens_launches("taste"), design.provider.lens_launches("alignment")) == (1, 1)
    taste = (design.provider.directory / "prompt-taste").read_text()
    alignment = (design.provider.directory / "prompt-alignment").read_text()
    for prompt in (taste, alignment):
        for _, path in images():
            assert f"`{path}`" in prompt
        assert "`docs/DESIGN.md`" in prompt and "`docs/BEHAVIORS.md`" in prompt
    assert "`docs/TASTE.md`" in taste and "`docs/SYSTEM.md`" not in taste
    assert "`docs/SYSTEM.md`" in alignment and "`docs/TASTE.md`" not in alignment
    assert "## Design rubric" in taste and "## Alignment rubric" not in taste
    assert "## Alignment rubric" in alignment and "## Families" in alignment and "## Design rubric" not in alignment
    assert f"`{GUIDE}`" in taste and f"`{FIGMA}`" not in taste
    assert f"`{FIGMA}`" in alignment and f"`{GUIDE}`" not in alignment
    assert report["schema_version"] == 2 and report["status"] == "satisfied"
    assert report["summary"] == "taste: satisfied; alignment: satisfied"
    assert set(report["reviews"]) == {"taste", "alignment"}
    assert report["reviews"]["alignment"]["families"][0]["verdict"] == "aligned"
    sessions = {name: review["reviewer"]["session_id"] for name, review in report["reviews"].items()}
    assert sessions == {"taste": "test-taste-session-1", "alignment": "test-alignment-session-1"}
    assert all(review["reviewer"]["provider"] == "codex" for review in report["reviews"].values())


@pytest.mark.parametrize(
    ("taste", "alignment", "expected"),
    [
        (taste_report(), alignment_report(), "satisfied"),
        (taste_report(findings=[finding()]), alignment_report(), "needs work"),
        (taste_report(), alignment_report(references=[inaccessible()], families=[]), "incomplete"),
        (taste_report(findings=[finding()]), alignment_report(references=[inaccessible()], families=[]), "needs work"),
        (
            taste_report(),
            alignment_report(families=[drift()[0]], findings=[drift()[1]], references=[opened()]),
            "needs work",
        ),
    ],
)
def test_the_aggregate_is_satisfied_only_when_both_lenses_are(
    lenses: DesignWorld, taste: dict[str, Any], alignment: dict[str, Any], expected: str
) -> None:
    lenses.provider.complete_lens("taste", taste)
    lenses.provider.complete_lens("alignment", alignment)

    report = json.loads(lenses.run("agent", "design-review").stdout)

    assert report["status"] == expected
    assert (report["reviews"]["taste"]["status"], report["reviews"]["alignment"]["status"]) == (
        taste["status"],
        alignment["status"],
    )


def test_unreferenced_families_do_not_block_and_unassessed_families_make_the_lens_incomplete(
    lenses: DesignWorld,
) -> None:
    local = family("timestamp chip", "unreferenced", sources=[], notes="No library equivalent; fits the language.")
    lenses.provider.complete_lens("alignment", alignment_report(families=[family(), local]))
    assert json.loads(lenses.run("agent", "design-review").stdout)["status"] == "satisfied"

    unassessed = family(verdict="unassessed", sources=[FIGMA], notes="The library could not be opened.")
    declared = family("timestamp chip", sources=["docs/SYSTEM.md#Buttons"])
    lenses.provider.complete_lens(
        "alignment", alignment_report(families=[unassessed, declared], references=[inaccessible()])
    )
    report = json.loads(lenses.run("agent", "design-review").stdout)
    assert report["status"] == "incomplete" and report["reviews"]["alignment"]["status"] == "incomplete"


@pytest.mark.parametrize(
    "material",
    [
        finding("missing state", variants=[], screenshots=[], authority="docs/SYSTEM.md#Buttons"),
        finding("guidance conflict", authority="docs/SYSTEM.md#Buttons"),
    ],
)
def test_alignment_follows_the_shared_finding_status_rules(lenses: DesignWorld, material: dict[str, Any]) -> None:
    lenses.provider.complete_lens("alignment", alignment_report(findings=[material]))

    report = json.loads(lenses.run("agent", "design-review").stdout)

    assert report["reviews"]["alignment"]["status"] == "needs work" and report["status"] == "needs work"


def test_an_inaccessible_shared_link_makes_an_existing_taste_only_review_incomplete_and_names_it(
    tmp_path: Path,
) -> None:
    design = DesignWorld(tmp_path)
    (design.source / "docs" / "DESIGN.md").write_text(f"# Design\n\nSee the [library]({FIGMA}).\n\n## Tokens\n\nX.\n")
    design.provider.complete(design_report(references=[inaccessible()]))

    report = json.loads(design.run("agent", "design-review").stdout)
    human = design.run("design-review").stdout

    assert report["status"] == "incomplete" and report["reviews"]["alignment"] is None
    assert report["reviews"]["taste"]["references"] == [inaccessible()]
    assert human.startswith("Design review (root): incomplete")
    taste = human[human.index("Taste lens: incomplete") :]
    assert "Inaccessible references:" in taste and f"- {FIGMA}: The Figma tool returned 403 Forbidden." in taste


@pytest.mark.parametrize(
    "references",
    [
        [inaccessible("https://www.figma.com/design/other")],
        [inaccessible(GUIDE)],
        [opened(), opened()],
        [{**opened(), "notes": " "}],
    ],
)
def test_references_must_be_links_in_the_lens_documents(lenses: DesignWorld, references: list[dict[str, Any]]) -> None:
    broken = alignment_report(references=references, families=[], status="incomplete")
    lenses.provider.complete_lens("alignment", broken, alignment_report())
    repaired = json.loads(lenses.run("agent", "design-review").stdout)
    assert repaired["reviews"]["alignment"]["reviewer"]["repair"]["violations"]
    assert lenses.provider.lens_launches("alignment") == 2

    lenses.provider.complete_lens("alignment", broken, broken)
    result = lenses.run("agent", "design-review", ok=False)
    message = json.loads(result.stdout)["error"]["message"]
    assert "design review alignment lens failed: report repair failed" in message


@pytest.mark.parametrize(
    "fields",
    [
        {"families": [drift()[0]], "references": [opened()]},
        {"families": [family(sources=[])]},
        {"families": [family(verdict="drift", sources=[])], "findings": [drift()[1]], "references": [opened()]},
        {"families": [family(verdict="unassessed")]},
        {"families": [family(sources=[FIGMA])], "references": [inaccessible()], "status": "incomplete"},
    ],
    ids=[
        "drift-without-defect",
        "aligned-without-source",
        "drift-without-source",
        "unassessed-without-inaccessible",
        "inaccessible-outside-unassessed",
    ],
)
def test_family_violations_get_one_repair_run_recorded_in_the_alignment_transcript(
    lenses: DesignWorld, tmp_path: Path, fields: dict[str, Any]
) -> None:
    broken = alignment_report(**fields)
    log = tmp_path / "logs" / "design.log"
    transcript = tmp_path / "logs" / "design.alignment.log"
    lenses.provider.complete_lens("alignment", broken, alignment_report())

    repaired = json.loads(lenses.run("agent", "design-review", "-o", str(log)).stdout)

    assert repaired["status"] == "satisfied"
    assert repaired["reviews"]["alignment"]["reviewer"]["repair"]["violations"]
    assert repaired["reviews"]["alignment"]["reviewer"]["repair"]["session_id"] == "test-alignment-session-2"
    text = transcript.read_text()
    assert text.index("test-alignment-session-1") < text.index("test-alignment-session-2")
    assert "test-alignment" not in (tmp_path / "logs" / "design.taste.log").read_text()

    lenses.provider.complete_lens("alignment", broken, broken)
    result = lenses.run("agent", "design-review", "-o", str(log), ok=False)

    message = json.loads(result.stdout)["error"]["message"]
    assert "design review alignment lens failed: report repair failed" in message
    assert lenses.provider.lens_launches("alignment") == 4
    text = transcript.read_text()
    assert text.index("test-alignment-session-3") < text.index("test-alignment-session-4")
    assert "test-alignment-session-1" not in text


def test_a_taste_lens_cannot_cite_a_link_only_alignment_documents_contain(lenses: DesignWorld) -> None:
    broken = taste_report(references=[opened(FIGMA)])
    lenses.provider.complete_lens("taste", broken, broken)

    result = lenses.run("agent", "design-review", ok=False)

    message = json.loads(result.stdout)["error"]["message"]
    assert "design review taste lens failed" in message and "not a link in this lens's configured documents" in message


def alignment_lens() -> tuple[Lens, Inventory]:
    by_variant = {variant: tuple(path for owner, path in images() if owner == variant) for variant in VARIANTS}
    return Lens("alignment", tuple(ALIGNMENT_DOCS), (FIGMA,)), Inventory(Path("/screens"), by_variant, ())


@pytest.mark.parametrize(
    ("fields", "valid"),
    [
        ({"families": [family(sources=[FIGMA])], "references": [opened()]}, True),
        ({"findings": [finding(authority=FIGMA)], "references": [opened()]}, True),
        ({"findings": [finding(authority=FIGMA)], "references": [inaccessible()], "families": []}, False),
        ({"findings": [finding(authority="design rubric")]}, False),
        ({"families": [drift()[0]], "references": [opened()]}, False),
        ({"families": [family(sources=[])]}, False),
        (
            {"families": [family(verdict="drift", sources=[])], "findings": [drift()[1]], "references": [opened()]},
            False,
        ),
        ({"families": [family(verdict="unassessed")]}, False),
        ({"families": [family(verdict="unassessed", sources=[FIGMA])], "references": [opened()]}, False),
        ({"families": [family(sources=[FIGMA, "docs/SYSTEM.md#Buttons"])], "references": [inaccessible()]}, False),
        ({"families": [family("x", "unreferenced", sources=[FIGMA])], "references": [inaccessible()]}, False),
        ({"families": [family("x", "unreferenced", sources=[])]}, True),
        ({"families": [family(verdict="unassessed", sources=[FIGMA])], "references": [inaccessible()]}, True),
        ({"families": [family(), family()]}, False),
        ({"families": [family(screenshots=[])]}, False),
        ({"families": [family(screenshots=["wide-light/missing.png"])]}, False),
        ({"families": [family(sources=["the team wiki"])]}, False),
    ],
)
def test_alignment_family_and_reference_rules(fields: dict[str, Any], valid: bool) -> None:
    lens, inventory = alignment_lens()
    report = alignment_report(**fields)
    if valid:
        assert validate_report(report, lens, inventory) is report
    else:
        with pytest.raises(ReportViolations):
            validate_report(report, lens, inventory)


def test_a_failing_lens_fails_the_review_naming_it_and_keeps_both_transcripts(
    lenses: DesignWorld, tmp_path: Path
) -> None:
    lenses.provider.complete_lens("alignment", alignment_report(), returncode=3)
    log = tmp_path / "logs" / "design.log"

    result = lenses.run("agent", "design-review", "-o", str(log), ok=False)

    assert result.returncode == 3
    output = json.loads(result.stdout)
    assert set(output) == {"schema_version", "error"} and output["error"]["code"] == "design_review_failed"
    assert "design review alignment lens failed: configured reviewer exited with status 3" in output["error"]["message"]
    assert "taste lens failed" not in output["error"]["message"]
    assert "capture line 29" in log.read_text()
    assert "test-taste-session-1" in (tmp_path / "logs" / "design.taste.log").read_text()
    assert "test-alignment-session-1" in (tmp_path / "logs" / "design.alignment.log").read_text()
    human = lenses.run("design-review", ok=False)
    assert human.stdout == "" and "design review alignment lens failed" in human.stderr


def test_a_missing_provider_command_fails_before_capture(tmp_path: Path) -> None:
    design = lens_world(
        tmp_path / "project", config=CONFIG + LENSES + '\n[adapters.codex]\ncommand = "test-missing-codex"\n'
    )
    log = tmp_path / "logs" / "design.log"

    result = design.run("agent", "design-review", "-o", str(log), ok=False)

    assert json.loads(result.stdout)["error"]["message"] == "configured codex command not found: test-missing-codex"
    assert design.captures() == [] and not log.parent.exists()


def test_a_provider_that_cannot_start_fails_naming_each_lens_and_keeps_both_transcripts(tmp_path: Path) -> None:
    provider = tmp_path / "broken provider" / "codex"
    provider.parent.mkdir()
    provider.write_text("#!/nonexistent/test-interpreter\n")
    provider.chmod(0o755)
    adapter = f"\n[adapters.codex]\ncommand = {json.dumps(str(provider))}\n"
    design = lens_world(tmp_path / "project", config=CONFIG + LENSES + adapter)
    log = tmp_path / "logs" / "design.log"

    result = design.run("agent", "design-review", "-o", str(log), ok=False)

    message = json.loads(result.stdout)["error"]["message"]
    for lens in ("taste", "alignment"):
        assert f"design review {lens} lens failed: adapter command not found: {provider}" in message
        transcript = (tmp_path / "logs" / f"design.{lens}.log").read_text()
        assert f"adapter command not found: {provider}" in transcript
    assert "capture line 29" in log.read_text() and design.launches() == 0


@pytest.mark.parametrize("added", ["notes.md", "wide-dark/extra.png"])
def test_a_file_added_during_review_fails_and_both_lenses_saw_one_inventory(lenses: DesignWorld, added: str) -> None:
    path = screenshots_directory(lenses) / added
    lenses.provider.change_during_lens("taste", path, "added")

    result = lenses.run("agent", "design-review", ok=False)

    message = json.loads(result.stdout)["error"]["message"]
    assert "inventory changed while the reviewers ran" in message and added in message
    assert path.read_text() == "added"
    taste = (lenses.provider.directory / "prompt-taste").read_text()
    alignment = (lenses.provider.directory / "prompt-alignment").read_text()
    inventory = [
        [
            line
            for line in prompt.splitlines()
            if line.startswith(("  - `", "- `")) and line.endswith((".png`", ".webp`", ".json`"))
        ]
        for prompt in (taste, alignment)
    ]
    assert inventory[0] and inventory[0] == inventory[1]
    assert all(f"`{added}`" not in prompt for prompt in (taste, alignment))


@pytest.mark.parametrize("target", ["wide-light/home.png", "capture.json"])
def test_an_inventory_change_during_review_fails_naming_the_file(lenses: DesignWorld, target: str) -> None:
    path = screenshots_directory(lenses) / target
    lenses.provider.change_during_lens("alignment", path, "changed")

    result = lenses.run("agent", "design-review", ok=False)

    message = json.loads(result.stdout)["error"]["message"]
    assert "inventory changed while the reviewers ran" in message and target in message
    assert path.read_text() == "changed"


def test_no_capture_still_checks_the_inventory(lenses: DesignWorld) -> None:
    lenses.run("agent", "design-review")
    path = screenshots_directory(lenses) / "wide-dark" / "home.png"
    lenses.provider.change_during_lens("taste", path, "changed")

    result = lenses.run("agent", "design-review", "--no-capture", ok=False)

    assert "wide-dark/home.png" in json.loads(result.stdout)["error"]["message"]
    assert path.read_text() == "changed"


def test_verbose_prefixes_each_lens_and_stdout_stays_json(lenses: DesignWorld) -> None:
    result = lenses.run("agent", "design-review", "--verbose")

    assert json.loads(result.stdout)["status"] == "satisfied"
    provider = [line for line in result.stderr.splitlines() if "agent_message" in line or "diagnostic" in line]
    assert {line.split(" ", 1)[0] for line in provider} == {"[taste]", "[alignment]"}
    sessions = [line for line in result.stderr.splitlines() if "test-alignment-session-1" in line]
    assert sessions and all(line.startswith("[alignment] ") for line in sessions)


def test_the_human_report_shows_the_aggregate_and_each_lens(lenses: DesignWorld) -> None:
    unassessed = family(verdict="unassessed", sources=[FIGMA], notes="The library could not be opened.")
    lenses.provider.complete_lens("taste", taste_report(findings=[finding()]))
    lenses.provider.complete_lens("alignment", alignment_report(families=[unassessed], references=[inaccessible()]))

    human = lenses.run("design-review").stdout

    assert human.startswith("Design review (root): needs work\ntaste: needs work; alignment: incomplete")
    assert human.index("Taste lens: needs work") < human.index("Alignment lens: incomplete")
    alignment = human[human.index("Alignment lens: incomplete") :]
    assert f"- buttons: unassessed ({FIGMA})" in alignment
    assert f"Inaccessible references:\n- {FIGMA}: The Figma tool returned 403 Forbidden." in alignment


@pytest.mark.parametrize("mode", ["embedded", "stealth"])
def test_prompt_renders_the_selected_lens(tmp_path: Path, mode: str) -> None:
    lenses = lens_world(tmp_path, mode=mode)
    default = lenses.run("agent", "prompt", "design-review").stdout
    taste = lenses.run("agent", "prompt", "design-review", "--lens", "taste").stdout
    alignment = lenses.run("agent", "prompt", "design-review", "--lens", "alignment").stdout

    assert default == taste and "Lens: `taste`" in taste
    assert "Lens: `alignment`" in alignment
    assert "`docs/SYSTEM.md`" in alignment and f"`{FIGMA}`" in alignment and "`docs/SYSTEM.md`" not in taste
    assert lenses.captures() == []
    rejected = lenses.run("agent", "prompt", "implement", "--lens", "taste", ok=False)
    assert "--lens is available only for the design-review prompt" in rejected.stderr


def test_the_alignment_prompt_needs_alignment_documents(tmp_path: Path) -> None:
    design = DesignWorld(tmp_path)

    result = design.run("agent", "prompt", "design-review", "--lens", "alignment", ok=False)

    assert "the alignment lens needs a [design_review.alignment] table" in result.stderr


def test_a_component_with_alignment_runs_both_lenses_while_the_root_runs_taste(tmp_path: Path) -> None:
    alignment = '\n[components.web.design_review.alignment]\ndocs = ["web/SYSTEM.md"]\n'
    design = monorepo(tmp_path, CONFIG + WEB + alignment)
    (design.source / "web" / "SYSTEM.md").write_text(SYSTEM.replace("docs/SYSTEM.md", "web/SYSTEM.md"))
    web_family = family(screenshots=["wide-light/home.png"], sources=["web/SYSTEM.md#Buttons"])
    design.provider.complete_lens("taste", design_report(["wide-light"], docs=["web/DESIGN.md"]))
    design.provider.complete_lens(
        "alignment", design_report(["wide-light"], docs=["web/DESIGN.md", "web/SYSTEM.md"], families=[web_family])
    )

    web = json.loads(design.run("agent", "design-review", "--component", "web").stdout)
    assert web["component"] == "web" and web["reviews"]["alignment"]["status"] == "satisfied"
    assert "Scope: component `web` at `web`" in (design.provider.directory / "prompt-alignment").read_text()

    before = design.provider.lens_launches("alignment")
    design.provider.complete_lens("taste", design_report())
    root = json.loads(design.run("agent", "design-review").stdout)
    assert root["reviews"]["alignment"] is None and design.provider.lens_launches("alignment") == before
    rejected = design.run("agent", "prompt", "design-review", "--lens", "alignment", ok=False)
    assert "[design_review.alignment]" in rejected.stderr


def test_a_missing_lens_document_fails_before_capture(lenses: DesignWorld) -> None:
    (lenses.source / "docs" / "SYSTEM.md").unlink()

    result = lenses.run("agent", "design-review", ok=False)

    message = json.loads(result.stdout)["error"]["message"]
    assert "design_review.alignment.docs must name existing files: docs/SYSTEM.md does not exist" in message
    assert lenses.captures() == [] and lenses.launches() == 0


def table(**lenses: Any) -> dict[str, Any]:
    return {"capture": ["run"], **lenses}


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"design_review": table(taste={"docs": ["d.md"], "extra": 1})}, "design_review.taste.extra"),
        ({"design_review": table(alignment={"docs": ["d.md"], "capture": ["x"]})}, "design_review.alignment.capture"),
        ({"design_review": table(alignment={})}, "design_review.alignment.docs"),
        ({"design_review": table(alignment={"docs": []})}, "design_review.alignment.docs"),
        ({"design_review": table(alignment={"docs": ["/abs/SYSTEM.md"]})}, "design_review.alignment.docs"),
        ({"design_review": table(taste={"docs": ["../TASTE.md"]})}, "design_review.taste.docs"),
        ({"design_review": table(taste={"docs": ["taste.png"]})}, "design_review.taste.docs"),
        ({"design_review": table(taste="docs/TASTE.md")}, "design_review.taste"),
        (
            {
                "components": {
                    "web": {"path": "web", "flavor": "web-app", "design_review": table(alignment={"docs": []})}
                }
            },
            "components.web.design_review.alignment.docs",
        ),
        (
            {
                "components": {
                    "web": {
                        "path": "web",
                        "flavor": "web-app",
                        "design_review": table(taste={"docs": ["web/T.md"], "themes": ["light"]}),
                    }
                }
            },
            "components.web.design_review.taste.themes",
        ),
        (
            {
                "components": {
                    "web": {
                        "path": "web",
                        "flavor": "web-app",
                        "design_review": table(alignment={"docs": ["/abs/SYSTEM.md"]}),
                    }
                }
            },
            "components.web.design_review.alignment.docs",
        ),
        (
            {
                "components": {
                    "web": {"path": "web", "flavor": "web-app", "design_review": table(taste={"docs": ["../T.md"]})}
                }
            },
            "components.web.design_review.taste.docs",
        ),
    ],
)
def test_invalid_lens_tables_name_the_qualified_key(tmp_path: Path, data: dict[str, Any], key: str) -> None:
    (tmp_path / "web").mkdir()

    with pytest.raises(ConfigError) as error:
        config_from_data(tmp_path, data)

    assert error.value.key == key


def test_lens_documents_are_shared_once_and_absent_alignment_runs_taste_only(tmp_path: Path) -> None:
    loaded = config_from_data(
        tmp_path,
        {"design_review": table(docs=["a.md", "b.md"], taste={"docs": ["b.md", "t.md"]}, alignment={"docs": ["a.md"]})},
    )
    settings = loaded.design_review
    assert settings is not None
    assert settings.lenses == ("taste", "alignment")
    assert settings.lens_docs("taste") == ("a.md", "b.md", "t.md")
    assert settings.lens_docs("alignment") == ("a.md", "b.md")
    plain = config_from_data(tmp_path, {"design_review": table(docs=["a.md"])}).design_review
    assert plain is not None and plain.lenses == ("taste",)


def test_document_links_keep_balanced_parentheses_and_drop_surrounding_punctuation(tmp_path: Path) -> None:
    (tmp_path / "LINKS.md").write_text(
        "- [Library](https://example.com/Foo_(bar)) and <https://example.com/auto>.\n"
        "- (see https://example.com/aside) or **https://example.com/bold**, then `https://example.com/code`\n"
        "- https://example.com/wiki/Button_(component)?node-id=1-2.\n"
        '- [Export](https://example.com/files/export_) and [titled](https://example.com/titled_. "Title").\n'
        "- <https://example.com/angle_>, then _https://example.com/emphasis_ and https://example.com/bare_.\n"
    )

    assert document_links(tmp_path, ("LINKS.md", "MISSING.md")) == (
        "https://example.com/Foo_(bar)",
        "https://example.com/auto",
        "https://example.com/aside",
        "https://example.com/bold",
        "https://example.com/code",
        "https://example.com/wiki/Button_(component)?node-id=1-2",
        "https://example.com/files/export_",
        "https://example.com/titled_.",
        "https://example.com/angle_",
        "https://example.com/emphasis",
        "https://example.com/bare",
    )


def test_a_reference_url_with_balanced_parentheses_is_accepted_exactly(lenses: DesignWorld) -> None:
    url = "https://www.figma.com/design/test-library/Buttons_(v2)"
    system = lenses.source / "docs" / "SYSTEM.md"
    system.write_text(system.read_text() + f"\nThe [button library]({url}) has the variants.\n")
    lenses.provider.complete_lens("alignment", alignment_report(references=[opened(url)]))

    report = json.loads(lenses.run("agent", "design-review").stdout)

    assert report["status"] == "satisfied"
    assert report["reviews"]["alignment"]["references"] == [opened(url)]
    assert report["reviews"]["alignment"]["reviewer"]["repair"] is None
    assert f"`{url}`" in (lenses.provider.directory / "prompt-alignment").read_text()
