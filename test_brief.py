"""Offline tests: python3 -m unittest"""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import brief

OVERVIEW = '''monitorCount: 9
withViolations: 1
monitors[1]{clearCount,criticalCount,deviatingCount,flappingCount,id,identifier,name,status,unknownCount}:
  32,1,0,0,7,"urn:x:certificate-expiration","Certs, all",ENABLED,0'''
VIOLATIONS = '''violationCount: 2
violations[2]{checkStateId,checkStateIdentifier,componentIdentifier,componentName,componentType,healthState,lastUpdated}:
  b,key0,"urn:kubernetes:/c1:ns1:secret/ok",ok,secret,CLEAR,1
  a,key1,"urn:kubernetes:/c1:ns1:secret/tls",tls,secret,CRITICAL,1'''


def item(key="k", state="CRITICAL", **extra):
    return {"key": key, "monitor": "M", "monitor_id": "urn:x:m", "component": "c", "type": "pod",
            "urn": "urn:kubernetes:/c1:ns1:pod/c", "cluster": "c1", "namespace": "ns1",
            "state": state, **extra}


class FakeMCP:
    def __init__(self, overview=OVERVIEW):
        self.overview = overview

    def call(self, tool, **arguments):
        return self.overview if tool == "monitors_overview" else VIOLATIONS


class Tests(unittest.TestCase):
    def test_collect_does_not_confuse_clear_with_critical(self):
        total, items, warnings = brief.collect(FakeMCP())
        self.assertEqual(warnings, [])
        self.assertEqual((total, len(items)), (9, 1))
        self.assertEqual((items[0]["cluster"], items[0]["namespace"]), ("c1", "ns1"))
        self.assertEqual(items[0]["monitor"], "Certs, all")

    def test_missing_rows_are_reported(self):
        warnings = brief.collect(FakeMCP(OVERVIEW.replace("32,1,", "32,2,")))[2]
        self.assertEqual(len(warnings), 1)

    def test_server_side_filter_is_not_used(self):
        """The server applies limit before health_state, which loses failing rows."""
        class Spy(FakeMCP):
            def call(self, tool, **arguments):
                if tool == "monitor_violations":
                    assert "health_state" not in arguments and arguments["limit"] > 33
                return super().call(tool, **arguments)
        brief.collect(Spy())

    def test_table_format_change_is_an_error(self):
        for text in ("nothing here", "t[2]{a,b}:\n  1,2", "t[1]{a,b}:\n  1"):
            with self.assertRaises(brief.BriefError):
                brief.parse_table(text, "t")
        self.assertEqual(brief.parse_table('t[1]{a,b}:\n  "x, \\"y\\"",2', "t"),
                         [{"a": 'x, "y"', "b": "2"}])
        self.assertEqual(brief.parse_table("t[0]:", "t"), [])

    def test_noise_needs_both_patterns(self):
        rule = {"monitor": "m$", "component": ":ns1:", "reason": "why"}
        attention, noise = brief.split_noise(
            [item("a"), item("b", urn="urn:kubernetes:/c1:other:pod/c"),
             item("c", monitor_id="urn:x:z")], [rule])
        self.assertEqual([i["key"] for i in noise], ["a"])
        self.assertEqual([i["key"] for i in attention], ["b", "c"])

    def test_diff(self):
        self.assertEqual(brief.diff([item()], None, {"k"}), (None, None))
        old = [item("same"), item("worse", "DEVIATING"), item("gone"), item("now-noise")]
        now = [item("same"), item("worse"), item("new")]
        new, cleared = brief.diff(now, old, {"same", "worse", "new", "now-noise"})
        self.assertEqual([i["key"] for i in new], ["worse", "new"])
        self.assertEqual([i["key"] for i in cleared], ["gone"])

    def test_invented_numbers(self):
        self.assertFalse(brief.invented_numbers("node-02 over 12 hours", "trend over 12 hours"))
        self.assertTrue(brief.invented_numbers("There are 87.", "trend over 12 hours"))

    def test_write_tools_are_refused(self):
        client = object.__new__(brief.MCP)
        with self.assertRaises(brief.BriefError):
            client.call("dashboard_create")

    def test_each_call_has_its_own_id(self):
        sent = []

        class Client(brief.MCP):
            def _post(self, message):
                sent.append(message.get("id"))
                return {"content": []}

        client = Client("https://example.com/mcp", "token")
        client.call("monitors_overview")
        client.call("monitors_overview")
        ids = [i for i in sent if i is not None]
        self.assertEqual(len(ids), len(set(ids)))

    def test_reply_formats(self):
        body = json.dumps({"id": 2, "result": {"ok": 1}})
        for text in (body, "event: message\ndata: " + body + "\n\n"):
            self.assertEqual(brief.parse_reply(text, 2), {"ok": 1})

    def test_dated_copies_are_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            brief.save_page(folder, datetime(2026, 1, 2, 3, 4, 5), "first")
            latest = brief.save_page(folder, datetime(2026, 1, 3, 3, 4, 5), "second")
            self.assertEqual(latest.read_text(), "second")
            self.assertEqual((folder / "brief-2026-01-02_030405.html").read_text(), "first")
            self.assertEqual((folder / "brief-2026-01-03_030405.html").read_text(), "second")

    def test_page_escapes_names(self):
        bad = item(component="<script>x</script>")
        page = brief.render(datetime.now().astimezone(), 1, [bad], [], [bad], [], "t", "<b>", None)
        self.assertNotIn("<script>x", page)
        self.assertNotIn("<b>", page)


if __name__ == "__main__":
    unittest.main()
