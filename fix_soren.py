#!/usr/bin/env python3
"""Fix the indentation issue in hello_claude.py"""

with open("hello_claude.py", "r") as f:
    content = f.read()

# The problem: everything after line 387 (after total_user_inputs += 1) needs to be
# indented by 4 more spaces to be inside the while True loop

lines = content.split('\n')
output = []
fix_started = False

for i, line in enumerate(lines):
    line_num = i + 1

    # Find the line "        total_user_inputs += 1"
    if line_num == 386 and 'total_user_inputs += 1' in line:
        output.append(line)
        fix_started = True
        continue

    # After that line, indent everything by 4 more spaces (except empty lines and the final if __name__)
    if fix_started and line_num < 644:  # Don't indent the if __name__ line
        if line.strip() == '':
            output.append(line)
        else:
            output.append('    ' + line)
    else:
        output.append(line)

with open("hello_claude.py", "w") as f:
    f.write('\n'.join(output))

print("Fixed indentation in hello_claude.py")
