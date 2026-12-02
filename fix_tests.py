#!/usr/bin/env python3
"""
Script to fix import tests by adding monkeypatch and ROOT patching
"""
import re
from pathlib import Path

test_file = Path("tests/test_import_comprehensive_fixed.py")
content = test_file.read_text()

# Pattern to match test function definitions for import_public_dataset tests
test_pattern = r'(def test_import_public_dataset_\w+)\(tmp_path: Path\) -> None:'

# Find all test functions
functions = []
for match in re.finditer(test_pattern, content):
    func_name = match.group(1)
    functions.append(func_name)

print(f"Found {len(functions)} test functions to fix")

# We'll need to add monkeypatch parameter to each function
# and add ROOT patching at the start of each function

# First, let's see what the current content looks like
lines = content.split('\n')
output_lines = []
i = 0

while i < len(lines):
    line = lines[i]
    
    # Check if this is a test function definition for import_public_dataset
    for func_name in functions:
        if line.strip().startswith(f"{func_name}(tmp_path: Path) -> None:"):
            # Add monkeypatch parameter
            line = line.replace("(tmp_path: Path) -> None:", "(tmp_path: Path, monkeypatch) -> None:")
            output_lines.append(line)
            i += 1
            
            # Find the function body (next line should be docstring)
            if i < len(lines) and lines[i].strip().startswith('"""'):
                output_lines.append(lines[i])
                i += 1
                
                # Find the first non-docstring, non-empty line
                while i < len(lines) and (lines[i].strip().startswith('"""') or lines[i].strip() == ''):
                    output_lines.append(lines[i])
                    i += 1
                
                # Now insert monkeypatch.setattr after any initial comments/blank lines
                # but before any actual test code
                # Look for first non-comment, non-import, non-assignment line
                while i < len(lines) and lines[i].startswith('    #'):
                    output_lines.append(lines[i])
                    i += 1
                
                # Insert monkeypatch.setattr
                indent = ' ' * 4
                output_lines.append(f'{indent}# Patch ROOT to point to temp directory for testing')
                output_lines.append(f'{indent}monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)')
                output_lines.append('')
                
                # Continue with rest of function
                # We need to find all lines until next function or end of file
                # This is complex - let's do it differently
                
                # Actually, let me rewrite this more simply
                print(f"Need to handle function: {func_name}")
                # For now, just continue with current approach
                break
            break
    
    # If we didn't match, add the line as-is
    if line not in output_lines or (output_lines and output_lines[-1] != line):
        output_lines.append(line)
    i += 1

# Write back fixed version
test_file.write_text('\n'.join(output_lines))
print(f"Updated {test_file}")