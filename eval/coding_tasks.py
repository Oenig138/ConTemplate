"""Coding tasks and their hidden checks. The checks are never sent to a model.

tests/test_tasks.py runs every check against a reference solution.
"""

from __future__ import annotations

from pydantic import BaseModel


class CodingTask(BaseModel):
    function: str
    text: str
    checks: str


CODING: list[CodingTask] = [
    CodingTask(
        function="merge_intervals",
        text="Write `merge_intervals(intervals)`. It takes a list of half-open integer "
        "intervals (start, end) in any order and returns a sorted list of disjoint "
        "(start, end) tuples covering the same integers. Touching intervals merge, and "
        "empty intervals (start >= end) are ignored. Do not modify the input.",
        checks="""
assert merge_intervals([]) == []
assert merge_intervals([(5, 7), (1, 3), (3, 5)]) == [(1, 7)]
assert merge_intervals([(1, 10), (2, 3), (12, 13)]) == [(1, 10), (12, 13)]
assert merge_intervals([(4, 4), (9, 2)]) == []
assert merge_intervals([(1, 2), (2, 2), (3, 4)]) == [(1, 2), (3, 4)]
data = [(3, 4), (1, 2)]
merge_intervals(data)
assert data == [(3, 4), (1, 2)]
""",
    ),
    CodingTask(
        function="parse_duration",
        text="Write `parse_duration(s)`. It converts strings such as '1h30m', '45s' or "
        "'2d4h' to whole seconds. Units are d, h, m and s; each may appear at most once "
        "and they must appear in that order. Raise ValueError for anything else, "
        "including empty strings, spaces, signs and missing numbers.",
        checks="""
assert parse_duration('1h30m') == 5400
assert parse_duration('45s') == 45
assert parse_duration('2d4h') == 187200
assert parse_duration('1d1h1m1s') == 90061
assert parse_duration('0s') == 0
for bad in ['', '30m1h', '1h1h', '5', 'h', '-1h', '1h 30m', '1.5h', '1H', '1h\\n']:
    try:
        parse_duration(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
""",
    ),
    CodingTask(
        function="roman_to_int",
        text="Write `roman_to_int(s)`. It returns the value of a Roman numeral from 1 to "
        "3999 in standard form, using uppercase letters. Return None for any string that "
        "is not a valid standard numeral, such as 'IIII', 'VX', 'IC' or ''.",
        checks="""
good = {'I': 1, 'IV': 4, 'XIV': 14, 'XC': 90, 'MCMXCIV': 1994, 'MMMCMXCIX': 3999, 'CDXLIV': 444}
for k, v in good.items():
    assert roman_to_int(k) == v, k
for bad in ['', 'IIII', 'VX', 'IC', 'VV', 'IXI', 'MMMM', 'iv', 'IIV', 'XCX', 'A', 'IV\\n']:
    assert roman_to_int(bad) is None, bad
""",
    ),
    CodingTask(
        function="make_cache",
        text="Write `make_cache(capacity, ttl)`. It returns an object with "
        "`get(key, now)` and `put(key, value, now)`. An entry expires when "
        "now - put_time >= ttl. `get` returns None for missing or expired keys. When a "
        "new key would exceed capacity, first drop expired entries, then evict the least "
        "recently used entry if still necessary. Successful gets and all puts count as "
        "use. Putting an existing key replaces its value and restarts its ttl.",
        checks="""
c = make_cache(2, 10)
c.put('a', 1, 0); c.put('b', 2, 1)
assert c.get('a', 2) == 1
c.put('c', 3, 3)
assert c.get('b', 4) is None and c.get('a', 4) == 1 and c.get('c', 4) == 3
assert c.get('a', 9) == 1 and c.get('a', 10) is None
d = make_cache(2, 10)
d.put('old', 1, 0); d.put('new', 2, 5)
assert d.get('old', 9) == 1
d.put('x', 3, 11)
assert d.get('new', 12) == 2 and d.get('x', 12) == 3
e = make_cache(1, 10)
e.put('k', 1, 0); e.put('k', 2, 9)
assert e.get('k', 15) == 2 and e.get('k', 19) is None
""",
    ),
    CodingTask(
        function="calculate",
        text="Write `calculate(expr)`. It evaluates an integer expression string with +, "
        "-, *, /, parentheses, spaces and unary minus. Division truncates toward zero. "
        "Unary minus may be repeated or follow an operator, as in '2*-3' or '--4'. "
        "Results must be exact for very large integers. Do not use eval or exec.",
        checks="""
assert calculate('1 + 2 * 3') == 7
assert calculate('(1+2)*3') == 9
assert calculate('-7/2') == -3
assert calculate('7/-2') == -3
assert calculate('2*-3') == -6
assert calculate('--4') == 4
assert calculate('10-3-2') == 5
assert calculate('100/10/5') == 2
assert calculate('-(2+3)*2') == -10
assert calculate('100000000000000000001/1') == 100000000000000000001
""",
    ),
    CodingTask(
        function="order_tasks",
        text="Write `order_tasks(tasks, deps)`. `tasks` is a list of unique strings and "
        "`deps` a list of (before, after) pairs, possibly with duplicates. Return the "
        "lexicographically smallest order that respects every pair, or None if there is "
        "a cycle.",
        checks="""
assert order_tasks([], []) == []
assert order_tasks(['c', 'b', 'a'], []) == ['a', 'b', 'c']
assert order_tasks(['a', 'b', 'c'], [('c', 'a')]) == ['b', 'c', 'a']
assert order_tasks(['a', 'b', 'c'], [('c', 'a'), ('c', 'a')]) == ['b', 'c', 'a']
assert order_tasks(['a', 'b'], [('a', 'b'), ('b', 'a')]) is None
assert order_tasks(['a'], [('a', 'a')]) is None
assert order_tasks(['a', 'b', 'c', 'd'], [('d', 'a'), ('b', 'c')]) == ['b', 'c', 'd', 'a']
""",
    ),
    CodingTask(
        function="split_csv_line",
        text="Write `split_csv_line(line)` without using the csv module. It splits one "
        "CSV record on commas and returns a list of strings. A field may be wrapped in "
        "double quotes, in which case it can contain commas, and a doubled quote means a "
        "literal quote. Spaces are preserved. An empty line gives ['']. Raise ValueError "
        "for an unterminated quoted field or for text after a closing quote.",
        checks='''
assert split_csv_line('') == ['']
assert split_csv_line('a,b,,c,') == ['a', 'b', '', 'c', '']
assert split_csv_line('"a,b",c') == ['a,b', 'c']
assert split_csv_line('"he said ""hi""",x') == ['he said "hi"', 'x']
assert split_csv_line('"",""') == ['', '']
assert split_csv_line(' a , b ') == [' a ', ' b ']
for bad in ['"abc', '"a"b,c', '"a""']:
    try:
        split_csv_line(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
''',
    ),
    CodingTask(
        function="compare_versions",
        text="Write `compare_versions(a, b)`. It compares two valid Semantic Versioning "
        "2.0.0 strings by precedence and returns -1, 0 or 1. Handle pre-release "
        "identifiers and ignore build metadata, as the specification requires.",
        checks="""
order = ['1.0.0-alpha', '1.0.0-alpha.1', '1.0.0-alpha.beta', '1.0.0-beta', '1.0.0-beta.2',
         '1.0.0-beta.11', '1.0.0-rc.1', '1.0.0', '1.0.1', '1.2.0', '1.10.0', '2.0.0']
for i, x in enumerate(order):
    for j, y in enumerate(order):
        assert compare_versions(x, y) == (i > j) - (i < j), (x, y)
assert compare_versions('1.0.0+build.1', '1.0.0+build.2') == 0
assert compare_versions('1.0.0+a-b', '1.0.0') == 0
assert compare_versions('1.0.0-1', '1.0.0-a') == -1
assert compare_versions('1.0.0-a-b', '1.0.0-a') == 1
""",
    ),
    CodingTask(
        function="add_months",
        text="Write `add_months(d, n)`. `d` is a datetime.date and `n` any integer, "
        "possibly negative. Return the date n months later. If the day does not exist in "
        "the target month, use that month's last day. If d is the last day of its month, "
        "the result must also be the last day of its month.",
        checks="""
from datetime import date as D
assert add_months(D(2024, 1, 31), 1) == D(2024, 2, 29)
assert add_months(D(2023, 1, 30), 1) == D(2023, 2, 28)
assert add_months(D(2023, 2, 28), 1) == D(2023, 3, 31)
assert add_months(D(2024, 2, 28), 1) == D(2024, 3, 28)
assert add_months(D(2024, 4, 30), -2) == D(2024, 2, 29)
assert add_months(D(2024, 1, 15), -1) == D(2023, 12, 15)
assert add_months(D(2024, 12, 15), 13) == D(2026, 1, 15)
assert add_months(D(2024, 5, 5), 0) == D(2024, 5, 5)
""",
    ),
    CodingTask(
        function="min_window",
        text="Write `min_window(s, t)`. It returns the shortest substring of s that "
        "contains every character of t, counting repeats. If several are equally short, "
        "return the leftmost. Return '' if there is none or t is empty. It must run in "
        "linear time.",
        checks="""
assert min_window('ADOBECODEBANC', 'ABC') == 'BANC'
assert min_window('a', 'aa') == ''
assert min_window('aa', 'aa') == 'aa'
assert min_window('abc', '') == ''
assert min_window('abXba', 'ab') == 'ab'
assert min_window('xaybz', 'zb') == 'bz'
big = 'a' * 200000 + 'b'
assert min_window(big, 'ab') == 'ab'
assert min_window(big, 'a' * 100000 + 'b') == 'a' * 100000 + 'b'
""",
    ),
    CodingTask(
        function="glob_match",
        text="Write `glob_match(pattern, s)` without using re, fnmatch or glob. It "
        "returns whether the whole string matches. '*' matches any run of characters, "
        "'?' exactly one, and '[abc]', '[a-z]' or '[!a-z]' one character from (or "
        "outside) a set. A backslash makes the next character literal. Patterns are "
        "always well formed. It must stay fast for patterns with many stars.",
        checks="""
assert glob_match('', '') and not glob_match('', 'a')
assert glob_match('*', '') and glob_match('a*c', 'abbbc') and not glob_match('a*c', 'abbb')
assert glob_match('?b', 'ab') and not glob_match('?', '')
assert glob_match('[a-c]x', 'bx') and not glob_match('[a-c]x', 'dx')
assert glob_match('[!a-c]', 'd') and not glob_match('[!a-c]', 'a')
assert glob_match('\\\\*', '*') and not glob_match('\\\\*', 'a')
assert glob_match('*.[ch]', 'main.c') and not glob_match('*.[ch]', 'main.o')
assert not glob_match('*a' * 25 + 'b', 'a' * 300)
""",
    ),
    CodingTask(
        function="wrap_text",
        text="Write `wrap_text(text, width)` without using textwrap. Split the text into "
        "words on whitespace and return a list of lines, each holding as many words as "
        "fit in `width` characters with single spaces between them. A word longer than "
        "`width` is broken into pieces of `width` characters; it starts on a new line, "
        "and following words may share the line with its last piece. Empty text gives [].",
        checks="""
assert wrap_text('', 5) == []
assert wrap_text('  \\n ', 5) == []
assert wrap_text('the quick brown fox', 9) == ['the quick', 'brown fox']
assert wrap_text('a  b\\tc', 5) == ['a b c']
assert wrap_text('abcdefgh', 3) == ['abc', 'def', 'gh']
assert wrap_text('hi abcdefgh x', 5) == ['hi', 'abcde', 'fgh x']
assert wrap_text('abcdef g', 3) == ['abc', 'def', 'g']
""",
    ),
]

PILOT_CODING: list[CodingTask] = [
    CodingTask(
        function="run_length",
        text="Write `run_length(s)`. It returns a list of (character, count) tuples for "
        "each run of equal characters in s, in order.",
        checks="""
assert run_length('') == []
assert run_length('aabccc') == [('a', 2), ('b', 1), ('c', 3)]
""",
    ),
]
