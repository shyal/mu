# RFC 0001: Guards on parameters

Status: built in 0.22, 2026-11-30. The spec section "Guards on
parameters" is the reference. The differences from this draft:

- The head of a block lambda has its `->` after the parameters: `{(cap >=
  0! -inf, i < len weights! 0) ->`.
- The parameter is the first name in the condition that is not a builtin
  or a helper. It may be bound outside the function.
- A condition may read a parameter that comes later. All the parameters
  are bound before the first check.
- Several values go in brackets: `node! (0, 0)`.
- `!` is the token. Open questions 1, 2 and 3 are open: a parameter with a
  guard takes no type and no default value, and py2mu writes guards in the
  head.

## Summary

A parameter may have a condition and a value: `cap >= 0! -inf`. When
the function is called and the condition is false, the function returns
the value. When the condition is true, the next parameter is checked.
The body runs only when all conditions are true.

```python
# 0/1 knapsack
def knapsack(weights: [int], values: [int], capacity: int) -> int
  memo {
    (cap >= 0! -inf, i < len weights! 0)
      skip = mu(cap, i + 1)
      take = values[i] + mu(cap - weights[i], i + 1)
      max(skip, take)
  }(capacity, 0)
```

compiles to

```python
@cache
def _mu1(cap, i):
    if not (cap >= 0):
        return -inf
    if not (i < len(weights)):
        return 0
    skip = _mu1(cap, i + 1)
    take = values[i] + _mu1(cap - weights[i], i + 1)
    return max(skip, take)
```

## Motivation

The same function in 0.21 has its base cases in head guards:

```python
memo {
  (i, cap) -> cap < 0: -inf
           -> i == len weights: 0
    skip = mu(i + 1, cap)
    take = values[i] + mu(i + 1, cap - weights[i])
    max(skip, take)
}(0, capacity)
```

With a guard on each parameter:

- The condition is written where the parameter is declared. It tells the
  range of values for which the body runs: `cap >= 0`, `i < len weights`.
  It reads like a precondition.
- The head has one line, not one line for each base case.
- The parameter list and the guards do not repeat the names.

## Specification

### Form

A parameter of a `def`, a `memo` or a block lambda may be

    CONDITION! VALUE

CONDITION is one expression. VALUE is one expression, or several values
in a tuple, as in a head guard. `!` must have no space before it and a
space after it. `!=` is not changed: `!` followed by `=` is the
operator.

The parameter that the entry declares is the first name in CONDITION
that is not bound outside the function. In `i < len weights`, `weights`
is bound outside, so the parameter is `i`.

### Meaning

When the function is called:

1. The guards on the parameters are checked from left to right.
2. If a CONDITION is false, the function returns its VALUE. The guards
   after it are not checked.
3. Then the head guards (`-> guard: value`) are checked, in order.
4. Then the body runs.

A guard on a parameter returns a value. It does not raise an error. This
is the difference from a precondition in Eiffel (`require`), Ada
(`Pre =>`) or D (`in`), where a false condition is a fault.

### Where it is accepted

- `def f(n >= 0! 0)`
- `memo f(cap >= 0! -inf, i < n! 0)`
- `{(cap >= 0! -inf, i < n! 0) -> ...` and `{n >= 0! 0 -> ...`

A `memo` with cases (`| guard -> value`) takes no guards on parameters,
because it takes no types either.

## Known problems

1. **The condition is the opposite of a head guard.** A head guard gives
   the condition to return: `-> cap < 0: -inf`. A guard on a parameter
   gives the condition to continue: `cap >= 0! -inf`. A function may have
   both. The reader must see which form a condition is in before reading
   it. The `!` and the position in the parameter list are the only
   signals.
2. **The order of the checks is the order of the parameters.** In the
   knapsack, `cap` must be checked before `i`. The state
   (len weights, negative cap) must give `-inf`, not 0. If a function
   needs its checks in a different order, its parameters must move, and
   each call must change too. The workaround is a head guard.
3. **One condition with two parameters.** In `i < cap! 0` the first name
   is `i`, so the entry declares `i`, and `cap` must come before it in
   the list. If `cap` comes after it, mu gives an error.

## Open questions

1. **Types.** A parameter with a type and a guard has no form yet.
   Candidates: `cap: int >= 0! -inf` (the type, then the rest of the
   condition), or `cap: int ? cap >= 0! -inf`. The first form is shorter
   but `int >= 0` is not an expression.
2. **Default values.** `k = 0` and a guard on the same parameter.
3. **py2mu.** Does py2mu write `if not c: return v` at the start of a body
   as a guard on a parameter, or as a head guard? Head guards are written
   now. A change makes the round trip of the old solves different.
4. **The token.** `!` is a new token. Other candidates: `cap >= 0 else
   -inf`, which is longer but uses a Python word, and `cap >= 0 ?: -inf`.
