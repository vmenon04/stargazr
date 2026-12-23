import json

# Load both JSON files
with open("dark_sky_places_full.json", "r", encoding="utf-8") as f1:
    partial_data = json.load(f1)

with open("dark_sky_zones.json", "r", encoding="utf-8") as f2:
    full_data = json.load(f2)

# Build lookup from name → partial fields
partial_lookup = {
    item["name"]: {
        "designation_type": item.get("designation_type"),
        "description": item.get("description"),
    }
    for item in partial_data
}

# Track matches and mismatches
matched_names = set()
unmatched_names = []

for item in full_data:
    name = item.get("name")
    if name in partial_lookup:
        patch = partial_lookup[name]
        if patch.get("designation_type"):
            item["designation_type"] = patch["designation_type"]
        if patch.get("description"):
            item["description"] = patch["description"]
        matched_names.add(name)
    else:
        unmatched_names.append(name)

# Check for partial entries not in the full data
unused_partial_names = [name for name in partial_lookup if name not in matched_names]

# Save merged result
with open("merged.json", "w", encoding="utf-8") as f_out:
    json.dump(full_data, f_out, ensure_ascii=False, indent=2)

# Log report
print("✅ Merge completed and saved to merged.json")
print("🔍 Summary:")
print(f"  ✔️ Matched and updated: {len(matched_names)}")
print(f"  ⚠️ Full data entries with no match in partial data: {len(unmatched_names)}")
print(f"  ⚠️ Partial entries not matched in full data: {len(unused_partial_names)}")

# Optionally write mismatches to files
with open("missing_in_partial.txt", "w", encoding="utf-8") as f:
    for name in unmatched_names:
        f.write(name + "\n")

with open("missing_in_full.txt", "w", encoding="utf-8") as f:
    for name in unused_partial_names:
        f.write(name + "\n")

print("📄 Logged mismatches to missing_in_partial.txt and missing_in_full.txt")
