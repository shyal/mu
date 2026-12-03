// The playground: mu in a textarea on the left, the Python it compiles to on
// the right. The compiler is mulang itself, run in Pyodide; mkdocs_hooks.py
// puts it and pydsa next to this file as packages.zip, and playground.py, also
// here, is the Python side. Both panes are highlighted by Pygments, the left
// with mu's own lexer: the textarea's text is transparent over a <pre> with
// the highlighted copy. Each pane numbers its lines, and the cursor or
// selection in either marks the lines of the other it maps to, as the
// compiler maps each Python line to a mu line. The source is kept in the
// URL's #, so the address is a link to it.

(function () {
  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
  // What Pyodide downloads, asked for at once on opening so that it finds
  // them in the browser's cache, with each one's size as decoded: jsDelivr
  // sends them compressed, Content-Length is the compressed size, and a
  // stream counts decoded bytes. With a new Pyodide, these change.
  const PYODIDE_FILES = {
    "pyodide.asm.wasm": 9597892,
    "python_stdlib.zip": 2545550,
    "pyodide.asm.mjs": 1250259,
    "pyodide-lock.json": 119077,
    "pygments-2.20.0-py3-none-any.whl": 1231151,
  };
  // asked for with this script's ?v=, the build's hash of their sources
  const HERE = document.currentScript.src;
  const ZIP = new URL("packages.zip" + new URL(HERE).search, HERE).href;
  const SIDE = new URL("playground.py" + new URL(HERE).search, HERE).href;

  // solves from the author's LeetCode repo, picked to cover most of mu:
  // memo blocks with guards, parameter guards and cases; chained
  // assignments, primes and value sides in DP; loop marks; folds; default
  // dicts; push; `:f(y)`; pydsa's helpers; a class not Solution. Each ends
  // with its first example printed and two of its tests. GROUPS orders
  // them in the menu.
  const EXAMPLES = {
    "914. X of a Kind in a Deck of Cards": `# 914. X of a Kind in a Deck of Cards
from math import gcd

class Solution
  def hasGroupsSizeX(deck: [int]) -> bool
    gcd(*counter(deck).values()) > 1

sol = Solution()
print(sol.hasGroupsSizeX([1, 2, 3, 4, 4, 3, 2, 1]))  # True
assert sol.hasGroupsSizeX([1, 2, 3, 4, 4, 3, 2, 1]) == true
assert sol.hasGroupsSizeX([1, 1, 1, 2, 2, 2, 3, 3]) == false
`,
    "187. Repeated DNA Sequences": `# 187. Repeated DNA Sequences
class Solution
  def findRepeatedDnaSequences(s: str) -> [str]
    seq = {:int}
    for i in 10..len(s)
      seq[s[i-10:i]] += 1
    list(set([k for k, v in seq.items() if v > 1]))

sol = Solution()
print(sol.findRepeatedDnaSequences('AAAAACCCCCAAAAACCCCCCAAAAAGGGTTT'))  # ["AAAAACCCCC","CCCCCAAAAA"]
`,
    "554. Brick Wall": `# 554. Brick Wall
class Solution
  def leastBricks(wall: [[int]]) -> int
    cnt = counter()
    for row in wall
      for +prefix in row[:-1]
        cnt[prefix] += 1
    len wall - cnt.most_common(1)[0][1] if cnt else len wall

sol = Solution()
print(sol.leastBricks([[1, 2, 2, 1], [3, 1, 2], [1, 3, 2], [2, 4], [3, 1, 2], [1, 3, 1, 1]]))  # 2
assert sol.leastBricks([[1, 2, 2, 1], [3, 1, 2], [1, 3, 2], [2, 4], [3, 1, 2], [1, 3, 1, 1]]) == 2
assert sol.leastBricks([[1], [1], [1]]) == 3
`,
    "2389. Longest Subsequence With Limited Sum": `# 2389. Longest Subsequence With Limited Sum
class Solution
  def answerQueries(nums: [int], queries: [int]) -> [int]
    nums.sort()
    ret res = []
    for q in queries
      best = 0
      for >i, +p in nums
        if p <= q
          best = i + 1
      res <- best

sol = Solution()
print(sol.answerQueries([4, 5, 2, 1], [3, 10, 21]))  # [2,3,4]
assert sol.answerQueries([4, 5, 2, 1], [3, 10, 21]) == [2, 3, 4]
assert sol.answerQueries([2, 3, 4, 5], [1]) == [0]
`,
    "1010. Pairs of Songs With Total Durations Divisible by 60": `# 1010. Pairs of Songs With Total Durations Divisible by 60
class Solution
  def numPairsDivisibleBy60(time: [int]) -> int
    cnt = {:int}
    sum for t in time
      c = cnt[-t % 60]
      cnt[t % 60] += 1
      c

sol = Solution()
print(sol.numPairsDivisibleBy60([30, 20, 150, 100, 40]))  # 3
assert sol.numPairsDivisibleBy60([30, 20, 150, 100, 40]) == 3
assert sol.numPairsDivisibleBy60([60, 60, 60]) == 3
`,
    "3584. Maximum Product of First and Last Elements of a Subsequence": `# 3584. Maximum Product of First and Last Elements of a Subsequence
class Solution
  def maximumProduct(nums: [int], m: int) -> int
    ret best = -inf
    lo, hi = inf, -inf
    for x, y in zip(nums, nums[m - 1:])
      lo = :min(x)
      hi = :max(x)
      best = :max(lo * y, hi * y)

sol = Solution()
print(sol.maximumProduct([-1, -9, 2, 3, -2, -3, 1], 1))  # 81
assert sol.maximumProduct([-1, -9, 2, 3, -2, -3, 1], 1) == 81
assert sol.maximumProduct([1, 3, -5, 5, 6, -4], 3) == 20
`,
    "Unequal Pairs From Two Values": `# Unequal Pairs From Two Values
class Solution
  def unequalPairs(nums: [int]) -> int
    a * b = counter(nums).values()

sol = Solution()
print(sol.unequalPairs([4, 4, 2, 4, 2]))  # 6
assert sol.unequalPairs([4, 4, 2, 4, 2]) == 6
assert sol.unequalPairs([7, 7, 7, 7, 1]) == 4
`,
    "72. Edit Distance": `# 72. Edit Distance
class Solution
  def minDistance(word1: str, word2: str) -> int
    memo {
      (i! j, j! i) -> word1[i-1] == word2[j-1]: mu(i-1,j-1)
        1 + min(mu(i-1, j), mu(i, j-1), mu(i-1, j-1))
    }(len word1, len word2)

sol = Solution()
print(sol.minDistance('horse', 'ros'))  # 3
assert sol.minDistance('horse', 'ros') == 3
assert sol.minDistance('intention', 'execution') == 5
`,
    "53. Maximum Subarray": `# 53. Maximum Subarray
class Solution
  def maxSubArray(nums: [int]) -> int
    ret best = end = -inf
    for x in nums
      best = :max(end') = max(x, end + x)

sol = Solution()
print(sol.maxSubArray([-2, 1, -3, 4, -1, 2, 1, -5, 4]))  # 6
assert sol.maxSubArray([-2, 1, -3, 4, -1, 2, 1, -5, 4]) == 6
assert sol.maxSubArray([-3, -1, -2]) == -1
`,
    "198. House Robber": `# 198. House Robber
class Solution
  def rob(nums: [int]) -> int
    n = len nums
    max(memo {
      i -> i == n: 0, 0
        max(s, t), nums[i] + s = mu(i + 1)
    }(0))

sol = Solution()
print(sol.rob([1, 2, 3, 1]))  # 4
assert sol.rob([1, 2, 3, 1]) == 4
assert sol.rob([2, 7, 9, 3, 1]) == 12
`,
    "714. Best Time to Buy and Sell Stock with Transaction Fee": `# 714. Best Time to Buy and Sell Stock with Transaction Fee
class Solution
  def maxProfit(prices: [int], fee: int) -> int
    memo {
      i -> i == len prices: 0, 0
        max(s, h - prices[i]), max(h, s + prices[i] - fee) = mu(i + 1)
    }(0)[0]

sol = Solution()
print(sol.maxProfit([1, 3, 2, 8, 4, 9], 2))  # 8
assert sol.maxProfit([1, 3, 2, 8, 4, 9], 2) == 8
assert sol.maxProfit([1, 3, 7, 5, 10, 3], 3) == 6
`,
    "Maximum Alternating Subarray Sum": `# Maximum Alternating Subarray Sum
class Solution
  def maxAlternatingSum(nums: [int]) -> int
    n = len nums
    memo best(s, i) =
      | i == n    -> -inf
      |           -> s * nums[i] + max(0, best(-s, i + 1))
    max for >i in nums: best(1, i)

sol = Solution()
print(sol.maxAlternatingSum([1, 2, 3]))  # 3
assert sol.maxAlternatingSum([1, 2, 3]) == 3
assert sol.maxAlternatingSum([1, -5]) == 6
`,
    "1911. Maximum Alternating Subsequence Sum": `# 1911. Maximum Alternating Subsequence Sum
class Solution
  def maxAlternatingSum(nums: [int]) -> int
    max for 0..<len nums
      memo {
        (i < len nums! -inf, s) ->
          take = nums[i] * s + max(0, mu(i + 1, -s))
          skip = max(0, mu(i + 1, s))
          max(take, skip)
      }(_, 1)

sol = Solution()
print(sol.maxAlternatingSum([4, 2, 5, 3]))  # 7
assert sol.maxAlternatingSum([4, 2, 5, 3]) == 7
assert sol.maxAlternatingSum([5, 6, 7, 8]) == 8
`,
    "91. Decode Ways": `# 91. Decode Ways
class Solution
  def numDecodings(s: str) -> int
    memo {
      i -> i == len s: 1
        -> int(s[i]) == 0: 0
        mu(i + 1) + (mu(i + 2) if 10 <= int(s[i:i+2]) <= 26 else 0)
    }(0)

sol = Solution()
print(sol.numDecodings('12'))  # 2
assert sol.numDecodings('12') == 2
assert sol.numDecodings('226') == 3
`,
    "2767. Partition String Into Minimum Beautiful Substrings": `# 2767. Partition String Into Minimum Beautiful Substrings
class Solution
  def minimumBeautifulSubstrings(s: str) -> int
    words = [''.join(str(x) for x in to_digits(5 ** i, base=2)) for i in 0..7]
    memo {
      (i < len s! d, d) ->
        min from inf for w in words if s.startswith(w, i): mu(i + len w, d + 1)
    }(0, 0) or -1 if inf

sol = Solution()
print(sol.minimumBeautifulSubstrings('1011'))  # 2
assert sol.minimumBeautifulSubstrings('1011') == 2
assert sol.minimumBeautifulSubstrings('111') == 3
`,
    "3882. Minimum XOR Path in a Grid": `# 3882. Minimum XOR Path in a Grid
class Solution
  def minCost(grid: [[int]]) -> int
    memo f(i, j) =
      | i == 0 and j == 0 -> {grid[0][0]}
      | i == 0            -> {grid[i][j] ^ x for x in f(i, j - 1)}
      | j == 0            -> {grid[i][j] ^ x for x in f(i - 1, j)}
      | else              -> {grid[i][j] ^ x for x in f(i - 1, j) | f(i, j - 1)}
    min(f(*shape(grid, last_index=true)))

sol = Solution()
print(sol.minCost([[1, 2], [3, 4]]))  # 6
assert sol.minCost([[1, 2], [3, 4]]) == 6
assert sol.minCost([[6, 7], [5, 8]]) == 9
`,
    "2187. Minimum Time to Complete Trips": `# 2187. Minimum Time to Complete Trips
class Solution
  def minimumTime(time: [int], totalTrips: int) -> int
    def trips(x)
      sum(x // y for y in time)
    first_true(1, min(time) * totalTrips, ok = x -> trips(x) >= totalTrips)

sol = Solution()
print(sol.minimumTime([1, 2, 3], 5))  # 3
assert sol.minimumTime([1, 2, 3], 5) == 3
assert sol.minimumTime([2], 1) == 2
`,
    "2685. Count the Number of Complete Components": `# 2685. Count the Number of Complete Components
class Solution
  def countCompleteComponents(n: int, edges: [[int]]) -> int
    G = adjacency(edges, n, directed=false)
    ret num_connected = 0
    for comps in components(0..<n, u -> G[u])
      g = {u: G[u] for u in comps}
      num_connected += all(len(g[c]) == len(comps) -1 for c in comps)

sol = Solution()
print(sol.countCompleteComponents(6, [[0, 1], [0, 2], [1, 2], [3, 4]]))  # 3
assert sol.countCompleteComponents(6, [[0, 1], [0, 2], [1, 2], [3, 4]]) == 3
assert sol.countCompleteComponents(6, [[0, 1], [0, 2], [1, 2], [3, 4], [3, 5]]) == 1
`,
    "3709. Design Exam Scores Tracker": `# 3709. Design Exam Scores Tracker
from bisect import bisect_left, bisect_right

class ExamTracker
  def __init__()
    self.prefix = []
    self.times = []

  def record(time: int, score: int) -> none
    self.times <- time
    self.prefix <- self.prefix ? self.prefix[-1] + score : score

  def totalScore(startTime: int, endTime: int) -> int
    lo = bisect_left(self.times, startTime)
    hi = bisect_right(self.times, endTime)
    rhi = (hi > 0 ? self.prefix[hi - 1] : 0)
    rlo = (lo > 0 ? self.prefix[lo - 1] : 0)
    rhi - rlo

sol = ExamTracker()
sol.record(1, 98)
sol.record(5, 10)
print(sol.totalScore(1, 5))  # 108
assert sol.totalScore(1, 1) == 98
assert sol.totalScore(5, 5) == 10
`,
  };
  const GROUPS = [
    ["Basics", ["914. X of a Kind in a Deck of Cards", "187. Repeated DNA Sequences", "554. Brick Wall", "2389. Longest Subsequence With Limited Sum", "1010. Pairs of Songs With Total Durations Divisible by 60", "3584. Maximum Product of First and Last Elements of a Subsequence", "Unequal Pairs From Two Values"]],
    ["Dynamic programming", ["72. Edit Distance", "53. Maximum Subarray", "198. House Robber", "714. Best Time to Buy and Sell Stock with Transaction Fee", "Maximum Alternating Subarray Sum", "1911. Maximum Alternating Subsequence Sum", "91. Decode Ways", "2767. Partition String Into Minimum Beautiful Substrings", "3882. Minimum XOR Path in a Grid"]],
    ["pydsa helpers", ["2187. Minimum Time to Complete Trips", "2685. Count the Number of Complete Components"]],
    ["Design", ["3709. Design Exam Scores Tracker"]],
  ];
  const FIRST = "72. Edit Distance";

  const root = document.querySelector(".mu-playground");
  if (!root) return;
  const $ = (sel) => root.querySelector(sel);
  const editor = $(".mu-pg-editor");
  const input = $(".mu-pg-input");
  const shadow = $(".mu-pg-shadow");
  const outPane = $(".mu-pg-output");
  const output = $(".mu-pg-output code");
  const status = $(".mu-pg-status");
  const problem = $(".mu-pg-problem");
  const copy = $(".mu-pg-copy");
  const runBtn = $(".mu-pg-run-btn");
  const runOut = $(".mu-pg-out");
  const runInfo = $(".mu-pg-run-info");
  const examples = $(".mu-pg-examples");
  const panes = $(".mu-pg-panes");

  // the source in the URL: base64url of its UTF-8
  const encode = (s) =>
    btoa(String.fromCharCode(...new TextEncoder().encode(s)))
      .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const decode = (s) =>
    new TextDecoder().decode(
      Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)));

  // The menu shows the example the text is, or the one it was edited from,
  // "(edited)", on a placeholder that is not in the list, so that picking
  // the example again puts it back as it was.
  const placeholder = new Option("Examples…", "");
  placeholder.hidden = true;
  examples.append(placeholder);
  for (const [label, names] of GROUPS) {
    const group = document.createElement("optgroup");
    group.label = label;
    for (const name of names) group.append(new Option(name, name));
    examples.append(group);
  }
  let base = null; // the example the text came from
  function showExample() {
    const same = Object.keys(EXAMPLES).find((name) => EXAMPLES[name] === input.value);
    if (same) base = same;
    placeholder.text = base ? `${base} (edited)` : "Examples…";
    examples.value = same || "";
  }

  let initial = EXAMPLES[FIRST];
  if (location.hash.length > 1) {
    try { initial = decode(location.hash.slice(1)); } catch (e) { /* a bad link: the example */ }
  }
  input.value = initial;
  showExample();

  let render = null; // the Python function, once Pyodide is up
  let runPy = null;  // and the one that runs the program
  let runLine = null; // the mu line the last run raised on, until the next edit
  let python = "";   // the whole Python shown, for the copy button
  let origin = [];   // for each line of the Python shown, its mu line or null

  // Each line of both panes is a <span class="mu-pg-l">, joined by
  // newlines: inline, so the text lays out as plain text would, under the
  // textarea's. The line numbers and the marks of the linked lines are
  // placed from where those spans are.
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const joined = (lines) => lines.map((l) => `<span class="mu-pg-l">${l}</span>`).join("\n");

  // Mid-word, mu often does not parse. The Python of the last text that did
  // stays up; the line the error is on, and the Python of the lines changed
  // since, are tinted; the message shows once typing stops a moment.
  let good = null;       // the last text that compiled, as lines
  let errLine = null;    // the mu line of the current error, or null
  let problemTimer = 0;

  function update() {
    if (!render) {
      shadow.innerHTML = joined(input.value.split("\n").map(esc)) + "\n";
      return layout();
    }
    const result = render(input.value);
    const [mu, py, org, whole, err] = result.toJs();
    result.destroy();
    // a trailing newline in a <pre> shows no line: one more keeps the
    // shadow as tall as the textarea's text
    shadow.innerHTML = joined(mu) + "\n";
    clearTimeout(problemTimer);
    if (!err) {
      good = input.value.split("\n");
      output.innerHTML = joined(py);
      python = whole;
      origin = org;
      errLine = null;
      problem.textContent = "";
    } else {
      const m = /^line (\d+)/.exec(err);
      errLine = m ? +m[1] : null;
      if (!good) output.innerHTML = `<span class="mu-pg-error">${esc(err)}</span>`;
      problemTimer = setTimeout(() => (problem.textContent = err), 900);
    }
    copy.disabled = !good;
    link();
  }

  // From the last text that compiled to this one: the lines before the
  // first that differs and after the last are the same lines, moved; those
  // between are changed. old(L) is the lines of the old text a line of this
  // one stands for, now(o) the lines of this one an old line is.
  function moves() {
    const a = good || [], b = input.value.split("\n");
    let p = 0;
    while (p < a.length && p < b.length && a[p] === b[p]) p++;
    let q = 0;
    while (q < a.length - p && q < b.length - p && a[a.length - 1 - q] === b[b.length - 1 - q]) q++;
    const range = (lo, hi) => Array.from({ length: Math.max(0, hi - lo + 1) }, (_, k) => lo + k);
    return {
      old: (L) => L <= p ? [L] : L > b.length - q ? [L - b.length + a.length] : range(p + 1, a.length - q),
      now: (o) => o <= p ? [o] : o > a.length - q ? [o + b.length - a.length] : range(p + 1, b.length - q),
      changed: range(p + 1, a.length - q), // the old lines changed
      above: p, // the last line before the change
    };
  }

  // the Python lines from old mu lines; for a line with no Python of its
  // own, a case of a memo say, the statement around it: the nearest line
  // above that has Python
  function pythonOf(olds, fallback) {
    const out = new Set();
    origin.forEach((o, k) => olds.includes(o) && out.add(k + 1));
    if (!out.size && fallback != null) {
      const above = Math.max(...origin.filter((o) => o != null && o <= fallback));
      origin.forEach((o, k) => o === above && out.add(k + 1));
    }
    return out;
  }

  // ---- line numbers and linked lines ----

  let from = "mu";            // the pane the cursor is in: "mu" or "py"
  let muLines = new Set();    // the lines of each pane to mark, 1-based
  let pyLines = new Set();

  function spans(code) { return code.querySelectorAll(":scope > .mu-pg-l"); }

  // where each line is in its pane: [top, bottom] in px from the pane's top
  function boxes(pane, code) {
    const top = pane.getBoundingClientRect().top;
    const lh = parseFloat(getComputedStyle(code).lineHeight);
    let last = null;
    return [...spans(code)].map((span) => {
      const rects = span.getClientRects();
      if (!rects.length) return last ? (last = [last[1], last[1] + lh]) : [0, lh];
      const a = rects[0], b = rects[rects.length - 1];
      const pad = (lh - a.height) / 2; // a span's box is its font's, not its line's
      return (last = [a.top - top - pad, b.bottom - top + pad]);
    });
  }

  function draw(pane, code, marked, bad, none) {
    const gutter = pane.querySelector(".mu-pg-gutter");
    const marks = pane.querySelector(".mu-pg-marks");
    const at = none ? [] : boxes(pane, code);
    const cls = (n) => [marked.has(n) && "on", bad.has(n) && "bad"].filter(Boolean).join(" ");
    gutter.innerHTML = at.map(([t], k) =>
      `<span style="top:${t}px" class="${cls(k + 1)}">${k + 1}</span>`).join("");
    marks.innerHTML = at.map(([t, b], k) => cls(k + 1) &&
      `<span style="top:${t}px;height:${b - t}px" class="${cls(k + 1)}"></span>`).join("");
  }

  // Side by side, both boxes are one height: what the bar under them was
  // dragged to, or else the taller pane's code, and at least 18rem.
  let userHeight = null;
  function fit() {
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
    const natural = Math.max(shadow.parentElement.offsetHeight, output.parentElement.offsetHeight, 18 * rem);
    const h = `${Math.round(userHeight ?? natural)}px`;
    if (panes.style.getPropertyValue("--mu-pg-h") !== h) panes.style.setProperty("--mu-pg-h", h);
  }

  // the linked lines of the other pane, scrolled into its box when out of it
  function reveal() {
    const pane = from === "mu" ? outPane : editor;
    const box = pane.parentElement;
    const on = pane.querySelectorAll(".mu-pg-marks span.on");
    if (!on.length) return;
    const top = on[0].offsetTop, bottom = on[on.length - 1].offsetTop + on[on.length - 1].offsetHeight;
    if (top < box.scrollTop || bottom > box.scrollTop + box.clientHeight)
      box.scrollTop = Math.max(0, top - box.clientHeight / 3);
  }

  function layout() {
    fit();
    let muBad = new Set(), pyBad = new Set();
    // the error is on the line it names; the Python it puts at risk is
    // that of the lines changed since the text last compiled, as `max(`
    // on one line is an error on the next
    if (errLine != null && good) {
      const m = moves();
      muBad = new Set([errLine]);
      pyBad = pythonOf(m.changed, m.changed[0] ?? m.above);
    }
    if (runLine != null) muBad.add(runLine);
    draw(editor, shadow, muLines, muBad);
    draw(outPane, output, pyLines, pyBad, !good);
  }

  const lineAt = (text, i) => text.slice(0, i).split("\n").length;

  // the mu lines under the textarea's cursor or selection, and the Python
  // lines that come from them
  function fromMu() {
    const { value, selectionStart: a, selectionEnd: b } = input;
    let lo = lineAt(value, a), hi = lineAt(value, b);
    if (b > a && value[b - 1] === "\n") hi--; // a selection to a line's start
    muLines = new Set();
    for (let k = lo; k <= hi; k++) muLines.add(k);
    const m = moves();
    const olds = [...muLines].flatMap(m.old);
    const text = value.split("\n");
    const blank = !text.slice(lo - 1, hi).some((l) => l.trim());
    pyLines = pythonOf(olds, blank ? null : (olds[0] ?? m.above));
  }

  // the Python lines under the selection in the right pane, and their mu lines
  function fromPy() {
    const sel = getSelection();
    const all = [...spans(output)];
    const lineOf = (node, offset) => {
      // a point in the pane itself is before its offset-th child
      if (node === output) node = output.childNodes[Math.min(offset, output.childNodes.length - 1)];
      if (!node) return 1;
      const span = (node.nodeType === 1 ? node : node.parentElement).closest(".mu-pg-l");
      if (span && output.contains(span)) return all.indexOf(span) + 1;
      // a newline between two spans: the line it ends
      let prev = node.previousSibling;
      while (prev && !(prev.classList && prev.classList.contains("mu-pg-l"))) prev = prev.previousSibling;
      return prev ? all.indexOf(prev) + 1 : 1;
    };
    let lo = lineOf(sel.anchorNode, sel.anchorOffset), hi = lineOf(sel.focusNode, sel.focusOffset);
    if (lo > hi) [lo, hi] = [hi, lo];
    pyLines = new Set();
    for (let k = lo; k <= hi; k++) pyLines.add(k);
    const m = moves();
    muLines = new Set([...pyLines].map((k) => origin[k - 1]).filter((o) => o != null).flatMap(m.now));
  }

  function link() {
    if (from === "mu") fromMu();
    layout();
    reveal();
  }

  document.addEventListener("selectionchange", () => {
    if (document.activeElement === input) {
      from = "mu";
      link();
      return;
    }
    const sel = getSelection();
    if (good && sel.rangeCount && output.contains(sel.anchorNode) && output.contains(sel.focusNode)) {
      from = "py";
      fromPy();
      layout();
      reveal();
    }
  });
  new ResizeObserver(layout).observe(editor);

  let hashTimer = 0;
  function changed() {
    from = "mu";
    runLine = null;
    showExample();
    update(); // a few milliseconds: the shadow must follow every key
    clearTimeout(hashTimer);
    hashTimer = setTimeout(() => history.replaceState(null, "", "#" + encode(input.value)), 400);
  }
  input.addEventListener("input", changed);

  // an indentation language: Tab indents by two spaces, Enter keeps the
  // indent of its line, Shift+Tab takes two off the start of the line
  function insert(text) {
    // execCommand keeps the browser's undo; setRangeText where it is gone
    if (!document.execCommand("insertText", false, text)) {
      input.setRangeText(text, input.selectionStart, input.selectionEnd, "end");
      changed();
    }
  }
  input.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      return runProgram();
    }
    const { value, selectionStart: at } = input;
    const lineStart = value.lastIndexOf("\n", at - 1) + 1;
    if (e.key === "Tab" && !e.shiftKey && !e.altKey && !e.metaKey && !e.ctrlKey) {
      e.preventDefault();
      insert("  ");
    } else if (e.key === "Tab" && e.shiftKey) {
      e.preventDefault();
      const n = value.startsWith("  ", lineStart) ? 2 : value[lineStart] === " " ? 1 : 0;
      if (!n) return;
      input.setSelectionRange(lineStart, lineStart + n);
      document.execCommand("delete") || input.setRangeText("", lineStart, lineStart + n, "end");
      input.setSelectionRange(at - n, at - n);
      changed();
    } else if (e.key === "Enter" && !e.shiftKey && !e.metaKey && !e.ctrlKey) {
      e.preventDefault();
      insert("\n" + value.slice(lineStart).match(/^ */)[0]);
    }
  });

  examples.addEventListener("change", () => {
    if (!examples.value) return;
    input.value = EXAMPLES[examples.value];
    changed();
    input.focus();
    input.setSelectionRange(0, 0);
  });

  // ---- layout: side by side or stacked, the split, full screen ----
  // The layout and the split are kept between visits; full screen is not.

  const split = $(".mu-pg-split");
  const resize = $(".mu-pg-resize");
  const fullToggle = $(".mu-pg-full-toggle");
  const saved = JSON.parse(localStorage.getItem("mu-pg-layout") || "{}");
  let layoutName = saved.layout === "stacked" ? "stacked" : "split";
  let share = Math.min(.8, Math.max(.2, +saved.share || .45)); // the mu pane's: Python is the wider
  userHeight = +saved.height || null; // px, or null to fit the code

  function setLayout() {
    root.classList.toggle("mu-pg-stacked", layoutName === "stacked");
    for (const b of root.querySelectorAll(".mu-pg-layouts button"))
      b.setAttribute("aria-pressed", String(b.dataset.layout === layoutName));
    panes.style.setProperty("--mu-pg-l", `${share}fr`);
    panes.style.setProperty("--mu-pg-r", `${1 - share}fr`);
    localStorage.setItem("mu-pg-layout", JSON.stringify({ layout: layoutName, share, height: userHeight }));
    layout();
  }
  for (const b of root.querySelectorAll(".mu-pg-layouts button"))
    b.addEventListener("click", () => { layoutName = b.dataset.layout; setLayout(); });

  split.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    split.setPointerCapture(e.pointerId);
    split.classList.add("dragging");
  });
  split.addEventListener("pointermove", (e) => {
    if (!split.hasPointerCapture(e.pointerId)) return;
    const box = panes.getBoundingClientRect();
    share = Math.min(.8, Math.max(.2, (e.clientX - box.left) / box.width));
    setLayout();
  });
  split.addEventListener("pointerup", () => split.classList.remove("dragging"));
  split.addEventListener("dblclick", () => { share = .45; setLayout(); });

  // the bar under the panes sets their height; a double-click fits it to the code again
  let dragFrom = null;
  resize.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    resize.setPointerCapture(e.pointerId);
    resize.classList.add("dragging");
    dragFrom = [e.clientY, root.querySelector(".mu-pg-scroll").offsetHeight];
  });
  resize.addEventListener("pointermove", (e) => {
    if (!dragFrom || !resize.hasPointerCapture(e.pointerId)) return;
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
    userHeight = Math.max(8 * rem, dragFrom[1] + e.clientY - dragFrom[0]);
    setLayout();
  });
  resize.addEventListener("pointerup", () => { dragFrom = null; resize.classList.remove("dragging"); });
  resize.addEventListener("dblclick", () => { userHeight = null; setLayout(); });

  function setFull(on) {
    root.classList.toggle("mu-pg-full", on);
    document.documentElement.classList.toggle("mu-pg-locked", on);
    fullToggle.setAttribute("aria-pressed", String(on));
    fullToggle.textContent = on ? "Leave full screen" : "Full screen";
    layout();
  }
  fullToggle.addEventListener("click", () => setFull(!root.classList.contains("mu-pg-full")));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && root.classList.contains("mu-pg-full")) setFull(false);
  });
  new ResizeObserver(layout).observe(outPane);
  setLayout();

  // ---- running ----
  // Run, or Cmd/Ctrl+Enter, runs the program in Pyodide on this page: what
  // it prints shows under the panes, and the mu line it raised on is
  // marked until the next edit. A run is stopped after 5 seconds.

  const mac = /Mac|iPhone|iPad/.test(navigator.platform);
  runBtn.title = `Run (${mac ? "⌘" : "Ctrl"}+Enter)`;
  function runProgram() {
    if (!runPy) return;
    runInfo.textContent = "running…";
    runBtn.disabled = true;
    // a moment for the page to show "running…" before the run holds it
    setTimeout(() => {
      const result = runPy(input.value);
      const [printed, err, line, ms] = result.toJs();
      result.destroy();
      runOut.textContent = printed;
      if (err) {
        const span = document.createElement("span");
        span.className = "mu-pg-error";
        span.textContent = err;
        runOut.append(span);
      } else if (!printed) {
        runOut.textContent = "(nothing printed)";
      }
      runInfo.textContent = `${err ? "failed" : "done"} in ${ms ? `${ms} ms` : "under 1 ms"}`;
      runLine = line ?? null;
      runBtn.disabled = false;
      layout();
    }, 20);
  }
  runBtn.addEventListener("click", runProgram);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && root.contains(document.activeElement) && e.target !== input) {
      e.preventDefault();
      runProgram();
    }
  });

  copy.addEventListener("click", async () => {
    await navigator.clipboard.writeText(python);
    copy.textContent = "Copied";
    setTimeout(() => (copy.textContent = "Copy the Python"), 1200);
  });

  update();

  // The status while Python loads: what it is at, and the bar under it.
  const say = (text, busy) => {
    $(".mu-pg-say").textContent = text;
    status.classList.toggle("mu-pg-busy", busy);
  };

  // Every download at once, counted for the bar: the bytes on the wire so
  // far, each file's Content-Length times the part of it decoded.
  const downloads = [];
  function shown() {
    const all = downloads.reduce((n, d) => n + d.sent, 0);
    const got = downloads.reduce((n, d) => n + d.sent * Math.min(1, d.got / (d.whole || Infinity)), 0);
    if (!all || downloads.some((d) => !d.sent)) return;
    const mb = (n) => (n / 1e6).toFixed(1);
    status.style.setProperty("--mu-pg-done", got / all);
    if (status.classList.contains("mu-pg-busy")) return;
    say(`Downloading Python: ${mb(got)} of ${mb(all)} MB`, false);
  }
  function download(url, whole) {
    const d = { sent: 0, got: 0, whole };
    downloads.push(d);
    return fetch(url).then(async (r) => {
      if (!r.ok) throw new Error(`${url.split("/").pop().split("?")[0]}: ${r.status}`);
      d.sent = +r.headers.get("content-length") || 1;
      // a file sent as it is: its length is its size
      if (!d.whole && !r.headers.get("content-encoding")) d.whole = d.sent;
      const reader = r.body.getReader();
      const chunks = [];
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        d.got += value.length;
        shown();
      }
      d.whole = d.got;
      shown();
      return new Blob(chunks);
    });
  }

  async function boot() {
    const fetched = Object.entries(PYODIDE_FILES).map(([f, n]) => download(PYODIDE + f, n));
    const zip = download(ZIP);
    const source = download(SIDE);
    await new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = PYODIDE + "pyodide.js";
      s.onload = resolve;
      s.onerror = () => reject(new Error("could not load Pyodide"));
      document.head.append(s);
    });
    await Promise.all([...fetched, zip, source]);
    performance.mark("mu-pg downloaded");
    say("Starting Python…", true);
    const py = await loadPyodide({ indexURL: PYODIDE });
    performance.mark("mu-pg python");
    say("Loading mu and pydsa…", true);
    await py.loadPackage("pygments");
    performance.mark("mu-pg pygments");
    py.unpackArchive(await (await zip).arrayBuffer(), "zip", { extractDir: "/home/pyodide/mu" });
    py.runPython(`import sys; sys.path.insert(0, "/home/pyodide/mu")`);
    performance.mark("mu-pg unpacked");
    py.runPython(await (await source).text(), { filename: "playground.py" });
    performance.mark("mu-pg ready");
    render = py.globals.get("render");
    runPy = py.globals.get("run");
    runBtn.disabled = false;
    say("", false);
    root.classList.add("mu-pg-ready");
    update();
  }

  boot().catch((err) => {
    say(`The compiler did not load (${err.message}).`, false);
    status.classList.add("mu-pg-error");
  });
})();
