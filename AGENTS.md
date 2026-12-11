# Repository Guidelines

## Project Structure

This workspace contains the design and delivery plan for a WeChat mini program for family meal ordering.

- `成果物/` holds the [product design](成果物/miniprogram-menu-design.md), [implementation plan](成果物/miniprogram-implementation-plan.md), and [interactive prototype](成果物/miniprogram-prototype.html), plus the [UI/UX redesign document](成果物/miniprogram-ui-ux-redesign.md), its [visual prototype](成果物/miniprogram-ui-redesign-prototype.html), and the [functional specification](成果物/miniprogram-functional-spec.md). The original 9-screen design source exported from Google Stitch is archived as the [prototype source](成果物/miniprogram-prototype-source-google-stitch.html) (see its [provenance note](成果物/miniprogram-prototype-source-google-stitch.md)). The domain registration certificate is archived as [chishenmene.online-domain-certificate.png](成果物/chishenmene.online-domain-certificate.png).
- `AI工作/` holds working notes, draft plans, and temporary files, organized into `scripts/`, `assets/`, `proto/`, `proto-wxml/`, `qa/`, `previews/`, and `archives/` (see its [README](AI工作/README.md)). Consult the [requirements log](AI工作/requirements-and-confirmation-log.md) before changing confirmed behavior.

Application source is in `code/miniprogram/` and `code/backend/`. The implementation uses a native WeChat mini program in TypeScript and a Python/FastAPI backend with MySQL 8, SQLAlchemy, Alembic, and a background worker.

## Local Development and Verification

Run `Invoke-Item -LiteralPath '成果物/miniprogram-prototype.html'` from the project root to open the prototype in the default browser. Use the interactive demo to select dishes, choose a recipient, and exercise both acceptance and rejection. Use the page gallery to review the remaining screens.

See the [README](README.md) for the application build and database-backed tests. For document changes, verify relative links and keep the design, implementation plan, and prototype consistent wherever a change affects all three.

## Style and Naming

Save Markdown and HTML as UTF-8. Keep product terminology consistent with the Chinese design documents and use descriptive, lowercase, hyphenated filenames for new deliverables. When implementation starts, use two spaces in TypeScript and four in Python. Follow `camelCase` for TypeScript variables and functions and `snake_case` for Python modules and functions.

## Implementation and Testing

Use the design’s acceptance scenarios when writing tests. Prioritize cross-family access, concurrent joins at the five-member limit, duplicate order submissions, and in-app delivery when WeChat delivery fails. Use mock WeChat adapters locally. Keep real credentials on the server and verify subscription templates and delivery on a device before release.

## Commits and Reviews

Git history is unavailable in this checkout. When version control is added, use short, action-oriented commit subjects. In pull requests, summarize the affected flow, record what you verified, link the relevant issue or design section, and include screenshots for visual changes.
