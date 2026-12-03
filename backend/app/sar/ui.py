"""Builds the A2UI v1.0 SAR-review surface deterministically (the LLM never picks components)."""

import difflib
import re

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Button,
    Card,
    CheckRule,
    Column,
    DataBinding,
    DynamicChildList,
    FormatString,
    Icon,
    List,
    Modal,
    Row,
    Text,
)
from a2ui.builder.v1_0.catalogs.basic import (
    ChoicePicker,
    ChoicePickerOption,
    Not,
    Numeric,
    Or,
    Regex,
    Required,
    TextField,
)
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

from app.sar.store import REJECT_REASONS, SECTION_KEYS

CATALOG_ID = "https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json"
TOTAL_SECTIONS = len(SECTION_KEYS)


def surface_id(case_id: str) -> str:
    return f"sar-{case_id}"


def progress(sections: list[dict]) -> dict:
    approved = sum(1 for s in sections if s.get("status") == "approved")
    return {
        "approved": approved,
        "total": TOTAL_SECTIONS,
    }


def update(case_id: str, path: str, value) -> dict:
    return {
        "version": "1.0",
        "updateDataModel": {"surfaceId": surface_id(case_id), "path": path, "value": value},
    }


def section_updates(
    case_id: str, index: int, section: dict, progress: dict, audit_row: dict, audit_index: int
) -> list[dict]:
    return [
        update(case_id, f"/sections/{index}", section),
        update(case_id, "/progress", progress),
        update(case_id, f"/audit/{audit_index}", audit_item(audit_row)),
    ]


SECTION_DESCRIPTIONS = {
    "who": "Subjects, accounts and relationships involved",
    "what": "The suspicious activity and amounts",
    "when": "Dates and the timeline of activity",
    "where": "Branches, locations and channels used",
    "why": "Why the activity is suspicious",
    "how": "How the activity was carried out",
    "summary": "Overall conclusion for the SAR",
}


def status_fields(section: dict) -> dict:
    """Display fields of a section item: `statusIcon`, `actionable` (draft: Approve, Approve with
    changes and Reject show; approved or rejected: only Regenerate), its `description` and
    `hasCitations` (the Evidence block shows only then)."""
    return {
        "statusIcon": status_icon(section),
        "actionable": section.get("status") == "draft",
        "description": SECTION_DESCRIPTIONS.get(section.get("key"), ""),
        "hasCitations": bool(section.get("citations")),
    }


def normalise_section(stored: dict) -> dict:
    """The single place a stored section becomes the current shape: input fields get defaults and
    the validation label and status/display fields are recomputed from the core fields."""
    s = {"instruction": "", "rejectReason": [], "rejectNotes": "", "selectedEvidence": None,
         "citations": [], "claims": []} | stored  # fmt: skip
    s.setdefault("draftText", s.get("text", ""))
    s.setdefault("edited", s["draftText"] != s.get("text"))
    s["unsupportedCount"] = bad = sum(not c["supported"] for c in s["claims"])
    s["validationLabel"] = "Verified" if bad == 0 else f"{bad} unsupported claim{'s' * (bad > 1)}"
    return s | status_fields(s)


def assembled(markdown: str = "") -> dict:
    """/assembled: the full SAR markdown (exports), its `body` without the `# title` line (the
    surface shows it under its own title row), and the header button's label and icon:
    Generate before a (current) narrative exists, Regenerate after."""
    return {
        "markdown": markdown,
        "body": markdown.split("\n\n", 1)[-1] if markdown else "",
        "buttonLabel": f"{'Regenerate' if markdown else 'Generate'} SAR narrative",
        "buttonIcon": "refresh" if markdown else "star",
    }


def status_icon(section: dict) -> str:
    """The section's status as a basic-catalog Icon name (the frontend picks symbol and colour)."""
    if section.get("status") == "approved":
        return "check"
    if section.get("status") == "rejected":
        return "close"
    return "error" if section.get("unsupportedCount") else "info"


MAX_DIFF_CHARS = 8_000  # word diffs beyond this fall back to the unified diff text


