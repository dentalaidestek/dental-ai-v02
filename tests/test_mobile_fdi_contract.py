"""Regression checks for the FDI tooth-number contract shared by mobile clinical endpoints."""
import ast
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "app" / "mobile_api.py"


def _load_validator():
    # The mobile wrapper delegates to the shared tooth_surface_status
    # validator; load the real function so the 52-number contract is checked
    # against the exact implementation the clinical routes call. The old
    # AST-fragment exec raised NameError because the wrapper is not
    # self-contained any more.
    from app.mobile_api import _valid_fdi_tooth_number
    return _valid_fdi_tooth_number


def test_fdi_all_and_only_52_valid_numbers():
    valid = {f"{q}{n}" for q in "1234" for n in "12345678"} | {f"{q}{n}" for q in "5678" for n in "12345"}
    validator = _load_validator()
    assert len(valid) == 52
    for number in (f"{a}{b}" for a in "0123456789" for b in "0123456789"):
        assert validator(number) is (number in valid), number
    for number in ("", "1", "111", "55 ", " 55", "A1", "59", "49", "00"):
        assert validator(number) is False


def test_mobile_clinical_routes_use_shared_fdi_validator():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    nodes = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    # mobile_update_tooth validates directly; mobile_create_treatment and
    # mobile_update_treatment centralise validation in
    # _normalize_treatment_payload, which itself calls the shared validator.
    normalize = nodes.get("_normalize_treatment_payload")
    assert normalize is not None, "treatment payload normalizer missing"
    assert any(
        isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        and call.func.id == "_valid_fdi_tooth_number"
        for call in ast.walk(normalize)
    ), "_normalize_treatment_payload"
    for name in ("mobile_update_tooth", "mobile_create_treatment", "mobile_update_treatment"):
        node = nodes.get(name)
        assert node is not None, name
        calls = {
            call.func.id for call in ast.walk(node)
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        }
        assert "_valid_fdi_tooth_number" in calls or "_normalize_treatment_payload" in calls, name


def test_tooth_updates_do_not_create_completed_treatments():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    update = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "mobile_update_tooth")
    assert not any(isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id == "Treatment" for item in ast.walk(update))


def test_tooth_surface_updates_validate_duplicates_and_ownership():
    source_text = SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(source_text)
    update = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "mobile_update_tooth")
    source = ast.get_source_segment(source_text, update)
    assert "len(set(payload.surfaces))" in source
    assert "patient.owner_user_id != user.id" in source
    assert "for surface_name in requested_surfaces" in source
    assert "session.commit()" in source


WEB_SOURCE = Path(__file__).resolve().parents[1] / "app" / "main.py"


def test_web_tooth_chart_does_not_invent_treatment_history():
    tree = ast.parse(WEB_SOURCE.read_text(encoding="utf-8"))
    update = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "update_tooth_status")
    assert not any(isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id == "Treatment" for item in ast.walk(update))


def test_web_tooth_chart_validates_fdi_and_note_length():
    source = WEB_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(source)
    update = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "update_tooth_status")
    route = ast.get_source_segment(source, update)
    # Web validation moved to the shared tooth_surface_status helpers; the
    # route must still reject invalid FDI numbers, oversized notes and
    # anatomically inapplicable surfaces.
    assert "valid_fdi_tooth_number(tooth_number)" in route
    assert "Geçersiz FDI diş numarası" in route
    assert "len(note) > 2000" in route
    assert "is_applicable_tooth_surface(tooth_number, surface)" in route


def test_independent_surface_endpoint_never_mutates_whole_tooth():
    source_text = SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(source_text)
    update = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "mobile_update_tooth_surface")
    source = ast.get_source_segment(source_text, update)
    assert "_valid_fdi_tooth_number(tooth_number)" in source
    assert "patient.owner_user_id != user.id" in source
    assert "ToothSurfaceStatus" in source
    assert "session.commit()" in source
    assert not any(isinstance(node, ast.Name) and node.id == "ToothStatus" for node in ast.walk(update))
    assert not any(isinstance(node, ast.Name) and node.id == "Treatment" for node in ast.walk(update))


def test_independent_surface_route_is_put():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    update = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "mobile_update_tooth_surface")
    assert any(isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "put" for dec in update.decorator_list)
