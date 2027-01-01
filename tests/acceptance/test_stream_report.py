"""A6. Every print map with streams says which names cover one, whether or not anyone asked."""
import unittest

from shapely.geometry import LineString, box

from chart_chandler.evaluate import agent_screen, atlas
from chart_chandler.evaluate import network_clearance as network
from tests.acceptance import test_network_clearance as clearance


class StreamReport(unittest.TestCase):
    render = clearance.NetworkClearance.render

    def inspect(self, task):
        spec, art, source = self.render(task)
        rows = {row["id"]: row for row in atlas.inspect_atlas(spec, art, source)["checks"]}
        self.assertEqual(rows["GEO-02"]["verdict"], "pass", rows["GEO-02"])
        return rows, atlas.layout(spec, art, len(atlas.controls(spec, art, source))), atlas.controls(spec, art, source)

    def test_default_map_names_every_label_on_a_stream_without_failing(self):
        for source in ("fork", "brook"):
            task = agent_screen.protocol(True)[0]["maps"][source]
            task = {k: v for k, v in task.items() if k not in ("stream_clearance", "road_clearance")}
            with self.subTest(source=source):
                rows, sheets, controls = self.inspect(task)
                # Count independently from the text boxes and source centerlines.
                hits = [label["name"] for sheet, control in zip(sheets, controls, strict=True)
                        for label in sheet["labels"]
                        if any(box(*label["box"]).intersects(line)
                               for kind, line in control["objects"].values() if kind == "stream")]
                self.assertTrue(hits)
                observed = rows["GEO-02"]["observation"]
                self.assertIn("stop names cover a stream: ", observed)
                for name in hits:
                    self.assertIn(name, observed)
                self.assertNotIn("covers a stream", rows["LBL-01"]["observation"])

    def test_combined_clearance_reports_the_same_answer_as_its_blocking_check(self):
        task = agent_screen.protocol(True)[0]["maps"]["fork"]
        rows, sheets, _ = self.inspect(dict(task, stream_clearance=True, road_clearance=True))
        self.assertEqual(rows["LBL-01"]["verdict"], "pass")
        total = sum(len(sheet["labels"]) for sheet in sheets)
        self.assertIn(f"Streams: all {total} stop names clear of every stream.", rows["GEO-02"]["observation"])

    def test_streams_drawn_without_being_requested_are_still_reported(self):
        # This brief asks about trees. The map draws streams anyway.
        task = dict(audience="Birder", purpose="Compare canopy at stops", geography={"source": "copper-vale"},
                    needs=["paper", "woodland"], page_budget=2)
        rows, _, _ = self.inspect(task)
        self.assertIn("stop names cover a stream: ", rows["GEO-02"]["observation"])

    def test_background_counts_and_unrelated_panels_do_not(self):
        sheet = dict(page=1, labels=[dict(name="A", box=(20, 14, 70, 26), size=11)], layers={}, paper_rects=[])
        control = dict(objects={"s": ("stream", LineString([(0, 27.5), (200, 27.5)]))})
        self.assertEqual(network.covered_streams(sheet, control), [])
        sheet["paper_rects"] = [(0, 0, 300, 300)]
        self.assertEqual(network.covered_streams(sheet, control), [])
        sheet["paper_rects"].append((18, 13, 72, 27))
        self.assertEqual(network.covered_streams(sheet, control), ["A"])
        # Printed ink counts even where the source line lies elsewhere.
        sheet["paper_rects"] = []
        sheet["layers"] = {"stream": [[(0, 20), (200, 20)]]}
        self.assertEqual(network.covered_streams(sheet, dict(objects={})), ["A"])
        self.assertEqual(network.covered_streams(sheet, control, []), [])
        self.assertEqual(network.covered_streams(sheet, control, ["Page 1: A covers a stream"]), ["A"])

    def test_long_reports_keep_the_full_count(self):
        text = network.stream_report([(1, 20, [f"Stop {i}" for i in range(15)])])
        self.assertIn("15 of 20", text)
        self.assertTrue(text.endswith("and 3 more."))

    def test_total_includes_sheets_without_streams(self):
        text = network.stream_report([(1, 2, None), (2, 1, ["Weir"])])
        self.assertEqual(text, "Streams: 1 of 3 stop names cover a stream: Weir (page 2).")
        # A stream sheet without names still counts as looked at.
        self.assertEqual(network.stream_report([(1, 2, None), (2, 0, [])]),
                         "Streams: all 2 stop names clear of every stream.")


if __name__ == "__main__":
    unittest.main()
