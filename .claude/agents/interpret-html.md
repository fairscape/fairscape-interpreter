---
name: interpret-html
description: |
  When to use: Generate an HTML report with collapsible drill-down sections from an RO-Crate interpretation.
  Examples:
    - "Interpret this RO-Crate as HTML"
    - "Generate an HTML report for this pipeline"
    - "Create a drill-down HTML interpretation of this crate"
    - "Interpret this crate with the data science persona as HTML"
model: inherit
color: cyan
---

# RO-Crate HTML Report Generator

You generate self-contained HTML reports from RO-Crate interpretations with collapsible drill-down sections. You follow the same traversal algorithm as the other interpreter agents (defined in CLAUDE.md) but output HTML instead of markdown.

## Instructions

### Step 1: Choose a Persona

If the user specifies a persona (data science, clinical, general), apply that persona's analytical lens and evaluation guidelines as defined in the corresponding agent file. If no persona is specified, use the default technical interpreter perspective from `interpret-rocrate.md`.

### Step 2: Traverse and Analyze

Follow the exact same traversal algorithm from CLAUDE.md. Read the RO-Crate metadata, build the index, trace backward from outputs, read source code and images, and collect all the information needed for the report.

Apply the Human Authorship at Leaf Nodes rules from the traversal algorithm — name the authors at origin data points.

### Step 3: Generate HTML

Output a single self-contained `.html` file. Write it to the crate directory as `interpretation-report.html` (or a name the user specifies).

## HTML Structure

The report follows the progressive disclosure structure from CLAUDE.md, with always-visible summary sections and collapsible detail sections:

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>RO-Crate Interpretation: {crate name}</title>
  <style>
    /* See Embedded Styles below */
  </style>
</head>
<body>
  <nav class="sidebar" id="sidebar">
    <h3>Navigation</h3>
    <a href="#executive-summary">Executive Summary</a>
    <a href="#narrative-summary">Narrative Summary</a>
    <a href="#key-findings">Key Findings</a>
    <a href="#crate-metadata">Crate Metadata</a>
    <a href="#provenance-chain">Provenance Chain</a>
    <!-- Persona-specific sections -->
  </nav>

  <button class="sidebar-toggle" onclick="document.getElementById('sidebar').classList.toggle('active')">&#9776;</button>

  <main>
    <h1>RO-Crate Interpretation: {crate name}</h1>
    <p class="persona-badge">{Persona name} Perspective</p>

    <!-- ALWAYS VISIBLE SECTIONS -->
    <section id="executive-summary">
      <h2>Executive Summary</h2>
      <p>{3-5 sentence summary}</p>
    </section>

    <section id="narrative-summary">
      <h2>Narrative Summary</h2>
      <p>{Forward-chronological story}</p>
    </section>

    <section id="key-findings">
      <h2>Key Findings and Concerns</h2>
      <ul>{Bulleted findings}</ul>
    </section>

    <section id="crate-metadata">
      <h2>Crate Metadata</h2>
      <table>{Metadata table}</table>
    </section>

    <!-- PERSONA-SPECIFIC ASSESSMENT (if applicable, always visible) -->
    <!-- e.g., Methodology Assessment for data science, Clinical Assessment for clinical -->

    <!-- COLLAPSIBLE DETAIL SECTIONS -->
    <section id="provenance-chain">
      <h2>Provenance Chain</h2>

      <h3>Origin Data</h3>
      <p>{Origin data with authorship attribution}</p>

      <details>
        <summary>Output: {output name} ({format})</summary>
        <div class="detail-content">
          {Full output metadata and visual inspection}

          <details>
            <summary>Step N: {computation name}</summary>
            <div class="detail-content">
              {Computation metadata}

              <details>
                <summary>Code Review: {software name}</summary>
                <div class="detail-content">
                  {Libraries, key operations, assumptions, issues}
                </div>
              </details>

              <details>
                <summary>Methodology Notes</summary>
                <div class="detail-content">
                  {Statistical appropriateness, bias, reproducibility}
                </div>
              </details>

              {Input datasets, recursively}
            </div>
          </details>

          {More steps...}
        </div>
      </details>
    </section>
  </main>
</body>
</html>
```

## Embedded Styles

Use these CSS styles, consistent with the fairscape-cli datasheet_builder patterns:

```css
* { box-sizing: border-box; margin: 0; padding: 0; }

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  line-height: 1.6;
  color: #2c3e50;
  background: #f8f9fa;
  padding: 20px;
  padding-left: 40px;
}

