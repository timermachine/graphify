from __future__ import annotations

import pytest

from graphify.extract import extract_js


@pytest.mark.parametrize("suffix", [".js", ".ts", ".tsx"])
def test_flat_it_and_test_calls_emit_nodes(tmp_path, suffix):
    source = tmp_path / f"flat{suffix}"
    source.write_text(
        """
it("does the first thing", () => {
  expect(1).toBe(1);
});

test("does the second thing", function () {
  expect(2).toBe(2);
});
""",
        encoding="utf-8",
    )

    result = extract_js(source)
    labels = {node["label"] for node in result["nodes"]}

    assert "does the first thing" in labels
    assert "does the second thing" in labels


def test_nested_describe_blocks_emit_nested_test_nodes(tmp_path):
    """The realistic jest shape: it()/test() cases living inside one or more
    nested describe() callbacks, not at module level. graphify's generic
    node-emission walk treats function bodies as opaque (prevents phantom
    nodes for ordinary locals), so this requires explicit recursion into a
    matched describe/it/test call's own callback body -- this is the case
    that a first, naive fix (module-level-only) would still miss."""
    source = tmp_path / "nested.test.ts"
    source.write_text(
        """
describe("outer suite", () => {
  it("does the outer thing", () => {
    expect(1).toBe(1);
  });

  describe("inner suite", () => {
    it("does the inner thing", () => {
      expect(2).toBe(2);
    });
  });
});
""",
        encoding="utf-8",
    )

    result = extract_js(source)
    labels = {node["label"] for node in result["nodes"]}

    assert {"outer suite", "does the outer thing", "inner suite", "does the inner thing"} <= labels


def test_duplicate_test_names_across_describe_blocks_both_emit(tmp_path):
    """Two `it("renders correctly")` calls in different describe() blocks is
    extremely common real-world jest code. A name-only node id would collide
    and silently drop the second one via graphify's existing seen_ids dedup
    -- the id must be disambiguated (by line number) to avoid this."""
    source = tmp_path / "dup_names.test.ts"
    source.write_text(
        """
describe("suite A", () => {
  it("renders correctly", () => {
    expect(1).toBe(1);
  });
});

describe("suite B", () => {
  it("renders correctly", () => {
    expect(2).toBe(2);
  });
});
""",
        encoding="utf-8",
    )

    result = extract_js(source)
    dup_nodes = [n for n in result["nodes"] if n["label"] == "renders correctly"]

    assert len(dup_nodes) == 2
    assert {n["source_location"] for n in dup_nodes} == {"L3", "L9"}


def test_skip_and_each_call_forms_still_resolve_base_name(tmp_path):
    source = tmp_path / "modifiers.test.ts"
    source.write_text(
        """
describe("suite", () => {
  it.skip("is skipped", () => {
    expect(1).toBe(1);
  });

  it.only("is the only one", () => {
    expect(2).toBe(2);
  });
});
""",
        encoding="utf-8",
    )

    result = extract_js(source)
    labels = {node["label"] for node in result["nodes"]}

    assert "is skipped" in labels
    assert "is the only one" in labels


def test_non_test_calls_are_not_treated_as_test_registrations(tmp_path):
    """A call to some other function that happens to take a string then a
    function (not it/test/describe/hook names) must not be misclassified."""
    source = tmp_path / "not_a_test.ts"
    source.write_text(
        """
registerHandler("some-event", () => {
  doSomething();
});
""",
        encoding="utf-8",
    )

    result = extract_js(source)
    labels = {node["label"] for node in result["nodes"]}

    assert "some-event" not in labels
