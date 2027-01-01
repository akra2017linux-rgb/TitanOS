import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from update_core import interpret

class TestUpdates(unittest.TestCase):
    def test_two_updates(self):
        r=interpret(0,"titanos-branding 0.3-1 -> 0.4-1\nlinux 6.1-1 -> 6.2-1\n")
        self.assertEqual(r.state,"available")
        self.assertEqual(len(r.updates),2)
        self.assertEqual(r.updates[0].available,"0.4-1")
    def test_no_updates(self):
        self.assertEqual(interpret(2,"").state,"none")
    def test_network_failure(self):
        self.assertEqual(interpret(1,"","erro de rede").state,"error")
    def test_unexpected_response(self):
        self.assertEqual(interpret(0,"invalid output").state,"error")
    def test_inconsistent_exit(self):
        self.assertEqual(interpret(2,"linux 1 -> 2").state,"error")
    def test_blank_lines(self):
        self.assertEqual(interpret(0,"\n").state,"none")
    def test_epoch_version(self):
        r=interpret(0,"libfoo 1:1.0-1 -> 2:2.0-1")
        self.assertEqual(r.updates[0].available,"2:2.0-1")

if __name__=="__main__": unittest.main()
