import json
import os
import pathlib
import secrets
import string

PRODUCTS = ("mj", "nova", "eleven")
COUNT_PER_PRODUCT = 100
ALPHABET = string.ascii_uppercase + string.digits


def rand_code(length: int) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def main():
    access_keys = {}
    key_list = []

    for prod in PRODUCTS:
        prefix = prod.upper()
        for idx in range(1, COUNT_PER_PRODUCT + 1):
            key_name = f"{prefix}-ELITE-ALI-{idx:03d}-{rand_code(10)}"
            access_keys[key_name] = {
                "blocked": False,
                "isused": False,
                "permanent": False,
                "tier": "elite",
                "product": prod,
            }
            key_list.append({"product": prod, "key": key_name})

    output_data = {
        "access_keys": access_keys,
        "generated_summary": key_list,
    }

    for candidate in (
        pathlib.Path(os.environ.get("USERPROFILE", "")) / "OneDrive" / "Desktop",
        pathlib.Path(os.environ.get("USERPROFILE", "")) / "Desktop",
    ):
        if candidate.exists():
            desktop_file = candidate / "access_keys_firebase.json"
            desktop_file.write_text(json.dumps(output_data, indent=2), encoding="utf-8")
            print(f"Saved Desktop JSON: {desktop_file}")
            break

    local_file = pathlib.Path("E:/ai/sources/access_keys_firebase.json")
    local_file.write_text(json.dumps(output_data, indent=2), encoding="utf-8")
    print(f"Saved Project JSON: {local_file}")
    print(f"Total keys created: {len(key_list)} ({COUNT_PER_PRODUCT} each for mj, nova, eleven)")


if __name__ == "__main__":
    main()
