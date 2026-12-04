# Reference

Every form mu adds to Python, grouped by what it does. Each entry gives the
form, what it does, and a session in the REPL (`mu-repl`) that uses it.
Click the Python tab to see what mu compiles the session to. The tests run
every session on this page, so if an example here is wrong, the build
fails. `[spec]` takes you to the part of the spec that defines the form.

Anything not listed here is just Python, minus the colons: blocks are
marked by indentation, and a header has no colon at the end.

## Functions

How to write a function: its head, what it returns, and its base cases.

### `def name(p: T) -> R` { #def data-spec="functions" }

The last line of the body is the return value, so you don't write
`return`. If the body ends on an `if`, the last line of each branch is
returned. You can still write `return` when you want to leave early.

```mu-session
mu> def area(w: int, h: int) -> int
..    w * h
mu> area(3, 4)
12
```

### `class Name extends Base` { #class data-spec="classes" }

A class has its methods (defs) and its attributes (assignments). mu adds
`self` to every method for you, so you only write the real parameters.
`extends Base` is `class Name(Base)`. `__init__` returns nothing, and
neither does a def typed `-> none`.

```mu-session
mu> class Tally
..    def __init__(start: int)
..      self.n = start
..    def add(k: int) -> int
..      self.n += k
..      self.n
mu> Tally(1).add(2)
3
```

### `ret name = value` { #ret data-spec="functions" }

Assigns a name and makes it the return value. Then the function returns it
after its last line, and you never write `return res` at the bottom. In
`ret res, k = [], 0` the first name, `res`, is the one returned. A body
has one `ret` line at most, and it can't be inside a loop or an `if`.

```mu-session
mu> def decode(encoded: [int], first: int) -> [int]
..    ret res = [first]
..    for i in range len encoded
..      res <- encoded[i] ^ res[i]
mu> decode([1, 2, 3], 1)
[1, 0, 2, 1]
```

### `-> R, guard: value` { #guard data-spec="guards-in-a-head" }

