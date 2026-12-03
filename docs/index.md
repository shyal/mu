# mu

--8<-- "README.md:intro"

## Overview

Everything mu adds to Python, grouped by what it does. Click a form to see
its entry in the [Reference](reference.md): what it does, an example, and
the Python it compiles to.

<div class="mu-overview" markdown>

| | |
|---|---|
| Functions | [`def`](reference.md#def), [`class`](reference.md#class), [`ret`](reference.md#ret), [`-> R, guard: value`](reference.md#guard), [`-> guard: value`](reference.md#more-guards), [`condition! value`](reference.md#param-guard), [`@decorator`](reference.md#decorator), [types](reference.md#types), [`yield`](reference.md#yield) |
| Recursion | [`{x -> body}(arg)`](reference.md#block-lambda), [`memo f(i) =`](reference.md#memo-cases), [`memo f(i) ->`](reference.md#memo-body), [`memo {x -> body}`](reference.md#memo-lambda) |
| Loops | [`for >i, x`](reference.md#enumerate), [`for <i, x`](reference.md#reversed), [`for +p`](reference.md#running-sum), [`for xs`](reference.md#no-name) |
| Assignment | [`xs <- x`, `xs .`](reference.md#push-pop), [`int(a) = s`](reference.md#conversion), [`a * b = value`](reference.md#value-side), [`a = f(b) = g(c)`](reference.md#chain), [`m'`](reference.md#prime), [`x = :f(y)`](reference.md#target-argument), [`a, b = 0`](reference.md#one-value), [`x..`](reference.md#repeat) |
| Dicts | [`{k: v}`](reference.md#rec), [`{:factory}`](reference.md#default-dict), [`{:list: k <- v for ...}`](reference.md#fill), [`D = {:int: ... D ...}`](reference.md#self-fill) |
| Folds and searches | [`sum for x in xs: value`](reference.md#fold), [fold with a block](reference.md#fold-block), [`sum f in xs`](reference.md#fold-name), [`first k in lo..hi if pred`](reference.md#first) |
| Expressions | [`lo..hi by s`](reference.md#range), [`2n`](reference.md#number-name), [`f x`](reference.md#bare-call), [`x is name`](reference.md#is), [`c ? a : b`](reference.md#conditional), [`x or d if v`](reference.md#or-if), [`x -> value`](reference.md#lambda), [`true false none inf`](reference.md#constants) |
| Calls | [`sort(xs, by=key)`](reference.md#by), [`filter(xs, by=f)`](reference.md#filter), [`scan(op, xs)`](reference.md#scan), [`diff(op, xs)`](reference.md#diff), [`ceil(a / b)`](reference.md#ceil-floor), [`counter(xs)`](reference.md#counter) |

</div>

To see the forms in real code, the [Solves](solves.md) are LeetCode
problems solved in mu, each next to its Python.

To try a form, type it in the [Playground](playground.md): mu on the
left, its Python on the right as you type.

--8<-- "README.md:use"
