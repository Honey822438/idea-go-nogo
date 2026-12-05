"""Assemble docs/report/REPORT.md from the section files and render REPORT.pdf.

Order follows docs/spec/01-requirements.md §6. Screenshots (captions from screenshots/README*.md) come
after the report pages, one per page.

Usage: python docs/report/build_report.py   (needs pandoc and google-chrome; renders the mermaid figure
with mermaid.js from a CDN while printing)
"""
import re
import subprocess
import sys
from pathlib import Path

R = Path(__file__).parent


def section(path: str, title: str, drop: tuple[str, ...] = ()) -> str:
    text = (R / path).read_text() if not path.startswith("/") else Path(path).read_text()
    text = re.sub(r"^# .*\n", "", text, count=1)                 # the file's own title
    for d in drop:                                                # sub-sections handled elsewhere
        text = re.sub(rf"^## {re.escape(d)}\n.*?(?=^## |\Z)", "", text, flags=re.M | re.S)
    text = re.sub(r"^(#+) ", lambda m: "#" + m.group(1) + " ", text, flags=re.M)  # demote one level
    return f"# {title}\n\n{text.strip()}\n"


def subsection(path: str, name: str) -> str:
    text = (R / path).read_text()
    m = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    return m.group(1).strip() if m else ""


def mermaid(md: str) -> str:
    return re.sub(r"```mermaid\n(.*?)```", lambda m: f'<div class="mermaid">\n{m.group(1)}</div>', md, flags=re.S)


def captions() -> list[tuple[str, str]]:
    rows = []
    for readme in sorted((R / "screenshots").glob("README*.md")):
        for f, c in re.findall(r"^\| `([^`]+\.png)` \| (.+?) \|$", readme.read_text(), flags=re.M):
            if (R / "screenshots" / f).exists():
                rows.append((f, c))
    return sorted(rows)


def main() -> None:
    tuning = (R / "verdict-tuning.md").read_text()
    matrices = tuning[tuning.index("## Before / after"):tuning.index("## Next steps")]
    matrices = re.sub(r"^## ", "### ", matrices, flags=re.M)
    resources = Path("docs/resource-measurements.md").read_text()
    resources = re.sub(r"^# .*\n", "", resources, count=1)
    resources = re.sub(r"^## ", "#### ", resources, flags=re.M)

    parts = [
        "---\ntitle: \"Idea Generator with Go / No-Go: project report\"\n"
        "subtitle: \"FAST-NUCES. 2026-12-05\"\n---\n\n"
        '<div class="cover">\n'
        '<p><b>Course:</b> CS4032 Software Construction and Development &nbsp;&nbsp; <b>Section:</b> SE-5A</p>\n'
        '<p><b>Instructor:</b> Sir Irfanullah</p>\n'
        '<p><b>Group members:</b> Malaika (24i-3098) &nbsp;&nbsp; Rehan Ahmad (24i-3012)</p>\n'
        '</div>\n',
        "# Summary and changes from the architecture\n\n" + subsection("overview.md", "Summary")
        + "\n\n## Changes from the proposed architecture\n\n" + subsection("overview.md", "Changes from the proposed architecture"),
        "# Modules and architecture\n\n" + subsection("overview.md", "Architecture")
        + "\n\n## Modules\n\n" + subsection("overview.md", "Modules"),
        section("verdict-design.md", "Verdict design") + "\n## Tuning results: confusion matrices\n\n" + matrices.strip()
        + "\n\nScreenshots: verdict cards (16, 17), INSUFFICIENT_EVIDENCE (20, 20b), challenge (18, 18b), "
        "what-if version 2 (19).",
        section("knowledge-base.md", "Knowledge base"),
        section("fine-tuning.md", "Fine-tuning"),
        section("agenticops.md", "AgenticOps results"),
        section("platform.md", "Platform") + "\n### Measured requests and limits\n\n" + resources.strip(),
        section("limits.md", "Known limits and next steps"),
    ]
    contrib = Path("docs/contribution.md").read_text()
    contrib = re.sub(r"^# .*\n", "", contrib, count=1)
    contrib = re.sub(r"^## ", "### ", contrib, flags=re.M)
    appendix = '<div class="shot"><h1>Contribution table</h1></div>\n\n' + contrib.strip()
    shots = captions()
    pages = [
        f'<div class="shot">{"<h1>Screenshots</h1>" if i == 0 else ""}<img src="screenshots/{f}"><p><b>{f.rsplit(".", 1)[0]}</b>: {c}</p></div>\n'
        for i, (f, c) in enumerate(shots)]
    report = "\n\n".join(parts)
    (R / "REPORT.md").write_text(report + "\n\n" + appendix + "\n\n" + "\n".join(pages))

    css = R / "report.css"
    for name, md in (("report-only", report), ("REPORT", report + "\n\n" + appendix + "\n\n" + "\n".join(pages))):
        html = R / f".{name}.html"
        subprocess.run(["pandoc", "-f", "gfm+yaml_metadata_block", "-s", "--metadata", "lang=en", "-c", css.name,
                        "-o", str(html)], input=mermaid(md), text=True, check=True, cwd=R)
        t = html.read_text().replace("</body>", '<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js">'
                                     "</script><script>mermaid.initialize({startOnLoad:true,theme:'base',themeVariables:{primaryColor:'#ffffff',primaryTextColor:'#000000',primaryBorderColor:'#000000',lineColor:'#000000',secondaryColor:'#ffffff',tertiaryColor:'#ffffff',edgeLabelBackground:'#ffffff'}});</script></body>")
        html.write_text(t)
        pdf = R / f"{'REPORT' if name == 'REPORT' else '.report-only'}.pdf"
        subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--virtual-time-budget=15000", f"--print-to-pdf={pdf}", html.resolve().as_uri()],
                       check=True, capture_output=True)
        html.unlink()
    print(f"wrote {R / 'REPORT.md'} and {R / 'REPORT.pdf'} ({len(shots)} screenshots)", file=sys.stderr)


if __name__ == "__main__":
    main()