A guard in the head of the function. If the guard is true, the function
returns the value. If not, it runs the body. So the base case of a
recursion goes right next to the parameters, and the body is just the
recurrence. With no return type there's no comma: `def fib(k) -> k < 2:
k`.

```mu-session
mu> def height(t) -> int, not t: 0
..    1 + max(height(t[0]), height(t[1]))
mu> height(((none, none), none))
2
```

### `-> guard: value` { #more-guards data-spec="guards-in-a-head" }

One more guard, on its own line under a head that already has one. The
guards are tried in order, and the body only runs when none of them are true.
The formatter lines up each `->` under the `->` of the head.

```mu-session
mu> def fib(k: int) -> int, k == 0: 0
..                  -> k == 1: 1
..    fib(k - 1) + fib(k - 2)
mu> fib(10)
55
```

### `(condition! value)` { #param-guard data-spec="guards-on-parameters" }

A guard on a parameter. The condition says which values the body runs for,
and for any other value the function returns the value after the `!`.
Think of it as the domain of the function, written on the parameter. The
guards are checked from left to right. `node! 0` returns 0 for an empty
node.

```mu-session
mu> def knapsack(weights: [int], values: [int], capacity: int) -> int
..    memo {(cap >= 0! -inf, i < len weights! 0) ->
..      max(mu(cap, i + 1), values[i] + mu(cap - weights[i], i + 1))
..    }(capacity, 0)
mu> knapsack([1, 3, 4], [15, 20, 30], 4)
35
mu> def size(t) -> int
..    {(node! 0) -> 1 + mu(node[0]) + mu(node[1])}(t)
mu> size(((none, none), none))
2
```

### `@decorator` { #decorator data-spec="decorators" }

Same as Python: it decorates the `def`, `memo` or `class` under it. After
the `@` you can write any mu expression. When you stack several, the one
nearest the `def` is applied first.

```mu-session
mu> from functools import cache
mu> @cache
..  def paths(r: int, c: int) -> int, r == 0 or c == 0: 1
..    paths(r - 1, c) + paths(r, c - 1)
mu> paths(2, 2)
6
```

### `[T]  {K: V}  T?  A -> B` { #types data-spec="types" }

Short types: `[T]` is a list, `{T}` a set, `{K: V}` a dict, `(A, B)` a
tuple, `T?` an `Optional`, `A -> B` a function, `char` a `str`, and `none`
is `None`. Any other name is left as it is.

```mu-session
mu> def f(xs: [int], seen: {int}, cost: {str: float}, p: (int, str), t: int?, key: int -> int) -> none
..    pass
```

### `yield x` { #yield data-spec="yield" }

Same as Python: a function with a `yield` in it is a generator. If the last
line of the body is a `yield`, the function returns nothing after it.

```mu-session
mu> def evens(n: int)
..    for i in 0..<n
..      if i % 2 == 0
..        yield i
mu> list(evens(7))
[0, 2, 4, 6]
```

## Recursion

How to write a recursion right where you call it, and cache it.

### `{x -> body}(arg)` { #block-lambda data-spec="block-lambdas" }

A lambda in braces, called on the spot. Inside the braces `mu` is the
lambda itself, so it can call itself. The body is one expression, or
several lines indented under `{x ->` and closed by a `}` at the indent of
the line that opened it. The last line is the value. The head takes a
guard too.

```mu-session
mu> {k -> k < 2 ? k : mu(k - 1) + mu(k - 2)}(10)
55
mu> def rob(nums: [int]) -> int
..    n = len nums
..    max({i -> i == n: 0, 0
..      s, t = mu(i + 1)
..      max(s, t), nums[i] + s
..    }(0))
mu> rob([2, 7, 9, 3, 1])
12
```

### `memo f(i) = | guard -> value` { #memo-cases data-spec="memoized-functions" }

A cached function, written as cases. Each case is `| guard -> value`, and
they're tried in order. `| -> value` matches everything. The def that has
a `memo` runs on a 1 GB stack, so a recursion 10^4 deep, or deeper, is
fine.

```mu-session
mu> def lcs(a: str, b: str) -> int
..    memo f(i, j) =
..      | i == len(a) or j == len(b) -> 0
..      | a[i] == b[j]               -> 1 + f(i + 1, j + 1)
..      |                            -> max(f(i + 1, j), f(i, j + 1))
..    f(0, 0)
mu> lcs("abcde", "ace")
3
```

### `memo f(i) -> guard: value` { #memo-body data-spec="memoized-functions" }

A cached function with a body. Its head is a `def` head, so it takes types
and guards, and the body can loop, collect and return like any other.

```mu-session
mu> def stairs(n: int) -> int
..    memo f(i) -> i >= n: int(i == n)
..      f(i + 1) + f(i + 2)
..    f(0)
mu> stairs(5)
8
```

### `memo {x -> body}(arg)` { #memo-lambda data-spec="block-lambdas" }

A block lambda, cached. `mu` is then the cached function. The body can be a
list of cases, same as under a `memo`.

```mu-session
mu> def longest(G: {int: [int]}) -> int
..    memo {n ->
..      | not G[n] -> 0
..      |          -> max for v in G[n]: 1 + mu(v)
..    }(0)
mu> longest({0: [1, 2], 1: [3], 2: [], 3: []})
2
```

## Loops

Marks on a loop target, to get the index, the running sum, or no name at
all. They work the same in a comprehension and in a fold.

### `for >i, x in xs` { #enumerate data-spec="loops" }

`>` marks the index: `i` is the index of each item `x`, so you don't need
`enumerate`. `for >i in xs` gives just the indices.

```mu-session
mu> xs = [3, 1, 4]
mu> [(i, x) for >i, x in xs]
[(0, 3), (1, 1), (2, 4)]
```

### `for <i, x in xs` { #reversed data-spec="loops" }

`<` marks the index too, but it runs from the last item back to the first.

```mu-session
mu> xs = [3, 1, 4]
mu> [i for <i in xs]
[2, 1, 0]
```

### `for +p in xs` { #running-sum data-spec="loops" }

`+` marks the running sum: `p` is the sum of the items up to and including
the current one. With `<` the sum starts from the right. So a prefix sum is
one mark, not a separate array.

```mu-session
mu> xs = [3, 1, 4]
mu> [p for +p in xs]
[3, 4, 8]
mu> [(i, p) for <i, +p in xs]
[(2, 4), (1, 5), (0, 8)]
```

### `for xs` { #no-name data-spec="loops" }

A loop that doesn't name its item. The item is `_`. So `for 0..<n` just
runs n times.

```mu-session
mu> n = 0
mu> for [3, 1, 4]
..    n += _
mu> n
8
```

## Assignment

Ways to bind names in fewer lines.

### `xs <- x`, `xs .` { #push-pop data-spec="push-and-pop" }

Push and pop: `xs <- x` is `xs.append(x)`, and `xs .` is `xs.pop()`. Both
work as the element of a comprehension, which is then just a loop on one
line.

```mu-session
mu> stack = []
mu> stack <- 1
mu> stack <- 2
mu> stack .
2
mu> stack
[1]
```

### `int(a), b = value` { #conversion data-spec="assignment" }

Wrap a target in a one-argument function, and the name is assigned, then
passed through the function. So parsing a line and converting its parts is
one line.

```mu-session
mu> int(id), ev, int(t) = "0:start:3".split ':'
mu> (id, ev, t)
(0, 'start', 3)
```

### `a * b = value` { #value-side data-spec="assignment" }

The left side of `=` can be a value, not a target. Its new names are bound
from the value on the right, then the side is evaluated. One new name takes
the whole value. Two or more unpack it, in the order they first appear.

```mu-session
mu> a * b = (6, 7)
42
```

### `a = f(b) = g(c)` { #chain data-spec="assignment" }

Sides chain from right to left: each value side is the value for the side
on its left. Read it from the right: take the smaller wall, that's `h`,
times the width is `area`, and `best` keeps the max.

```mu-session
mu> def most_water(hs: [int]) -> int
..    ret best = 0
..    for >i, l in hs
..      for >j, r in hs
..        best = max(best, area) = h * (j - i) = min(l, r)
mu> most_water([1, 8, 6, 2, 5, 4, 8, 3, 7])
49
```

### `m'` { #prime data-spec="assignment" }

