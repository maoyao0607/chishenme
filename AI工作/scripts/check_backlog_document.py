import re
from pathlib import Path

source, = Path.cwd().glob('*/development-tasks/code-fixes-and-optimizations.md')
text = source.read_text(encoding='utf-8')
counts = [sum(line.startswith('| **') for line in text.splitlines()), sum(line.startswith(('| High |', '| Medium |')) for line in text.splitlines())]
assert counts[0] == 7
headings = re.split(r'^## ', text, flags=re.MULTILINE)
assert len(headings) == 3
assert len([line for line in headings[1].splitlines() if line.startswith('| ') and '**' in line]) == 12
links = re.findall(r'\[[^\]]+\]\(([^)]+)\)', text)
for link in links:
    target, _, fragment = link.partition('#')
    path = (source.parent / target).resolve(strict=True)
    linked_text = path.read_text(encoding='utf-8')
    if fragment.startswith('L'):
        assert 1 <= int(fragment[1:]) <= len(linked_text.splitlines()), link
    else:
        headings = re.findall(r'^#{1,6} (.+)$', linked_text, flags=re.MULTILINE)
        slugs = [re.sub(r'[^\w\- ]', '', h.lower()).replace(' ', '-') for h in headings]
        assert fragment in slugs, link
print(f'12 repairs, 7 optimizations, {len(links)} verified source links')
