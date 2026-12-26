"""Run from the project root with python3 -B -m unittest scripts.test_retained_assets."""
import contextlib
import hashlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import build


class RetainedAssetsTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        root = Path(workspace.name)
        self.src = root / "src"
        self.out = root / "dist"
        shutil.copytree(build.SRC, self.src)
        paths = patch.multiple(build, SRC=self.src, OUT=self.out)
        paths.start()
        self.addCleanup(paths.stop)

    def rebuild(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            build.main()
        return {p.relative_to(self.out).as_posix(): p.read_bytes()
                for p in self.out.rglob("*") if p.is_file()}

    def check_cache_rules(self, files):
        blocks = files["_headers"].decode().strip().split("\n\n")
        self.assertLessEqual(len(blocks), 100)
        self.assertNotIn("Cache-Control", blocks[0])
        immutable = set()
        paths = set()
        for block in blocks[1:]:
            path, headers = block.split("\n", 1)
            self.assertNotIn(path, paths)
            paths.add(path)
            self.assertRegex(path, r"^/[\w./-]+$")
            self.assertIn(path[1:], files)
            if "immutable" in headers:
                self.assertEqual(headers, "  Cache-Control: public, max-age=31536000, immutable")
                immutable.add(path[1:])
        expected = {rel for rel in files if rel.endswith((".css", ".js", ".json"))}
        self.assertEqual(immutable, expected)
        return immutable

    def test_only_pinned_files_are_added(self):
        with patch.object(build, "RETAINED_ASSETS", {}):
            original = self.rebuild()
        (self.src / "assets/retained/extra.txt").write_bytes(b"ignore me")
        candidate = self.rebuild()
        added_rules = self.check_cache_rules(candidate) - self.check_cache_rules(original)
        expected = original.copy()
        for name, digest in build.RETAINED_ASSETS.items():
            path = "assets/" + name
            data = candidate[path]
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
            self.assertEqual(expected.setdefault(path, data), data)
        # Only the added paths may introduce new header blocks.
        blocks = candidate["_headers"].decode().rstrip().split("\n\n")
        unchanged = [block for block in blocks if block.split("\n", 1)[0][1:] not in added_rules]
        self.assertEqual(("\n\n".join(unchanged) + "\n").encode(), expected.pop("_headers"))
        self.assertEqual({k: v for k, v in candidate.items() if k != "_headers"}, expected)
        self.assertEqual(self.rebuild(), candidate)

    def test_headers_follow_changed_assets_without_stale_paths(self):
        original = self.check_cache_rules(self.rebuild())
        for rel in ("assets/site.js", "assets/site.css"):
            with (self.src / rel).open("ab") as f:
                f.write(b"\n/* next release */\n")
        for home in (build.EN_HOME, build.ZH_HOME):
            p = self.src / home
            text = p.read_text(encoding="utf-8")
            p.write_text(text.replace('"keywords": "', '"keywords": "test ', 1), encoding="utf-8")
        changed = self.rebuild()
        updated = self.check_cache_rules(changed)
        pinned = {"assets/" + name for name in build.RETAINED_ASSETS}
        self.assertEqual(original & updated, pinned)
        self.assertEqual(len(updated - original), 4)
        for removed in original - updated:
            self.assertNotIn(removed, changed)
            self.assertNotIn(removed.encode(), changed["_headers"])

    def test_header_limits_and_wildcards(self):
        # Six fixed rules leave room for 94 immutable paths.
        paths = [f"assets/site.{i:08x}.js" for i in range(95)]
        self.assertEqual(build.build_headers(paths[:94]).count("immutable"), 94)
        with self.assertRaisesRegex(SystemExit, "_headers"):
            build.build_headers(paths)
        for name in ("*", "a" * 2000):
            with patch.object(build, "STATIC_ASSETS", ["assets/" + name]):
                with self.assertRaises(SystemExit):
                    build.build_headers([])

    def test_static_file_cannot_overwrite_generated_path(self):
        original = self.rebuild()
        rel = next(f for f in original if f.endswith(".js") and Path(f).name not in build.RETAINED_ASSETS)
        (self.src / rel).write_bytes(b"different script")
        with patch.object(build, "STATIC_ASSETS", build.STATIC_ASSETS + [rel]):
            with self.assertRaisesRegex(SystemExit, "conflicting bytes"):
                self.rebuild()
        self.assertEqual((self.out / rel).read_bytes(), original[rel])

    def test_conflicts_stop_before_replacing_output(self):
        self.rebuild()
        name = next(iter(build.RETAINED_ASSETS))
        dest = self.out / "assets" / name
        dest.write_bytes(b"conflicting file")
        with self.assertRaisesRegex(SystemExit, "conflicting bytes"):
            self.rebuild()
        self.assertEqual(dest.read_bytes(), b"conflicting file")
        src = self.src / "assets/retained" / name
        src.write_bytes(b"corrupt snapshot")
        with self.assertRaisesRegex(SystemExit, "fingerprint mismatch"):
            self.rebuild()
        src.unlink()
        with self.assertRaisesRegex(SystemExit, "missing or invalid"):
            self.rebuild()
        self.assertEqual(dest.read_bytes(), b"conflicting file")

    def test_same_path_requires_identical_bytes(self):
        name = next(iter(build.RETAINED_ASSETS))
        data = (self.src / "assets/retained" / name).read_bytes()
        build.add_retained_assets({"assets/" + name: data})
        with self.assertRaisesRegex(SystemExit, "conflicting bytes"):
            build.add_retained_assets({"assets/" + name: b"short hash collision"})

    def test_reused_script_has_one_cache_rule(self):
        name = next(name for name in build.RETAINED_ASSETS if name.endswith(".js"))
        shutil.copyfile(self.src / "assets/retained" / name, self.src / "assets/site.js")
        files = self.rebuild()
        self.assertIn("assets/" + name, self.check_cache_rules(files))
        self.assertIn(("/assets/" + name).encode(), files["index.html"])
