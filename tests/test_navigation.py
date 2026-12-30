import json
import subprocess
import tempfile
import unittest
from pathlib import Path


class NavigationTest(unittest.TestCase):
    def test_all_published_links(self):
        chapters = json.loads(Path('books/cookbook.json').read_bytes())['units']
        edges = [u['id'] + ':' + target for u in chapters for target in u['related']]
        self.assertTrue(edges)
        with tempfile.TemporaryDirectory() as classes:
            subprocess.run(['javac', '-d', classes, 'src/ReadingTrail.java', 'tests/TrailTest.java'], check=True)
            subprocess.run(['java', '-ea', '-cp', classes, 'dev.vivy.archive.TrailTest', *edges], check=True)
