import json
import os
import tempfile

from harness import cli

BIN = "/app/wordfreq"


def run(*args, stdin=None):
    return cli(BIN, *args, stdin=stdin)


def lines(res):
    return [l for l in res.stdout.splitlines() if l.strip()]


def write(text):
    fd, path = tempfile.mkstemp(suffix=".txt")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    return path


def test_executable_exists():
    assert os.access(BIN, os.X_OK)


def test_basic_stdin_counts_and_format():
    res = run(stdin="the cat and the hat")
    assert res.returncode == 0
    assert lines(res)[0] == "2\tthe"
    assert lines(res)[1:] == ["1\tand", "1\tcat", "1\that"]


def test_case_insensitive_and_lowercase_output():
    res = run(stdin="Apple apple APPLE banana")
    assert lines(res)[0] == "3\tapple"


def test_non_letters_split_words():
    res = run("--top", "0", stdin="don't stop-me now2day año")
    words = sorted(l.split("\t")[1] for l in lines(res))
    assert words == sorted(["don", "t", "stop", "me", "now", "day", "a", "o"])


def test_default_top_is_ten():
    text = " ".join(chr(97 + i) * 2 for i in range(15))  # aa bb cc ... 15 distinct words
    res = run(stdin=text)
    assert len(lines(res)) == 10


def test_top_n_and_top_zero():
    text = "a b c d e f g h i j k l"
    assert len(lines(run("--top", "3", stdin=text))) == 3
    assert len(lines(run("--top", "0", stdin=text))) == 12


def test_tie_break_alphabetical():
    res = run(stdin="pear apple pear apple fig")
    assert lines(res) == ["2\tapple", "2\tpear", "1\tfig"]


def test_min_length():
    res = run("--min-length", "4", stdin="a an the tree trees tree")
    assert lines(res) == ["2\ttree", "1\ttrees"]


def test_stopwords_file_with_comments_and_case():
    sw = write("# common words\nThe\n\nand\n")
    res = run("--stopwords", sw, stdin="the cat and THE hat")
    assert lines(res) == ["1\tcat", "1\that"]


def test_multiple_files_combined():
    f1, f2 = write("red blue"), write("blue green blue")
    res = run(f1, f2)
    assert lines(res)[0] == "3\tblue"
    assert sorted(lines(res)[1:]) == ["1\tgreen", "1\tred"]


def test_options_before_files():
    f1 = write("x y x")
    res = run("--top", "1", f1)
    assert lines(res) == ["2\tx"]


def test_json_output():
    res = run("--json", stdin="b a b")
    assert res.returncode == 0
    assert json.loads(res.stdout) == [{"word": "b", "count": 2}, {"word": "a", "count": 1}]


def test_empty_input():
    res = run(stdin="123 !!! ---")
    assert res.returncode == 0 and res.stdout.strip() == ""
    res = run("--json", stdin="")
    assert res.returncode == 0 and json.loads(res.stdout) == []


def test_missing_file_is_error():
    res = run("/nonexistent/file.txt")
    assert res.returncode == 2
    assert res.stderr.strip()


def test_bad_top_is_error():
    for bad in ("-1", "abc", "1.5"):
        res = run("--top", bad, stdin="a")
        assert res.returncode == 2, bad


def test_unknown_option_is_error():
    assert run("--frobnicate", stdin="a").returncode == 2


def test_large_input_is_fast():
    text = ("lorem ipsum dolor sit amet " * 40000)
    res = cli(BIN, stdin=text, timeout=20)
    assert lines(res)[0].endswith("\tamet")
