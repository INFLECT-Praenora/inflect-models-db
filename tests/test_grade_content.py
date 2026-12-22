"""The grade compares values and equations, not only names."""

import pytest

from inflect_models_db import extraction_for, get_model
from inflect_models_db.extraction import Auxiliary, Equation, Parameter
from inflect_models_db.grade import content_components
from test_extraction import _ex

TOY = "model m\n species X; X' = k*X; X = 1; k = 0.5;\nend"


def failed(ex, antimony):
    return [c.name for c in content_components(ex, antimony) if not c.ok]


def test_faithful_model_passes():
    assert failed(_ex(), TOY) == []


@pytest.mark.parametrize("old, new, component", [
    ("k = 0.5", "k = 0.6", "param-values"),
    ("X = 1", "X = 2", "initial-values"),
    ("k*X", "k*X^2", "equations"),
])
def test_each_kind_of_error_is_named(old, new, component):
    assert failed(_ex(), TOY.replace(old, new)) == [component]


@pytest.mark.parametrize("old, new, component", [
    ("k_pn = 1.8", "k_pn = 2.0", "param-values"),
    ("f_Nstar^6 / (x_dn^6 + f_Nstar^6)",
     "f_Nstar^5 / (x_dn^5 + f_Nstar^5)", "equations"),
])
def test_errors_the_name_check_missed(old, new, component):
    card = get_model("reynolds-2006-acute-inflammation")
    text = card.antimony()
    assert old in text
    assert failed(extraction_for(card), text.replace(old, new)) == [component]


def test_term_switched_off_by_a_zero_parameter_is_still_compared():
    """Two parameters are 0, so the terms they scale vanish at the printed values."""
    zeros = [Parameter("k", 0.5, "1/s", "Table 1"), Parameter("a", 0.0, "1/s", "Table 1"),
             Parameter("b", 0.0, "1/s", "Table 1")]
    ex = _ex(equations=[Equation("X", "k*X + a*X^2", "Eq. 1")], parameters=zeros)
    model = "model m\n species X; X' = k*X + a*X^2; X = 1; k = 0.5; a = 0; b = 0;\nend"
    assert failed(ex, model) == []
    assert failed(ex, model.replace("a*X^2", "b*X^2")) == ["equations"]


@pytest.mark.parametrize("rhs", ["k*f(X)", "k*X, with k small", "k*X*q", "k*X; k = 3"])
def test_unreadable_equation_fails(rhs):
    assert failed(_ex(equations=[Equation("X", rhs)]), TOY) == ["equations"]


def test_auxiliary_expressions():
    ex = _ex(equations=[Equation("X", "k*R")], auxiliaries=[Auxiliary("R", "X")])
    assert failed(ex, TOY) == []
