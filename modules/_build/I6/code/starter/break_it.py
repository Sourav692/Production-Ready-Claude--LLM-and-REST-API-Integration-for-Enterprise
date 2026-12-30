"""Do your tests notice a bug? This program builds bugs into copies of agent.py and runs test_agent.py on each.

python break_it.py        your files are not changed"""
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent

# [bugs]
# name: (code in agent.py, what we put in its place)
BUGS = {
    "Claude hears the internal error": ("UNKNOWN if call.writes else BROKEN", "str(e)"),
    "a failed tool looks like a success": ('"is_error": call.error is not None}', '"is_error": False}'),
    "no limit for turns": ("if run.turns >= limits.turns:", "if False:"),
    "one turn too many": ("if run.turns >= limits.turns:", "if run.turns > limits.turns:"),
    "lookups one after the other": ("return await asyncio.gather(*(run_tool(tools, block, run) for block in wanted))",
                                    "return [await run_tool(tools, block, run) for block in wanted]"),
    "one result is lost": ("results = await run_all(by_name, wanted, run)",
                           "results = (await run_all(by_name, wanted, run))[:1]"),
    "a cut-off answer is simply asked again": ('if e.reason != "schema_enforcement_failed":',
                                               'if e.reason not in ("schema_enforcement_failed", "max_tokens"):'),
}
# [/bugs]


# [run]
def failing_tests(old: str = "", new: str = "", folder: Path = HERE) -> list[str]:
    """Run test_agent.py on a copy in which old is replaced. Gives the names of the tests that fail."""
    code = (folder / "agent.py").read_text(encoding="utf-8")
    assert old in code, f"agent.py has no line with {old!r}"
    with tempfile.TemporaryDirectory() as copy:
        for path in folder.glob("*.py"):
            shutil.copy(path, copy)
        Path(copy, "agent.py").write_text(code.replace(old, new), encoding="utf-8")
        done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_agent.py"],
                              cwd=copy, capture_output=True, text=True, timeout=60)
    if done.returncode not in (0, 1):  # 1: some tests failed. Everything else is not an answer
        raise RuntimeError(done.stdout + done.stderr)
    return re.findall(r"^FAILED test_agent\.py::(\w+)", done.stdout, re.M)
# [/run]


def main() -> None:
    if broken := failing_tests():
        sys.exit(f"First repair these tests, they fail on the unchanged code: {', '.join(broken)}")
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(lambda bug: failing_tests(*bug), BUGS.values()))
    for name, tests in zip(BUGS, found):
        print(f"{'caught' if tests else 'MISSED':<8}{name:<40}{', '.join(tests)}")
    sys.exit(0 if all(found) else 1)


if __name__ == "__main__":
    main()
