#!/usr/bin/env python3
"""Helper script to properly indent the main loop in hello_claude.py"""

with open("hello_claude.py", "r") as f:
    lines = f.readlines()

# Find where the main() function starts and where to start indenting
in_main_function = False
output_lines = []
main_body_started = False

for i, line in enumerate(lines):
    if "def main():" in line:
        in_main_function = True
        output_lines.append(line)
        continue

    if in_main_function and not main_body_started:
        # We're in the function header/docstring
        output_lines.append(line)
        if "while True:" in line:
            main_body_started = True
        continue

    if main_body_started:
        # Indent all remaining lines by 4 spaces (they're already indented by 4, need to add 4 more)
        if line.strip():  # Don't add spaces to empty lines
            output_lines.append("    " + line)
        else:
            output_lines.append(line)
    else:
        output_lines.append(line)

# Add the if __name__ == "__main__" guard at the end
output_lines.append("\nif __name__ == \"__main__\":\n")
output_lines.append("    main()\n")

with open("hello_claude_fixed.py", "w") as f:
    f.writelines(output_lines)

print("Fixed file written to hello_claude_fixed.py")
