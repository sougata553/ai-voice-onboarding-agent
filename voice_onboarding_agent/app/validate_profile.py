
from app.profile_schema import PROFILE_FIELDS


def validate_profile(profile: dict) -> list[str]:

    errors = []

    if not isinstance(profile, dict):
        return ["Profile must be a dictionary"]

    for field, value in profile.items():

        spec = PROFILE_FIELDS.get(field)

        # Reject unknown fields
        if spec is None:
            errors.append(
                f"Unknown profile field: {field}"
            )
            continue

        # Missing or skipped information is allowed
        if value is None:
            continue

        field_type = spec["type"]
        allowed = spec.get("allowed_values")

        # Validate string fields
        if field == "address":
            errors.append("Exact addresses are excluded")
        elif field_type == "integer":
            if type(value) is not int or not spec["min"] <= value <= spec["max"]:
                errors.append(f"{field}: expected {spec['min']} to {spec['max']}")
        elif field_type == "string":

            if not isinstance(value, str):
                errors.append(
                    f"{field}: expected a string"
                )
                continue

            if not value.strip():
                errors.append(
                    f"{field}: empty string"
                )
                continue

            if allowed and value.lower() not in {opt.lower() for opt in allowed}:
                errors.append(
                    f"{field}: invalid value {value!r}"
                )

        # Validate array fields
        elif field_type == "array":

            if not isinstance(value, list):
                errors.append(
                    f"{field}: expected a list"
                )
                continue

            if not value:
                errors.append(
                    f"{field}: empty list; use None"
                )
                continue

            seen = set()

            for item in value:

                if not isinstance(item, str):
                    errors.append(
                        f"{field}: expected string items"
                    )
                    continue

                if not item.strip():
                    errors.append(
                        f"{field}: empty item"
                    )
                    continue

                if allowed and item not in allowed:
                    errors.append(
                        f"{field}: invalid item {item!r}"
                    )

                if item in seen:
                    errors.append(
                        f"{field}: duplicate item {item!r}"
                    )

                seen.add(item)

    low, high = profile.get("preferredAgeMin"), profile.get("preferredAgeMax")
    if type(low) is int and type(high) is int and low > high:
        errors.append("Preferred age minimum exceeds maximum")
    return errors