def word_diff(before: str, after: str) -> list[dict] | None:
    """Word-level diff segments `{op, text}` (op equal/insert/delete, plus a boolean per op for
    the surface's showIf), or None when the texts are too long to show word by word."""
    if len(before) + len(after) > MAX_DIFF_CHARS:
        return None
    a, b = (re.findall(r"\s+|\S+", t) for t in (before, after))
    segments: list[dict] = []

    def add(op: str, tokens: list[str]):
        if not tokens:
            return
        if segments and segments[-1]["op"] == op:
            segments[-1]["text"] += "".join(tokens)
        else:
            segments.append({"op": op, "text": "".join(tokens)})

    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            add("equal", a[i1:i2])
        else:
            add("delete", a[i1:i2])
            add("insert", b[j1:j2])
    return [s | {op: s["op"] == op for op in ("equal", "insert", "delete")} for s in segments]


def label_of(value: str | None) -> str:
    """`rejected_payload` -> `Rejected payload`: underscores to spaces, first letter upper."""
    text = (value or "").replace("_", " ")
    return text[:1].upper() + text[1:]


def audit_item(row: dict) -> dict:
    """An audit row plus display fields (stored values and exports stay as they are):
    - `time` (HH:MM:SS of the UTC ts); `actionLabel`, `sectionLabel` and `label`
      (`Approve · Why`, or just the action without a section);
    - `hasDiff`, and for text changes the word diff: `diffSegments`, `beforeSegments` /
      `afterSegments` (side by side); `hasSegments` / `unifiedOnly` pick the Diff view."""
    has_diff = bool(row.get("diff"))
    segments = None
    if has_diff and isinstance(row.get("before"), str) and isinstance(row.get("after"), str):
        segments = word_diff(row["before"], row["after"])
    segments = segments or []
    action, section = label_of(row.get("action")), label_of(row.get("section"))
    return row | {
        "time": row["ts"][11:19],
        "actionLabel": action,
        "sectionLabel": section,
        "label": f"{action} · {section}" if section else action,
        "hasDiff": has_diff,
        "hasSegments": bool(segments),
        "unifiedOnly": has_diff and not segments,
        "diffSegments": segments,
        "beforeSegments": [s for s in segments if s["op"] != "insert"],
        "afterSegments": [s for s in segments if s["op"] != "delete"],
    }


def diff_list(path: str) -> List:
    """Segments at `path` as one inline run of plain-text spans, styled by op (`diff` hint)."""
    return List(
        extensions={"inline": True},
        children=DynamicChildList(
            path=path,
            template=Row(
                extensions={"inline": True},
                children=[
                    Text(text=DataBinding(path="text"), extensions={"diff": op, "showIf": op})
                    for op in ("equal", "delete", "insert")
                ],
            ),
        ),
    )


def label(icon: str, text) -> Row:
    """Icon + text, as a button's or modal trigger's child."""
    return Row(align="center", children=[Icon(name=icon), Text(text=text)])


# Opens or closes a modal only: a local, side-effect-free call, so nothing reaches the server.
LOCAL_ONLY = Action(function_call=FormatString(value=""))


def input_modal(
    case_id: str,
    name: str,
    icon: str,
    trigger: str,
    fields: list,
    save: str,
    checks=None,
    **context,
) -> Modal:
    """A trigger button opening `fields` with Save (sends `name`) and Cancel (restores them)."""
    ctx = {"caseId": case_id, "sectionKey": DataBinding(path="key")} | context
    path = fields[0].value.path
    # Save stays disabled while the first field is empty (unless `checks` says otherwise).
    checks = checks or [
        CheckRule(condition=Required(value=DataBinding(path=path)), message="Required.")
    ]
    return Modal(
        trigger=label(icon, trigger),
        content=Column(
            children=[
                Text(text=FormatString(value=f"### {trigger} ${{title}}")),
                *fields,
                Row(
                    justify="end",
                    children=[
                        Button(
                            id=f"{name}_cancel",
                            child=Text(text="Cancel"),
                            variant="borderless",
                            action=LOCAL_ONLY,
                            extensions={"modalAction": "cancel"},
                        ),
                        Button(
                            id=f"{name}_btn",
                            child=Text(text=save),
                            variant="primary",
                            checks=checks,
                            action=Action(event=ActionEvent(name=name, context=ctx)),
                            extensions={"modalAction": "save"},
                        ),
                    ],
                ),
            ]
        ),
    )