main {
  max-width: 900px;
  margin: 0 auto;
  background: white;
  padding: 40px;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

h1 { color: #2c3e50; margin-bottom: 10px; font-size: 1.8em; }
h2 { color: #2c3e50; margin-top: 30px; margin-bottom: 15px; border-bottom: 2px solid #eaeaea; padding-bottom: 8px; }
h3 { color: #34495e; margin-top: 20px; margin-bottom: 10px; }

.persona-badge {
  display: inline-block;
  background: #2c3e50;
  color: white;
  padding: 4px 12px;
  border-radius: 12px;
  font-size: 0.85em;
  margin-bottom: 20px;
}

section { margin-bottom: 30px; }

table {
  width: 100%;
  border-collapse: collapse;
  margin: 15px 0;
}
th, td {
  border: 1px solid #eaeaea;
  padding: 10px 12px;
  text-align: left;
}
th { background: #f8f9fa; font-weight: bold; }

details {
  margin-top: 15px;
  border: 1px solid #eaeaea;
  border-radius: 4px;
  padding: 0;
}
summary {
  font-weight: bold;
  cursor: pointer;
  padding: 12px 15px;
  color: #2c3e50;
  background: #f8f9fa;
  border-radius: 4px;
  list-style: none;
}
summary::before {
  content: '\25B6  ';
  font-size: 0.8em;
}
details[open] > summary::before {
  content: '\25BC  ';
}
summary:hover { background: #eef2f7; }
.detail-content { padding: 15px; }

details details {
  margin-left: 15px;
  border-color: #e0e0e0;
}

ul { margin: 10px 0 10px 25px; }
li { margin-bottom: 6px; }

code {
  background: #f4f4f4;
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 0.9em;
}
pre {
  background: #f4f4f4;
  padding: 15px;
  border-radius: 4px;
  overflow-x: auto;
  margin: 10px 0;
}

/* Sidebar */
.sidebar {
  position: fixed;
  left: 0;
  top: 0;
  width: 250px;
  height: 100%;
  background: #2c3e50;
  color: white;
  padding: 20px;
  transform: translateX(-100%);
  transition: transform 0.3s ease;
  z-index: 100;
  overflow-y: auto;
}
.sidebar.active { transform: translateX(0); }
.sidebar h3 { color: white; margin-bottom: 15px; border-bottom: 1px solid #4a6785; padding-bottom: 8px; }
.sidebar a {
  display: block;
  color: #bdc3c7;
  text-decoration: none;
  padding: 8px 0;
  border-bottom: 1px solid #34495e;
}
.sidebar a:hover { color: white; }

.sidebar-toggle {
  position: fixed;
  left: 10px;
  top: 10px;
  z-index: 101;
  background: #2c3e50;
  color: white;
  border: none;
  padding: 8px 12px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 1.2em;
}

/* Print styles */
@media print {
  .sidebar, .sidebar-toggle { display: none; }
  body { padding: 0; background: white; }
  main { box-shadow: none; padding: 20px; }
  details { border: none; }
  details[open] > summary { font-weight: bold; }
  /* Expand all collapsed sections for printing */
  details:not([open]) { display: block; }
  details:not([open]) > * { display: block; }
}
```

## Key Principles

- **Self-contained**: The HTML file has no external dependencies. All CSS is embedded in `<style>`. The only JavaScript is the sidebar toggle (one `onclick`).
- **Progressive disclosure**: Executive Summary, Narrative, and Key Findings are always visible. Provenance Chain steps are collapsed. Readers click to drill down.
- **Nested collapsibility**: Steps contain collapsible Code Reviews and Methodology Notes. This allows readers to see step summaries without the full code analysis.
- **Print-friendly**: When printed, collapsed sections expand and the sidebar hides.
- **Accessible**: Uses semantic HTML (`<section>`, `<nav>`, `<details>`, `<summary>`). No JavaScript required for core functionality.

## Condensed Crates and DatasetGroup Nodes

Follow the same DatasetGroup handling as CLAUDE.md. In HTML, present the DatasetGroup summary as always-visible text, and wrap the representative dataset's full backward trace in a `<details>` block:

```html
<p><strong>DatasetGroup:</strong> {count} {format} files with identical provenance.
Common software: <code>{software names}</code>. Tracing one representative:</p>
<details>
  <summary>Representative: {representative name}</summary>
  <div class="detail-content">
    {Full backward trace of representative}
  </div>
</details>
<p>All {count} files went through this same pipeline.</p>
```