A prime binds a name that's already bound, again. On a value side, `m'`
means this side binds `m` from the value on its right. Here `m` is the
lowest price so far, and `M` the best profit.

```mu-session
mu> def max_profit(prices: [int]) -> int
..    ret M, m = 0, inf
..    for p in prices
..      M = max(p - m', M) = min(m, p)
mu> max_profit([7, 1, 5, 3, 6, 4])
5
```

### `x = :f(y)` { #target-argument data-spec="the-target-as-the-first-argument" }

On the right of `x = `, `:f(y)` is `f(x, y)`: the target is the first
argument of the call. So `best = :max(n)` is `best = max(best, n)`, without
writing `best` twice.

```mu-session
mu> best = 3
mu> best = :max(8)
mu> best
8
```

### `a, b, c = 0` { #one-value data-spec="one-value-for-several-names" }

If the right side is one number, `inf`, `true`, `false` or `none`, every
name on the left gets it.

```mu-session
mu> a, b, c = 0
mu> [a, b, c]
[0, 0, 0]
```

### `x..`, `x...` { #repeat data-spec="one-value-for-several-names" }

Dots after an item on the right side repeat it, one copy per dot. Each copy
is written out again, so `[]..` is two separate lists, not the same list
twice. The copies have to give one value per name, and if they don't, mu
tells you.

```mu-session
mu> a, b, c, d, e = 0..., 1..
mu> [a, b, c, d, e]
[0, 0, 0, 1, 1]
mu> x, y = [].., 1..
syntax: line 1: 2 names, 4 values
```

## Dicts

Ways to build dicts.

### `{k: v}` { #rec data-spec="dicts" }

Every dict mu makes is a `Rec`: a `dict` whose keys are also attributes. So
`d.a` reads the key `'a'`. If a key has the same name as a dict method, the
method wins: `d.items` is still the method.

```mu-session
mu> d = {'a': 1}
mu> d.a
1
mu> d.b = 2
mu> d
{'a': 1, 'b': 2}
```

### `{:factory}` { #default-dict data-spec="default-dicts" }

Braces that start with a colon make a `defaultdict`. The factory is a name,
or a lambda that takes nothing.

```mu-session
mu> dd = {:list}
mu> dd[1].append(2)
mu> dict(dd)
{1: [2]}
mu> pair = {:() -> [0, 0]}
mu> pair['x'][1] += 5
mu> dict(pair)
{'x': [0, 5]}
```

### `{:factory: key op value for ...}` { #fill data-spec="default-dicts" }

A default dict, filled by a loop. For each item, `op value` is applied to
the entry at `key`. The operator is a push, `=`, or an augmented assignment
like `+=`. So grouping, counting and summing per key are all one line.

```mu-session
mu> dict({:list: c <- i for >i, c in "egg"})
{'e': [0], 'g': [1, 2]}
mu> dict({:int: c += 1 for c in "egg"})
{'e': 1, 'g': 2}
mu> dict({:set: b <- a for a, b in [(1, 2), (3, 2)]})
{2: {1, 3}}
```

### `D = {:int: key = f(D) for ...}` { #self-fill data-spec="default-dicts" }

A fill that reads the dict it's building. The items go in order, so each
one sees what the items before it wrote. That's a DP keyed by value: here,
the longest run of consecutive numbers.

```mu-session
mu> D = {:int: a = max(D[a - 1] + 1, D[a]) for a in [3, 4, -1, 5, 0, 4, 1, 5, 6]}
mu> max(D.values())
4
```

## Folds and searches

Ways to boil an iterable down to one value.

### `sum for x in xs: value` { #fold data-spec="folds" }

A fold: `sum`, `max`, `min` or `count`, then a `for`. `from e` gives the
starting value, which is also the answer when there are no items. `if cond`
skips items. `count` counts the items the condition is true for.

```mu-session
mu> xs = [3, -1, 4, -1, 5]
mu> sum for x in xs: x * x
52
mu> max from 0 for x in xs if x < 0: -x
1
mu> count for x in xs if x > 0
3
mu> count for xs if _ < 0
2
```

### `sum for x in xs` + block { #fold-block data-spec="folds" }

A fold with a block instead of `: value`. The block runs once per item, and
its last line is the value that gets folded in. Handy when each item needs
a couple of steps, like updating a count first.

```mu-session
mu> def subarrays(nums: [int], k: int) -> int
..    cnt = {:int}
..    cnt[0] = 1
..    sum for +p in nums
..      got = cnt[p - k]
..      cnt[p] += 1
..      got
mu> subarrays([1, 1, 1], 2)
2
```

### `sum f in xs` { #fold-name data-spec="folds" }

A fold that names a function instead of a loop. `f` is applied to each
item, the way a `by=` key is. `count` counts the items `f` is true for.

```mu-session
mu> sum len in ["ab", "cde"]
5
```

### `first k in lo..hi if pred` { #first data-spec="first-true" }

The smallest `k` in the range where `pred` is true. It's a binary search,
so `pred` has to be false, then true. If it's never true, you get one past
the end. On a line of its own, the test can be a block: its last line is
the test.

```mu-session
mu> first k in 0..100 if k * k >= 50
8
mu> def ship(weights: [int], days: int) -> int
..    first cap in max weights..sum weights
..      used, total = 1, 0
..      for w in weights
..        if total + w > cap
..          used, total = used + 1, 0
..        total += w
..      used <= days
mu> ship([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 5)
15
```

## Expressions

Shorter ways to write an expression.

### `lo..hi by s` { #range data-spec="ranges" }

A range. `lo..hi` includes `hi`, `lo..<hi` doesn't, and `by s` is the
step. With an inclusive end, mu goes one past `hi` in the direction of the
step, so counting down works too.

```mu-session
mu> 1..5
1..5
mu> list(1..10 by 3)
[1, 4, 7, 10]
mu> list(10..1 by -3)
[10, 7, 4, 1]
mu> 0..<4
0..3
```

### `2n` { #number-name data-spec="a-number-before-a-name" }

A number right before a name or a `(` multiplies, as in maths. The product
is one operand, and `**` binds tighter: `2x**2` is `2 * x ** 2`.

```mu-session
mu> n = 5
mu> 2n + 1
11
mu> 2(n - 1)
8
```

### `f x` { #bare-call data-spec="calls-without-brackets" }

A call with one argument can drop its brackets. It binds tighter than any
operator, so `len xs - 1` is `len(xs) - 1`.

```mu-session
mu> len "abc" - 1
2
```

### `x is name` { #is data-spec="tests-with-is" }

Asks whether `x` has the property `name`. If `name` is a helper or a def,
it's called on `x`. If nothing binds it, it's the `is` method of `x`: `c is
digit` is `c.isdigit()`. `none`, `true`, `false` and the builtins keep
Python's identity test.

```mu-session
mu> "7" is digit
true
mu> "x" is not upper
true
mu> def smalls(ts: [int]) -> int
..    def small(t) -> bool
..      t < 3
..    count for t in ts if t is small
mu> smalls([1, 5, 2])
2
```

### `c ? a : b` { #conditional data-spec="conditional" }

`a` if `c`, else `b`. The `?` binds last, and it nests to the right, so a
chain of them reads top to bottom. Python's `a if c else b` works too.

```mu-session
mu> x = -3
mu> x > 0 ? 'R' : x < 0 ? 'L' : '.'
'L'
```

### `x or d if v` { #or-if data-spec="or-if" }

`x`, or `d` if `x` equals `v`. `x` is only evaluated once. So `dp[n] or -1
if inf` gives -1 when nothing reached `n`.

```mu-session
mu> inf or -1 if inf
-1
mu> d = {'a': 3}
mu> d['a'] or 0 if none
3
```

### `x -> value`, `-> _` { #lambda data-spec="lambdas" }

A lambda. `(a, b) ->` takes two arguments, or one pair that it unpacks, and
`() ->` takes none. `-> value` doesn't name its parameter: one argument is
`_`, and several are the tuple `_`.

```mu-session
mu> list(map(x -> x * 2, [1, 2]))
[2, 4]
mu> sorted([(1, 'b'), (2, 'a')], key=-> _[1])
[(2, 'a'), (1, 'b')]
```

### `true false none inf` { #constants data-spec="lexical-structure" }

`True`, `False` and `None`, lowercase. `inf` is `math.inf`, and mu imports
it for you.

```mu-session
mu> [true, false, none, -inf]
[True, False, None, -inf]
```

## Calls

Calls that do more than the Python functions they're named after.

### `sort(xs, by=key)` { #by data-spec="keyed-calls" }

`sort`, `max`, `min`, `nlargest`, `nsmallest` and `groupby` take `by=`,
which is Python's `key=`. A function is used as the key. Anything else is
indexed by the item, so you can rank items by their entries in a list, a
dict or a string.

```mu-session
mu> words = ["pear", "fig", "banana"]
mu> sort(words, by=len)
['fig', 'pear', 'banana']
mu> sort(words, by=w -> w[-1])
['banana', 'fig', 'pear']
mu> max(0, 2, by=[5, 1, 9])
2
```

### `filter(xs, by=f)` { #filter data-spec="calls-with-special-meaning" }

The items `f` is true for, as a list. `by=` works the same as for `sort`.

```mu-session
mu> filter(0..<10, by=x -> x % 3 == 0)
[0, 3, 6, 9]
```

### `scan(op, xs)` { #scan data-spec="calls-with-special-meaning" }

The running fold of `xs`, as Python's `accumulate`. The operator is any
binary operator, written bare, or a function. `type=list` gives a list,
`initial=v` starts from `v`, and `reverse=True` folds from the right.

```mu-session
mu> list(scan(+, [1, 2, 3, 4]))
[1, 3, 6, 10]
mu> scan(max, [3, 1, 4, 1, 5], type=list)
[3, 3, 4, 4, 5]
mu> scan(+, [1, 2, 3], initial=0, type=list)
[0, 1, 3, 6]
mu> scan(+, [1, 2, 3], reverse=True, type=list)
[6, 5, 3]
```

### `diff(op, xs)` { #diff data-spec="calls-with-special-meaning" }

`scan` undone. You get the first item, then `op(item, the item before it)`
for every item after that. It takes the same arguments as `scan`. So
`diff(-, scan(+, xs))` gives you `xs` back. `initial=v` is the item
before the first, as in `scan`, so the first item is `op(xs[0], v)`.

```mu-session
mu> diff(-, [1, 3, 6, 10], type=list)
[1, 2, 3, 4]
mu> diff(>, [1, 3, 5, 4, 6], type=list)
[1, True, True, False, True]
mu> diff(>, [1, 3, 5, 4, 6], initial=-inf, type=list)
[True, True, True, False, True]
```

### `ceil(a / b)`, `floor(a / b)` { #ceil-floor data-spec="calls-with-special-meaning" }

Integer division, rounded up or down. It's done in integers, so it's exact
for any size of number, with no float in between.

```mu-session
mu> ceil(7 / 2)
4
mu> floor(7 / 2)
3
```

### `counter(xs)` { #counter data-spec="calls-with-special-meaning" }

Just `Counter(xs)`, and mu adds the import.

```mu-session
mu> counter("hello").most_common(1)
[('l', 2)]
```
