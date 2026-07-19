"""The calculator and the reference implementation must agree.

`docs/breakeven.html` reimplements `gateway.economics` in JavaScript so it can
run as a single file with no server and no dependencies. That duplication is a
deliberate trade -- an artifact that cannot rot is worth one copy of forty lines
of arithmetic -- but a silent divergence between the page a reader trusts and
the module the tests cover would be worse than either.

So this extracts the marked pure-maths block out of the HTML, runs it under
node, and diffs every field against Python. It rides the existing pytest gate
rather than adding a sixth CI gate, and skips cleanly where node is absent.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from gateway.economics import CascadeParams, breakeven_price_ratio, evaluate

REPO_ROOT = Path(__file__).resolve().parent.parent
CALCULATOR = REPO_ROOT / "docs" / "breakeven.html"
START, END = "// ===== MATH START =====", "// ===== MATH END ====="

# (theta_cheap, theta_strong, recall, fpr, price_ratio, verify_ratio, correlation)
CASES = {
    "perfect_nested": (0.7, 0.9, 1.0, 0.0, 10.0, 0.0, 1.0),
    "independent": (0.7, 0.9, 1.0, 0.0, 10.0, 0.0, 0.0),
    "the_trap": (0.4, 0.95, 0.2, 0.05, 2.5, 0.0, 1.0),
    "judge_costs_as_much": (0.6, 0.92, 0.85, 0.08, 6.0, 6.0, 1.0),
    "escalates_everything": (0.05, 0.9, 1.0, 1.0, 5.0, 0.0, 1.0),
    "half_correlated": (0.55, 0.88, 0.6, 0.12, 4.0, 0.3, 0.5),
    "cheap_model_is_perfect": (1.0, 1.0, 0.5, 0.1, 3.0, 0.0, 1.0),
    "cheap_model_is_useless": (0.0, 0.9, 0.9, 0.1, 3.0, 0.2, 1.0),
}

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None, reason="node not available to run the calculator's JavaScript"
)


def extract_math() -> str:
    source = CALCULATOR.read_text(encoding="utf-8")
    assert START in source and END in source, "the maths sentinels are gone from breakeven.html"
    return source.split(START, 1)[1].split(END, 1)[0]


def run_in_node(cases: dict) -> dict:
    script = f"""
{extract_math()}
const cases = {json.dumps(cases)};
const out = {{}};
for (const [name, c] of Object.entries(cases)) {{
  const p = {{tc: c[0], ts: c[1], r: c[2], f: c[3], k: c[4], v: c[5], rho: c[6]}};
  const o = evaluate(p);
  const be = breakevenPriceRatio(p);
  out[name] = {{
    escalation_rate: o.esc,
    solve_rate: o.solve,
    cost_per_request: o.cost,
    cost_per_solved_task: isFinite(o.cpst) ? o.cpst : null,
    verifier_precision: o.precision,
    breakeven: be
  }};
}}
console.log(JSON.stringify(out));
"""
    result = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, check=False, cwd=REPO_ROOT
    )
    assert result.returncode == 0, f"node failed:\n{result.stderr}"
    return json.loads(result.stdout)


def python_results(cases: dict) -> dict:
    out = {}
    for name, values in cases.items():
        params = CascadeParams(
            theta_cheap=values[0],
            theta_strong=values[1],
            recall=values[2],
            false_positive_rate=values[3],
            price_ratio=values[4],
            verify_ratio=values[5],
            correlation=values[6],
        )
        outcome = evaluate(params)
        cpst = outcome.cost_per_solved_task
        out[name] = {
            "escalation_rate": outcome.escalation_rate,
            "solve_rate": outcome.solve_rate,
            "cost_per_request": outcome.cost_per_request,
            "cost_per_solved_task": cpst if cpst != float("inf") else None,
            "verifier_precision": outcome.verifier_precision,
            "breakeven": breakeven_price_ratio(params),
        }
    return out


@pytest.mark.parametrize("case_name", list(CASES))
def test_calculator_agrees_with_reference(case_name):
    case = {case_name: CASES[case_name]}
    from_js = run_in_node(case)[case_name]
    from_py = python_results(case)[case_name]

    assert from_js.keys() == from_py.keys()
    for field, py_value in from_py.items():
        js_value = from_js[field]
        if py_value is None or js_value is None:
            assert js_value == py_value, (
                f"{case_name}.{field}: JS {js_value!r} vs Python {py_value!r}"
            )
        else:
            assert js_value == pytest.approx(py_value, rel=1e-12, abs=1e-12), (
                f"{case_name}.{field}: JS {js_value!r} vs Python {py_value!r}"
            )


def test_the_sentinels_still_delimit_real_code():
    # A guard against the check silently going dark: if someone removes the
    # functions but leaves the markers, every case above would still "pass"
    # against an empty script -- node would just fail, but make the intent
    # explicit anyway.
    math = extract_math()
    for symbol in ("function evaluate", "function breakevenPriceRatio", "solveGivenCheapWrong"):
        assert symbol in math, f"{symbol} is no longer inside the extracted block"
