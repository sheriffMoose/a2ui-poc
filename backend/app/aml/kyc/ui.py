"""The KYC panel (surface `kyc-<case>`), built deterministically with the v1.0 basic catalog."""

from a2ui.builder.v1_0 import (
    Action,
    ActionEvent,
    Button,
    Card,
    Column,
    DataBinding,
    FormatString,
    Text,
)
from a2ui.core.basic_catalog.v1_0 import BasicCatalog
from a2ui.core.schema.v1_0 import CreateSurface, CreateSurfaceMessage

from app.common.a2ui import update


def surface_id(case_id: str) -> str:
    return f"kyc-{case_id}"


def refresh(flagged_at: str | None) -> dict:
    label = f"KYC refresh flagged ({flagged_at})" if flagged_at else "No KYC refresh flag"
    return {"flagged": flagged_at is not None, "label": label}


def activity(r: dict) -> dict:
    label = (
        f"Expected USD {r['expected_monthly']:,.0f}/month; actual USD"
        f" {r['actual_monthly_avg']:,.0f}/month ({r['ratio']:.1f}x expected)"
    )
    if r["flag"]:
        label += " **above profile**"
    return {
        "expectedMonthly": r["expected_monthly"],
        "actualMonthlyAvg": r["actual_monthly_avg"],
        "ratio": r["ratio"],
        "flag": r["flag"],
        "label": label,
    }


def flagged_update(case_id: str, flagged_at: str) -> dict:
    return update(surface_id(case_id), "/refresh", refresh(flagged_at))


def panel(case_id: str, p: dict, r: dict, flagged_at: str | None) -> dict:
    root = Card(
        id="root",
        child=Column(
            children=[
                Text(text="## KYC profile"),
                Text(
                    text=FormatString(
                        value="**${/profile/name}**, born ${/profile/dob}, ${/profile/nationality}"
                    )
                ),
                Text(text=DataBinding(path="/profile/address"), variant="caption"),
                Text(text=FormatString(value="Occupation: ${/profile/occupation}")),
                Text(
                    text=FormatString(value="Risk rating: ${/profile/riskRating}"),
                    extensions={"badge": True},
                ),
                Text(text=FormatString(value="KYC refresh date: ${/profile/kycRefreshDate}")),
                Text(text=DataBinding(path="/activity/label")),
                Text(text=DataBinding(path="/refresh/label"), variant="caption"),
                Button(
                    id="flag_btn",
                    child=Text(text="Flag KYC refresh needed"),
                    variant="primary",
                    action=Action(
                        event=ActionEvent(name="flag_kyc_refresh", context={"caseId": case_id})
                    ),
                ),
            ]
        ),
    )
    message = CreateSurfaceMessage(
        create_surface=CreateSurface(
            surface_id=surface_id(case_id),
            catalog_id=BasicCatalog().catalog_id,
            components=root.flatten(),
            data_model={
                "profile": {
                    "name": p["name"],
                    "dob": p["dob"],
                    "nationality": p["nationality"],
                    "address": p["address"],
                    "occupation": p["occupation"],
                    "riskRating": p["risk_rating"],
                    "kycRefreshDate": p["kyc_refresh_date"],
                },
                "activity": activity(r),
                "refresh": refresh(flagged_at),
            },
        )
    )
    return message.model_dump(mode="json", by_alias=True, exclude_none=True)
