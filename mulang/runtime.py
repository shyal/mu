"""The helpers mu pastes into its Python, as plain Python.

The transpiler pastes the source of each helper a mu file uses into its
Python (RUNTIME in helpers.py reads it from here), so each one stands
alone: nothing from the rest of mulang, and only the imports RUNTIME
lists for it. The comment above a helper is its one-line description in
the IDE. diff undoes scan: `diff(-, scan(+, xs))` is xs. initial means
the same on both: the value before the first item.
"""

import threading


# A list of rows that also takes a (row, col) pair as an index.
class Grid(list):
    """A list of rows that also takes a (row, col) pair as an index."""

    def __getitem__(self, k):
        if type(k) is tuple:
            return list.__getitem__(self, k[0])[k[1]]
        return list.__getitem__(self, k)

    def __setitem__(self, k, v):
        if type(k) is tuple:
            list.__getitem__(self, k[0])[k[1]] = v
        else:
            list.__setitem__(self, k, v)


# A dict that also gives its keys as attributes: d.k is d["k"].
class Rec(dict):
    """A dict that also gives its keys as attributes: d.k is d["k"]."""

    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k) from None

    def __setattr__(self, k, v):
        self[k] = v

    def __delattr__(self, k):
        try:
            del self[k]
        except KeyError:
            raise AttributeError(k) from None


# Memoise fn on its arguments, in pure Python, so deep recursion fits.
def cache(fn):
    """Memoise fn on its arguments. Pure Python, so a deep memo recursion
    is not cut short by the C recursion limit of Python 3.12 and 3.13."""
    memo = {}

    def cached(*args, **kwargs):
        key = (args, tuple(sorted(kwargs.items()))) if kwargs else args
        if key not in memo:
            memo[key] = fn(*args, **kwargs)
        return memo[key]

    cached.__name__, cached.__doc__, cached.__wrapped__ = fn.__name__, fn.__doc__, fn
    return cached


# Run fn on a thread with a 1 GB stack, so deep memo recursion fits.
def deep(fn):
    """Run fn on a thread with a 1 GB stack, so deep memo recursion fits."""
    out, err = [], []

    def target():
        try:
            out.append(fn())
        except BaseException as e:
            err.append(e)

    threading.stack_size(1 << 30)
    t = threading.Thread(target=target)
    t.start()
    t.join()
    if err:
        raise err[0]
    return out[0]


# A key for sort, max and min: a function as it is, anything else indexed.
def _by(key):
    return key if callable(key) else key.__getitem__


# scan(op, xs): the running fold; initial is the start, written out first.
def _scan(op, xs, initial=None, reverse=False):
    if reverse:  # fold from the right, then read the result left to right
        yield from reversed(list(_scan(op, list(xs)[::-1], initial)))
        return
    it = iter(xs)
    if initial is None:
        for initial in it:  # no initial: the first item is the start
            break
        else:
            return  # no items
    total = initial
    yield total  # the start is written out: initial makes it one item longer
    for x in it:
        total = op(total, x)
        yield total


# diff(op, xs): op(item, the item before it); initial is the item before the first.
def _diff(op, xs, initial=None, reverse=False):
    if reverse:  # from the right, then read the result left to right
        yield from reversed(list(_diff(op, list(xs)[::-1], initial)))
        return
    it = iter(xs)
    if initial is None:
        for initial in it:  # no initial: the first item is written out as it is
            yield initial
            break
    prev = initial
    for x in it:
        yield op(x, prev)
        prev = x


# x is f: a function applied to x, anything else the identity test.
def _is(x, f):
    if callable(f) and not isinstance(f, type):
        return f(x)
    return x is f


# key applied to each item of xs: a function called, anything else indexed.
def _each(key, xs):
    f = _by(key)
    return [f(x) for x in xs]


# d[k].append(v) for each pair (k, v); returns d.
def _pushed(d, pairs):
    for k, v in pairs:
        d[k].append(v)
    return d


# d[k].add(v) for each pair (k, v); returns d.
def _added(d, pairs):
    for k, v in pairs:
        d[k].add(v)
    return d


# d[k] = op(d[k], v) for each pair (k, v); returns d.
def _updated(d, pairs, op):
    for k, v in pairs:
        d[k] = op(d[k], v)
    return d


# d[k] = v for each pair (k, v); returns d.
def _stored(d, pairs):
    for k, v in pairs:
        d[k] = v
    return d
