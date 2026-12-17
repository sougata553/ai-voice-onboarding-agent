
import copy
import json
import os

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.profile_schema import empty_profile
from app.validate_profile import validate_profile


FIELD_LABELS = {
    "age": "Self-reported age",
    "heightCm": "Height in centimetres",
    "gender": "Gender",
    "interestedIn": "Interested in dating",
    "preferredAgeMin": "Minimum partner age",
    "preferredAgeMax": "Maximum partner age",
    "relationshipHistory": "Relationship history",
    "partnerQualities": "Partner qualities",
    "relationshipValues": "Relationship values",
    "partnerLifestylePreferences": "Preferred partner lifestyle",
    "religiousBeliefs": "Religion or spirituality",
    "interfaithPreference": "Interfaith dating",
    "dealBreakers": "Boundaries and deal-breakers",
    "name": "First name",
    "surname": "Surname",
    "location": "Location",
    "address": "Address",
    "profession": "Profession",
    "education": "Education",
    "university": "University",
    "hobbies": "Hobbies",
    "lookingFor": "Relationship preference",
    "drinking": "Drinking habits",
    "smoking": "Smoking habits",
    "workout": "Workout habits",
    "personalityType": "Personality",
    "introduction": "Introduction",
}


class ProfileManager:

    def __init__(self):

        self.draft = empty_profile()

        self.session_id = uuid4().hex

        self.pending_confirmation = False

        self.finalized = False

        self.output_path = None

    def set_draft(self, draft: dict):

        if self.finalized:
            raise ValueError(
                "Profile is already finalized"
            )

        errors = validate_profile(
            draft["profile"]
        )

        if errors:
            raise ValueError(
                "; ".join(errors)
            )

        self.draft = copy.deepcopy(draft)

        self.draft["status"] = "draft"

        self.pending_confirmation = True

    def invalidate_review(self):

        self.pending_confirmation = False

    def build_summary(self) -> str:

        parts = [
            "Here is the profile I have collected."
        ]

        for field, value in self.draft["profile"].items():

            if value is None:
                continue

            label = FIELD_LABELS.get(
                field, field
            )

            if isinstance(value, list):
                value = ", ".join(value)

            parts.append(
                f"{label}: {value}."
            )

        skipped = self.draft.get(
            "skipped_fields", []
        )

        if skipped:

            labels = [
                FIELD_LABELS.get(f, f)
                for f in skipped
            ]

            parts.append(
                "You chose to skip "
                + ", ".join(labels)
                + "."
            )

        review = self.draft.get(
            "needs_review", []
        )

        if review:

            labels = [
                FIELD_LABELS.get(f, f)
                for f in review
            ]

            parts.append(
                "These details remain unclear: "
                + ", ".join(labels)
                + ". They will be left blank."
            )

        parts.append(
            "All other unanswered information "
            "will remain blank."
        )

        parts.append(
            "If anything is incorrect, "
            "please tell me the correction "
            "and request another review."
        )

        parts.append(
            "If everything is correct, "
            "say Confirm my profile. "
            "This will save a local JSON file "
            "including supporting quotations "
            "from your answers."
        )

        return " ".join(parts)

    def confirm_and_export(
        self,
        output_dir: str = "outputs",
    ) -> Path:

        if self.finalized:
            raise ValueError(
                "Profile already finalized"
            )

        if not self.pending_confirmation:
            raise ValueError(
                "Profile must be reviewed first"
            )

        errors = validate_profile(
            self.draft["profile"]
        )

        if errors:
            raise ValueError(
                "; ".join(errors)
            )

        if self.draft["profile"].get("age") is not None and not self.draft["evidence"].get("age"):
            raise ValueError("Age evidence required")

        final_data = copy.deepcopy(
            self.draft
        )

        final_data["status"] = "finalized"

        final_data["session_id"] = (
            self.session_id
        )

        final_data["confirmed_at"] = (
            datetime.now(
                timezone.utc
            ).isoformat()
        )

        directory = Path(output_dir)

        directory.mkdir(
            parents=True,
            exist_ok=True
        )

        path = directory / (
            f"profile_{self.session_id}.json"
        )

        temp_path = path.with_suffix(".tmp")

        try:

            with temp_path.open(
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(
                    final_data,
                    file,
                    indent=2,
                    ensure_ascii=False,
                )

            os.replace(temp_path, path)

        finally:

            temp_path.unlink(
                missing_ok=True
            )

        self.draft = final_data

        self.pending_confirmation = False

        self.finalized = True

        self.output_path = path

        return path
