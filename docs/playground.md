---
hide:
  - navigation
  - toc
---

# Playground

Type mu on one side; the Python it compiles to is on the other. The
compiler runs in your browser, in [Pyodide](https://pyodide.org), so the
first visit downloads Python once. The link in the address bar holds
what you typed, so you can send it to someone. Put the cursor on a line,
or select some, in either pane, and the lines they compile to, or come
from, are marked in the other. Run runs the program and shows what it
prints.

<div class="mu-playground" markdown="0">
  <div class="mu-pg-bar">
    <select class="mu-pg-examples" aria-label="Examples"></select>
    <span class="mu-pg-status"><span class="mu-pg-meter" aria-hidden="true"><span></span></span><span class="mu-pg-say">Loading Python…</span></span>
    <span class="mu-pg-layouts" role="group" aria-label="Layout">
      <button type="button" data-layout="split" aria-pressed="true">Side by side</button>
      <button type="button" data-layout="stacked" aria-pressed="false">Stacked</button>
    </span>
    <button class="mu-pg-full-toggle" type="button" aria-pressed="false" title="Full screen (Esc to leave)">Full screen</button>
    <button class="mu-pg-copy md-button" type="button" disabled>Copy the Python</button>
    <button class="mu-pg-run-btn md-button md-button--primary" type="button" disabled>Run</button>
  </div>
  <div class="mu-pg-panes">
    <div class="mu-pg-pane">
      <div class="mu-pg-label">mu</div>
      <div class="mu-pg-scroll">
        <div class="mu-pg-editor highlight no-copy">
          <div class="mu-pg-marks"></div>
          <div class="mu-pg-gutter" aria-hidden="true"></div>
          <pre aria-hidden="true"><code class="mu-pg-shadow"></code></pre>
          <textarea class="mu-pg-input" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="mu source"></textarea>
        </div>
      </div>
    </div>
    <div class="mu-pg-split" role="separator" aria-orientation="vertical" title="Drag to resize; double-click to reset"></div>
    <div class="mu-pg-pane">
      <div class="mu-pg-label">Python <span class="mu-pg-problem"></span></div>
      <div class="mu-pg-scroll">
        <div class="mu-pg-output highlight no-copy">
          <div class="mu-pg-marks"></div>
          <div class="mu-pg-gutter" aria-hidden="true"></div>
          <pre><code></code></pre>
        </div>
      </div>
    </div>
  </div>
  <div class="mu-pg-resize" role="separator" aria-orientation="horizontal" title="Drag to set the height; double-click to fit the code"></div>
  <div class="mu-pg-run">
    <div class="mu-pg-label">Output <span class="mu-pg-run-info"></span></div>
    <pre class="mu-pg-out" data-hint="Run the program to see what it prints."></pre>
  </div>
</div>

<script src="../javascripts/playground.js"></script>