def create_surface(
    case: dict, summary: dict, sections: list[dict], audit: list[dict], assembled_md: str = ""
) -> dict:
    case_id = case["case_id"]
    case_data = {
        "subject": case["subjects"][0]["name"],
        "typology": case["typology"],
        "alertIds": [a["alert_id"] for a in case["alerts"]],
        "totalSuspicious": summary["total_suspicious"],
        "dateRange": f"{summary['date_from']} to {summary['date_to']}",
    }
    generate = Button(
        id="assemble_btn",
        # Generate, or Regenerate once a current narrative exists: the same assemble action.
        child=Row(
            align="center",
            children=[
                Icon(name=DataBinding(path="/assembled/buttonIcon")),
                Text(text=DataBinding(path="/assembled/buttonLabel")),
            ],
        ),
        variant="primary",
        # Enabled only when every section is approved; the server re-checks.
        checks=[
            CheckRule(
                condition=Numeric(value=DataBinding(path="/progress/approved"), min=TOTAL_SECTIONS),
                message=f"Approve all {TOTAL_SECTIONS} sections first.",
            )
        ],
        extensions={"quietChecks": True},  # its reason shows as a tooltip, not under it
        action=Action(event=ActionEvent(name="assemble", context={"caseId": case_id})),
    )
    # Sticks under the top bar; past its full height it shows only the condensed line.
    header = Card(
        id="header",
        extensions={"layout": "stickyHeader"},
        child=Column(
            children=[
                Row(
                    align="center",
                    children=[
                        Column(
                            weight=1,
                            children=[
                                Text(
                                    id="header_condensed",
                                    text=FormatString(
                                        value=f"**{case_id}** · ${{/case/subject}} · ${{/case/typology}}"
                                    ),
                                    extensions={"stickyPart": "condensed"},
                                ),
                                Column(
                                    extensions={"stickyPart": "full"},
                                    children=[
                                        Text(text=f"# {case_data['subject']}"),
                                        Row(
                                            children=[
                                                Text(text=f"{case_id} · Typology: **{case_data['typology']}**",
                                                     variant="caption"),
                                                Text(text=f"Alerts: {', '.join(case_data['alertIds'])}",
                                                     variant="caption"),
                                                Text(text="Total suspicious: USD "
                                                     f"{case_data['totalSuspicious']:,.2f}", variant="caption"),
                                                Text(text=f"Period: {case_data['dateRange']}",
                                                     variant="caption"),
                                            ]
                                        ),
                                    ],
                                ),
                            ],
                        ),
                        Text(
                            id="progress_badge",
                            text=FormatString(value=f"Approved ${{/progress/approved}}/{TOTAL_SECTIONS}"),
                            extensions={"badge": True},
                        ),
                        generate,
                    ],
                ),
                # The generated narrative, full width under the case details and only once
                # assembled (never in the condensed strip); the sparkle (enum `star`, shown as
                # auto_awesome) marks it as AI-written.
                # Capped height with its own scroll, so the sections stay in view below it.
                Column(
                    extensions={
                        "showIf": "/assembled/markdown",
                        "stickyPart": "full",
                        "scroll": "capped",
                    },
                    children=[
                        # Title left, the AI marker at the right end (gradient, `tone: ai`).
                        Row(align="center", justify="spaceBetween", children=[
                            Text(text=f"## SAR narrative – {case_id}"),
                            Icon(name="star", extensions={"tone": "ai"}),
                        ]),
                        Text(id="assembled_text", text=DataBinding(path="/assembled/body")),
                    ],
                ),
            ]
        ),
    )  # fmt: skip
    # Templates: paths without a leading "/" resolve against the current /sections or /audit item.
    chip = Button(
        id="evidence_chip",
        child=label("payment", DataBinding(path="id")),
        variant="borderless",
        extensions={"chip": True},
        action=Action(
            event=ActionEvent(
                name="show_evidence",
                context={
                    "caseId": case_id,
                    "sectionKey": DataBinding(path="section"),
                    "evidenceId": DataBinding(path="id"),
                },
            )
        ),
    )
    section_ctx = {"caseId": case_id, "sectionKey": DataBinding(path="key")}
    approve = Button(
        id="approve_btn",
        child=label("check", "Approve"),
        variant="primary",
        # Only for unchanged, fully supported text; the server re-checks both.
        checks=[
            CheckRule(
                condition=Numeric(value=DataBinding(path="unsupportedCount"), max=0),
                message="Fix the unsupported claims before approving.",
            ),
            CheckRule(
                condition=Not(value=DataBinding(path="edited")),
                message="The text has changes: use Approve with changes.",
            ),
        ],
        action=Action(
            event=ActionEvent(
                name="approve",
                # The server refuses an approve over unsaved edits.
                context=section_ctx | {"draftText": DataBinding(path="draftText")},
            )
        ),
    )
    approve_changes = Button(
        id="approve_with_changes_btn",
        child=label("edit", "Approve with changes"),
        # Only once the text differs from the saved text (`edited`, set by the editor).
        checks=[CheckRule(condition=DataBinding(path="edited"), message="No changes yet.")],
        extensions={"quietChecks": True},
        action=Action(
            event=ActionEvent(
                name="approve_with_changes",
                context=section_ctx | {"text": DataBinding(path="draftText")},
            )
        ),
    )
    reasons = [ChoicePickerOption(label=v, value=k) for k, v in REJECT_REASONS.items()]
    reject = input_modal(
        case_id,
        "reject",
        "close",
        "Reject",
        [
            ChoicePicker(
                id="reject_reason",
                label="Reason",
                options=reasons,
                value=DataBinding(path="rejectReason"),
                variant="mutuallyExclusive",
            ),
            TextField(
                id="reject_notes",
                label="Notes",
                value=DataBinding(path="rejectNotes"),
                variant="longText",
                extensions={"richText": True},  # Markdown: bold, italic, lists
            ),
        ],
        "Reject section",
        checks=[
            CheckRule(
                condition=Required(value=DataBinding(path="rejectReason")), message="Pick a reason."
            ),
            CheckRule(
                condition=Or(
                    values=[
                        Not(
                            value=Regex(
                                value=FormatString(value="${rejectReason/0}"), pattern="^other$"
                            )
                        ),
                        Required(value=DataBinding(path="rejectNotes")),
                    ]
                ),
                message="Notes are required for Other.",
            ),
        ],
        reasonCode=DataBinding(path="rejectReason/0"),
        notes=DataBinding(path="rejectNotes"),
    )
    regenerate = input_modal(
        case_id,
        "regenerate",
        "refresh",
        "Regenerate",
        [
            TextField(
                id="instruction_field",
                label="Instructions",
                value=DataBinding(path="instruction"),
                variant="longText",
            )
        ],
        "Regenerate section",
        instruction=DataBinding(path="instruction"),
    )
    section_card = Column(
        id="section_card",
        children=[
                # Always visible; a click toggles the body. Closes itself once approved or
                # rejected, opens again when regenerated.
                # `accordionHeader: "title"`: the trigger's accessible name is the title only.
                Row(
                    align="center",
                    extensions={"accordionHeader": "title"},
                    children=[
                        Column(weight=1, children=[
                            Text(text=FormatString(value="**${title}**")),
                            Text(text=DataBinding(path="description"), variant="caption"),
                        ]),
                        Text(text=DataBinding(path="validationLabel"), variant="caption",
                             extensions={"badge": True}),
                        Text(text=DataBinding(path="status"), variant="caption",
                             extensions={"badge": True, "collapseWhen": "approved|rejected"}),
                    ],
                ),
                Column(
                    extensions={"accordionBody": True},
                    children=[
                        # "Narrative" with the actions on the same line (right, small; they wrap
                        # under the label when narrow). Approved or rejected (not `actionable`):
                        # only Regenerate shows.
                        Row(align="start", justify="spaceBetween", children=[
                            Text(text="#### Narrative"),
                            Row(align="start", children=[
                                Row(align="start", extensions={"showIf": "actionable"},
                                    children=[approve, approve_changes, reject]),
                                regenerate,
                            ]),
                        ]),
                        # Always editable; typing sets `edited` (draftText != text) on the client.
                        # Its label is for assistive tech only (the sub-header above shows it).
                        TextField(id="narrative_field", label="Narrative",
                                  value=DataBinding(path="draftText"), variant="longText",
                                  extensions={"editedFlag": "edited", "savedPath": "text",
                                              "hideLabel": True}),
                        # A chip click opens the modal and sends show_evidence.
                        Column(
                            extensions={"showIf": "hasCitations"},
                            children=[
                                Text(text="#### Evidence"),
                                Modal(
                                    trigger=Row(children=DynamicChildList(path="citations",
                                                                          template=chip)),
                                    content=Text(text=DataBinding(path="selectedEvidence/details")),
                                ),
                            ],
                        ),
                    ],
                ),
        ],
    )  # fmt: skip
    audit_row = Row(
        id="audit_row",
        align="start",
        children=[
            Text(text=DataBinding(path="time"), variant="caption"),
            Column(
                weight=1,
                children=[
                    Text(text=DataBinding(path="label")),
                    # Rejections and blocks carry the reason here.
                    Text(
                        text=DataBinding(path="note"),
                        variant="caption",
                        extensions={"hideWhenEmpty": True},
                    ),
                ],
            ),
            # `diffViews`: the Modal shows one `diffView` Column at a time and a header toggle
            # between them (suggested edits first); a fixed-height dialog, only its body scrolls.
            Modal(
                extensions={"diffViews": True},
                trigger=Button(
                    id="diff_btn",
                    child=label("visibility", "Diff"),
                    variant="borderless",
                    checks=[CheckRule(condition=DataBinding(path="hasDiff"), message="No diff.")],
                    action=LOCAL_ONLY,
                    extensions={"hideWhenDisabled": True},
                ),
                content=Column(
                    children=[
                        Text(text=FormatString(value="### Diff – ${sectionLabel}")),
                        Column(
                            extensions={"showIf": "hasSegments"},
                            children=[
                                Column(
                                    extensions={"diffView": "suggested"},
                                    children=[diff_list("diffSegments")],
                                ),
                                Column(
                                    extensions={"diffView": "sideBySide"},
                                    children=[
                                        Row(
                                            align="start",
                                            children=[
                                                Column(
                                                    weight=1, children=[diff_list("beforeSegments")]
                                                ),
                                                Column(
                                                    weight=1, children=[diff_list("afterSegments")]
                                                ),
                                            ],
                                        )
                                    ],
                                ),
                            ],
                        ),
                        # Too long for a word diff: the unified diff as before.
                        Column(
                            extensions={"showIf": "unifiedOnly"},
                            children=[Text(text=FormatString(value="```diff\n${diff}\n```"))],
                        ),
                    ]
                ),
            ),
        ],
    )
    audit_card = Card(
        id="audit_panel",
        child=Column(
            children=[
                Text(text="## Audit log"),
                # Only the rows scroll, inside the card, pinned to the newest row.
                List(
                    children=DynamicChildList(path="/audit", template=audit_row),
                    extensions={"scroll": "end"},
                ),
            ]
        ),
    )
    # Hidden until assembled: the Text renders as its own card (R5).
    root = Row(
        id="root",
        align="start",
        children=[
            Column(
                id="main",
                weight=3,
                children=[
                    header,
                    # One HeroUI Accordion; each section is an item (header row / body column).
                    List(
                        children=DynamicChildList(path="/sections", template=section_card),
                        extensions={"accordion": True},
                    ),
                ],
            ),
            Column(
                id="rail",
                weight=1,
                extensions={"layout": "rail"},
                children=[audit_card],
            ),
        ],
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case_id),
            catalog_id=CATALOG_ID,
            components=root.flatten(),
            data_model={
                "case": case_data,
                "progress": progress(sections),
                "sections": [s | status_fields(s) for s in sections],
                "audit": [audit_item(r) for r in audit],
                "assembled": assembled(assembled_md),
            },
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
