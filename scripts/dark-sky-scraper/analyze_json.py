# Read in dark_sky_places_full.json
import json
import re
from collections import Counter

def load_places(file_path):
    """Load places from a JSON file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ Error loading places: {e}")
        return []  

def analyze_designation_types(json_file_path):
    """
    Analyze the JSON file to find all unique designation_type values
    """
    # Read the JSON file
    with open(json_file_path, 'r', encoding='utf-8') as file:
        data = json.load(file)
    
    # Extract all designation_type values
    designation_types = []
    for location in data:
        designation_type = location.get('designation_type')
        if designation_type is not None:
            designation_types.append(designation_type)
    
    # Get unique values and their counts
    unique_types = set(designation_types)
    type_counts = Counter(designation_types)
    
    # Print results
    print(f"Total locations: {len(data)}")
    print(f"Locations with designation_type: {len(designation_types)}")
    print(f"Locations with null designation_type: {len(data) - len(designation_types)}")
    print(f"\nNumber of unique designation types: {len(unique_types)}")
    
    print("\nUnique designation types:")
    print("-" * 50)
    for designation_type in sorted(unique_types):
        print(f"- {designation_type}")
    
    print(f"\nDesignation types with counts:")
    print("-" * 50)
    for designation_type, count in type_counts.most_common():
        print(f"{designation_type}: {count}")
    
    return unique_types, type_counts

if __name__ == "__main__":
    json_file_path = "merged.json"
    unique_types, counts = analyze_designation_types(json_file_path)

